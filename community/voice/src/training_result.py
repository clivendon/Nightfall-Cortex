"""Print aggregate voice-match results only. No recordings or voice vectors."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import speaker_match as match, train
def result():
    if not match.enabled():return 'No profile. Choose Train my voice for a clean start.'
    try: *_,profile=match.read(details=True)
    except (OSError,KeyError,ValueError,TypeError,OverflowError):
        return 'Cannot read the saved voice profile. Check permissions and profile integrity.'
    r=profile.get('rounds')
    if not r:return 'Initial profile saved.'+train.drill_history(profile)
    msg=f'{r["index"]} of 30 lines complete. {profile["updates"]} automatic updates.'
    if r['index']>20:msg+='\n'+train.report(r,instructions=False)
    else:msg+='\nLines 21 to 30 test your voice on new speech.'
    return msg+train.drill_history(profile)
if __name__=='__main__':print(result())
