#!/usr/bin/env python3
"""Exercise an installed build with synthetic speech and a disposable profile. No mic or speakers."""
from pathlib import Path
import argparse, subprocess as sp, sys, tempfile, threading
from unittest.mock import patch

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target',type=Path)
    parser.add_argument('--full',action='store_true',help='also run the full 30-line voice course')
    args=parser.parse_args()
    root=args.target.expanduser().resolve()
    sys.path.insert(0,str(root))
    import train, speaker_match as match, engine, speech, local_clock
    def audio(text,voice='am_michael'):
        pcm=speech.SYNTH.render(text,lambda:False,voice)
        return bytes(8000)+sp.check_output(['ffmpeg','-nostdin','-v','error','-f','s16le','-ar',
            '22050','-ac','1','-i','pipe:0','-f','s16le','-ar','16000','pipe:1'],input=pcm,timeout=15)+bytes(20000)
    with tempfile.TemporaryDirectory() as tmp,patch.object(match,'FILE',Path(tmp)/'profile.json'):
        q=engine.transcribe(audio('What time is it?','af_heart'))
        if not local_clock.answer(q):raise RuntimeError('Clock transcription check failed')
        print('Local speech synthesis, transcription and clock passed.',flush=True)
        if not args.full:return
        events=[]
        def emit(event,**data):events.append((event,data))
        def capture(stop):
            if events[-1][0]!='line':raise RuntimeError('Unexpected prompt state')
            p=events[-1][1]
            print(f"Reading synthetic line {p['index']}/30",flush=True)
            return audio(p['phrase'])
        with patch.object(train,'capture',capture), patch.object(train,'emit',emit):
            def cmd():
                kind,info=events[-1]
                if kind=='ready':return 'save'
                if kind!='line' or info['index']!=sum(k=='line' for k,_ in events):raise RuntimeError(str(info))
                return 'record'
            train.run(cmd,threading.Event())
        assert events[-1][0]=='saved'
        state=match.read(details=True)[-1]
        assert state['rounds']['index']==30 and state['examples']==17
        print(train.report(state['rounds'],instructions=False))
        if match.verify(audio('Confirm number eight four two six.','af_heart'),True):
            raise RuntimeError('Different synthetic voice was accepted.')
        print('Different synthetic voice rejected. Test profile discarded.')

if __name__=='__main__':main()
