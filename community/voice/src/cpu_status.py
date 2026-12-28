"""On-demand temperature and load readings for the Intel CPU, without a background poller."""
from pathlib import Path
import math
import re
import psutil

THERMAL=Path('/sys/class/thermal')

def temperatures():
    """Package and hottest core in Celsius. Ignore the board, RAM, Wi-Fi and SSD."""
    package=None
    cores=[]
    try:
        for sensor in psutil.sensors_temperatures().get('coretemp', ()):
            c=sensor.current
            if c is None or not math.isfinite(c) or not 0 < c <= 130:
                continue
            if sensor.label=='Package id 0':
                package=c
            elif re.fullmatch(r'Core \d+',sensor.label or ''):
                cores.append(c)
    except (OSError, ValueError, AttributeError, psutil.Error):
        pass
    if package is None:
        for zone in THERMAL.glob('thermal_zone*'):
            try:
                if (zone/'type').read_text().strip()!='x86_pkg_temp':
                    continue
                c=int((zone/'temp').read_text().strip())/1000
                if 0 < c <= 130:
                    package=c
                    break
            except (OSError, ValueError):
                continue
    return package, max(cores,default=None)

def load():
    try:
        return round(psutil.cpu_percent(interval=.12))
    except (OSError, ValueError, psutil.Error):
        return None

def status():
    package,core=temperatures()
    utilization=load()
    def fmt(n,unit):
        return 'unavailable' if n is None else f'{n:.0f}{unit}'
    return (f"CPU package temperature {fmt(package,'°C')}, "
            f"hottest core {fmt(core,'°C')}, CPU usage {fmt(utilization,'%')}.")

# Only current reading requests take the shortcut. Advice, compound questions and
# comparisons still go to the model with current sensor readings.
CURRENT_WORDS=set("""
a about am and are at available busy can check core cores could cpu cpus current currently
degrees do doing fahrenheit f c celsius for get give got have heat hot hottest how i in is it its
load look me much my now of on package percent percentage please processor processors
read reading right running see show tell temp temps temperature temperatures the usage
use utilization warm what whats where wheres you your
""".split())

def direct_answer(query,history):
    """Fast local path for current sensor questions. Leave advice and comparisons to chat."""
    text=re.sub(r"[^a-z0-9 ]","",query.lower().replace('’',"'"))
    text=re.sub(r'\bc\s*p\s*u\b','cpu',' '.join(text.split()))
    prior=next((h['content'].lower() for h in reversed(history) if h['role']=='user'),'')
    if re.fullmatch(r'(?:and |what about |how about )?(?:my |the )?(?:cpu|processor)(?: now)?', text):
        if re.search(r'\b(?:temp\w*|hot|warm)\b',prior):
            text+=' temperature'
        elif re.search(r'\b(?:usage|utilization|load)\b',prior):
            text+=' usage'
    if text in ('what about now','how about now','and now','check again','what is it now','whats it now'):
        if re.search(r'\b(cpu|processor)\b',prior) and re.search(r'\b(temp\w*|hot|warm)\b',prior) and not re.search('gpu|graphics',prior):
            text='cpu temperature'
    if not re.search(r'\b(cpu|cpus|processor|processors|hottest core)\b',text):
        return None
    if not set(text.split()).issubset(CURRENT_WORDS) or 'can my' in text:
        return None
    want_core='hottest core' in text or 'core temp' in text
    want_temp=bool(re.search(r'\b(temp(?:erature)?s?|hot|warm|heat)\b',text))
    want_load=bool(re.search(r'\b(usage|load|utilization|busy|percent|percentage)\b',text))
    if not (want_core or want_temp or want_load):
        return None
    f=bool(re.search(r'\b(fahrenheit|in f)\b',text))
    def degrees(c):
        return f'{c*1.8+32:.0f}°F' if f else f'{c:.0f}°C'
    parts=[]
    if want_temp or want_core:
        package,core=temperatures()
        if not want_core or 'package' in text:
            if package is not None:
                parts.append(f'Your CPU’s at {degrees(package)}.')
            else:
                parts.append("I can’t read the CPU package temperature right now.")
        if want_core or (package is None and core is not None):
            parts.append(f'The hottest core’s at {degrees(core)}.' if core is not None else
                         "I can’t read individual core temperatures right now.")
    if want_load:
        utilization=load()
        parts.append(f'CPU usage is {utilization}%.' if utilization is not None else
                     "I can’t read CPU usage right now.")
    return ' '.join(parts)
