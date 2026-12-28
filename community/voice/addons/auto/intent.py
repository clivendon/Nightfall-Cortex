"""Offline English routing hints, never permissions."""
import re


def _plain(text):
    """Keep quoted examples, links and pasted code from selecting an engine."""
    text = text[:24000].casefold().translate(str.maketrans('“”‘’', '""\'\''))
    text = re.sub(r'(?m)^\s*>[^\n]*', ' ', text)
    text = re.sub(r'(?s)(?:\x60{3}.*?(?:\x60{3}|$)|~~~.*?(?:~~~|$)|\x60[^\x60]*\x60|"[^"]*(?:"|$)|https?://\S+)', ' ', text)
    text = re.sub(r"(?<!\w)'[^'\n]*'(?!\w)", ' ', text)
    text = re.sub(r"(?<=\w)'(?=\w)", '', text)
    text = re.sub(r'\bc(?:\+\+| plus plus)(?!\w)', 'cpp', text)
    text = re.sub(r'\bc(?:#| sharp)(?!\w)', 'csharp', text)
    return re.sub(r'[^a-z0-9.]+', ' ', text).strip(' .')


def preference(text, config):
    """Exact commands only. Quoted examples, temperatures and voice evidence are not orders."""
    if not isinstance(text, str):
        return None
    query = _plain(re.split(r'\n\n(?:Local, read-only |Recent on-device reading )', text, maxsplit=1)[0])
    targets = set()
    for key, labels in (('side', r'(?:small|smaller|side|assistant|secondary) (?:gpu|card|model)'),
                        ('coder', r'(?:big|bigger|large|larger|coding|main|primary) (?:gpu|card|model)')):
        alternatives = [labels]
        for alias in config.get(key, {}).get('aliases', []):
            label = re.escape(alias.casefold())
            alternatives.append((r'(?:rtx ?)?' if alias.isdigit() else '') + label)
        card = r'\b(?:' + '|'.join(alternatives) + r')\b'
        # Parse negative instructions in the same match so "don't use" cannot also be "use".
        for match in re.finditer(r"\b(?:(dont|do not|never) )?(?:use|switch to|stay on|keep (?:it|this) on|run (?:it|this) on) (?:my |the )?" + card, query):
            targets.add(('coder' if key == 'side' else 'side') if match[1] else key)
    return 'conflict' if len(targets) > 1 else next(iter(targets), None)


def choose(text, previous=None):
    if not isinstance(text, str):
        return 'normal'
    text = re.split(r'\n\n(?:Local, read-only |Recent on-device reading )', text, maxsplit=1)[0]
    s = _plain(text)
    if not s:
        return 'code' if re.search(r'\x60{3}(?:python|js|ts|rust|cpp|go|java)\b', text, re.I) else 'normal'

    def has(pattern):
        return bool(re.search(r'\b(?:' + pattern + r')\b', s))

    requested = preference(text, {})
    if requested:
        return 'code' if requested == 'coder' else 'side'
    coding = has(r'coding|programming|codebase|code audit|source code|source files?|repo(?:sitory)?|pull requests?|unit tests?|test suite|refactor\w*|debug\w*|bugfix\w*|stack trace|traceback|compil(?:e|er|ing|ation)|recompile|linker|lint(?:ing)?|syntax error|segfault|dependency error|build error|build failed|memory leak|git diff|cargo build|cmake|npm run|pytest')
    coding |= has(r'(?:review|inspect|analy[sz]e|look (?:over|at|through|into)|go (?:over|through)|check|audit|improve|optimi[sz]e|work on|fix|test|build|rebuild|change|edit|implement|write|create|make|patch|develop|update|add|explain|rewrite|design|finish|run) (?:\w+ ){0,9}(?:projects?|code|source|architecture|scripts?|functions?|classes?|program|plugins?|modules?|patch|diff|tests?|app|application|api|feature|backend|frontend|website|tool|launcher|implementation|algorithm|config file|code base|library|shader|bugs?)')
    coding |= has(r'code (?:reviews?|analysis|changes)|(?:write|generate|review|improve|fix|build) (?:\w+ ){0,3}(?:cpp|csharp|python|rust|bash|javascript|typescript|sql|golang|java)|(?:build|project) (?:review|analysis)|(?:fix|find|check) (?:\w+ ){0,5}(?:bugs?|errors?)')
    coding |= bool(re.search(r'\.(?:py|rs|cpp|h|tsx?|jsx?|go|java|cs|lua|sh|sql)\b', s))
    symptom = has(r'crash(?:ed|es|ing)?|froze|freez(?:e|es|ing)|frozen|hung|stopped (?:working|responding)|failed to (?:launch|start)|wont (?:start|launch)|black screen')
    if symptom and has(r'game|app|program|system|driver|software|it|this') and not has(r'^(?:did|has|is|was|when did)'):
        coding = True
    if has(r'(?:postal|zip|verification|one time|authentication|recovery|access|promo|confirmation|login|discount|security) codes?'):
        return 'normal'
    if coding:
        return 'code'
    if has(r'temps?|temperatures?|utili[sz]ation|usage|watts?|wattage|vram|ram|memory|fps|frame rate|disk space|power draw|sensors?|monitoring|how (?:hot|busy)|which gpu|whats using|what is using'):
        return 'monitor'
    if previous in ('code', 'side') and has(
        r'^(?:ok(?:ay)? |yes |yeah |please |then |and |just |now )*(?:do it|go ahead|continue|keep going|try again|run it|take another look|make (?:the|those|these) changes|do the same|(?:fix|test|implement|review|check|patch) (?:it|that|this|them|the rest))'
    ):
        return previous
    return 'normal'
