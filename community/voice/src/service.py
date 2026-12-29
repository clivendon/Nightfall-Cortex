"""Local Nightfall Cortex speech worker. No windows, notifications, hotkeys or transcript files."""
import os,sys,json,threading,signal,socket,resource,fcntl,time,struct,contextlib
from pathlib import Path
os.umask(0o077)
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import engine,speech,speaker_match as match,handsfree,standby
RUNTIME=Path(os.environ['XDG_RUNTIME_DIR'])
PATH=RUNTIME/'larpcode-voice-portable.sock'
lock=open(RUNTIME/'larpcode-voice-portable.lock','a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
closing=threading.Event()
speaker=speech.Headphones()
status='Starting'
detail=''
until=0
hint=''
hint_until=0
owner=None
def post(evt,*args):
    global status,detail,until,hint,hint_until
    if evt=='level':return
    if evt=='ready':status=engine.wake_phrase()
    elif evt=='listen':status='Listening';hint_until=0
    elif evt=='matching':status='Checking voice'
    elif evt=='transcribe':status='Transcribing'
    elif evt=='thinking':status='Thinking'
    elif evt=='follow':status='Reply now · '+str(args[0])+'s'
    elif evt=='synth':status='Preparing reply'
    elif evt=='speak':status='Speaking'
    elif evt=='reply':
        # Leave one-time challenges out of last-answer history.
        detail='' if owner and owner.voice and owner.voice.pending else args[1]
        until=time.monotonic()+65
    elif evt=='note':
        detail=args[0]
        until=time.monotonic()+7
        hint_until=time.monotonic()+3
        hint='Voice missed' if detail.startswith('Voice not recognized') else 'Cancelled' if detail.startswith('Cancelled') else 'Try again'
    elif evt=='silent':status='Text only'
    elif evt in ('off','error'):closing.set()
    if evt in ('listen','ready','speak','reply','error','off','silent'):
        print('Nightfall Cortex voice:',evt,flush=True)

def handle(command):
    if command=='words' or command.startswith('words '):
        try:
            if not match.enabled():return {'error':'Train your voice first.'}
            if command!='words':
                pair=json.loads(command[6:])
                if not isinstance(pair,list) or len(pair)!=2:raise ValueError()
                match.teach(*pair)
            return {'words':match.words()}
        except (OSError,ValueError,KeyError,TypeError):
            return {'error':'Use up to four ordinary words. Skip numbers, approvals, secrets and action commands.'}
    if command=='ask':
        speaker.interrupt()
        owner.ask.set()
    elif command=='sound':speaker.set_enabled(not speaker.enabled)
    elif command=='test':owner.check_voice.set()
    elif command=='cue':
        if speech.NO_WAKE_CUE.exists():speech.NO_WAKE_CUE.unlink()
        else:speech.NO_WAKE_CUE.touch(mode=0o600)
    elif command in ('follow0','follow6','follow15'):
        engine.FOLLOW_FILE.write_text(command[6:]+'\n')
        owner.end_follow.set()
    elif command.startswith('voice-') and command[6:] in speech.VOICES:
        speech.VOICEFILE.write_text(command[6:]+'\n')
    elif command in ('computer','jarvis'):
        engine.WAKE_FILE.write_text(command+'\n')
        owner.rearm.set()
    elif command=='cancel':
        owner.voice.cancel()
        owner.end_follow.set()
        speaker.interrupt()
    elif command not in ('status','detail'):return {'error':'Unknown action'}
    activity=status
    if owner.voice.working and status==engine.wake_phrase():activity='Working · '+status
    state={'status':hint if hint_until>time.monotonic() else activity,'profile':match.enabled(),'sound':speaker.enabled,'voice':speech.selected(),
           'cue':not speech.NO_WAKE_CUE.exists(),'follow':engine.follow_seconds(),'phrase':engine.wake_phrase()}
    reminder=owner.voice.pending_view()
    if reminder:state['approval']=reminder
    if command=='detail':
        p=owner.voice.pending
        state['detail']=p.prompt if p and reminder and p.code==reminder['code'] else (detail if time.monotonic()<until else '')
        state['updates']=match.count() if match.enabled() else 0
    return state
def listen():
    owner.listen()
    closing.set()
def run():
    global owner
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,lambda *_:closing.set())
    signal.signal(signal.SIGUSR1,lambda *_:owner.check_voice.set() if owner else None)
    signal.signal(signal.SIGUSR2,signal.SIG_IGN)
    PATH.unlink(missing_ok=True)
    owner=engine.Listener(post)
    owner.speaker=speaker
    owner.on_wake=speaker.wake_cue
    owner.voice=handsfree.Voice(owner.stop)
    owner.check_speaker=True
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as srv:
        srv.bind(str(PATH));srv.listen(6);srv.settimeout(.25)
        standby.manager.start()
        if match.enabled():owner.voice.follow_link()
        thread=threading.Thread(target=listen,daemon=True)
        thread.start()
        while not closing.is_set():
            try:c,_=srv.accept()
            except socket.timeout:continue
            with c,contextlib.suppress(OSError,ValueError):
                c.settimeout(.45)
                if struct.unpack('3i',c.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]!=os.getuid():continue
                req=c.recv(512).decode('utf-8').strip()
                c.sendall(json.dumps(handle(req)).encode()+b'\n')
        owner.stop.set()
        speaker.interrupt()
        thread.join(timeout=.8)
if __name__=='__main__':
    try:run()
    finally:
        PATH.unlink(missing_ok=True)
        standby.manager.close()
