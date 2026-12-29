"""Local voice assistant. Explicit device selection, local inference and an optional Nightfall Cortex bridge."""
import contextlib, collections, http.client, json, math, os, re, select, shutil
import subprocess as sp, threading, time
from pathlib import Path
import numpy as np
import psutil
import cpu_status
import speaker_match,local_clock
import standby

BASE=Path(__file__).resolve().parent
from configuration import setting
MIC=setting('microphone')
MODEL=standby.MODEL
N=2560 # 80 ms, 16-bit mono 16 kHz
SILENCE=bytes(N)
MIC_CLEANUP=setting('mic_cleanup',False) is True
WAKE_FILE=BASE/'wake-name'
WAKE_CHOICES={'computer':('Hey Computer','worker-computer'),'jarvis':('Hey Jarvis','worker')}
def wake_name():
    try:key=WAKE_FILE.read_text().strip()
    except OSError:key='computer'
    if key not in WAKE_CHOICES or not os.access(BASE/'wake'/WAKE_CHOICES[key][1],os.X_OK):
        return 'jarvis'
    return key

def wake_phrase():
    return WAKE_CHOICES[wake_name()][0]

def readout():
    """Supply only the local counters relevant to gaming, never active audio or window contents."""
    lines=['Local date and time on this PC: '+local_clock.stamp().strftime('%A, %B %d, %Y %I:%M:%S %p %Z'),cpu_status.status()]
    try:
        data=sp.check_output(['/usr/bin/nvidia-smi','--query-gpu=name,utilization.gpu,memory.used,memory.total,memory.free,temperature.gpu','--format=csv,noheader,nounits'],timeout=2,stderr=sp.DEVNULL,text=True)
        for line in data.splitlines():
            name,util,used,total,free,temp=map(str.strip,line.split(','))
            # Precalculate the spoken units to avoid mental math by the chat model.
            temp_text = f'{float(temp):.0f}°C' if re.fullmatch(r'\d+(?:\.\d+)?',temp) else 'temperature unavailable'
            used_mib, total_mib, free_mib = int(used), int(total), int(free)
            lines.append(f'{name} {util}% busy, {temp_text}, {used_mib/1024:.1f} of {total_mib/1024:.1f} GiB VRAM in use, {free_mib/1024:.1f} GiB free after driver reservations.')
    except Exception: pass
    ram=psutil.virtual_memory()
    lines.append('System RAM %.1f of %.1f GiB available, %.1f GiB free on home drive.'%(ram.available/2**30,ram.total/2**30,shutil.disk_usage(Path.home()).free/2**30))
    return ' '.join(lines)

# Match entire turns only. A courteous prefix on a request, negation or
# extra words after a farewell must still go through normal handling.
_THANK = (r"(?:thanks(?: a lot| so much| a bunch)?|thank you(?: so much| very much)?"
          r"|(?:i )?(?:really )?appreciate (?:it|that|the help|you)|no thanks)"
          r"(?: man| dude| bro| friend| buddy| computer| again| for (?:that|your help|the help))?")
_DONE = (r"(?:(?:that'?s|that is) (?:it(?: for me)?|all(?: (?:i|we) (?:need|needed|wanted))?|enough|everything)"
         r"|that(?:'ll| will) (?:do(?: it)?|be all)|that (?:covers it|does it|worked|helped)"
         r"|(?:i'?m|i am|we'?re|we are) (?:all )?(?:good|set|done)|all good|all set|nothing else"
         r"|(?:please |you can )?(?:(?:go )?back to standby|stand by|standby|end (?:this |the )?conversation"
         r"|stop waiting(?: for (?:a |my )?(?:reply|response|answer))?)"
         r"|goodbye|bye(?: bye)?|talk to you later|good ?night)(?: for now| for tonight| now)?")
_END_TURN = re.compile(
    r"(?:(?:okay|ok|alright|all right|cool|great|perfect|awesome|well|yeah|yep|nice|sweet) ){0,2}"
    rf"(?:{_THANK}(?: {_DONE})?|{_DONE}(?: please| {_THANK})?)"
)

def finish_turn(text):
    words=' '.join(re.sub(r'[.,!?:;…]+',' ',text.casefold().replace('’',"'")).split())
    return bool(_END_TURN.fullmatch(words))

def answer(q,history,bridge=None):
    # Recognition of a mic check is useful even when the model is cold or busy.
    phrase=re.sub(r"[^a-z ]","",q.lower()).strip()
    if re.fullmatch(r"(?:yeah |yes |okay |ok |yep |now )?i (?:can )?hear you(?: now| fine| clearly| loud and clear)?",phrase):
        return "I can hear you too. What’s up?"
    if re.fullmatch(r"(?:can|do) you hear me(?: now| okay)?|(?:hello )?mic(?:rophone)? check",phrase):
        return "Yep, I hear you."
    if re.fullmatch(r"(?:so |okay )?(?:what (?:can|could) i (?:even )?ask you|what can you do|what can you check|what do you do|help|what are your capabilities)(?: for me| then)?",phrase):
        return ("Just ask me normally. I can check what’s using your memory, look into a crash, "
                "or work on a project. I’ll ask when I need permission.")
    if re.fullmatch(r"(?:hello|hey|hi|hey there|you there|are you there|hello there)",phrase):
        return "I’m here. What’s up?"
    direct=local_clock.answer(q) or cpu_status.direct_answer(q,history)
    if direct is not None:return direct
    if bridge and bridge.verified:
        from app_usage import answer as usage
        try:reading=usage(q,history)
        except (OSError,ValueError,psutil.Error,sp.SubprocessError):reading=None
        if reading:return reading
        response=bridge.converse(q,history)
        if response is not None:
            history.clear()
            return response
    prompt=('You answer questions while the voice assistant is unlinked or unenrolled. Use brief conversational English. '
            'Use the live figures below. If asked to operate the computer, explain how to connect the voice profile. '
            'Never claim to have performed an action. '+readout())
    payload={'model':MODEL,'stream':False,'think':False,
        'messages':[{'role':'system','content':prompt}]+history[-4:]+[{'role':'user','content':q}],
        'options':{'num_ctx':standby.CTX,'num_predict':170,'temperature':0.22}}
    try:
        result=standby.manager.chat(payload)
    except standby.Busy:
        return 'For more help, open voice settings with F nine and check the active chat and voice profile.'
    text=result['message']['content'].strip()
    return text or 'I missed that. Could you try again?'

def trim_edges(pcm):
    """Remove only near-silent lead-in and tail, retaining consonants and context."""
    frames=len(pcm)//320
    if frames<50:return pcm
    a=np.frombuffer(pcm,dtype='<i2',count=frames*160).astype(np.float32).reshape(-1,160)
    levels=np.sqrt(np.mean(a*a,axis=1))
    active=np.flatnonzero(levels>min(80.,float(levels.max())*.015))
    if not len(active):return pcm
    left=max(0,int(active[0])-12)
    right=min(frames,int(active[-1])+46)
    return pcm[left*320:right*320] if right-left>=42 else pcm

def clean_mic(pcm,*,detector=False):
    """Reduce rumble and steady background sound in a temporary recognition copy.

    40 ms windows with half-overlap and square-root Hann synthesis. The wake
    and activity detectors get only the gentle low cut. Estimate a noise floor
    from quieter windows of a full utterance, never from previous conversations.
    """
    if (not isinstance(pcm,bytes) or not pcm or len(pcm)%N or len(pcm)>202*N
            or (detector and len(pcm)!=N)):
        raise ValueError('Invalid microphone frame')
    samples=np.frombuffer(pcm,dtype='<i2').astype(np.float32)
    if not samples.any():return pcm
    hop=320
    window=np.sin(np.pi*(np.arange(2*hop)+.5)/(2*hop)).astype(np.float32)
    padded=np.pad(samples,hop,mode='reflect')
    frames=np.lib.stride_tricks.sliding_window_view(padded,2*hop)[::hop]
    spectrum=np.fft.rfft(frames*window,axis=1)
    # Keep consonants and speech harmonics. Roll off below 125 Hz.
    freq=np.fft.rfftfreq(2*hop,1/16000)
    spectrum*=np.clip((freq-35)/90,0,1)
    if not detector and len(frames)>=26:
        power=np.abs(spectrum)**2
        energy=power.sum(axis=1)
        # Ignore silent padding. Skip subtraction unless there is a clear
        # level difference, e.g. continuous speech without a noise sample.
        active=np.flatnonzero(energy>energy.max()*1e-6)
        if len(active)>=20:
            quiet=active[np.argsort(energy[active])[:max(4,len(active)//5)]]
            if np.mean(energy[quiet])*4 < energy.max():
                floor=power[quiet].mean(axis=0)
                gain=np.sqrt(np.clip(1-1.2*floor/(power+1e-6),.12,1))
                smooth=np.pad(gain,((1,1),(0,0)),mode='edge')
                spectrum*=(smooth[:-2]+2*smooth[1:-1]+smooth[2:])*.25
    blocks=np.fft.irfft(spectrum,n=2*hop,axis=1)*window
    output=(blocks[:-1,hop:]+blocks[1:,:hop]).reshape(-1)
    if len(output)!=len(samples) or not np.all(np.isfinite(output)):
        raise ValueError('Invalid microphone samples')
    return np.rint(output).clip(-32768,32767).astype('<i2').tobytes()


def transcribe(pcm,confirmation=False):
    pcm=trim_edges(pcm)
    command=[BASE/'stt/transcribe']
    if confirmation:command.append('--confirmation')
    proc=sp.run(command,input=pcm,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=25,check=True)
    q=proc.stdout.decode('utf-8',errors='replace').strip()
    q=re.sub(r'^(?:hey|hi|okay)[, ]+computer\b[, .!?-]*','',q,flags=re.I)
    if wake_name()=='computer':
        if re.fullmatch(r'(?:computer|puter|pewder|pewter)[.?!, ]*',q,re.I):return ''
        q=re.sub(r'^(?:computer|puter|pewder|pewter)[, .!?-]+(?=(?:can|could|what|how|tell|do|is|where|check|show|give|are|will|why|would)\b)','',q,flags=re.I)
    q=re.sub(r'^(?:(?:hey|hi|okay)[, ]+)?(?:jarvis|jervis|jarves|jarviss|darvis|travis|service|harvest|jarbus|jarva|jarvus)[, .!?-]*','',q,flags=re.I)
    q=re.sub(r'^\s*(?:\[[^]]*\]|\([^)]*\))\s*','',q).strip()
    if not re.search('[a-z0-9]',q,re.I):return ''
    return q[:720]

FOLLOW_FILE=BASE/'follow-seconds'
FOLLOW_CHOICES=(0,6,15)

def follow_seconds():
    try:n=int(FOLLOW_FILE.read_text().strip())
    except (OSError,ValueError):return 0
    return n if n in FOLLOW_CHOICES else 0

def vad_score(process,frame):
    process.stdin.write(frame)
    if not select.select([process.stdout],[],[],2)[0]:raise RuntimeError('No VAD result')
    result=float(process.stdout.readline())
    if not 0<=result<=1:raise RuntimeError('Invalid VAD result')
    return result

def rms(pcm):
    a=np.frombuffer(pcm,dtype='<i2').astype(np.float32)
    return math.sqrt(float(np.dot(a,a))/len(a))

@contextlib.contextmanager
def child(args,stdin=sp.DEVNULL):
    p=sp.Popen(args,stdin=stdin,stdout=sp.PIPE,stderr=sp.DEVNULL,bufsize=0)
    try:yield p
    finally:
        if p.poll() is None:
            p.terminate()
            try:p.wait(timeout=0.6)
            except sp.TimeoutExpired:p.kill();p.wait()
        p.stdout.close()
        if p.stdin:p.stdin.close()

def microphone():
    # Nonexclusive capture on the physical input used by Discord. Never reroute playback.
    listing=json.loads(sp.check_output(['/usr/bin/pactl','-f','json','list','sources'],timeout=3))
    if not MIC or not MIC.startswith('alsa_input.') or not any(s['name']==MIC and not s['name'].endswith('.monitor') for s in listing):raise RuntimeError('Mic unavailable')
    return ['/usr/bin/parec','--raw','--format=s16le','--rate=16000','--channels=1',
        '--latency-msec=80','--device='+MIC,'--client-name=Larp Voice','--stream-name=Local wake word',
        '--property=node.dont-reconnect=true','--property=media.role=Production']

class Listener:
    def __init__(self,status):
        self.post=status
        self.speaker=None
        self.voice=None
        self.check_speaker=False
        self.wake_audio=b""
        self.on_wake=None
        self.alert=None
        self.stop=threading.Event()
        self.ask=threading.Event()
        self.end_follow=threading.Event()
        self.wake_only=False
        self.check_voice=threading.Event()
        self.rearm=threading.Event()
        self.history=[]
        self.last=0
    def respond(self,pcm):
        if self.check_speaker and self.voice:self.voice.verified=False
        if not isinstance(pcm,bytes) or not pcm or len(pcm)%N or len(pcm)>202*N:
            self.wake_audio=b''
            self.post('note','Incomplete microphone audio. Try again.')
            return
        print('End of speech, %.2f s of input'%(len(pcm)/32000),flush=True)
        wake_audio,self.wake_audio=self.wake_audio,b''
        checking=bool(self.voice and self.voice.pending and self.voice.pending.until>time.monotonic())
        if self.check_speaker:
            locked=speaker_match.enabled()
            if locked:
                self.post('matching')
                try:accepted=speaker_match.verify(pcm,confirming=checking,wake=wake_audio)
                except Exception:
                    self.post('note','Voice match unavailable. Press F9 in Nightfall Cortex to check voice settings.')
                    return
                if self.stop.is_set():return
                if not accepted:
                    self.post('note','Voice not recognized. Try a full sentence.')
                    return
                if self.voice:self.voice.verified=True
        self.post('transcribe')
        try:
            if checking:q=transcribe(pcm,True)
            else:q=transcribe(clean_mic(pcm) if MIC_CLEANUP else pcm)
        except Exception:
            if self.voice:self.voice.verified=False
            self.post('note','Speech recognition stopped. Try again.')
            return
        if self.stop.is_set():return
        if not q:
            self.post('note','I didn’t catch that. Try again.');return
        if re.fullmatch(r'(cancel|never mind|nevermind|forget it|stop)[.?! ]*',q,re.I):
            if self.voice:
                self.voice.cancel()
                self.voice.returned=''
            self.history.clear();self.post('note','Cancelled.');return
        if re.fullmatch(r'(?:please[, ]+)?(stop listening|microphone off|turn off the microphone|pause listening)(?:[, ]+please)?[.?! ]*',q,re.I):
            self.stop.set();self.post('off');return
        if finish_turn(q) and not (self.voice and self.voice.dictate_until>time.monotonic()):
            # A later background announcement may still be spoken. Only a new
            # wake or explicit Ask now may open another hands-free turn.
            self.wake_only=True
            self.end_follow.set()
            return False
        print('Local transcription ready',flush=True)
        if (self.voice and self.voice.verified and not checking and not self.voice.pending
                and not self.voice.dictate_until and self.check_speaker):
            q,ack=speaker_match.personalize(q)
            if ack:
                self.post('reply','Voice words',ack)
                return self.speaker.say(ack,self.stop,self.post) if self.speaker else False
        self.post('thinking',q)
        if time.monotonic()-self.last>180:self.history.clear()
        bridged=False
        try:
            reply=self.voice.handle(q) if self.voice else None
            bridged=reply is not None
            if not bridged:
                reply=answer(q,self.history,self.voice)
                if self.voice and self.voice.verified:
                    if self.voice.working or self.voice.pending:
                        bridged=True
                    else:
                        self.voice.returned=reply
                        self.voice.returned_at=time.monotonic()
        except Exception as exc:
            if self.voice:
                from larp_link import Problem
                self.voice.cancel()
                reply=str(exc) if isinstance(exc,Problem) else 'I couldn’t confirm that request. Check the Nightfall Cortex tab before trying again.'
                self.post('reply',q,reply)
                return self.speaker.say(reply,self.stop,self.post) if self.speaker else False
            self.post('note','Local model unavailable or busy. Try again shortly.');return
        if self.stop.is_set():return
        if not bridged and not (self.voice and self.voice.pending):
            self.history=(self.history+[{'role':'user','content':q},{'role':'assistant','content':reply}])[-4:]
            self.last=time.monotonic()
        self.post('reply',q,reply)
        if self.speaker is not None and not self.stop.is_set():
            return self.speaker.say(reply,self.stop,self.post)

    def listen(self,source=None):
        """Capture closes before each local answer. A successful spoken reply can open one short follow-up."""
        follow=0
        try:
            while not self.stop.is_set():
                with child(source if source else microphone()) as mic:
                    pcm=self.loop(mic,follow)
                if self.stop.is_set():return
                spoken=False
                if self.check_voice.is_set():
                    self.check_voice.clear()
                    if self.speaker and self.speaker.enabled:
                        self.post('reply','Voice check','Hello. Can you hear me?')
                        spoken=self.speaker.say('Hello. Can you hear me?',self.stop,self.post)
                elif self.alert:
                    msg,self.alert=self.alert,None
                    self.post('reply','Nightfall',msg)
                    if self.speaker:spoken=self.speaker.say(msg,self.stop,self.post)
                elif pcm:spoken=self.respond(pcm)
                elif pcm==b'' and not follow:self.post('note',f'I didn’t catch that. Say “{wake_phrase()}” again.')
                follow=follow_seconds() if spoken and not self.wake_only else 0
                if source:return
        except Exception as error:
            if not self.stop.is_set():
                print('Listener stopped:',type(error).__name__,flush=True)
                self.post('error','Mic or detector unavailable. Press F9 to retry.')

    def frames(self,mic):
        buf=bytearray()
        while not self.stop.is_set():
            if not select.select([mic.stdout],[],[],.10)[0]:
                if mic.poll() is not None:raise RuntimeError('Mic stopped')
                yield None
                continue
            data=os.read(mic.stdout.fileno(),N-len(buf))
            if not data:raise RuntimeError('Mic closed')
            buf+=data
            if len(buf)<N:continue
            frame=bytes(buf);buf.clear()
            self.post('level',min(1.,math.log1p(rms(frame)/95)/3.5))
            yield frame

    def have_alert(self):
        if not self.voice or self.ask.is_set():return False
        self.alert=self.voice.notice()
        return bool(self.alert)

    def loop(self,mic,follow=0):
        self.wake_audio=b''
        context=collections.deque(maxlen=18)
        frames=self.frames(mic)
        pre=collections.deque(maxlen=6)
        if follow and self.ask.is_set():follow=0
        if not follow:
            self.rearm.clear()
            detector=BASE/'wake'/WAKE_CHOICES[wake_name()][1]
            with child([detector],sp.PIPE) as wake:
                if not select.select([wake.stdout],[],[],8)[0] or wake.stdout.readline().strip()!=b'READY':
                    raise RuntimeError('Detector unavailable')
                self.post('ready')
                for frame in frames:
                    if self.check_voice.is_set() or self.rearm.is_set() or self.have_alert():return None
                    if self.ask.is_set():
                        self.ask.clear()
                        if frame:pre.append(frame)
                        break
                    if wake.poll() is not None:raise RuntimeError('Detector offline')
                    if not frame:continue
                    pre.append(frame)
                    if self.check_speaker:context.append(frame)
                    wake.stdin.write(clean_mic(frame,detector=True) if MIC_CLEANUP else frame)
                    if select.select([wake.stdout],[],[],0.004)[0] and wake.stdout.readline().strip()==b'WAKE':
                        self.wake_audio=b''.join(context)
                        if self.on_wake:self.on_wake(self.stop)
                        # Keep a small overlap for a continuous command without
                        # handing the recognizer the entire end of 'computer'.
                        if detector.name=='worker-computer':
                            while len(pre)>5:pre.popleft()
                        break
                else:return None
            self.wake_only=False
            self.post('listen')
        else:
            self.end_follow.clear()
            self.post('follow',follow)
        with child([BASE/'vad/detect'],sp.PIPE) as vad:
            if not select.select([vad.stdout],[],[],3)[0] or vad.stdout.readline().strip()!=b'READY':
                raise RuntimeError('VAD unavailable')
            return self.capture(frames,vad,pre,follow)

    def capture(self,frames,vad,pre,follow,*,practice=False):
        # Limit the pre-speech buffer to 480 ms. Silence before a question is never transcribed.
        limit=follow or (10 if practice else 6)
        countdown=limit
        began=time.monotonic()
        votes=collections.deque(maxlen=4)
        spoken=[]
        idle=0
        quiet=0
        for frame in frames:
            if self.stop.is_set():return None
            if follow and not spoken:
                if self.check_voice.is_set() or (not any(votes) and self.have_alert()):return None
                if self.end_follow.is_set() or follow_seconds()==0:
                    self.end_follow.clear()
                    return None
                if self.ask.is_set():
                    self.ask.clear();follow=0;idle=0;limit=6
                    self.post('listen');began=time.monotonic()
            if not spoken and time.monotonic()-began>limit+.20:return None if follow else b''
            if time.monotonic()-began>limit+17:break
            if frame is None:continue
            if not isinstance(frame,bytes) or len(frame)!=N:raise ValueError('Invalid microphone frame')
            cleanup=MIC_CLEANUP and not practice and not (self.voice and self.voice.pending)
            score=vad_score(vad,clean_mic(frame,detector=True) if cleanup else frame)
            if not spoken:
                pre.append(frame)
                votes.append(score>=.5)
                idle+=1
                if sum(votes)>=2:
                    spoken=list(pre)
                    if follow:self.post('listen')
                    continue
                if idle*80>=limit*1000:return None if follow else b''
                left=limit-(idle*80)//1000
                if follow and left!=countdown:
                    countdown=left
                    self.post('follow',left)
                continue
            spoken.append(frame)
            quiet=quiet+1 if score<.3 else 0
            if quiet>=(16 if practice else 9) or len(spoken)>=200:break
        if self.stop.is_set():return None
        if not spoken:return None if follow else b''
        return b''.join(spoken)+SILENCE*2
