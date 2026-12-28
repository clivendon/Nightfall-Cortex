"""Read-only guard for two user-owned, CUDA-pinned local Ollama servers."""
import http.client
import json
import os
from pathlib import Path
import re
import subprocess

import psutil


DESKTOP = {'kwin_wayland', 'kwin_x11', 'xwayland', 'xorg', 'plasmashell',
           'steam', 'steamwebhelper', 'gnome-shell', 'discord'}
WINE_HELPERS = {'services.exe', 'explorer.exe', 'svchost.exe', 'winedevice.exe',
                'plugplay.exe', 'rpcss.exe', 'conhost.exe', 'start.exe', 'steam.exe',
                'steamwebhelper.exe', 'steamclient.exe', 'wineboot.exe', 'wineserver',
                'wineserver64', 'wineconsole.exe', 'toolhelp.exe', 'rundll32.exe'}
STEAM_TOOLS = ('proton ', 'steamlinuxruntime', 'steamworks shared', 'steam controller configs',
               'steamvr driver', 'steamworks sdk', 'proton-', 'steam client', 'steam linux runtime')


def _run(*args):
    return subprocess.check_output(['nvidia-smi', *args], text=True, timeout=2,
                                   stderr=subprocess.DEVNULL).strip()


def _engines(config):
    """Match actual loopback listeners, independently of service and device ordering."""
    ports = {config[key]['port']: key for key in ('side', 'coder')}
    found = {}
    for proc in psutil.process_iter(['pid', 'name']):
        if proc.info['name'] != 'ollama':
            continue
        try:
            if proc.uids().real != os.getuid() or Path(proc.exe()).name != 'ollama':
                continue
            for sock in proc.net_connections('tcp'):
                if sock.status != 'LISTEN' or sock.laddr[0] != '127.0.0.1':
                    continue
                key = ports.get(sock.laddr[1])
                if not key:
                    continue
                env = proc.environ()
                card = env.get('CUDA_VISIBLE_DEVICES', '')
                if key in found or not card.startswith('GPU-') or ',' in card:
                    raise ValueError()
                if env.get('OLLAMA_NO_CLOUD') not in ('1', 'true'):
                    raise ValueError()
                found[key] = (card, proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if 'side' not in found:
        raise ValueError()
    return found


def _query(port, endpoint, payload=None):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=1)
    try:
        conn.request('POST' if payload else 'GET', '/api/' + endpoint,
                     json.dumps(payload) if payload else None, {'Content-Type': 'application/json'})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError()
        raw = response.read(2**20 + 1)
        if len(raw) > 2**20:
            raise ValueError()
        return json.loads(raw)
    finally:
        conn.close()


def _models(port, endpoint):
    models = _query(port, endpoint)['models']
    if not isinstance(models, list):
        raise ValueError()
    return models


def _installed(service):
    tag = service['model']
    matches = [item for item in _models(service['port'], 'tags')
               if tag in (item.get('name'), item.get('model'))]
    if len(matches) != 1:
        return False
    item = matches[0]
    if (item.get('name') != tag or item.get('model') != tag or item.get('remote_host')
            or item.get('remote_model') or type(item.get('size')) is not int or item['size'] <= 0):
        return False
    info = _query(service['port'], 'show', {'model': tag})
    caps = info.get('capabilities')
    return (not info.get('remote_host') and not info.get('remote_model') and not info.get('error')
            and isinstance(caps, list) and 'completion' in caps and 'tools' in caps)


def _devices():
    """Use one physical inventory for both servers. UUID prefixes never identify a card."""
    rows = _run('--query-gpu=index,uuid,memory.free,utilization.gpu', '--format=csv,noheader,nounits')
    devices = {}
    indices = set()
    for row in rows.splitlines():
        index, uuid, free, util = row.split(', ')
        index = int(index)
        if (index in indices or uuid in devices or
                not re.fullmatch(r'GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', uuid)):
            raise ValueError()
        indices.add(index)
        # Only the coding GPU requires usable free memory and load counters.
        devices[uuid] = (index, free, util)
    return devices


def _allocations():
    rows = _run('--query-compute-apps=gpu_uuid,pid,used_gpu_memory', '--format=csv,noheader,nounits')
    return [(card, int(pid), mem) for card, pid, mem in
            (row.split(', ') for row in rows.splitlines())]


def _workers(proc):
    return {p.pid for p in proc.children(recursive=True) if p.name() in ('llama-server', 'ollama')}


def _placed(models, service, workers, uuid, allocations):
    """A loaded model needs real VRAM and a worker on only the assigned GPU."""
    if len(models) != 1 or models[0]['name'] != service['model']:
        return False
    size = models[0].get('size_vram')
    cards = {card for card, pid, mem in allocations if pid in workers and int(mem) > 0}
    return type(size) is int and size > 0 and cards == {uuid}


def _clients(index, uuid, allocations):
    readings = {}
    found = False
    fb = 9  # Headerless modern output. Older drivers omit the JPEG and OFA columns.
    for line in _run('pmon', '-s', 'um', '-c', '1').splitlines():
        cols = line.split()
        if cols[:3] == ['#', 'gpu', 'pid']:
            fb = cols.index('fb') - 1
            continue
        if not cols or cols[0] != str(index):
            continue
        found = True
        if cols[1] != '-':
            sm, memory = 0 if cols[3] == '-' else int(cols[3]), int(cols[fb])
            pid = int(cols[1])
            prev_sm, prev_mem = readings.get(pid, (0, 0))
            readings[pid] = (max(sm, prev_sm), max(memory, prev_mem))
    if not found:
        raise ValueError()
    compute = set()
    for card, pid, mem in allocations:
        if card == uuid:
            compute.add(pid)
            readings.setdefault(pid, (0, int(mem)))
    return readings, compute


def _busy(readings, workers, util, games):
    names = {}
    for proc in psutil.process_iter(['pid', 'name', 'exe', 'status']):
        data = proc.info
        if data['status'] == psutil.STATUS_ZOMBIE:
            continue
        name = (data['name'] or '').casefold()
        exe = (data['exe'] or '').casefold()
        names[data['pid']] = name
        if name in games or exe.rsplit('/', 1)[-1] in games:
            return True
        if name in DESKTOP or name in WINE_HELPERS:
            continue
        if name.endswith('.exe') or '/wine' in exe:
            try:
                work = proc.cwd().casefold()
                if '/steamapps/common/' in work:
                    exe = work + '/' + name
            except (OSError, psutil.Error):
                pass
        if '/steamapps/common/' in exe:
            suffix = exe.split('/steamapps/common/', 1)[1]
            if not suffix.startswith(STEAM_TOOLS) and not any(p in name for p in ('launcher', 'crashhandler', 'crashreport')):
                return True
    for pid, (sm, mem) in readings.items():
        if pid not in workers and names.get(pid) not in DESKTOP and (sm >= 18 or mem >= 900):
            return True
    return util >= 85 and not any(sm >= 20 and pid in workers for pid, (sm, _) in readings.items())


def choose_engine(config, coding):
    """Fail closed on an unverified assistant. Fall back on an uncertain coder."""
    fallback = 'blocked'
    try:
        engines = _engines(config)
        devices = _devices()
        side_uuid, assistant = engines['side']
        side = config['side']
        if side_uuid not in devices or not _installed(side):
            return fallback
        loaded = _models(side['port'], 'ps')
        allocations = None
        if loaded:
            allocations = _allocations()
            if not _placed(loaded, side, _workers(assistant), side_uuid, allocations):
                return fallback
        if not assistant.is_running():
            return fallback
        if not coding:
            return 'side'
        fallback = 'unverified'
        uuid, proc = engines['coder']
        coder = config['coder']
        if side_uuid == uuid or uuid not in devices or not _installed(coder):
            return fallback
        index, free, util = map(int, devices[uuid])
        models = _models(coder['port'], 'ps')
        if models and (len(models) != 1 or models[0]['name'] != coder['model']):
            return 'busy'
        workers = _workers(proc)
        if allocations is None:
            allocations = _allocations()
        readings, compute = _clients(index, uuid, allocations)
        if models and not _placed(models, coder, workers, uuid, allocations):
            return fallback
        if not models and workers.intersection(compute):
            return 'busy'
        threshold = config['warm_free_mib' if models else 'cold_free_mib']
        games = {s.casefold() for s in config['game_processes']}
        if free < threshold or _busy(readings, workers, util, games):
            return 'busy'
        return 'coder' if proc.is_running() else fallback
    except (KeyError, TypeError, AttributeError, ValueError, IndexError, OSError, RecursionError,
            psutil.Error, subprocess.SubprocessError, http.client.HTTPException):
        return fallback
