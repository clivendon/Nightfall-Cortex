"""On-demand app and device readings. No argv, window titles, stored samples or polling."""
from collections import Counter
import os
import re
import subprocess
import time

import psutil


def _name(pid):
    root = f'/proc/{pid}'
    if os.stat(root).st_uid != os.getuid():
        return None
    name = os.path.basename(os.readlink(root + '/exe')).removesuffix(' (deleted)')
    if re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.+ -]{0,31}', name):
        return name


def _ram():
    # Sum proportional set sizes so a library shared by ten workers counts only
    # for their combined share, rather than ten copies of its resident pages.
    totals = Counter()
    for pid in psutil.pids():
        try:
            name = _name(pid)
            if not name:
                continue
            with open(f'/proc/{pid}/smaps_rollup', 'rb') as f:
                for line in f:
                    if line.startswith(b'Pss:'):
                        totals[name] += int(line.split()[1]) / 1024
                        break
        except (OSError, ValueError, IndexError):
            continue
    return totals


def _cpu():
    active = []
    for pid in psutil.pids():
        try:
            name = _name(pid)
            if name:
                p = psutil.Process(pid)
                p.cpu_percent()
                active.append((name, p))
        except (OSError, psutil.Error):
            continue
    time.sleep(.35)
    totals = Counter()
    cores = psutil.cpu_count() or 1
    for name, p in active:
        try:
            if p.is_running():
                totals[name] += p.cpu_percent() / cores
        except (OSError, psutil.Error):
            continue
    return totals


def _smi(*args):
    return subprocess.check_output(['/usr/bin/nvidia-smi', *args], text=True, timeout=2,
                                   errors='replace', stderr=subprocess.DEVNULL).splitlines()


def _cards():
    cards = {}
    rows = _smi('--query-gpu=index,name,memory.used,memory.total,memory.free,utilization.gpu,temperature.gpu',
                '--format=csv,noheader,nounits')
    for row in rows:
        i, name, used, total, free, util, temp = [s.strip() for s in row.split(',')]
        model = re.search(r'\b\d{4}\b', name)
        cards[int(i)] = (model[0] if model else 'GPU ' + i, used, total, free, util, temp)
    return cards


def _gpu_apps(memory):
    # pmon reports graphics clients as well as compute clients. The fourth
    # column is framebuffer MiB in m mode and SM utilization in u mode.
    by_card = {}
    for row in _smi('pmon', '-s', 'm' if memory else 'u', '-c', '1'):
        fields = row.split(None, 4)
        if len(fields) < 4 or not fields[0].isdigit() or not fields[3].isdigit():
            continue
        try:
            name = _name(int(fields[1]))
            if name:
                by_card.setdefault(int(fields[0]), Counter())[name] += int(fields[3])
        except (OSError, ValueError):
            continue
    return by_card


def _size(mib):
    if mib < 1:
        return 'under 1 MiB'
    return f'{mib / 1024:.1f} GiB' if mib >= 1024 else f'{mib:.0f} MiB'


def _normal(q):
    q = re.sub(r"[^a-z0-9]+", " ", q.lower().replace("'", "").replace("’", "")).strip()
    q = re.sub(r'\b([gc])\s*p\s*u\b', r'\1pu', q)
    # Fold spelled letters before matching phrases like "GPU R A M".
    q = re.sub(r'\b(?:v ?)?r ?a ?m\b', lambda m: m[0].replace(' ', ''), q)
    q = re.sub(r'\b(?:video|graphics|gpu) (?:ram|memory)\b', 'vram', q)
    q = re.sub(r'\brune ?(?:lite|light)\b', 'runelite', q)
    return q.replace('fifty eighty', '5080').replace('forty sixty', '4060')


def _rank(totals, resource, q, count, offset):
    memory = resource in ('RAM', 'VRAM')
    choices = [(n, v) for n, v in totals.most_common() if v > 0]
    # In "how much CPU is Firefox taking up", the verb describes the named app.
    # Keep explicit rankings such as a later "top three" follow-up.
    subject = re.match(r'how much .+? (?:is|are|does) (\w+(?: \w+){0,2}) (?:taking|using|use) up\b', q)
    if subject and not RANK.search(q[subject.end():]):
        q = subject[1]
    # If a particular app was requested, never substitute the overall winner.
    if not RANK.search(q):
        matches = [(n, v) for n, v in totals.items() if len(_normal(n)) >= 3 and
                   re.search(r'\b' + re.escape(_normal(n)).replace(' ', ' *') + r'\b', q)]
        if len(matches) != 1:
            return None
        choices = matches
    rows = choices[offset:offset + count]
    if not rows:
        return None
    def fmt(value):
        if memory:
            return _size(value)
        return 'under 1%' if 0 < value < 1 else f'{value:.0f}%'
    if len(rows) == 1:
        name, value = rows[0]
        return f'{name} is using {fmt(value)} of {resource}.'
    parts = [f'{name} at {fmt(value)}' for name, value in rows]
    conjunction = ' and ' if len(parts) == 2 else ', and '
    return f'For {resource}, ' + ', '.join(parts[:-1]) + conjunction + parts[-1] + '.'


RANK = re.compile(r'\b(?:most|highest|biggest|largest|top|main|hog\w*|using all|eating|chewing|consuming|using up|taking up|apps?|process(?:es)?|programs?|whats using|what is using|who is using)\b')
ACTION = re.compile(r'\b(?:close|end|stop|kill|open|start|restart|fix|free up|reduce|clear|diagnose|investigate|install|uninstall|change|launch|remove|delete|optimize|set|turn|compare|find out why|why|should|would|could i|used to|yesterday|recommend|need|upgrade|explain|average|leak|save|send|tell larpcode|alert|monitor|limit|check logs|history|record|before|after|mean|too high|too low|enough|how (?:do|can|would|could) i|how to|supposed|normal|safe|lower|increase|decrease|advice|tips|best|help|slow|lag|problem|broken|teach|breakdown of|crash\w*|download|replace|permission|tell me why|what if|write|read the|when|always|past)\b')
FOLLOW = re.compile(r'(?:and |show me |give me |what are |whats |list |tell me )?(?:the )?(?:top (?:two|2|three|3|five|5)|next (?:one|two|2|three|3)|what else|who else|which one comes next|second|second most|what about now|check again|how about now|now)(?: apps| programs| processes)?')


RANK_COUNT = re.compile(r'\b(?:top|next) (two|2|three|3|five|5)\b')
COUNTS = {'two': 2, '2': 2, 'three': 3, '3': 3, 'five': 5, '5': 5}


def answer(q, history):
    """Recognize current resource readings only. Leave other requests to Nightfall Cortex."""
    text = _normal(q)
    # "Use my 5080" delegates work. Only actual sensor questions belong here.
    if re.search(r'\b(?:review|look (?:at|over|through|into)|analy[sz]e|project|code|coding|programming|debug|refactor|compile|inspect|implement|build|develop|improve|audit|route|delegate|offload|switch to|move to|run on)\b',text):
        return None
    if re.search(r'\buse (?:the |my |both |your |rtx |nvidia ){0,4}(?:[1-9]0[1-9]0|gpus?|vram|graphics cards?)\b',text) and not re.match(r'^(?:how much|how many|which|does|what|who|is|are)\b',text):
        return None
    if not text or ACTION.search(text):
        return None
    recent = (_normal(h.get('content', '')) for h in reversed(history) if h.get('role') == 'user')
    prior = next((previous for previous in recent if not FOLLOW.fullmatch(previous)), '')
    offset = 0
    if FOLLOW.fullmatch(text) and prior and not ACTION.search(prior):
        offset = int(bool(re.search(r'\b(?:else|next|second)\b', text)))
        if RANK_COUNT.search(text):
            prior = RANK_COUNT.sub('top', prior)
        text = prior + ' ' + text
    elif re.fullmatch(r'(?:and|what about|how about) (?:the |my )?(?:\d{4}|cpu|gpu|vram|ram|memory)', text):
        if RANK.search(prior):
            text += ' most'
        if re.search(r'\b(?:vram|memory|ram)\b', prior) and re.search(r'\d{4}|gpu', text):
            text += ' vram'
        if re.search(r'\b(?:free|left|available|remaining)\b', prior):
            text += ' free'
        elif re.search(r'\b(?:hot|warm|temp\w*)\b', prior):
            text += ' temperature'
        elif re.search(r'\b(?:usage|utilization|load|using)\b', prior):
            text += ' usage'
    gpu = bool(re.search(r'\b(?:gpus?|vram|graphics cards?|[1-9]0[1-9]0)\b', text))
    cpu = bool(re.search(r'\b(?:cpu|processor)\b', text))
    memory = bool(re.search(r'\b(?:ram|memory|vram)\b', text))
    if not (cpu or memory or gpu) or (cpu and (gpu or memory)):
        return None
    if re.search(r'\b(?:disk|storage|swap|fps|drive|power|network|cost|speed|cache|bandwidth|clock|model|settings|performance|game settings)\b', text):
        return None
    rank = bool(RANK.search(text))
    requested = RANK_COUNT.search(text)
    count = 3 if re.search(r'\b(?:apps|programs|processes)\b', text) else 1
    if requested:
        count = COUNTS[requested[1]]
    usage = bool(re.search(r'\b(?:usage|used|using|taking|use|load|utilization|busy|working|percent)\b', text))
    available = bool(re.search(r'\b(?:free|left|available|remaining|total|have|got)\b', text))
    thermal = bool(re.search(r'\b(?:heat|temps?|temperatures?|hot|warm)\b', text))
    if not (rank or usage or available or thermal):
        return None
    if re.search(r'\b(?:the|my) (?:games?|apps?|program|browser|process|ai|model) (?:using|taking|use)\b', text):
        return None
    named = not rank and bool(re.search(r'\b(?:is|does|are) (?!my |the |being |in |used |available|free|left|remaining|currently |it |on |there |i )\w+(?: \w+){0,2} (?:using|taking|use)\b', text))
    if not (rank or named) and re.search(r'\b(?:of|for|by) (?!ram|memory|vram|gpu|the|cpu|my|this|those|these|both|us|each)\w+', text):
        return None
    try:
        if cpu:
            return _rank(_cpu(), 'CPU', text, count, offset) if rank or named else None
        if not gpu:
            if rank or named:
                return _rank(_ram(), 'RAM', text, count, offset)
            if thermal or not (available or usage):
                return None
            m = psutil.virtual_memory()
            return (f'You have {_size(m.available / 2**20)} of RAM available. '
                    f'{_size((m.total - m.available) / 2**20)} of {_size(m.total / 2**20)} is in use.')
        cards = _cards()
        numbers = re.findall(r'\b[1-9]0[1-9]0\b', text)
        if numbers:
            cards = {i: card for i, card in cards.items() if card[0] in numbers}
        apps = _gpu_apps(memory) if rank or named else {}
        lines = []
        for i, (model, used, total, free, util, temp) in cards.items():
            if rank or named:
                line = _rank(apps.get(i, Counter()), 'VRAM' if memory else 'GPU', text, count, offset)
                if line:
                    lines.append(f'On the {model}, {line}')
                continue
            stats = []
            if thermal:
                val = float(temp)
                stats.append(f'{val * 1.8 + 32:.0f} degrees Fahrenheit' if 'fahrenheit' in text else f'{val:.0f}°C')
            if usage and not memory and not available:
                stats.append(f'{int(util)}% busy')
            if stats:
                lines.append(f'The {model} is ' + ' and '.join(stats) + '.')
            if memory or available:
                if available and 'total' not in text:
                    lines.append(f'The {model} has {_size(float(free))} of VRAM free.')
                else:
                    lines.append(f'The {model} is using {_size(float(used))} of its {_size(float(total))} of VRAM.')
        return ' '.join(lines) or None
    except (OSError, psutil.Error, ValueError, subprocess.SubprocessError):
        return None
