"""Local voice matching and explicit vocabulary corrections. No audio recordings."""
import json,os,re,stat,sys,tempfile,threading,time
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parent/'identity'
FILE=ROOT/'profile.json'
MODEL='wespeaker-voxceleb-resnet34-6928c40c'
PHRASES=('Hey computer, check how my game is running today.',
         'I use my headphones to talk with my friends.',
         'Tell me what happened in the last few minutes.')
_lock=threading.RLock()
_extractor=None

def available():
    return (ROOT/'wespeaker.onnx').is_file() and (ROOT/'lib/sherpa_onnx/__init__.py').is_file()

def enabled():
    # A damaged or inaccessible file is still a locked profile.
    try:FILE.lstat()
    except FileNotFoundError:return False
    except OSError:return True
    return True

def unit(x):
    x=np.asarray(x,dtype=np.float32)
    norm=np.linalg.norm(x)
    if x.shape!=(256,) or not np.isfinite(norm) or norm<1e-6:raise ValueError('Bad voice vector')
    return x/norm

def samples(pcm):
    a=np.frombuffer(pcm,dtype='<i2').astype(np.float32)/32768
    if len(a)<8000 or len(a)>18*16000:return a[:0]
    rms=np.sqrt(np.mean(np.square(a[:len(a)//320*320].reshape(-1,320)),axis=1))
    active=np.flatnonzero(rms>max(.0015,float(rms.max())*.045))
    if len(active)<16 or np.mean(np.abs(a)>.995)>.03:return a[:0]
    return a[max(0,int(active[0])-2)*320:(int(active[-1])+3)*320]

def embedding(a):
    global _extractor
    with _lock:
        if _extractor is None:
            sys.path.insert(0,str(ROOT/'lib'))
            try:import sherpa_onnx as sr
            finally:sys.path.pop(0)
            config=sr.SpeakerEmbeddingExtractorConfig(model=str(ROOT/'wespeaker.onnx'),num_threads=2,provider='cpu')
            if not config.validate():raise ValueError('Speaker model unavailable')
            _extractor=sr.SpeakerEmbeddingExtractor(config)
        stream=_extractor.create_stream()
        stream.accept_waveform(16000,a)
        stream.input_finished()
        if not _extractor.is_ready(stream):raise ValueError('Short sample')
        return unit(_extractor.compute(stream))

def validate_rounds(r):
    kinds={'general','short','numbers'}
    if not isinstance(r,dict) or type(r.get('index')) is not int or not 3<=r['index']<=30:
        raise ValueError('Invalid progress')
    if type(r.get('peak')) is not int or not -100<=r['peak']<=0:
        raise ValueError('Invalid input level')
    scores=r.get('scores')
    counts=r.get('counts')
    if not isinstance(scores,dict) or set(scores)!=kinds or not isinstance(counts,dict) or set(counts)-kinds:
        raise ValueError('Invalid practice groups')
    if any(type(n) is not int or n<0 for n in counts.values()) or sum(counts.values())!=min(20,r['index'])-3:
        raise ValueError('Invalid practice counts')
    for score in scores.values():
        if (not isinstance(score,list) or len(score)!=3 or any(type(n) is not int for n in score)
                or not 0<=score[0]<=score[2] or not 0<=score[1]<=score[2]):
            raise ValueError('Invalid test scores')
    if sum(score[2] for score in scores.values())!=max(0,r['index']-20):
        raise ValueError('Invalid test totals')

def validate_guided(log):
    if not isinstance(log,dict) or type(log.get('count')) is not int or log['count']<1:
        raise ValueError('Invalid practice count')
    rows=log.get('history')
    if not isinstance(rows,list) or len(rows)!=min(log['count'],6):
        raise ValueError('Invalid practice history')
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('date'),str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',row['date']):
            raise ValueError('Invalid practice date')
        scores=row.get('scores')
        if not isinstance(scores,dict) or set(scores)!={'short','numbers','general'}:
            raise ValueError('Invalid practice results')
        for values in scores.values():
            if (not isinstance(values,list) or len(values)!=3 or any(type(k) is not int for k in values)
                    or not 0<=values[0]<=values[1]<=values[2]==2):
                raise ValueError('Invalid practice score')

def read(*,details=False):
    with os.fdopen(os.open(FILE,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)) as f:
        st=os.fstat(f.fileno())
        if (st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_size>48000
                or not stat.S_ISREG(st.st_mode)):raise ValueError('Unsafe profile')
        d=json.load(f)
    if not isinstance(d,dict) or d.get('model')!=MODEL:raise ValueError('Wrong model')
    if 'rounds' in d:validate_rounds(d['rounds'])
    if type(d.get('updates')) is not int or d['updates']<0 or not np.isfinite(float(d['last'])):
        raise ValueError('Invalid update counters')
    if 'guided' in d:validate_guided(d['guided'])
    floor=float(d['floor'])
    if not .48<=floor<=.675:raise ValueError('Bad voice threshold')
    anchor=unit(d['original'])
    practice=d.get('practice',{})
    count=d.get('examples',0)
    if (not isinstance(practice,dict) or set(practice)-{'general','short','numbers'}
            or type(count) is not int or count<len(practice)):
        raise ValueError('Bad voice practice')
    for group,vector in practice.items():
        # The profile must be able to load every vector accepted during guided
        # enrollment, including single early-save samples. Live gates are separate.
        if float(anchor@unit(vector))<{'short':.284,'numbers':.374,'general':.4}[group]:
            raise ValueError('Inconsistent voice practice')
    base=(anchor,unit(d['recent']),int(d['updates']),float(d['last']),floor)
    return (*base,d) if details else base

def save(anchor,recent,updates,now,floor,previous=None):
    d={'model':MODEL,'original':unit(anchor).tolist(),'recent':unit(recent).tolist(),'updates':updates,'last':now,'floor':floor}
    if previous is not None:
        # Do not round-trip the immutable reference or practice data through
        # another floating point conversion during an adaptive update.
        for field in ('original','practice','examples','rounds','guided','words'):
            if field in previous:d[field]=previous[field]
    with _lock:
        fd,name=tempfile.mkstemp(prefix='.voice-',dir=FILE.parent)
        try:
            with os.fdopen(fd,'w') as f:
                json.dump(d,f,allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(name,FILE)
        finally:Path(name).unlink(missing_ok=True)

def forget():
    with _lock:FILE.unlink(missing_ok=True)

def count():
    try:return read()[2]
    except Exception:return None

def gate(x,length,profile,confirming=False,wake=b"",audio=None):
    """Same speaker check for held-out tests and live requests. Never adapt here."""
    anchor=unit(profile['original'])
    recent=unit(profile['recent'])
    floor=float(profile['floor'])
    if length<(12800 if confirming else 6400):return False
    similarity=float(anchor@x)
    score=float(unit(.78*anchor+.22*recent)@x)
    # Full-sentence enrollment scores overestimate similarity on short requests.
    threshold=min(.57,max(.535,floor-.075)) if confirming else min(.51,max(.455,floor-.145))
    if not confirming and length<24000:threshold-=.045
    practice=profile.get('practice',{})
    corroborated=False
    if not confirming and similarity>=threshold-.025 and threshold-.06<=score<threshold:
        # A matching practice phrase can resolve a borderline request.
        # It cannot authorize a confirmation or train the adaptive model.
        vector=practice.get('short' if length<32000 else 'general')
        if vector is not None:
            trained=float(unit(vector)@x)
            corroborated=trained>=threshold+.10 and .75*score+.25*trained>=threshold
    if confirming and 'numbers' in practice and score<threshold+.04:
        # Numeric practice can veto a contradictory match, never rescue one.
        if float(unit(practice['numbers'])@x)<.30:return False
    # Once a complete practice set is available, score a strong second
    # reference on conversational turns without changing approval limits.
    if (not confirming and not corroborated and profile.get('examples',0)>=17
            and similarity>=.36 and score>=.36):
        key='short' if length<32000 else 'general'
        if key in practice:
            learned=float(unit(practice[key])@x)
            if learned>=.57 and .55*score+.45*learned>=threshold:corroborated=True
    if (similarity<threshold-.025 or score<threshold) and not corroborated:
        # The trigger is supporting evidence only for short, non-authorizing turns.
        # A different or missing command voice still fails. No wake-only approval.
        ok=False
        if wake and audio is not None and not confirming and length<26000 and similarity>=.28:
            prefix=samples(wake)
            if len(prefix)>7500:
                combined=embedding(np.concatenate((prefix,audio)))
                ok=float(anchor@combined)>=.50 and float(anchor@embedding(prefix))>=.35
        if not ok:
            return False
    return True

def verify(pcm,confirming=False,wake=b""):
    """Gate before STT. Never adapt from a code, a short clip or a mixed-speaker utterance."""
    with _lock:
        anchor,recent,updates,last,floor,profile=read(details=True)
        audio=samples(pcm)
        if len(audio)<(12800 if confirming else 6400):
            print('Voice match skipped: too little speech',flush=True)
            return False
        x=embedding(audio)
        if not gate(x,len(audio),profile,confirming,wake,audio):
            print('Voice mismatch: '+('confirmation' if confirming else 'short request' if len(audio)<24000 else 'request'),flush=True)
            return False
        similarity=float(anchor@x)
        score=float(unit(.78*anchor+.22*recent)@x)
        weakest=similarity
        # Reject changes of speaker that a single averaged vector might hide.
        if len(audio)>=4*16000:
            chunks=np.array_split(audio,len(audio)//32000)
            weakest=min(float(anchor@embedding(c)) for c in chunks)
            if weakest<.33:return False
        now=time.time()
        if (not confirming and len(audio)>=2.25*16000 and weakest>=.52
                and similarity>=.70 and score>=.70 and now-last>=90):
            # Keep the initial enrollment immutable. Even after many updates
            # a match must independently clear the original voice floor.
            step=min(.14,1/(updates+5))
            try:save(anchor,unit((1-step)*recent+step*x),updates+1,now,floor,previous=profile)
            except OSError:pass
        return True

# Only an explicit correction can add an entry. No guesses from model output,
# ambient speech, negative decisions, numbers or approval phrases.
_RESERVED=re.compile(r"(?i)\b(?:yes|no|never|not|dont|don.t|skip|without|cancel|repeat|approve|allow|deny|confirm|reject|send|permission|code|password|secret|account|token|credentials?|pin|start|stop|run|install|uninstall|buy|transfer|delete|remove|wipe|edit|change|set|post|publish|upload|pay|disable|enable|shutdown|reboot|kill|sudo|offline|cloud|local|reset|zero|one|two|three|four|five|six|seven|eight|nine)\b")
def _term(value):
    if not isinstance(value,str):raise ValueError()
    value=' '.join(value.split())
    if (not 2<=len(value)<=38 or not re.fullmatch(r"[a-zA-Z]+(?:[ -][a-zA-Z]+){0,3}",value)
            or _RESERVED.search(value) or any(len(k)>22 for k in value.split())):raise ValueError()
    return value

def words():
    if not enabled():return {}
    with _lock:
        pairs=read(details=True)[-1].get('words',{})
        if not isinstance(pairs,dict) or len(pairs)>32:raise ValueError()
        return {_term(k).casefold():_term(v) for k,v in pairs.items()}

def teach(before,after=None):
    key=_term(before).casefold()
    with _lock:
        a,b,n,t,f,profile=read(details=True)
        pairs=words()
        if after is None:pairs.pop(key,None)
        else:
            pairs[key]=_term(after)
            if len(pairs)>32:raise ValueError()
        profile['words']=pairs
        save(a,b,n,t,f,previous=profile)
        return len(pairs)

def personalize(text):
    """Return a corrected ordinary utterance or an acknowledgement, never both."""
    lesson=re.fullmatch(r"(?i)(?:please |remember that )?when i say (.+?)[, ]+i mean (.+?)[.!?]*",text.strip())
    if lesson:
        try:teach(lesson[1],lesson[2])
        except (OSError,ValueError,TypeError,KeyError):return '',"I couldn't save that. Try a short name in Voice words."
        return '',"Saved. I'll use "+lesson[2]+"."
    # Typed dictation and decision processing bypass this function entirely.
    if re.search(r"(?i)\b(?:confirm|approve|reject|deny|allow|permission|cancel|send|repeat|dictate|password|secret|credential|token|passcode|passphrase|key)\b",text):
        return text,''
    try:pairs=words()
    except (OSError,ValueError,TypeError,KeyError):return text,''
    if not pairs:return text,''
    pattern=r"(?<![\w./@-])(?:"+'|'.join(re.escape(k) for k in sorted(pairs,key=len,reverse=True))+r")(?![\w/@-]|\.\w)"
    return re.sub(pattern,lambda m:pairs.get(m[0].casefold(),m[0]),text,flags=re.I),''
