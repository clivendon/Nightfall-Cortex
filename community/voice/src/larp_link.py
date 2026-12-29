"""Bound Nightfall Cortex session, local authenticated API only. Never inject keyboard input."""
import base64, http.client, json, os, psutil, re, secrets, subprocess as sp, time
from pathlib import Path
from configuration import setting,path as config_path
from urllib.parse import urlencode, urlsplit
import standby

HERE=Path(__file__).resolve().parent
HOME=Path.home()
DOC=config_path('workspace','~/Documents/LarpCode')
LINK=HERE/'linked-session.json'
DEFAULT=HERE/'voice-session.json'
PROGRAM=config_path('larpcode_binary','~/.local/bin/larpcode')
def mode_for(info,api=None):
    model=info.get('model') or {}
    provider=model.get('providerID')
    # A name in settings cannot prove that a provider is still local.
    builtin=provider in ('ollama','ollama-side')
    if api is None:return 0
    if not builtin and (not isinstance(provider,str) or provider!=setting('local_provider')
            or provider=='community-local' or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',provider)):
        return 0
    try:
        location=info['location']['directory']
        if not isinstance(location,str) or not location:return 0
        query='?'+urlencode({'location[directory]':location})
        registry=api.req('provider/'+provider+query)
        options=registry['settings']
        port=standby.PORT
        if builtin:
            port=11434
            profile=config_path('service_config','~/.config/larpcode-community/service-community.json').with_name('local-engines.json')
            if profile.exists():
                engines=json.loads(profile.read_text())
                index=0 if provider=='ollama' else 1
                if not isinstance(engines,list) or len(engines)<=index:return 0
                # The catalog only exposes a second device behind a valid,
                # distinct primary. Never interpret an invalid row as a fallback.
                ports=[row.get('port') for row in engines[:index+1]]
                if any(type(p)!=int or not 1024<=p<=65535 for p in ports):return 0
                if len(set(ports))!=len(ports):return 0
                port=ports[index]
            elif provider=='ollama-side':return 0
        if type(port)!=int or not 1024<=port<=65535:return 0
        origin='http://127.0.0.1:'+str(port)
        urls={origin+suffix for suffix in ('','/','/v1','/v1/','/api','/api/')}
        if (registry['id']!=provider or registry['activation']!='enabled'
                or registry['package']!='@opencode/ai/providers/openai-compatible'
                or options['baseURL'] not in urls or options.get('provider')!=provider
                or (registry.get('body') or {}).get('model') is not None):return 0
        selected=model['id']
        match=[m for m in api.req('model'+query) if m.get('providerID')==provider and m.get('id')==selected]
        if len(match)!=1:return 0
        row=match[0]
        if (row.get('enabled') is not True or row.get('modelID')!=selected
                or row.get('package',registry['package'])!=registry['package']
                or (row.get('settings') or {}).get('baseURL',origin) not in urls
                or (row.get('body') or {}).get('model') is not None):return 0
        return 3 if standby.local_model(selected,port) else 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError,Problem,http.client.HTTPException):
        return 0
def clean(s):
    return ' '.join(''.join(c for c in str(s) if c.isprintable() or c.isspace()).split())
class Problem(Exception):pass
def required_id(s,prefix):
    if not isinstance(s,str) or not re.fullmatch(prefix+r'_[a-zA-Z0-9_-]{5,100}',s):
        raise Problem('Invalid Nightfall Cortex identifier.')
    return s
def write(path,record):
    temp=path.with_name(path.name+'.'+secrets.token_hex(6))
    try:
        with temp.open('x') as f:
            os.fchmod(f.fileno(),0o600)
            json.dump(record,f)
        temp.replace(path)
    finally:temp.unlink(missing_ok=True)

class API:
    def __init__(self,mode):
        self.label='local' if mode==3 else 'external provider'
        self.mode=mode
        self.bin=PROGRAM
        self.config=config_path('service_config','~/.config/opencode/service-prod.json')
        if not DOC.is_dir() or not self.bin.is_file():raise Problem('Check your Nightfall Cortex workspace and binary settings.')
        env=dict(os.environ,LARPCODE_INNER='1')
        def run(*args):
            return sp.run([self.bin,*args],cwd=DOC,env=env,stdin=sp.DEVNULL,
                          capture_output=True,text=True,timeout=8)
        for attempt in range(2):
            status=run('service','status')
            origin=urlsplit(status.stdout.strip())
            if status.returncode==0 and origin.scheme=='http' and origin.hostname=='127.0.0.1' and origin.port:
                self.port=origin.port
                break
            if attempt==0:run('api','session.active')
        else:raise Problem('The local Nightfall Cortex service is unavailable.')
        # Check that the service address belongs to this installation before using its auth.
        # Linux comm is truncated to 15 bytes. Verify executable identity, not
        # the short display name, then bind it to the owner and listening socket.
        for p in psutil.process_iter():
            try:
                if p.uids().real!=os.getuid() or Path(p.exe()).resolve(strict=True)!=PROGRAM:continue
                if any(s.status=='LISTEN' and s.laddr==('127.0.0.1',self.port)
                       for s in p.net_connections('inet')):
                    self.server=p
                    break
            except (psutil.Error,OSError,RuntimeError):continue
        else:raise Problem('Could not verify the local Nightfall Cortex service.')
    def req(self,path,data=None,method=None):
        if not self.server.is_running():raise Problem('Nightfall Cortex restarted. Please ask again.')
        passwd=json.loads(self.config.read_text())['password']
        auth='Basic '+base64.b64encode(('opencode:'+passwd).encode()).decode()
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=7)
        try:
            c.request(method or ('GET' if data is None else 'POST'),'/api/'+path,
                None if data is None else json.dumps(data).encode(),
                {'Content-Type':'application/json','Authorization':auth})
            r=c.getresponse()
            if r.status==204:return None
            if r.status not in (200,201,202):raise Problem('Nightfall Cortex rejected that request. Check the linked tab.')
            body=r.read(2097153)
            if len(body)>2097152:raise Problem('That reply is too long. Check the Nightfall Cortex tab.')
            return json.loads(body)['data']
        finally:c.close()

class Target:
    def __init__(self,record=None):
        if not record and not LINK.exists():raise Problem('Open a saved Nightfall Cortex chat and select Link voice first.')
        self.record=record or json.loads(LINK.read_text())
        self.sid=required_id(self.record['id'],'ses')
        self.path='session/'+self.sid
        self.mode=self.record['mode']
        self.api=API(self.mode)
        self.info=self.verify(registration=True)
        title=clean(self.info.get('title') or 'Untitled')
        self.name=title if re.fullmatch(r'[\w .-]{1,30}',title) and not re.search(
            r'(?i)password|passphrase|api[ _-]?key|secret|token|bearer|confirm|approve|[a-z0-9_-]{20}',title
        ) else 'Linked chat'
        self.label=self.name+', '+self.api.label
    def verify(self,*,registration=False):
        i=self.api.req(self.path)
        model=i.get('model') or {}
        if (i['id']!=self.sid or i.get('parentID') or i.get('time',{}).get('archived')
            or not model.get('providerID') or model!=self.record['model']
            or i.get('location',{}).get('directory')!=self.record['directory']):
            raise Problem('This chat changed. Link it again in Nightfall Cortex.')
        if registration and mode_for(i,self.api)!=self.mode:
            raise Problem('The provider changed. Link the chat again in Nightfall Cortex.')
        return i
    def get(self,suffix):return self.api.req(self.path+'/'+suffix)
    def busy(self):
        tm=self.info.get('time',{})
        return ((tm.get('busy') or 0)>(tm.get('idle') or 0) or
                self.sid in self.api.req('session/active') or bool(self.get('inbox')))
    def pending(self):
        return [r for r in self.get('permission') if r.get('sessionID')==self.sid]
    def last(self):
        messages=self.get('message?order=desc&limit=10')
        latest=next((m for m in messages if m.get('type')=='user'),None)
        if getattr(self,'turn_id',None) and not latest:
            messages=self.get('message?order=desc&limit=40')
            latest=next((m for m in messages if m.get('type')=='user'),None)
        if getattr(self,'turn_id',None) and (not latest or latest.get('id')!=self.turn_id):
            return 'The chat moved on. Check the tab for that answer.'
        for m in messages:
            if m.get('type')=='user':break
            if m.get('type')!='assistant':continue
            if m.get('error'):return 'Nightfall Cortex reported an error. Check the tab for details.'
            parts=[p.get('text','') for p in m.get('content',[]) if p.get('type')=='text']
            if any(parts):return '\n'.join(clean(line) for line in '\n'.join(parts).splitlines() if line.strip())
        return ''
    def send(self,text):
        self.verify(registration=True)
        r=self.api.req(self.path+'/prompt',{'text':text})
        if r.get('sessionID')!=self.sid or r.get('type')!='user':raise Problem('Check the chat before trying again.')
        self.turn_id=r.get('id')
    def decide(self,req,decision):
        if decision not in ('once','reject'):raise Problem('Unsupported decision.')
        rid=required_id(req['id'],'per')
        self.verify(registration=True)
        self.api.req(self.path+'/permission/'+rid+'/reply',{'decision':decision})

def record(i,mode):
    return {'id':i['id'],'directory':i['location']['directory'],'mode':int(mode),
            'model':i['model'],'link':secrets.token_hex(10)}
def select(sid,mode):
    info=API(mode).req('session/'+required_id(sid,'ses'))
    r=record(info,mode)
    t=Target(r)
    write(LINK,r)
    return t
# Scope quick diagnostics to our own local voice session only. All other tools ask.
def voice_rules():
    return [dict(action='*',resource='*',effect='ask')]+[
        dict(action=a,resource='*',effect='allow') for a in
        ('glob','grep','list')]
def quick_target(t):
    if setting('quick_diagnostics',False) is not True or not DEFAULT.exists() or t.mode!=3 or t.info.get('permissions')!=voice_rules():return False
    saved=json.loads(DEFAULT.read_text())
    return (saved['id']==t.sid and saved['model']==t.record['model'] and
            t.record['directory']==saved['directory']==str(DOC) and t.info.get('agent')=='build')
def home_chat():
    wanted={'providerID':setting('local_provider'),'id':setting('local_model')}
    if not all(wanted.values()):raise Problem('Set a local provider and model in settings first.')
    api=API(3)
    saved=json.loads(DEFAULT.read_text()) if DEFAULT.exists() else None
    create=True
    if saved is not None:
        sid=required_id(saved['id'],'ses')
        prior=api.req('session/'+sid)
        if (saved.get('mode')!=3 or prior.get('id')!=sid or prior.get('parentID')
                or prior.get('location',{}).get('directory')!=saved.get('directory')):
            raise Problem('Check the saved Voice chat before linking.')
        # A model switch belongs to the original chat. Never retarget it, copy
        # its history, or promote an external model to the dedicated local role.
        model=prior.get('model') or {}
        create=(bool(prior.get('time',{}).get('archived')) or saved['directory']!=str(DOC)
                or model!=saved.get('model') or any(model.get(k)!=v for k,v in wanted.items()))
    if create:
        draft=dict(title='Voice',agent='build',location={'directory':str(DOC)},
                   model=wanted,permissions=voice_rules())
        if mode_for(draft,api)!=3:raise Problem('Verify the local model and link again.')
        info=api.req('session',draft)
        if (info.get('location',{}).get('directory')!=str(DOC)
                or any((info.get('model') or {}).get(k)!=v for k,v in wanted.items())
                or (saved and info.get('id')==saved['id'])):
            raise Problem('The requested local Voice chat was not created.')
        saved=record(info,3)
    current=dict(saved,link=secrets.token_hex(10))
    t=Target(current)
    if t.busy() or t.pending():raise Problem('Finish the current Voice turn and approvals first.')
    if create:write(DEFAULT,saved)
    write(LINK,current)
    return t
