"""The installer keeps local settings outside the checkout."""
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parent
FILE=ROOT/'settings.json'
CONFIG=json.loads(FILE.read_text()) if FILE.exists() else {}
def setting(name,default=''):
    return CONFIG.get(name,default)
def path(name,default):
    return Path(setting(name,default)).expanduser().resolve()
