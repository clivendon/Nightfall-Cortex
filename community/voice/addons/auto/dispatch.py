"""Read a single local request on stdin. Only routing labels leave this process."""
import json
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import game_guard
import intent


def route(data):
    config = data['config']
    side, coder = config['side'], config['coder']
    aliases = set()
    for service in (side, coder):
        port, model = service['port'], service['model']
        if type(port) is not int or not 1024 <= port <= 65535:
            raise ValueError()
        names = service.get('aliases', [])
        if not isinstance(names, list) or len(names) > 12:
            raise ValueError()
        for name in names:
            if not isinstance(name, str) or not re.fullmatch(r'[a-zA-Z0-9]{2,24}', name) or name.casefold() in aliases:
                raise ValueError()
            aliases.add(name.casefold())
        if not isinstance(model, str) or not re.fullmatch(r'[a-zA-Z0-9_./:-]{1,200}', model) or 'cloud' in model.casefold():
            raise ValueError()
    if side['port'] == coder['port'] or side['model'] == coder['model']:
        raise ValueError()
    for key in ('warm_free_mib', 'cold_free_mib'):
        if type(config[key]) is not int or config[key] < 1:
            raise ValueError()
    if not isinstance(config['game_processes'], list) or any(
            not isinstance(game, str) or not game.strip() or '/' in game for game in config['game_processes']):
        raise ValueError()
    requested = intent.preference(data.get('text'), config)
    if requested == 'conflict' or (data.get('files') and requested == 'coder'):
        return {'route': 'incompatible'}
    if data.get('guard') or requested == 'coder':
        kind = 'code'
    elif requested == 'side':
        kind = 'side'
    elif data.get('files'):
        kind = 'normal'
    else:
        kind = intent.choose(data.get('text'), data.get('previous'))
    return {'intent': kind, 'route': game_guard.choose_engine(config, kind == 'code'),
            'required': requested == 'coder'}


if __name__ == '__main__':
    try:
        result = route(json.load(sys.stdin))
    except Exception:
        result = {'route': 'blocked'}
    print(json.dumps(result))
