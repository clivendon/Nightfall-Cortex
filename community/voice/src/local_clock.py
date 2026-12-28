"""Live local clock, independent of Ollama and network connections."""
from datetime import datetime, timedelta
import re


def stamp():
    return datetime.now().astimezone()


def clock_text(t):
    # Keep the English suffix even under a 24-hour system locale.
    return f'{t.hour % 12 or 12}:{t.minute:02d} {"AM" if t.hour < 12 else "PM"}'


_DAYS = 'Monday Tuesday Wednesday Thursday Friday Saturday Sunday'.split()
_MONTHS = 'January February March April May June July August September October November December'.split()


def day_text(t):
    d = t.day
    ordinal = 'th' if 10 < d < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(d % 10, 'th')
    return f'{_DAYS[t.weekday()]}, {_MONTHS[t.month - 1]} {d}{ordinal}, {t.year}'


# Match whole requests so games, timers, appointments, locations and other
# questions that merely mention a time or date still reach the assistant.
_PREFIX = re.compile(
    r'^(?:(?:hey|hi|ok|okay|so|computer|jarvis|please|uh|um|well|yeah|now|real quick) )+')
_REQUEST = re.compile(
    r'^(?:(?:(?:can|would|could|will) you (?:please )?)?'
    r'(?:tell me|give me|show me|read me|check|read|say|get me|look up)|'
    r'(?:do you |you |would you |did you )?(?:happen to )?(?:know|have|got)|have you got|'
    r'(?:can|could) i (?:get|have)) ')
_TIME = re.compile(
    r'(?:(?:whats|what is|what s) )?(?:the |my )?(?:(?:local|current|system|pc) ){0,2}time'
    r'|what time(?: is it| it is| do you have| have you got| you got| we got| do we have)?'
    r'|(?:what is|whats) the time of day'
    r'|how late (?:is it|it is)|what does (?:the|my) clock (?:say|read|show)'
    r'|(?:the |my )?(?:system |local |pc )?clock')
_BOTH = re.compile(
    r'(?:(?:what is|whats|what are|what) )?(?:the )?(?:current |local |todays )?'
    r'(?:(?:day|date) and (?:the )?time|time and (?:the )?(?:date|day))'
    r'(?: is it| it is)?(?: today)?')
_DATE = re.compile(
    r'(?:(?:whats|what is|what was|what will|what) )?(?:the )?'
    r'(?:(?:current|todays|tomorrows|yesterdays) )?(?:date|day(?: of (?:the )?(?:week|month))?)'
    r'(?: is it| is it today| is it tomorrow| it is| is today| today is| today| tomorrow| yesterday| is tomorrow|'
    r' was yesterday| will it be tomorrow| will tomorrow be| are we on| are we in)?'
    r'|(?:what is|whats|what was) (?:today|yesterday|tomorrow)')


def answer(q, now=None):
    x = q.casefold().replace("'", "").replace("’", "")
    x = ' '.join(re.findall(r'\w+', x))
    if not re.search(r'\b(?:time|times|date|day|days|today|tomorrow|yesterday|late|clock)\b', x):
        return None
    x = re.sub(r'\b(?:fucking|freaking|damn|the hell|the fuck|the heck|exactly|actually|even|just|currently|really)\b', '', x)
    x = _PREFIX.sub('', ' '.join(x.split()))
    # Duration or availability questions should not be reported as clock readings.
    if re.fullmatch(r'(?:(?:do )?you |have you )?(?:have|got) time(?: for me)?|what is time', x):
        return None
    # The small local recognizer sometimes hears “tell me the date” as
    # “tell me for date”. Keep the correction specific to this command.
    x = re.sub(r'^tell me for (?=date and time\b)', 'tell me the ', x)
    x = _REQUEST.sub('', x)
    x = re.sub(r'(?: (?:now|right now|please|real quick|for me|here|where i am|on my pc|on my computer))+$', '', x)
    x = re.sub(r'^what times it\b', 'what time is it', x)
    x = re.sub(r'^what days it\b', 'what day is it', x)
    t = now or stamp()
    if _TIME.fullmatch(x):
        return 'It’s ' + clock_text(t) + '.'
    if _BOTH.fullmatch(x):
        return 'It’s ' + clock_text(t) + ' on ' + day_text(t) + '.'
    if _DATE.fullmatch(x):
        if 'tomorrow' in x:
            return 'Tomorrow is ' + day_text(t + timedelta(days=1)) + '.'
        if 'yesterday' in x:
            return 'Yesterday was ' + day_text(t - timedelta(days=1)) + '.'
        return 'It’s ' + day_text(t) + '.'
    return None


def pronounce(m):
    hour, minute, suffix = m.groups()
    minute = int(minute)
    reading = hour
    if minute:
        reading += (' oh ' if minute < 10 else ' ') + str(minute)
    # eSpeak en-us pronounces “ay” like “eye”. “eh” produces the letter A.
    return reading + (' eh em' if suffix.upper() == 'AM' else ' pee em')
