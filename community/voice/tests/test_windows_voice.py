"""Offline Windows voice tests. Stub the terminal and both Windows speech devices."""
import ast
import json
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
      confirm:async o=>{
        if(o.label?.confirm==="Record"){
          h.lines??=[]
          h.lines.push(o.message)
          if(h.echoPrompt) h.transcript=h.recognize?.(o.message,h.mic)??o.message
        }
        if(o.label?.confirm==="Save scores") h.review=o.message
        if(o.label?.confirm==="Voice words") return !!h.teach
        return h.confirm?.(o)??true
      },
      select:async o=>{
        if(o.title.startsWith("Voice controls")){
          h.menuItems=o.options.map(q=>q.value)
          if(h.menu!==undefined)assert(h.menuItems.includes(h.menu))
          return h.menu
        }
        if(o.title==="Saved voice words")return h.word
        ;(h.misses??=[]).push(o.title)
        return h.retries?.shift()??"next"
      },alert:async o=>{h.alert=o.message}}},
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
      h.script=args.at(-1)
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
  h.run=(k="dictate")=>h.commands.find(c=>c.bind===k || c.slash?.name===k).run()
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
    def test_f9_opens_voice_menu_without_starting_microphone(self):
        self.js("""
const h=host()
const bound=h.commands.filter(c=>c.bind==="f9")
assert.equal(bound.length,1)
assert.equal(bound[0].slash.name,"voice")
h.menu=undefined
await h.run("f9")
assert.deepEqual(h.menuItems.slice(0,5),["dictate","train","practice","results","words"])
assert(h.menuItems.includes("forget"))
assert.equal(h.mic,0)
assert.equal(h.edits.length,0)
assert.equal(h.sent.length,0)
h.menu="dictate"
h.draft=undefined
await h.run("f9")
assert.equal(h.mic,1)
assert.equal(h.edits.length,1)
assert.equal(h.sent.length,0)
""")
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
assert.match(h.edits[0].title,/^Voice draft .*build .*Enter to send .*Esc to discard/)
assert.match(h.edits[0].description,/Sending may share this text online/)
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
 if(op==="hotkey") await h.run("f9"); else h.close()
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
assert(h.mic===12 && !h.sent.length && h.prefs.practice.last===12 && h.prefs.practice.rounds===1)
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
    def test_same_linux_lines_and_rotating_checks(self):
        def literal(file, name):
            result = ()
            for statement in ast.parse((ROOT / "src" / file).read_text()).body:
                if isinstance(statement, ast.Assign) and getattr(statement.targets[0], "id", None) == name:
                    result = ast.literal_eval(statement.value)
                if isinstance(statement, ast.AugAssign) and statement.target.id == name:
                    result += ast.literal_eval(statement.value)
            return result
        phrases = literal("speaker_match.py", "PHRASES")
        lines = list(phrases) + [p for _,p in literal("train.py", "PRACTICE") + literal("train.py","TEST")]
        drills = literal("train.py", "DRILLS")
        checks = [[drills[k][phase][2*r+i] for phase in (0,1) for i in (0,1)
                   for k in ("general","short","numbers")] for r in range(3)]
        self.js("const lines="+json.dumps(lines)+",checks="+json.dumps(checks)+""";
const h=host()
h.echoPrompt=true
h.menu="train"
await h.run("trainvoice")
assert.deepEqual(h.lines,lines)
assert.equal(h.prefs.training.last,30)
assert.equal(h.prefs.training.check,10)
assert.equal(h.prefs.training.baseline,30)
assert(!h.sent.length && !h.edits.length)
for(let i=0;i<4;i++){
  h.menu="practice"
  h.lines=[]
  await h.run("voice")
  assert.deepEqual(h.lines, checks[i%3])
  assert.equal(h.prefs.practice.last,12)
  assert.equal(h.prefs.practice.check,6)
  assert.equal(h.prefs.practice.rounds,i+1)
}
assert.equal(h.mic,78)
assert.deepEqual(h.sent,[])
assert.deepEqual(h.spoken,[])
""")

    def test_english_drills_with_pauses_and_natural_contractions(self):
        self.js("""
const h=host()
h.echoPrompt=true
h.menu="train"
h.recognize=line=>line.replace("I am","I’m").replace("headphones","head phones")
await h.run("voice")
assert.equal(h.prefs.training.last,30)
assert(h.script.includes("$training = $true"))
assert(h.script.includes("TwoLetterISOLanguageName -eq 'en'"))
assert(h.script.includes("EndSilenceTimeoutAmbiguous"))
assert(!h.script.includes(h.lines.at(-1)))
h.menu="mic"
await h.run("voice")
assert(h.script.includes("$training = $false"))
assert.equal(h.sent.length,0)
""")

    def test_mismatch_retains_wrong_digit_and_missing_tail(self):
        self.js("""
const h=host()
h.echoPrompt=true
h.menu="train"
h.recognize=(line,i)=>i===0?"Hey computer":line.replace("eight four two six","8427")
await h.run("voice")
assert.equal(h.prefs.training.last,28)
assert.match(h.misses[0],/Stopped before “check”/)
assert.match(h.misses[1],/Expected “six”, heard “seven”/)
assert.equal(h.sent.length,0)
h.exit=14
await h.run("voice")
assert.match(h.notices.at(-1),/English speech recognition/)
""")

    def test_digit_retries_comparison_and_no_raw_storage(self):
        self.js("""
const h=host()
h.echoPrompt=true
h.menu="train"
h.recognize=(line,i)=>i===0?"untrusted miss":line.replace("eight four two six","8,426")
h.retries=["retry"]
await h.run("voice")
assert.equal(h.mic,31)
assert.deepEqual(h.prefs.training,{rounds:1,baseline:29,last:29,check:10,corrected:29,retries:1,recovered:1})
assert(!JSON.stringify(h.prefs).includes("untrusted"))
h.recognize=undefined
await h.run("voice")
assert.match(h.review,/Previous 29[/]30/)
assert.match(h.review,/Baseline 29[/]30 .*1/)
h.menu="results"
await h.run("f9")
assert.match(h.alert,/First try 30[/]30/)
assert.match(h.alert,/Baseline 29[/]30/)
assert.equal(h.mic,61)
assert.deepEqual(h.sent,[])
""")

    def test_cancel_discard_retry_silence_and_forget(self):
        self.js("""
const h=host()
h.menu="practice"
h.echoPrompt=true
h.exit=13
h.retries=["retry"]
h.recognize=(line,i)=>{if(i)h.exit=0;return line}
await h.run("voice")
assert.equal(h.mic,13)
assert.equal(h.prefs.practice.last,11)
assert.equal(h.prefs.practice.recovered,1)
h.prefs.words=[["redhat","Red Hat"]]
h.prefs.rounds=2
h.prefs.last=4
const before=JSON.stringify(h.prefs)
h.confirm=o=>o.label?.confirm!=="Save scores"
await h.run("voice")
assert.equal(h.mic,25)
assert.equal(JSON.stringify(h.prefs),before)
h.confirm=()=>false
await h.run("voice")
assert.equal(h.mic,25)
h.menu="forget"
await h.run("voice")
assert.equal(JSON.stringify(h.prefs),before)
h.confirm=()=>true
await h.run("voice")
assert.deepEqual(h.prefs,{words:[["redhat","Red Hat"]]})
h.menu="results"
await h.run("voice")
assert.match(h.alert,/No saved scores/)
assert(!h.sent.length && !h.edits.length)
""")

    def test_explicit_teaching_after_review_and_cancel_during_capture(self):
        self.js("""
const h=host()
h.menu="train"
h.echoPrompt=true
h.recognize=line=>line.replace("Nightfall","table")
h.teach=true
h.entry=["table","Nightfall"]
h.word="+new"
await h.run("voice")
assert.deepEqual(h.prefs.words,[["table","Nightfall"]])
await h.run("voice")
assert.equal(h.prefs.training.last,29)
assert.equal(h.prefs.training.corrected,30)
const saved=JSON.stringify(h.prefs)
h.hang=true
const pending=h.run("voice")
await h.poll()
await h.run("f9")
await pending
assert(h.killed)
assert.equal(JSON.stringify(h.prefs),saved)
assert.deepEqual(h.sent,[])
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
