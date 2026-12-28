"""Offline F9 controls. Run the real menu handlers with fake terminals and no devices."""
from pathlib import Path
import shutil
import subprocess
import unittest

VOICE = Path(__file__).resolve().parents[1]
HARNESS = r"""
import assert from "node:assert/strict"
import {EventEmitter} from "node:events"
import {readFileSync} from "node:fs"
import {stripTypeScriptTypes} from "node:module"

const shared=["Ask now","Train my voice","Practice my voice","My training results","Voice words","Test speaking voice"]
function host({windows=false,online=false,installed=true,approval=false,sound=true}={}){
  // Only JSX renderers are omitted. Exercise the F9 binding, menu and action dispatcher.
  const code=readFileSync(windows?"addons/windows/tui.tsx":"plugin/tui.tsx","utf8")
    .replace(/^import .*$/gm,"")
    .replace(/^    const badge=.*$/m,"    const badge=()=>null")
    .replace(/function Trainer\(\)\{[\s\S]*?\n      dialog.show\(.*$/m,"")
    .replace(/function Decision\([\s\S]*?(?=    ctx.keymap.layer)/,"")
    .replace("export default Plugin.define","return Plugin.define")
  const h={online,requests:[],calls:[],notices:[],menus:[],alerts:[]}
  const env={
    Plugin:{define:p=>p},createSignal:v=>[()=>v,x=>v=x],createEffect:f=>f(),onCleanup:()=>{},
    homedir:()=>"/fake",process:{platform:windows?"win32":"linux",env:{XDG_RUNTIME_DIR:"/fake"}},
    setInterval:()=>1,clearInterval:()=>{},
    readFileSync:path=>{
      if(installed&&path.endsWith("/settings.json"))return '{"larpcode_binary":"/fake/larpcode-community"}'
      throw Error("missing")
    },
    existsSync:path=>path.endsWith(".sock")?h.online:path.endsWith("/profile.json"),
    connect:(path,ready)=>{
      const c=new EventEmitter()
      c.setTimeout=c.destroy=()=>{}
      c.write=line=>{
        h.requests.push(line.trim())
        c.emit("data",JSON.stringify({status:"Ready",sound,approval,updates:3,words:{}})+"\n")
      }
      queueMicrotask(ready)
      return c
    },
    spawn:()=>{h.calls.push("spawn");throw Error("no devices")},
    execFile:(file,args,opts,cb)=>{h.calls.push(args);cb(null,"Local results")},
  }
  const source=stripTypeScriptTypes("function load(){"+code+"\n}")
  const plugin=Function(...Object.keys(env),source+";return load()")(...Object.values(env))
  plugin.setup({storage:{store:(_,o)=>[o.initial,async()=>{}]},data:{session:{}},
    keymap:{layer:f=>h.commands=f().commands},ui:{
      slot:()=>{},router:{current:()=>({type:"home"})},toast:{show:o=>h.notices.push(o.message)},
      dialog:{alert:async o=>h.alerts.push(o),select:async o=>{
        h.menus.push(o)
        return h.choose?.(o)
      }}
    }})
  const keys=h.commands.filter(c=>c.bind==="f9")
  assert.equal(keys.length,1)
  assert.equal(keys[0].slash.name,"voice")
  h.open=async choose=>{h.choose=choose;await keys[0].run();return h.menus.at(-1)}
  return h
}
"""


class LinuxVoiceMenu(unittest.TestCase):
    def js(self, checks):
        if not shutil.which("node") or subprocess.run(
                ["node", "--input-type=module", "-e", 'import {stripTypeScriptTypes} from "node:module"'],
                capture_output=True).returncode:
            self.skipTest("Requires Node 22.13+")
        p = subprocess.run(["node", "--input-type=module"], input=HARNESS+checks, cwd=VOICE,
                           text=True, capture_output=True, timeout=10)
        self.assertEqual(p.returncode, 0, p.stderr[-1400:])

    def test_windows_linux_share_the_first_six_actions_without_starting_audio(self):
        self.js("""
for(const windows of [false,true]){
  const h=host({windows})
  const menu=await h.open()
  assert.equal(menu.title,"Voice controls · Mic off")
  assert.deepEqual(menu.options.slice(0,6).map(o=>o.title),shared)
  assert.deepEqual(menu.options.slice(0,6).map(o=>o.value),windows
    ?["dictate","train","practice","results","words","test"]
    :["ask","train","voice-practice","results","words","test"])
  assert.deepEqual(h.calls,[])
  assert.deepEqual(h.requests,[])
}
""")

    def test_guides_setup_and_keeps_paused_mic_off(self):
        self.js(r"""
const fresh=host({installed:false})
await fresh.open()
assert.match(fresh.alerts[0].message,/larpcode-community --setup-voice/)
assert.match(fresh.alerts[0].message,/Train my voice/)
assert.deepEqual(fresh.calls,[])
const h=host()
for(const action of ["ask","words","test"]){
  const menu=await h.open(()=>action)
  assert.equal(menu.options[6].title,"Start microphone")
  assert.match(h.notices.at(-1),/Start microphone/)
}
assert.deepEqual(h.calls,[])
assert.deepEqual(h.requests,[])
await h.open(()=>"results")
assert.equal(h.calls.length,1)
assert.match(h.calls[0][1],/training_result\.py$/)
assert.equal(h.alerts[0].message,"Local results")
""")

    def test_live_menu_keeps_approvals_first_and_existing_controls(self):
        self.js("""
const h=host({online:true,approval:true})
const menu=await h.open()
assert.equal(menu.title,"Voice controls · Mic on")
assert.equal(menu.options[0].title,"Pending voice decision")
assert.deepEqual(menu.options.slice(1,7).map(o=>o.title),shared)
assert.deepEqual(menu.options.slice(7).map(o=>o.value),
  ["toggle","open","link","home","detail","sound","follow","cue","voice","wake","forget"])
assert(h.requests.every(r=>["status","detail"].includes(r)))
assert.deepEqual(h.calls,[])
await h.open(()=>"train")
assert.match(h.notices.at(-1),/pending voice decision/)
assert.deepEqual(h.calls,[])
""")

    def test_live_dispatch_and_stale_pause_do_not_restart_worker(self):
        self.js("""
const h=host({online:true})
for(const action of ["ask","test"]){
  await h.open(()=>action)
  assert.equal(h.requests.at(-1),action)
}
await h.open(()=>{h.online=false;return "toggle"})
assert.deepEqual(h.calls,[])
assert.match(h.notices.at(-1),/status changed/)
const muted=host({online:true,sound:false})
await muted.open(()=>"test")
assert.match(muted.notices.at(-1),/Speak replies/)
assert(!muted.requests.includes("test"))
""")


if __name__ == "__main__":
    unittest.main()
