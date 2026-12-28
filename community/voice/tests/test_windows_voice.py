"""Offline Windows voice tests. Stub the terminal and both Windows speech devices."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = ROOT / "addons" / "windows"

HARNESS = r"""
import {stripTypeScriptTypes} from "node:module"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {EventEmitter} from "node:events"
import {PassThrough} from "node:stream"
import {win32} from "node:path"
const code = readFileSync("tui.tsx","utf8")
  .replace(/^import .*$/gm,"")
  .replace(/^    const badge=.*$/m,"    const badge=()=>null")
  .replace("export default Plugin.define","return Plugin.define")
const src=stripTypeScriptTypes("function load(){"+code+"\n}")
function host(platform="win32"){
  const h={tid:"demo",spoken:[],edits:[],sent:[],notices:[],mic:0,menu:"mic",ready:true,
    transcript:"what time is it?",draft:"what time is it?",permissions:[],messages:[],pending:[],forms:[]}
  let tick, cleanup, effect
  const info={id:h.tid,model:{providerID:"home",id:"test"},agent:"build",location:{directory:"work"},time:{updated:1}}
  h.info=info
  const sync=async()=>{}
  const session={sync,get:()=>info,status:()=>h.ready?"idle":"running",permission:{sync,list:()=>h.permissions},
      pending:{sync,list:()=>h.pending},form:{sync,list:()=>h.forms},message:{list:()=>h.messages}}
  const storage={store:(_,options)=>[h.prefs=options.initial,async update=>update(h.prefs)]}
  const ctx={storage,data:{session},keymap:{layer:f=>h.commands=f().commands},ui:{
    model:{current:()=>({providerID:"home",modelID:"test",variant:h.variant})},router:{current:()=>({type:"session",sessionID:h.tid})},
    toast:{show:o=>h.notices.push(o.message)},slot:()=>{},dialog:{
      prompt:async o=>{h.edits.push(o);h.change?.(info);return h.entry?h.entry.shift():h.draft},
      confirm:async o=>{if(h.echoPrompt) h.transcript=o.message;return true},
      select:async o=>o.title==="Saved voice words"?h.word:o.title==="Windows Voice"?h.menu:"next",alert:async o=>{h.alert=o.message}}},
    client:{session:{get:async()=>h.remote||info,prompt:async r=>{h.sent.push(r);return {type:"user",id:"turn",sessionID:r.sessionID}}}}}
  function spawn(file,args,opts){
    assert.match(file,/WindowsPowerShell.*powershell\.exe$/)
    assert(!opts.shell && opts.windowsHide && opts.timeout<=45000)
    assert(!args.join(" ").includes("untrusted"))
    const proc=new EventEmitter()
    proc.stdout=new PassThrough()
    proc.stdin=new PassThrough()
    proc.kill=()=>{h.killed=true;proc.emit("close",null)}
    if(args.at(-1).includes("DictationGrammar")){
      h.mic++
      if(!h.hang)queueMicrotask(()=>{
        proc.stdout.write("REA")
        proc.stdout.write("DY\r\n"+Buffer.from(h.transcript).toString("base64")+"\r\n")
        proc.emit("close",h.exit??0)
      })
    } else {
      assert(args.at(-1).includes("SpeechSynthesizer"))
      proc.stdin.on("data",s=>h.spoken.push(Buffer.from(s.toString().trim(),"base64").toString("utf8")))
      queueMicrotask(()=>proc.emit("close",0))
    }
    return proc
  }
  const plugin=Function("Plugin","createSignal","onCleanup","spawn","win32","process","setInterval","clearInterval","createEffect",
    src+";return load()")({define:x=>x},v=>[()=>v,x=>{v=x;h.status=x}],f=>cleanup=f,spawn,win32,{platform,env:{}},
    f=>{tick=f;return 1},()=>{tick=undefined},f=>{effect=f;f()})
  plugin.setup(ctx)
  h.run=(k="f9")=>h.commands.find(c=>c.bind===k || c.slash?.name===k).run()
  h.poll=async()=>{effect?.();tick?.();await new Promise(r=>setImmediate(r))}
  h.close=()=>cleanup()
  h.result=(id="turn",answer="Done.")=>[
    {type:"user",id,time:{created:1}},
    {type:"assistant",time:{created:2,completed:3},finish:"stop",content:[
      {type:"reasoning",text:"hidden"},{type:"tool",text:"hidden"},{type:"text",text:answer}]},
    {type:"idle",outcome:"succeeded",time:{created:4}}]
  return h
}
"""
class WindowsVoice(unittest.TestCase):
    def js(self, check):
        if not shutil.which("node") or subprocess.run(
                ["node","--input-type=module","-e",'import {stripTypeScriptTypes} from "node:module"'],
                capture_output=True).returncode:
            self.skipTest("Requires Node 22.13+")
        p = subprocess.run(["node","--input-type=module"],input=HARNESS+check,cwd=WINDOWS,
                           capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,0,p.stderr[-1400:])
    def test_device_tests_and_inert_startup(self):
        self.js("""
assert.equal(host("linux").commands,undefined)
const h=host()
assert.equal(h.mic,0)
h.transcript="Español ✓"
await h.run("voice")
assert.equal(h.alert,h.transcript)
h.menu="test"
await h.run("voice")
assert.equal(h.spoken.length,1)
assert.deepEqual(h.sent,[])
""")
    def test_normalize_default_variant_but_reject_a_different_choice(self):
        self.js("""
for(const [saved,picked] of [["default",undefined],[undefined,"default"],["default","default"],["fast","fast"]]){
  const h=host()
  h.info.model.variant=saved
  h.variant=picked
  await h.run()
  assert.equal(h.sent.length,1)
}
const h=host()
h.info.model.variant="default"
h.variant="fast"
await h.run()
assert.equal(h.sent.length,0)
""")
    def test_review_and_exact_reply(self):
        self.js(r"""
const h=host()
h.draft="Edited untrusted ' $(demo) & |"
await h.run()
assert.equal(h.edits[0].value,h.transcript)
assert.match(h.edits[0].title,/build/)
assert.match(h.edits[0].description,/home \/ test/)
assert.deepEqual(h.sent,[{sessionID:"demo",text:h.draft}])
h.messages=h.result("old")
await h.poll()
assert.deepEqual(h.spoken,[])
h.permissions=[{id:"request"}]
h.messages=h.result("turn","untrusted $([demo]) Français. ```hidden```")
await h.poll()
assert.equal(h.status,"Review in chat")
h.permissions=[]
await h.poll()
await h.poll()
assert.deepEqual(h.spoken,["untrusted $([demo]) Français."])
""")
    def test_stale_and_cancelled_drafts(self):
        self.js("""
for(const change of [h=>h.tid="elsewhere",(h,i)=>i.model.id="other",(h,i)=>i.time.updated++,
  (h,i)=>i.model.variant="fast",(h,i)=>i.agent="plan",(h,i)=>i.revert={},h=>h.permissions=undefined,
  (h,i)=>h.remote={...i,agent:"plan"},h=>h.permissions.push({}),h=>h.ready=false,h=>h.draft=undefined,h=>h.draft=" "]){
  const h=host()
  h.change=i=>change(h,i)
  await h.run()
  assert.deepEqual(h.sent,[])
}
""")
    def test_no_wrong_or_failed_answer(self):
        self.js("""
for(const mutate of [h=>h.tid="another",h=>h.messages.push({type:"user",id:"new",time:{created:8}}),
  h=>h.messages[2].outcome="failed",h=>h.messages[1].error={},
  h=>h.messages.push({type:"assistant",time:{created:5},content:[{type:"text",text:"working"}]})]){
  const h=host()
  await h.run()
  h.messages=h.result()
  mutate(h)
  await h.poll()
  assert.deepEqual(h.spoken,[])
}
""")
    def test_stop_and_failures(self):
        self.js("""
for(const op of ["hotkey","dispose"]){
 const h=host()
 h.hang=true
 const pending=h.run()
 await h.poll()
 if(op==="hotkey") await h.run(); else h.close()
 await pending
 assert(h.killed && !h.sent.length && !h.edits.length)
}
for(const code of [1,12,13,null]){
 const h=host()
 if(code===null) h.transcript=""
 else h.exit=code
 await h.run()
 assert(h.notices.length && !h.sent.length && !h.edits.length)
}
""")
    def test_practice_and_explicit_word_corrections(self):
        self.js("""
const h=host()
h.echoPrompt=true
h.menu="practice"
await h.run("voice")
assert(h.mic===4 && !h.sent.length && h.prefs.last===4 && h.prefs.rounds===1)
assert(!JSON.stringify(h.prefs).includes("memory"))
h.menu="words"; h.word="+new";h.entry=["penguin","PengVIn"]
await h.run("voice")
h.entry=["approve","reject"]
await h.run("voice")
assert.deepEqual(h.prefs.words,[["penguin","PengVIn"]])
h.transcript="Check Penguin please";h.entry=[]
await h.run()
assert.equal(h.edits.at(-1).value,"Check PengVIn please")
assert(!h.sent.length)
h.word="penguin"
await h.run("voice")
assert.deepEqual(h.prefs.words,[])
""")
    def test_busy_and_quiet(self):
        self.js("""
for(const key of ["pending","forms","permissions"]){
 const h=host()
 h[key]=[{}]
 await h.run()
 assert(!h.mic && !h.sent.length)
}
const h=host()
h.menu="quiet"
await h.run("voice")
h.messages=h.result()
await h.poll()
assert.equal(h.sent.length,1)
assert(!h.spoken.length)
await h.run("readreply")
assert.deepEqual(h.spoken,["Done."])
""")

if __name__=="__main__":
    unittest.main()
