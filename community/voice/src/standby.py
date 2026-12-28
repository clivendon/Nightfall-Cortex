"""Use a pre-configured loopback Ollama server on demand. Do not evict other clients."""
import http.client,json,re
from configuration import setting,ROOT

PORT=int(setting('ollama_port',11434))
MODEL=setting('ollama_model')
CTX=int(setting('context',4096))
class Busy(Exception):pass

def game_reserved():
    return (ROOT/'pause-model').exists()

def local_model(model,port):
    """Check the installed tag and its metadata before disclosing any speech."""
    if (not isinstance(model,str) or not re.fullmatch(r'[a-zA-Z0-9_./:-]{1,200}',model)
            or re.search(r'(?i)(?:^|[:/.-])cloud(?:$|[:/.-])',model)):
        return False
    def read(path,body=None):
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
        try:
            c.request('POST' if body else 'GET','/api/'+path,body,{'Content-Type':'application/json'})
            response=c.getresponse()
            if response.status!=200:raise Busy()
            data=response.read(2097153)
            if len(data)>2097152:raise Busy()
            return json.loads(data)
        finally:c.close()
    def remote(row):
        return row.get('remote_model') or row.get('remote_host') or row.get('error')
    try:
        tags=read('tags')['models']
        found=[row for row in tags if row.get('model')==model and row.get('name')==model]
        if len(found)!=1 or remote(found[0]) or found[0]['size']<=0:return False
        info=read('show',json.dumps({'model':model}))
        return not remote(info) and 'completion' in info['capabilities']
    except (OSError,ValueError,KeyError,TypeError,AttributeError,RecursionError,http.client.HTTPException,Busy):
        return False

class Standby:
    def start(self):pass
    def close(self):pass
    def chat(self,payload):
        if not MODEL or game_reserved() or not local_model(MODEL,PORT):raise Busy('Local model paused')
        c=http.client.HTTPConnection('127.0.0.1',PORT,timeout=45)
        try:
            body=json.dumps(dict(payload,keep_alive=setting('keep_alive','60s'))).encode()
            c.request('POST','/api/chat',body,{'Content-Type':'application/json'})
            res=c.getresponse()
            if res.status!=200:raise Busy('Local model unavailable')
            data=json.loads(res.read(524288))
            if not isinstance(data['message']['content'],str):raise Busy('Invalid reply')
            return data
        except (OSError,ValueError,KeyError,TypeError,http.client.HTTPException) as exc:
            raise Busy('Local model unavailable') from exc
        finally:c.close()

manager=Standby()
