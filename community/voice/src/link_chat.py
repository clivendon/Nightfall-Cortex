"""UI-only operations. Never run arbitrary arguments or submit prompts."""
import sys,os,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import larp_link as l
if __name__=='__main__':
    try:
        if sys.argv[1]=='home':t=l.home_chat()
        else:
            sid=l.required_id(sys.argv[1],'ses')
            api=l.API(3)
            d=api.req('session/'+sid)
            mode=l.mode_for(d,api)
            t=l.Target(l.record(d,mode))
            if t.busy() or t.pending():raise ValueError()
            l.write(l.LINK,t.record)
        print(t.api.label)
    except Exception:sys.exit(1)
