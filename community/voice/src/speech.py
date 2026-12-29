"""Private, interruptible local playback. Never uses a default audio device."""
import threading,atexit,contextlib,json,os,re,select,subprocess as sp,time
from pathlib import Path

HERE=Path(__file__).resolve().parent
from configuration import setting
HEADPHONES=setting('headphones')
MUTE=HERE/'text-only'
NO_WAKE_CUE=HERE/'no-wake-cue'
RATE=22050
GUARDS={'node.dont-move':True,'node.dont-fallback':True,'node.dont-reconnect':True,
        'node.follow-default-target':False, 'stream.restore-target':False,
        'stream.restore-volume':False,'node.linger':False}
class Unsafe(Exception):pass
class Cancelled(Exception):pass

def state():
    info=sp.check_output(['/usr/bin/pw-dump','-N'],stderr=sp.DEVNULL,timeout=1.4)
    return json.loads(info)

def inspect(items, destination=None, stream=None):
    """Accept only the motherboard analog output, with no monitor taps or other playback routes."""
    nodes={o['id']:o['info']['props'] for o in items if o['type'].endswith(':Node')}
    sinkids=[i for i,p in nodes.items() if p.get('node.name')==HEADPHONES and
             p.get('device.api')=='alsa' and p.get('media.class')=='Audio/Sink'
             and bool(HEADPHONES) and HEADPHONES.startswith('alsa_output.') and not p.get('node.virtual')]
    if len(sinkids)!=1:raise Unsafe('Analog output unavailable')
    sink=sinkids[0]
    ident=(sink,int(nodes[sink]['object.serial']))
    if destination is not None and destination!=ident:raise Unsafe('Analog output changed')
    links=[o['info'] for o in items if o['type'].endswith(':Link')]
    if any(l['output-node-id']==sink for l in links):raise Unsafe('Headphone output tapped')
    if stream is None:return ident
    ours=[i for i,p in nodes.items() if p.get('node.name')==stream]
    if not ours:return False
    if len(ours)!=1:raise Unsafe('Ambiguous playback stream')
    node=nodes[ours[0]]
    if (str(node.get('target.object'))!=str(ident[1]) or node.get('media.class')!='Stream/Output/Audio'
        or not all(node.get(k) is v for k,v in GUARDS.items())):
        raise Unsafe('Unconfirmed audio route')
    outgoing=[l for l in links if l['output-node-id']==ours[0]]
    if any(l['input-node-id']!=sink for l in outgoing):raise Unsafe('Reply stream is being captured')
    return len(outgoing)==2 and all(l['state']=='active' for l in outgoing)

@contextlib.contextmanager
def process(args,**kw):
    p=sp.Popen(args,stderr=sp.DEVNULL,bufsize=0,**kw)
    try:yield p
    finally:
        if p.poll() is None:
            p.terminate()
            try:p.wait(timeout=0.35)
            except sp.TimeoutExpired:p.kill();p.wait()
        for f in (p.stdin,p.stdout):
            if f:f.close()

VOICES={'af_heart':'Heart · US','af_bella':'Bella · US',
        'am_michael':'Michael · US','am_fenrir':'Fenrir · US','am_onyx':'Onyx · US',
        'bm_george':'George · UK','bm_lewis':'Lewis · UK','bm_daniel':'Daniel · UK','bm_fable':'Fable · UK'}
VOICEFILE=HERE/'voice-name'

def selected():
    try:v=VOICEFILE.read_text().strip()
    except OSError:v=''
    return v if v in VOICES else 'af_heart'

class Synth:
    """Keep the neural voice loaded locally. Reset on cancellation or a corrupt reply."""
    def __init__(self):
        self.lock=threading.RLock()
        self.proc=None
        self.model=None
    def close(self):
        with self.lock:
            p,self.proc=self.proc,None
            if p is None:return
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=.35)
                except sp.TimeoutExpired:p.kill();p.wait()
            p.stdin.close()
            p.stdout.close()
    def prepare(self,model):
        with self.lock:
            if self.proc and self.proc.poll() is None and model==self.model:return self.proc
            self.close()
            self.model=model
            speed='0.98' if model=='af_heart' else ('1.0' if model.startswith('af_') else '1.03')
            self.proc=sp.Popen([HERE/'kokoro/speak','--server','--voice',model,'--speed',speed],
                               stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL,bufsize=0)
            return self.proc
    def render(self,text,stopped,model):
        data=spoken_text(text)
        if not data:raise Unsafe('Text reply')
        with self.lock:
            if stopped():raise Cancelled()
            p=self.prepare(model)
            deadline=time.monotonic()+18
            def take(n):
                buf=bytearray()
                while len(buf)<n:
                    if stopped():raise Cancelled()
                    if time.monotonic()>=deadline:raise Unsafe('Speech timed out')
                    if not select.select([p.stdout],[],[],.05)[0]:continue
                    chunk=os.read(p.stdout.fileno(),min(65536,n-len(buf)))
                    if not chunk:raise Unsafe('Voice offline')
                    buf.extend(chunk)
                return bytes(buf)
            try:
                p.stdin.write(data.encode('utf-8')+b'\n')
                n=int.from_bytes(take(4),'little')
                if n<1000 or n>RATE*2*75 or n%2:raise Unsafe('Voice unavailable')
                return take(n)
            except Exception:
                self.close()
                raise

SYNTH=Synth()
atexit.register(SYNTH.close)

def render(text,stopped):
    return SYNTH.render(text,stopped,selected())

def spoken_text(text):
    """Make ordinary replies easier to hear. Keep confirmation readbacks literal."""
    import local_clock
    # The synth protocol takes one line. Never clip, abbreviate, strip URLs,
    # or substitute numbers or filenames in a pending action or approval.
    if re.search(r'(?i)\b(?:confirm (?:number|one|two|three|four|five|six|seven|eight|nine)|reject number|to approve once|to send, say|asks for)\b',text):
        return ' '.join(text.splitlines()).strip()

    text=re.sub(r'\b(1[0-2]|[1-9]):([0-5][0-9]) (AM|PM)\b',local_clock.pronounce,text)
    text=re.sub(r'```.*?(?:```|\Z)',' See Nightfall Cortex for the code. ',text,flags=re.S)
    text=re.sub(r'\[([^\]]+)\]\([^)]+\)',r'\1',text)
    text=re.sub(r'https?://\S+','link on screen',text)
    text=re.sub(r'(?m)^\s*(?:[-*•]|\d+[.)])\s+', '',text)
    text=re.sub(r'[\r\n]+(?=\S)',lambda m:' ' if text[m.start()-1:m.start()] in '.!?:,' else '. ',text)
    text=re.sub(r'(?<=\d)\s*([<>])\s*(?=\d)',lambda m:' less than ' if m[1]=='<' else ' greater than ',text)
    text=re.sub(r'[`*#]',' ',text)
    for long,short in [("you are","you're"),("you have got","you've got"),
                       ("it is","it's"),("that is","that's"),("I am","I'm"),
                       ("I cannot","I can't"),("I do not","I don't"),("I will","I'll"),
                       ("there is","there's"),("I have found","I've found")]:
        text=re.sub(r'\b'+long+r'\b(?=\s+\w)',lambda m:short[0].upper()+short[1:] if m[0][0].isupper() else short,text,flags=re.I)

    # Expand ranges before units so the voice pauses between readings.
    text=re.sub(r'(?<=\d)\s*[–-]\s*(?=\d+(?:\.\d+)?\s*(?:FPS|[kmg]?Hz|%|°|degrees|[kmgt]i?B|ms))',' to ',text,flags=re.I)
    text=re.sub(r'(?<=\d),(?=\d{3}\b)','',text)
    text=re.sub(r'(\d+(?:\.\d+)?)\s*°?\s*C\b',r'\1 degrees Celsius',text)
    text=re.sub(r'(\d+(?:\.\d+)?)\s*°\s*F\b',r'\1 degrees Fahrenheit',text)
    units={'KiB':'kilobyte','KB':'kilobyte','MiB':'megabyte','MB':'megabyte',
           'GiB':'gig','GB':'gig','TiB':'terabyte','TB':'terabyte','ms':'millisecond'}
    def quantity(m):
        value,unit=m.groups()
        plural='' if re.fullmatch(r'1(?:\.0+)?',value) else 's'
        return value+' '+units[unit]+plural
    text=re.sub(r'(?<![\w.])(\d+(?:\.\d+)?)\s*([KMGT]i?B|ms)\b',quantity,text)
    text=re.sub(r'(?i)(?<=\d)\s*([kmg]?hz)\b',
                lambda m:' '+{'hz':'hertz','khz':'kilohertz','mhz':'megahertz','ghz':'gigahertz'}[m[1].lower()],text)

    # Split graphics card names into pairs without changing numeric readings.
    text=re.sub(r'(?i)\bR\s*T\s*X\b','RTX',text)
    text=re.sub(r'(?i)\b(?:nvidia\s+)?(?:geforce\s+)?(?:rtx\s+)?([345]0)([56789]0)\b(?!\.\d|\s*(?:gigs?|megabytes?|hertz|megahertz|milliseconds?|FPS|%|degrees)\b)',
                lambda m:{'30':'thirty','40':'forty','50':'fifty'}[m[1]]+' '+
                {'50':'fifty','60':'sixty','70':'seventy','80':'eighty','90':'ninety'}[m[2]],text)
    text=re.sub(r'(?i)\b(720|1080|1440|2160)p\b',lambda m:{
        '720':'seven twenty P','1080':'ten eighty P','1440':'fourteen forty P',
        '2160':'twenty one sixty P'}[m[1]],text)
    text=re.sub(r'(?i)(?<=\d)\s*[x×](?!\w)', ' X',text)
    text=re.sub(r'(?i)(?<=\d)(?=FPS\b)',' ',text)
    text=re.sub(r'\bRAM\b','ram',text)
    text=re.sub(r'(?i)\bGTA\s*(?:VI|6)\b','GTA six',text)
    for term,phrase in [('VRAM','video ram'),('GPU','GPU'),('CPU','CPU'),('RTX','RTX'),('DLSS','DLSS'),
                        ('FPS','frames per second'),('GTA','GTA'),('PengVIn','penguin'),
                        ('RuneLite','Rune Light'),('ChatGPT','Chat GPT'),('steamwebhelper','Steam Web Helper'),
                        ('llama-server','llama server'),('LarpCode','Larp Code')]:
        text=re.sub(r'\b'+term+r'\b',phrase,text,flags=re.I)
    text=' '.join(text.split())
    if len(text)>520:
        clip=text[:490]
        end=max(clip.rfind(x) for x in ('. ','? ','! '))
        text=(clip[:end+1] if end>=100 else clip.rsplit(' ',1)[0]+'.')+' More on screen.'
    return text

def playback(pcm,stopped,on_ready,volume=.5):
    """Start with silence. Verify all links before sending speech, then watch for changes."""
    destination=inspect(state())
    stream='larpvoice-private-'+os.urandom(6).hex()
    props={**GUARDS,'node.name':stream,'application.name':'Larp Voice Replies',
           'media.name':'Headphone reply','media.role':'Accessibility'}
    player=['/usr/bin/pw-play','--raw','--format=s16','--channels=1','--rate='+str(RATE),
            '--latency=35ms','--target='+str(destination[1]),'--properties='+json.dumps(props),
            '--volume='+str(volume),'-']
    monitor=['/usr/bin/stdbuf','-oL','/usr/bin/pw-link','-l','-m']
    def check():
        if stopped():raise Cancelled()
        if mon.poll() is not None:raise Unsafe('Route monitor stopped')
        if play.poll() is not None:raise Unsafe('Analog output stream closed')
    with process(monitor,stdin=sp.DEVNULL,stdout=sp.PIPE) as mon,process(player,stdin=sp.PIPE,stdout=sp.DEVNULL) as play:
        fd=play.stdin.fileno()
        os.set_blocking(fd,False)
        # Sound stays on the client until the graph confirms both channels are safe.
        os.write(fd,bytes(3528))
        start=time.monotonic()
        while True:
            check()
            while select.select([mon.stdout],[],[],0)[0]:
                if not os.read(mon.stdout.fileno(),65536):raise Unsafe('Route monitor stopped')
            if inspect(state(),destination,stream):break
            if time.monotonic()-start>1.6:raise Unsafe('Unconfirmed headphones')
            time.sleep(.035)
        check()
        on_ready()
        data=memoryview(pcm)
        end=time.monotonic()+len(data)/(2*RATE)+3
        verify=time.monotonic()+1
        while True:
            if not data:
                try:
                    if play.wait(timeout=.015)!=0:raise Unsafe('Playback interrupted')
                    return
                except sp.TimeoutExpired:pass
            if not data and play.poll()==0:return
            check()
            if time.monotonic()>end:raise Unsafe('Playback timed out')
            changed,writable,_=select.select([mon.stdout],[fd] if data else [],[],.035)
            if changed or time.monotonic()>=verify:
                if changed and not os.read(mon.stdout.fileno(),65536):raise Unsafe('Route monitor stopped')
                if not inspect(state(),destination,stream):
                    # A drained pw-play unlinks the node just before a successful exit.
                    if not data:
                        try:
                            if play.wait(timeout=.075)==0:return
                        except sp.TimeoutExpired:pass
                    raise Unsafe('Audio route changed')
                verify=time.monotonic()+1
            if writable:
                if stopped():raise Cancelled()
                try:data=data[os.write(fd,data[:1764]):]
                except BlockingIOError:continue
                if not data:play.stdin.close()

def _wake_pcm():
    """One soft 90 ms pulse, with smooth edges and a falling frequency."""
    import math,struct
    frames=round(.09*RATE)
    def sample(i):
        x=i/(frames-1)
        fade=math.sin(math.pi*x)**2
        return round(2200*fade*math.sin(math.tau*(i/RATE)*(900-180*x)))
    return struct.pack(f'<{frames}h',*(sample(i) for i in range(frames)))

_WAKE_PCM=_wake_pcm()

class Headphones:
    """One shared output preference, and a cancellation token for each reply."""
    def __init__(self):
        self.enabled=not MUTE.exists()
        self.version=0
        self._cue=None
    def set_enabled(self,enabled):
        self.version+=1
        self.enabled=enabled
        if enabled:MUTE.unlink(missing_ok=True)
        else:MUTE.touch(mode=0o600)
    def interrupt(self):
        self.version+=1
    def wake_cue(self,stop):
        """Acknowledge detection without blocking capture or queuing late sounds."""
        if not self.enabled or stop.is_set() or NO_WAKE_CUE.exists() or MUTE.exists():return
        if self._cue and self._cue.is_alive():return
        current=self.version
        deadline=time.monotonic()+.55
        def stopped():
            return (stop.is_set() or self.version!=current or not self.enabled or
                    time.monotonic()>=deadline or NO_WAKE_CUE.exists() or MUTE.exists())
        def run():
            try:
                if not stopped():playback(_WAKE_PCM,stopped,lambda:None)
            except (Cancelled,Unsafe,OSError,sp.SubprocessError,ValueError,KeyError):
                # An unavailable or captured output must leave the wake silent.
                pass
        self._cue=threading.Thread(target=run,name='Headphone wake cue',daemon=True)
        self._cue.start()
        return self._cue
    def say(self,text,stop,notify):
        if not self.enabled or stop.is_set():return
        current=self.version
        def stopped():
            return stop.is_set() or self.version!=current or not self.enabled
        try:
            inspect(state())
            notify('synth')
            pcm=render(text,stopped)
            if stopped():return
            playback(pcm,stopped,lambda:notify('speak'))
            return not stopped()
        except Cancelled:pass
        except Unsafe as ex:
            if not stopped():notify('silent',str(ex))
        except Exception:
            if not stopped():notify('silent','Unverified audio route')
