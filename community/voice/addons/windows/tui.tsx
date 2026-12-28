// Windows terminal add-on. The microphone is open for one utterance only.
import { Plugin } from "@opencode/plugin/tui"
import { createSignal, createEffect, onCleanup } from "solid-js"
import { spawn } from "node:child_process"
import { win32 } from "node:path"
import { Buffer } from "node:buffer"

// No transcript, model output or user path is ever interpolated into shell code.
// Speech goes through stdin. The text protocol is ASCII with UTF-8 payloads.
const setup = String.raw`
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
`
const recognize = setup + String.raw`
$all = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()
if ($all.Count -eq 0) { exit 12 }
$choice = $all | Where-Object { $_.Culture.Name -eq (Get-Culture).Name } | Select-Object -First 1
if (-not $choice) { $choice = $all[0] }
$engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new($choice)
try {
  $engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
  $engine.SetInputToDefaultAudioDevice()
  [Console]::Out.WriteLine('READY')
  [Console]::Out.Flush()
  $reply = $engine.Recognize([TimeSpan]::FromSeconds(7))
  if (-not $reply -or -not $reply.Text) { exit 13 }
  [Console]::Out.WriteLine([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($reply.Text)))
} finally { $engine.Dispose() }
`
const synthesize = setup + String.raw`
$voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
  $text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadLine()))
  $voice.SetOutputToDefaultAudioDevice()
  $voice.Speak($text)
} finally { $voice.Dispose() }
`

function speechError(listen:boolean, code:number|null) {
  if(code===12) return "Install a Windows speech recognition language, then try F9."
  if(code===13) return "I didn't catch that. Press F9 to try again."
  return listen ? "Check Windows desktop microphone access, speech language and default input." :
                  "Check the default Windows output and installed speech voices."
}

function brief(text:string) {
  const plain=text.replace(/```[\s\S]*?(?:```|$)/g," ").replace(/\[([^\]]+)\]\([^)]*\)/g,"$1")
    .replace(/https?:\/\/\S+/g," ").replace(/[`*_#>|]/g," ").replace(/\s+/g," ").trim()
  if(!plain) return "See the full answer in the terminal."
  if(plain.length<=360) return plain
  const prefix=plain.slice(0,325)
  const end=Math.max(prefix.lastIndexOf(". "),prefix.lastIndexOf("! "),prefix.lastIndexOf("? "))
  return (end>70 ? prefix.slice(0,end+1) : prefix.replace(/\s+\S*$/,"")+"…")+" More in the chat."
}

// Never speak a previous answer, a reasoning block, or tool input when a
// prompt is still running. Match automatic replies to the admitted user turn.
function replyFor(messages:readonly any[], expected?:string) {
  const ordered=messages
  const start=ordered.findLastIndex(m=>m.type==="user")
  if(start<0) return
  const id=ordered[start].id
  if(expected && expected!==id)
    return ordered.some(m=>m.type==="user" && m.id===expected) ? {error:"Chat moved on. See the tab."} : undefined
  const turn=ordered.slice(start+1)
  const idx=turn.findLastIndex(m=>m.type==="assistant")
  const idle=turn.slice(idx+1).findLast(m=>m.type==="idle")
  if(idle && idle.outcome!=="succeeded") return {error:"The task didn't finish. Check the chat."}
  const answer=turn[idx]
  if(!answer) return
  if(answer.error || answer.finish==="error") return {error:"Check the error in the chat."}
  if(answer.finish==="tool-calls" || (!idle && (answer.finish!=="stop" || !answer.time.completed))) return
  const text=answer.content.filter((p:any)=>p.type==="text").map((p:any)=>p.text).join(" ")
  return {text:brief(text)}
}

export default Plugin.define({
  id:"larpcode-voice-windows",
  setup(ctx) {
    if(process.platform!=="win32") return
    const [status,setStatus]=createSignal("Voice")
    const session=ctx.data.session
    const notice=(message:string)=>ctx.ui.toast.show({message})
    const here=()=>{
      const r=ctx.ui.router.current()
      return r.type==="session" ? r.sessionID : undefined
    }
    let closed=false, busy=false, generation=0
    let bound:string|undefined
    let child:ReturnType<typeof spawn>|undefined
    let watch:ReturnType<typeof setInterval>|undefined
    function stop() {
      bound=undefined
      generation++
      if(watch) clearInterval(watch)
      watch=undefined
      child?.kill()
      child=undefined
      busy=false
      if(!closed) setStatus("Voice")
    }
    createEffect(()=>{const id=here(); if(bound && id!==bound) stop()})
    onCleanup(()=>{closed=true; stop()})

    function audio(out?:string) {
      const listening=out===undefined
      setStatus(listening?"Starting mic…":"Speaking")
      return new Promise<string>((resolve,reject)=>{
        const exe=win32.join(process.env.SystemRoot || "C:\\Windows","System32","WindowsPowerShell","v1.0","powershell.exe")
        const proc=spawn(exe,["-NoLogo","-NoProfile","-NonInteractive","-Command",listening?recognize:synthesize],
          {windowsHide:true,stdio:["pipe","pipe","ignore"],timeout:listening?24000:45000})
        child=proc
        let data=""
        proc.stdout.setEncoding("ascii")
        proc.stdout.on("data",part=>{
          data+=part
          if(data.length>16384) proc.kill()
          if(child===proc && listening && /^READY\r?\n/.test(data)) setStatus("Listening…")
        })
        proc.stdin.on("error",()=>{})
        proc.on("error",()=>reject(Error("Couldn’t start Windows PowerShell.")))
        proc.on("close",code=>{
          if(child===proc) child=undefined
          if(code!==0) return reject(Error(speechError(listening,code)))
          if(!listening) return resolve("")
          const encoded=/^READY\r?\n([A-Za-z0-9+/=]+)$/.exec(data.trim())?.[1]
          const text=encoded && Buffer.from(encoded,"base64").toString("utf8").trim()
          if(!text || text.length>1600 || /[\x00-\x1f\x7f]/.test(text)) return reject(Error(speechError(true,13)))
          resolve(text)
        })
        proc.stdin.end(listening?"":Buffer.from(out!,"utf8").toString("base64")+"\n")
      })
    }
    const waiting=(id:string)=>session.permission.list(id)?.length!==0 || session.form.list(id)?.length!==0
    async function refresh(id:string) {
      await Promise.all([session.sync(id),session.pending.sync(id),session.permission.sync(id),session.form.sync(id)])
    }
    const free=(id:string)=>here()===id && session.status(id)==="idle" &&
      !session.pending.list(id).length && !waiting(id)
    function target(id:string, info=session.get(id)) {
      const model=info?.model, selected=ctx.ui.model.current()
      if(!info?.agent || info.id!==id || info.revert || info.time.archived || (model?.variant??"default")!==(selected?.variant??"default")) return
      if(!model || !free(id) || !selected || model.providerID!==selected.providerID || model.id!==selected.modelID) return
      return JSON.stringify([id,model.providerID,model.id,model.variant??"default",info.agent,info.projectID,info.location.directory,info.time.updated])
    }
    function monitor(id:string, turn:string, ticket:number) {
      const deadline=Date.now()+300000
      setStatus("Working…")
      watch=setInterval(()=>{
        if(ticket!==generation) return
        if(here()!==id) {stop(); return}
        if(Date.now()>deadline) {stop();notice("Voice timed out. The task can continue in the chat.");return}
        if(waiting(id)) {setStatus("Review in chat");return}
        setStatus("Working…")
        if(!free(id)) return
        const answer=replyFor(session.message.list(id),turn)
        if(!answer) return
        clearInterval(watch)
        watch=undefined
        if(!answer.text){stop();notice(answer.error || "Check the chat.");return}
        void audio(answer.text).catch(e=>{if(generation===ticket) notice(e.message)})
          .finally(()=>{if(generation===ticket) stop()})
      },500)
    }
    // Terminal storage contains only deliberate corrections and aggregate scores.
    const [prefs,save]=ctx.storage.store("windows-voice-v1",{
      initial:{words:[] as string[][],rounds:0,last:0}
    })
    function term(s:string) {
      const blocked=/\b(yes|no|not|never|dont|stop|cancel|deny|allow|approve|confirm|permission|reject|delete|remove|run|install|publish|upload|send|password|secret|token|pin|cloud|offline|online|local|zero|one|two|three|four|five|six|seven|eight|nine)\b/i
      return typeof s==="string" && s.length>=2 && s.length<=36 && /^[a-z]+(?:[ -][a-z]+){0,3}$/i.test(s) && !blocked.test(s)
    }
    function correct(text:string) {
      const entries=prefs.words.filter(([k,v])=>term(k)&&term(v)).slice(0,32)
      if(!entries.length) return text
      const pattern=entries.map(([k])=>k).sort((a,b)=>b.length-a.length).join("|")
      return text.replace(new RegExp("\\b(?:"+pattern+")\\b","gi"),
        token=>entries.find(([k])=>k.toLowerCase()===token.toLowerCase())?.[1] || token)
    }
    async function words(){
      const dialog=ctx.ui.dialog
      const choice=await dialog.select({title:"Saved voice words",options:[
        {title:"Teach a name",value:"+new",description:"Changes future drafts. Keep personal details out."},
        ...prefs.words.map(([a,b])=>({title:a+" → "+b,value:a,description:"Remove correction"}))]})
      if(!choice || closed) return
      if(choice!=="+new"){
        if(await dialog.confirm({title:"Remove correction?",message:choice}))
          await save(d=>{d.words=d.words.filter(([a])=>a!==choice)})
        return
      }
      const a=(await dialog.prompt({title:"What did Windows hear?",placeholder:"penguin"}))?.trim().toLowerCase()
      if(!a) return
      const b=(await dialog.prompt({title:"What name did you mean?",placeholder:"PengVIn"}))?.trim()
      if(!b) return
      if(!term(a) || !term(b)) {notice("Use a short name without numbers or commands.");return}
      if(prefs.words.length>=32 && !prefs.words.some(([key])=>key===a)) {notice("Remove one of the 32 saved names first.");return}
      if(!closed && await dialog.confirm({title:"Save this correction on this PC?",message:a+" → "+b}))
        await save(d=>{d.words=[...d.words.filter(([key])=>key!==a),[a,b]]})
    }
    async function practice(ticket:number) {
      const prompts=["Can you hear me now","Show me the last answer","How much memory is free","Tell me when the tests finish"]
      const normalize=(s:string)=>s.toLowerCase().replace(/[^a-z]+/g," ").trim()
      const dialog=ctx.ui.dialog
      let score=0
      for(const [i,phrase] of prompts.entries()) {
        if(ticket!==generation) return
        setStatus("Practice")
        if(!await dialog.confirm({title:"Practice "+(i+1)+" of 4 · Enter, then wait for Listening",message:phrase})) return
        let first=true
        while(ticket===generation) {
          const text=await audio()
          if(ticket!==generation) return
          setStatus("Practice")
          const ok=normalize(phrase)===normalize(text)
          if(ok && first) score++
          first=false
          const next=await dialog.select({title:(ok?"Matched":"Heard")+" · "+text,
            options:[{title:"Continue",value:"next",description:phrase},{title:"Try again",value:"retry",description:phrase}]})
          if(!next) return
          if(next==="next") break
        }
      }
      if(ticket!==generation) return
      const last=prefs.rounds?" Previous round "+prefs.last+"/4.":""
      await save(d=>{d.rounds++; d.last=score})
      await dialog.alert({title:"Practice dictation",message:"First try "+score+"/4."+last+" Only the score is saved. Use Voice words to teach a name."})
    }
    async function act(mode="dictate") {
      if(busy) {stop();notice("Voice stopped. Any submitted task stays in the chat.");return}
      busy=true
      const ticket=++generation
      try {
        if(mode==="practice") {await practice(ticket);return}
        if(mode==="words") {await words();return}
        if(mode==="test") {await audio("Your voice output is working.");return}
        if(mode==="mic") {
          const text=await audio()
          if(ticket===generation) await ctx.ui.dialog.alert({title:"Microphone test · stays here",message:text})
          return
        }
        const id=here()
        if(id) {
          bound=id
          await refresh(id)
          if(ticket!==generation) return
        }
        if(!id || !free(id)) {notice("Open a saved chat and finish any pending work first.");return}
        if(mode==="read") {
          const result=replyFor(session.message.list(id))
          if(result?.text) await audio(result.text)
          else notice(result?.error || "No completed answer in this chat.")
          return
        }
        const key=target(id)
        if(!key) {notice("Send a typed message with your chosen model first.");return}
        const saved=session.get(id)!
        const model=saved.model!
        const heard=await audio()
        const draft=correct(heard)
        if(ticket!==generation) return
        if(target(id)!==key) {notice("Chat changed. Nothing sent.");return}
        setStatus("Review")
        const text=(await ctx.ui.dialog.prompt({
          title:"Send with "+saved.agent+"? · Enter to send · Esc to discard", value:draft,
          description:(draft===heard?"":"Voice words applied · ")+model.providerID+" / "+model.id+(model.variant?" / "+model.variant:"")+" · May send text online. "+(mode==="quiet"?"Text reply only.":"Speaks on your default output.")
        }))?.trim()
        if(ticket!==generation || !text) return
        const current=await ctx.client.session.get({sessionID:id})
        if(ticket!==generation) return
        if(!current || target(id,current)!==key || target(id)!==key) {notice("Chat changed. Nothing sent.");return}
        setStatus("Sending…")
        const result=await ctx.client.session.prompt({sessionID:id,text})
        if(ticket!==generation) return
        if(result?.type!=="user" || result.sessionID!==id || !result.id) {notice("Check the chat before retrying.");return}
        if(mode!=="quiet" && here()===id) monitor(id,result.id,ticket)
      } catch(e) {
        if(ticket===generation) notice(status()==="Sending…"?"Couldn't verify delivery. Check the chat before retrying.":
          e instanceof Error && /^(Check Windows|Check the default|Install a Windows|I didn't|Couldn’t start)/.test(e.message)?e.message:"Voice failed. Check /voice and try a device test.")
      } finally {if(ticket===generation && !watch) stop()}
    }
    async function menu() {
      if(busy) return act()
      const choice=await ctx.ui.dialog.select({title:"Windows Voice",options:[
        {title:"Dictate and hear the reply",value:"dictate",description:"F9 · Review before sending"},
        {title:"Dictate with a text reply",value:"quiet"},
        {title:"Read the last reply",value:"read"},
        {title:"Practice dictation",value:"practice",description:prefs.rounds?"Last score "+prefs.last+"/4 · No chat messages":"Four lines for a local speech check"},
        {title:"Voice words",value:"words",description:"Teach or remove name corrections"},
        {title:"Test microphone",value:"mic",description:"Shows one line without sending it"},
        {title:"Test speaking voice",value:"test",description:"Uses Windows default output"}
      ]})
      if(choice && !closed && !busy) await act(choice)
    }
    const badge=()=><text fg="#71D9BD" onMouseUp={()=>void menu()}>{status()} · F9</text>
    ctx.ui.slot({append:"home.footer.status",render:badge})
    ctx.ui.slot({append:"prompt.footer.status",render:props=>props.sessionID?badge():null})
    ctx.keymap.layer(()=>({mode:"global",commands:[
      {id:"voice.windows.dictate",title:"Dictate or stop speech",group:"Voice",palette:true,bind:"f9",run:()=>act()},
      {id:"voice.windows.menu",title:"Windows Voice",group:"Voice",palette:true,slash:{name:"voice"},run:menu},
      {id:"voice.windows.read",title:"Read last reply",group:"Voice",palette:true,slash:{name:"readreply"},run:()=>act("read")}
    ]}))
  }
})
