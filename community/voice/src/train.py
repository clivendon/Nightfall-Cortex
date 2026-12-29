"""Guided voice practice over stdin/stdout. Only an explicit save writes a profile."""
import collections, json, os, queue, resource, select, signal, stat, subprocess as sp
import sys, tempfile, threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import speaker_match as match

PRACTICE=(
    ('general','Please check my permissions and tell me what needs approval.'),
    ('short','Hey computer, can you hear me now?'),
    ('numbers','Confirm number eight four two six.'),
    ('short','Hey computer, what time is it?'),
    ('general','Tell Nightfall to check my game logs and explain what happened.'),
    ('short','How hot is my graphics card?'),
    ('numbers','Reject number five three nine seven.'),
    ('general','I had a good day and now I just want to play for a while.'),
    ('numbers','Confirm number six three five nine.'),
    ('general','Could you say that again a little more slowly this time?'),
)
PRACTICE += (
    ('short','What time is it?'),
    ('general','Hey computer, see why my audio keeps cutting out during the game.'),
    ('numbers','Confirm number four six one nine.'),
    ('short','Read the last answer.'),
    ('general','I am sitting at my desk and speaking in my usual voice.'),
    ('numbers','Reject number two eight five seven.'),
    ('short','Check my permissions.'),
)
TEST=(
    ('short','Can you hear me?'),
    ('general','How much memory do both graphics cards have left?'),
    ('numbers','Confirm number seven two four nine.'),
    ('short','Check my game logs.'),
    ('general','Set the lights on my computer to blue, please.'),
    ('numbers','Reject number one five eight six.'),
    ('short','What day is it?'),
    ('general','Tell me which program is using the most memory.'),
    ('numbers','Confirm number nine four seven two.'),
    ('general','Hey computer, could you look into why my game closed?'),
)
LINES=tuple(('base',p) for p in match.PHRASES)+PRACTICE+TEST
assert len(LINES)==30
KINDS=('general','short','numbers')
class Retry(Exception):pass

def emit(event,**data):
    print(json.dumps(dict(event=event,**data)),flush=True)

def capture(stop):
    import engine
    listener=engine.Listener(lambda *_:None)
    listener.stop=stop
    with engine.child([engine.BASE/'vad/detect'],sp.PIPE) as vad:
        if not select.select([vad.stdout],[],[],3)[0] or vad.stdout.readline().strip()!=b'READY':
            raise RuntimeError()
        if stop.is_set():return
        with engine.child(engine.microphone()) as mic:
            if stop.is_set():return
            emit('speak')
            return listener.capture(listener.frames(mic),vad,collections.deque(maxlen=6),0,practice=True)

def snapshot():
    try:fd=os.open(match.FILE,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:return None
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077
                or st.st_size>48000):raise ValueError()
        return f.read(48001)

def commit(data,before):
    fd,name=tempfile.mkstemp(prefix='.practice-',dir=match.FILE.parent)
    try:
        with os.fdopen(fd,'w') as f:
            json.dump(data,f,allow_nan=False)
            if f.tell()>48000:raise ValueError('Profile too large')
            f.flush()
            os.fsync(f.fileno())
        if snapshot()!=before:raise RuntimeError()
        os.replace(name,match.FILE)
    finally:Path(name).unlink(missing_ok=True)

def base_profile(base):
    anchor=match.unit(np.mean(base,0)).tolist()
    pair=float(np.mean([x@y for i,x in enumerate(base) for y in base[i+1:]]))
    return dict(original=anchor,recent=anchor,updates=0,last=0,model=match.MODEL,
                floor=min(.675,max(.48,.78*pair+.055)))

def analyze(pcm,kind):
    if not pcm:raise Retry('No speech heard. Wait for Listening before you speak.')
    audio=match.samples(pcm)
    # Inspect only levels. Do not retain raw samples or transcripts.
    raw=np.frombuffer(pcm,dtype='<i2').astype(np.float32)/32768
    peak=float(np.max(np.abs(raw))) if len(raw) else 0
    if peak<.004:raise Retry('Very quiet. Move closer to your mic.')
    if np.mean(np.abs(raw)>.98)>.015:raise Retry('Audio overloaded. Move the mic slightly farther away.')
    minimum={'base':1.35,'short':.42,'general':1.05,'numbers':.82}[kind]
    if len(audio)<minimum*16000:raise Retry('Too little speech. Read the line in one go.')
    if len(audio)>10*16000:raise Retry('Long background sound. Try again in a quiet moment.')
    return audio,round(20*np.log10(peak))

def reference(data):
    return match.unit(data['original'])

def check_sample(kind,audio,data,accepted):
    x=match.embedding(audio)
    if kind=='base':
        if accepted and float(x@match.unit(np.mean(accepted,axis=0)))<.405:
            raise Retry('Different voice on the mic. Use your natural speaking voice.')
        return x
    anchor=reference(data)
    threshold={'short':.285,'general':.41,'numbers':.375}[kind]
    if float(anchor@x)<threshold:
        raise Retry('Weak match. Read the longer version in your usual voice.')
    if len(audio)>=72000 and any(anchor@match.embedding(chunk)<.21
                   for chunk in np.array_split(audio,len(audio)//32000)):
        raise Retry('Voice changed mid-line. Try in a quiet moment.')
    return x

def check(kind,phrase,pcm,data,accepted):
    audio,_=analyze(pcm,kind)
    return check_sample(kind,audio,data,accepted)

def start_state(idx):
    return {'index':idx,'counts':{},'scores':{k:[0,0,0] for k in KINDS},'peak':-100}

def incorporate(data,r,kind,x):
    practice=data.setdefault('practice',{})
    count=r['counts'].get(kind,0)
    prior=match.unit(practice[kind]) if kind in practice else None
    v=x if prior is None else match.unit(min(10,max(1,count))*prior+x)
    practice[kind]=v.tolist()
    r['counts'][kind]=count+1
    data['examples']=int(data.get('examples',0))+1

def measure(data,r,kind,audio):
    # Never include test examples in the enrollment or update the running average.
    x=match.embedding(audio)
    old=dict(data,recent=data['original'],practice={},examples=0)
    def match_test(model):
        if len(audio)>=64000 and any(reference(data)@match.embedding(c)<.33 for c in np.array_split(audio,len(audio)//32000)):
            return 0
        return int(match.gate(x,len(audio),model,kind=='numbers'))
    before,after=match_test(old),match_test(data)
    s=r['scores'][kind]
    s[0]+=before;s[1]+=after;s[2]+=1
    return bool(after)

def report(r, *, instructions=True):
    a,b,total=map(int,np.sum(list(r['scores'].values()),axis=0))
    lines=[]
    for label,k in [('Short','short'),('General','general'),('Numbers','numbers')]:
        _,passed,tested=r['scores'][k]
        lines.append(f'{label} {passed}/{tested}')
    hint='   ·   S saves and starts the mic.' if instructions else ''
    return f'Voice matches on new speech    Original {a}/{total}   →   Trained {b}/{total}\n'+'    '.join(lines)+f'\nPeak {r["peak"]} dBFS{hint}'

def run(command,stop):
    before=snapshot()
    data=None
    if before is None:r=start_state(0)
    else:
        match.read()
        if snapshot()!=before:raise RuntimeError()
        data=json.loads(before)
        r=data.get('rounds',start_state(3))
        if r['index']>=30:r=start_state(3)
        if not 3<=r['index']<30:raise ValueError()
    accepted=[]
    longer=False
    feedback='Enter to record. Wait for Listening, then read naturally.'
    while not stop.is_set():
        n=r['index']
        if n==30:
            emit('ready',message=report(r))
        else:
            kind,phrase=LINES[n]
            if longer and n<20 and kind!='base':phrase='Hey computer, listen to my voice. '+phrase
            phase='Voice reference' if n<3 else 'Practice' if n<20 else 'New speech test'
            emit('line',index=n+1,total=30,phrase=phrase,canSave=bool(data and accepted),
                 message=phase+'   ·   '+feedback)
        action=command()
        if action=='cancel' or stop.is_set():return
        if action=='save':
            if not data or not accepted:
                feedback='Finish three reference lines to save.'
                continue
            data['rounds']=r
            commit(data,before)
            emit('saved')
            return
        if action!='record' or n==30:continue
        try:
            pcm=capture(stop)
            if stop.is_set():return
            emit('checking')
            audio,peak=analyze(pcm,kind)
            if n<20:
                x=check_sample(kind,audio,data,accepted)
                if kind=='base':
                    accepted.append(x)
                    if n==2:data=base_profile(accepted)
                else:
                    incorporate(data,r,kind,x)
                    accepted.append(x)
                result='Matched'
            else:
                ok=measure(data,r,kind,audio)
                accepted.append(None)
                result='Recognized' if ok else 'Test miss counted'
            r['peak']=max(r['peak'],peak)
            r['index']+=1
            longer=False
            feedback=f'{result}   ·   Peak {peak} dBFS   ·   Enter continues'
            if r['index'] in (10,20):
                feedback=f'{r["index"]} complete   ·   Enter continues, S saves progress'
        except Retry as err:
            feedback=str(err)
            longer=True
        except (OSError,RuntimeError,sp.SubprocessError,ValueError):
            feedback='Could not check the recording. Check your microphone and try again.'
        finally:pcm=None;audio=None

# Separate prompts for learning and evaluation, even across repeated rounds.
# Rotate two lines per category between sessions. No audio leaves this process.
DRILLS={
    'short':(
        ("How's it running?", "Check my audio.", "Read that again.", "What's the temperature?",
         "Can you pause?", "Any updates?"),
        ("Is it ready?", "Check my headset.", "Are we recording?", "How much space is left?",
         "What's my next step?", "Say it again.")),
    'general':(
        ("Can you look through those logs and tell me what went wrong?",
         "I want to hear the game in my headphones while I'm on a call.",
         "Keep this running while I switch over to my other screen.",
         "Take a look at the latest changes before you run the tests.",
         "Can you check if my clip has any sound this time?",
         "Tell me which program is keeping my graphics card busy."),
        ("Let me know when the tests are done so I can try it.",
         "Which app is using the most memory right now?",
         "Check the settings I used the last time this worked.",
         "How do I get back to the chat I was working on?",
         "Give me a short version of what you found in the logs.",
         "Could you tell me if the microphone is picking up the video?")),
    'numbers':(
        ("Two five zero eight.", "Seven nine three one.", "Six zero four three.",
         "Nine two eight five.", "Three four one seven.", "Five eight six two."),
        ("Four six nine zero.", "One eight five three.", "Seven three two four.",
         "Zero five six one.", "Eight one two nine.", "Six four three eight."))
}

def drill_lines(session):
    return [(kind, DRILLS[kind][phase][(session*2+i)%len(DRILLS[kind][phase])])
            for phase in (0,1) for i in (0,1) for kind in ('general','short','numbers')]

def drill_result(scores):
    before,after,total=map(int,np.sum(list(scores.values()),axis=0))
    details='   '.join(f'{k.title()} {a}→{b}/{n}' for k,(a,b,n) in scores.items())
    return f'Current {before}/{total}   →   With practice {after}/{total}\n{details}'

def drill_history(profile):
    drill=profile.get('guided')
    if not drill:return ''
    last=drill['history'][-1]
    return (f"\nPractice sessions saved: {drill['count']}   ·   Latest {last['date']}\n"
            + drill_result(last['scores']))

def check_drill(audio,kind,current,candidate,learn):
    x=match.embedding(audio)
    anchor=reference(current)
    consistent=True
    if len(audio)>=64000:
        consistent=all(float(anchor@match.embedding(chunk))>=.33
                       for chunk in np.array_split(audio,len(audio)//32000))
    def passes(profile):
        return int(consistent and match.gate(x,len(audio),profile,kind=='numbers'))
    old=passes(current)
    if learn:
        # Manual practice must pass the existing identity check. Never bootstrap
        # trust from an earlier line in this session or adjust approval thresholds.
        if not old or float(anchor@x)<{'general':.41,'short':.285,'numbers':.375}[kind]:
            raise Retry('Weak match. Try the line again without other voices nearby.')
        vectors=candidate.setdefault('practice',{})
        prior=vectors.get(kind)
        vectors[kind]=(x if prior is None else match.unit(5*match.unit(prior)+x)).tolist()
        candidate['examples']=candidate.get('examples',0)+1
        return
    return old,passes(candidate)

def practice_session(command,stop):
    import datetime
    before=snapshot()
    if before is None:
        emit('error',message='Choose Train my voice first. Save your first three lines to create a profile.')
        return
    *_,current=match.read(details=True)
    if snapshot()!=before:raise RuntimeError()
    candidate=json.loads(before)
    log=candidate.setdefault('guided',dict(count=0,history=[]))
    lines=drill_lines(log['count'])
    scores={k:[0,0,0] for k in KINDS}
    n=0
    regressed=False
    feedback='Wait for Listening. Use your everyday voice.'
    while not stop.is_set():
        if n==len(lines):
            msg=drill_result(scores)
            if regressed or sum(s[1] for s in scores.values())<4:
                emit('error',message=msg+'\nKept your current profile. Try again somewhere quieter.')
                return
            emit('ready',message=msg+'\nS to save these six examples. Esc keeps your current profile.')
        else:
            kind,phrase=lines[n]
            phase='Practice' if n<6 else 'Voice match test'
            emit('line',index=n+1,total=len(lines),phrase=phrase,canSave=False,message=phase+'   ·   '+feedback)
        action=command()
        if action=='cancel' or stop.is_set():return
        if action=='save':
            if n!=len(lines):
                feedback='Complete the six practice lines and six checks before saving.'
                continue
            log['count']+=1
            log['history']=(log['history']+[dict(date=datetime.date.today().isoformat(),scores=scores)])[-6:]
            commit(candidate,before)
            emit('saved')
            return
        if action!='record' or n==len(lines):continue
        try:
            pcm=capture(stop)
            if stop.is_set():return
            emit('checking')
            audio,peak=analyze(pcm,kind)
            result=check_drill(audio,kind,current,candidate,n<6)
            if result is not None:
                old,new=result
                regressed |= old>new
                row=scores[kind]
                row[0]+=old
                row[1]+=new
                row[2]+=1
            n+=1
            feedback='Enter for the next line.' if n!=6 else 'These six lines only measure progress.'
        except Retry as err:
            feedback=str(err)
        except (OSError,RuntimeError,sp.SubprocessError,ValueError):
            feedback='Could not check the recording. Check your microphone and try again.'
        finally:pcm=None;audio=None


def main():
    if not match.available():
        emit('error',message='Speaker model or runtime missing. Run scripts/prepare-speaker.py for this installation.')
        return
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    os.umask(0o077)
    stop=threading.Event()
    commands=queue.SimpleQueue()
    prompt=threading.Event()
    def command():
        prompt.set()
        return commands.get()
    def cancel(*_):
        stop.set()
        commands.put('cancel')
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,cancel)
    def reader():
        # Raw stream avoids a buffered stdin lock during interpreter shutdown.
        try:
            with os.fdopen(os.dup(0),'rb',buffering=0) as stream:
                while True:
                    line=stream.readline(32).strip()
                    if line not in (b'record',b'save'):break
                    if line==b'save':prompt.clear()
                    commands.put(line.decode('ascii'))
                    # An explicit save can be followed immediately by EOF.
                    # Only read further if the worker rejects an early save.
                    if line==b'save':prompt.wait()
        finally:cancel()
    threading.Thread(target=reader,daemon=True).start()
    try:
        if sys.argv[1:]==['--practice']:practice_session(command,stop)
        else:run(command,stop)
    except BrokenPipeError:pass
    except Exception:emit('error',message='Could not load or save the voice profile. No further recordings will be made.')

if __name__=='__main__':main()
