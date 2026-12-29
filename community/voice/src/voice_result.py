"""Plain speech for long answers and specific, reviewable process queries."""
import re

def wants_overview(text):
    """Match requests about our last reply. Leave new topics and tasks to the chat."""
    s = ' '.join(text.casefold().replace('’', "'").split()).strip(' .,!?')
    if re.search(r"\b(?:rewrite|write|implement|install|disable|turn off|stop|don't|do not|never|instead of|without)\b", s):
        return False
    answer = r'(?:answer|reply|response|explanation|result|results|message)'
    target = (r'(?:(?:(?:the|your|that|this) )?(?:(?:last|previous|latest) )?' + answer +
              r'|what you (?:just )?(?:said|wrote|found)|that|this|it)')
    medium = r'(?:by voice|with your voice|out loud|aloud|to me|back|in (?:a few words|plain english))'
    style = r'(?:(?:short|quick|brief|voice|spoken|audio|verbal) ){0,2}'
    noun = r'(?:overview|summary|recap|gist|short version|quick version|highlights)'
    qualifiers = (r'(?:,? ' + medium + r')*(?:,? please)?'
                  r'(?: whenever you (?:do that|reply|answer)| every time| from now on)?')
    summary = style + noun + r'(?: (?:of|for|on) ' + target + r')?'
    requested = (r'(?:read|say|speak|repeat|sum up|summari[sz]e|recap) '
                 r'(?:me |back |out |aloud )*' + target)
    prompt = (r'(?:(?:hey|okay|ok|please|just|can you|could you|would you|will you|go ahead and)[, ]+)*'
              r'(?:(?:give me|tell me|let me hear|i want|i need|i.d like|what.s|what is|you should|you can) )?')
    request = r'(?:' + requested + r'|(?:(?:a|an|the) )?' + summary + r')'
    return bool(re.fullmatch(prompt + request + qualifiers, s)
                or re.search(r'\byou should be giving me (?:like )?(?:a |an |the )?' + summary + qualifiers + r'$',s))


def voice_disclaimer(text):
    """Catch the agent disavowing speech, including contractions and multiline replies."""
    s = ' '.join(text[:650].casefold().replace('’', "'").replace('*','').split())
    return bool(re.search(
        r"\b(?:i (?:can(?:'t|not| not)|don'?t have|have no|lack|am (?:unable|not able))|i'm (?:unable|not able)|"
        r"there(?:'s| is) no|no (?:available|built.in))\b[^.!?]{0,95}?"
        r"\b(?:text.to.speech|tts|voice (?:tool|or text|output|capability)|speak (?:aloud|out loud|to you)|"
        r"read [^.!?]{0,48}?(?:aloud|out loud)|play audio|generate speech|produce audio)\b", s))


def overview(text):
    """Pick a conclusion with a supporting fact or caveat. Work only on a speech copy."""
    if text.lstrip().lower().startswith(("<tool_call>","<function=")):
        return "The model returned an unfinished tool request. No result was verified."
    text = re.sub(r'(?:\x60{3}|~~~).*?(?:\x60{3}|~~~|\Z)', '\n', text, flags=re.S)
    # Stop at an embedded transcript. Do not repeat its speakers or treat
    # quoted instructions, commands or approval challenges as a new result.
    text = re.split(r'(?im)^\s*(?:>\s*|\*{2})?(?:user|assistant|system|developer|tool)\s*:',text,maxsplit=1)[0]
    if re.search(r'(?i)\b(?:token|secret|authorization|cookie|password|passwd|api[ _-]?key|'
                 r'recovery[ _-]?code)\b["\x27]?\s*[:=]|-----BEGIN |\b(?:gh[pousr]_|sk-|AKIA|xox[baprs]-)'
                 r'[\w-]{8,}|\b(?:confirm|approve|reject)(?: number)? (?:\d|one |two |three |four |five |six |seven |eight |nine )',
                 text):
        return 'The reply may include private details. Check the Nightfall Cortex tab.'
    text = re.sub(r'\x60[^\x60\n]*(?:\x60|$)', 'the item in chat', text, flags=re.M)
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    text = re.sub(r'https?://\S+', 'the link in chat', text)
    text = re.sub(r'(?<=\*\*)[ \t]+(?=\*\*|[-•] +\*\*)','\n',text)
    text = re.sub(r'(?m)^[ \t]*(?:#{1,6}\s+|[-*•>]\s+|\d+[.)]\s+)', '', text)
    # Preserve structural breaks even if a host flattens markdown to one line.
    text = re.sub(r'(?<=[.!?])\s+(?=\*\*[^*]+\*\*|[-•]\s+\*\*)', '\\n',text)
    text = re.sub(r'[*\x60]|__', '', text).strip()
    label = re.compile(r'(?i)^(?:short answer|quick answer|summary|overview|bottom line|in short|tl;?dr|'
                       r'conclusion|result|verdict|spoken overview|voice summary|key takeaway)(?:\s*[:.—–-]+\s*|$)')
    alert = re.compile(r"(?i)\b(?:warning|caution|failed|failure|blocked|risk|unable|cannot|"
                       r"didn.t|can.t|don.t|couldn.t|not (?:tested|verified|safe)|do not|never|still (?:needs|waiting))\b")
    action = re.compile(r'(?i)^(?:next(?: steps?| action)?|your next step|to finish|what to do next)'
                        r'(?:\s*[:.—–,-]+\s*|$)')
    numbers = re.compile(r'\b\d+(?:\.\d+)?(?:\s*(?:[GMKT]i?B|°[CF]|%|FPS|Hz|ms))?')
    candidates = []
    table = []
    priority = False
    next_line = False
    followup = ''
    for row in text.splitlines():
        row = ' '.join(row.split())
        if not row or row.startswith(('$ ', 'http')) or re.fullmatch(r'[-=|: ]+',row):
            continue
        if re.match(r'(?i)^(?:sudo |git |curl |wget |npm |pip |python3? |bash |export |'
                    r'def |import |const |function |[\[{<]|[\w.]+=)',row):
            continue
        if row.startswith('|'):
            cols = [s.strip() for s in row.strip('|').split('|')]
            if len(cols)>=2 and numbers.search(row):
                table.append(', '.join(cols[:3]))
            continue
        # Speak a process's resident RAM once. Heap allocations can be a
        # subset and should not sound like a second amount to add to the total.
        rss=re.match(r'(?i)^([a-z][a-z0-9 ._+-]{0,32}?)(?: itself)?:\s*RSS\s*[~≈]?\s*(\d+(?:\.\d+)? [GM]i?B)\b',row)
        if rss:
            row=rss[1]+' is using about '+rss[2]+' of RAM.'
        if label.match(row):
            priority = True
            row = label.sub('',row,count=1)
            if not row:continue
        if not priority and len(row)<48 and not numbers.search(row) and not alert.search(row) and len(text)>155 and not row.endswith(('.','!','?')):
            continue
        for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9])',row):
            if label.match(sentence):
                priority = True
                sentence=label.sub('',sentence,count=1)
            if re.match(r"(?i)^(?:let me (?:check|look|see|start)|i.ll (?:check|look|start)|here (?:are|is) (?:the|a) (?:details|summary|breakdown))\b",sentence):
                continue
            if not sentence:continue
            if action.match(sentence) or next_line:
                sentence=action.sub('',sentence,count=1)
                next_line=not sentence
                if sentence and not followup:
                    if ('the item in chat' in sentence or re.match(r'(?i)^(?:run |sudo |git |curl |bash |python3? )',sentence)):
                        followup='The next step is in chat.'
                    elif len(sentence)<=125:
                        followup='Next, '+sentence
                    else:
                        followup='Check the next step in chat.'
                continue
            # Prefer whole sentences. For long run-ons, split only on clause boundaries.
            clauses = [sentence]
            if len(sentence)>222:
                clauses = re.split(r';\s+|\s+[—–]\s+|,\s+(?=(?:but |so |and |however |while |which ))', sentence)
            for clause in clauses:
                if clause:
                    candidates.append((priority, clause.strip()))
                    priority=False

    if not candidates and not table and followup:return followup
    if not candidates and not table:
        return 'The full details are in your chat.'
    def phrase_key(s):
        return s.rstrip(' .!?…').casefold()

    # Keep the preferred wording, even when it appears later in the reply.
    preferred = [s for selected,s in candidates if selected]
    unique = {}
    for phrase in preferred + [s for _,s in candidates] + table:
        unique.setdefault(phrase_key(phrase), phrase)
    choices = list(unique.values())
    # Avoid a wall of unbroken text even when the original contains no punctuation.
    def shorten(s):
        if len(s)<=222:return s
        chunks = re.split(r',\s+|\s+(?=(?:because|although|and|but|so|while|however) )', s)
        short = chunks[0]
        for chunk in chunks[1:]:
            if len(short)+len(chunk)>202:break
            short+=', '+chunk
        if 30<=len(short)<=202 and not (alert.search(s) and not alert.search(short)):
            return short
        focus = alert.search(s) or numbers.search(s)
        if focus and focus.start()>182:
            tail = s[max(0,focus.start()-80):].split(' ',1)[-1]
            return tail if len(tail)<=202 else tail[:202].rsplit(' ',1)[0]+'…'
        return s[:202].rsplit(' ',1)[0]+'…'

    lead = shorten(choices[0])
    if followup:
        # Preserve a blocker ahead of the next action if space is tight.
        warning=next((s for s in choices[1:] if alert.search(s)),None)
        for part in (warning,followup):
            if not part or phrase_key(part) == phrase_key(lead):continue
            if len(lead)+len(part)+2<=225:
                lead+=(' ' if lead.endswith(('.','!','?','…')) else '. ')+part
            elif part==warning and not alert.search(lead):
                lead=shorten(part)
        return lead
    if len(choices)==1:return lead
    def score(s):
        return (bool(alert.search(s)), bool(numbers.search(s)))
    for fact in sorted(choices[1:], key=score, reverse=True):
        if alert.search(fact) and not alert.search(lead) and len(lead)+len(fact)+2>225:
            if not any(selected for selected, _ in candidates):return shorten(fact)
            continue
        if len(lead)+len(fact)+2<=225 and phrase_key(fact) != phrase_key(lead):
            return lead.rstrip(' :') + (' ' if lead.endswith(('.','!','?','…')) else '. ') + fact
    return lead


def process_review(command):
    """Describe only a fully matched, read-only process listing. Never execute it."""
    m=re.fullmatch(r'ps (aux --sort=-%(?:mem|cpu)|-eo pid,rss,comm --sort=-rss) *\| *head -(?:n )?([1-9][0-9]?)',command)
    if m:
        metric='CPU' if 'cpu' in m[1] else 'memory'
        extra=' This includes command lines, which can contain private information.' if 'aux' in m[1] else ''
        return f'list the top {m[2]} processes by {metric} usage.'+extra
    m=re.fullmatch(r"ps aux *\| *grep -(?:iE|Ei) '([a-zA-Z0-9_.-]+(?:\|[a-zA-Z0-9_.-]+){0,4})' *\| *grep -v grep(?: *\| *awk '\{print (\$[1-9][0-9]?(?:, *\$[1-9][0-9]?){0,20})\}')? *\| *head -(?:n )?([1-9][0-9]?)",command)
    if m and len(m[1])<65:
        return ('inspect up to '+m[3]+' running command lines matching '+m[1].replace('|',', or ')+
                '. They can include private arguments.')
    return None

def command_for(t,req):
    """Return a preview only for one live tool in the specified assistant message."""
    if not isinstance(req,dict):return None
    src=req.get('source')
    if not isinstance(src,dict):return None
    ids=(src.get('messageID'),src.get('id'),req.get('action'))
    if not all(isinstance(x,str) and x.strip() for x in ids):return None
    message_id,tool_id,action=ids
    history=t.get('message?order=desc&limit=15')
    if not isinstance(history,list):return None
    messages=[m for m in history if isinstance(m,dict) and m.get('id')==message_id]
    if len(messages)!=1 or messages[0].get('type')!='assistant':return None
    content=messages[0].get('content')
    if not isinstance(content,list):return None
    matches=[part for part in content if isinstance(part,dict) and part.get('id')==tool_id]
    if len(matches)!=1:return None
    part=matches[0]
    if part.get('type')!='tool' or part.get('name')!=action:return None
    state=part.get('state')
    if not isinstance(state,dict) or state.get('status')!='running':return None
    payload=state.get('input')
    if not isinstance(payload,dict):return None
    command=payload.get('command')
    if isinstance(command,str) and command.strip() and command.isprintable():return command
    return None
