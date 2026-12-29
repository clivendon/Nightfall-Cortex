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
// Only the canned exercises are English. Keep free dictation on the user's normal recognizer.
// Never pass the expected sentence to the recognizer or force it to choose a training phrase.
const recognize = (training:boolean) => setup + String.raw`
$training = ${training ? "$true" : "$false"}
$all = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()
if ($all.Count -eq 0) { exit 12 }
if ($training) {
  $all = @($all | Where-Object { $_.Culture.TwoLetterISOLanguageName -eq 'en' })
  if ($all.Count -eq 0) { exit 14 }
}
$choice = $all | Where-Object { $_.Culture.Name -eq (Get-Culture).Name } | Select-Object -First 1
if ($training -and -not $choice) {
  $choice = $all | Where-Object { $_.Culture.Name -eq 'en-US' } | Select-Object -First 1
}
if (-not $choice) { $choice = $all[0] }
$engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new($choice)
try {
  $engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
  if ($training) {
    $engine.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(1100)
    $engine.EndSilenceTimeoutAmbiguous = [TimeSpan]::FromMilliseconds(1500)
  }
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
  if(code===14) return "Training needs English speech recognition. Install English Speech in Windows language options, then retry F9."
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

// Match Linux's line order and three rotating practice sets. These are
// local reading exercises, never commands to a chat or a permission handler.
const trainingLines = [
  "Hey computer, check how my game is running today.",
  "I use my headphones to talk with my friends.",
  "Tell me what happened in the last few minutes.",
  "Please check my permissions and tell me what needs approval.",
  "Hey computer, can you hear me now?",
  "Confirm number eight four two six.",
  "Hey computer, what time is it?",
  "Tell Nightfall to check my game logs and explain what happened.",
  "How hot is my graphics card?",
  "Reject number five three nine seven.",
  "I had a good day and now I just want to play for a while.",
  "Confirm number six three five nine.",
  "Could you say that again a little more slowly this time?",
  "What time is it?",
  "Hey computer, see why my audio keeps cutting out during the game.",
  "Confirm number four six one nine.",
  "Read the last answer.",
  "I am sitting at my desk and speaking in my usual voice.",
  "Reject number two eight five seven.",
  "Check my permissions.",
  "Can you hear me?",
  "How much memory do both graphics cards have left?",
  "Confirm number seven two four nine.",
  "Check my game logs.",
  "Set the lights on my computer to blue, please.",
  "Reject number one five eight six.",
  "What day is it?",
  "Tell me which program is using the most memory.",
  "Confirm number nine four seven two.",
  "Hey computer, could you look into why my game closed?",
]
const practiceSets = [
  [
    "Can you look through those logs and tell me what went wrong?",
    "How's it running?",
    "Two five zero eight.",
    "I want to hear the game in my headphones while I'm on a call.",
    "Check my audio.",
    "Seven nine three one.",
    "Let me know when the tests are done so I can try it.",
    "Is it ready?",
    "Four six nine zero.",
    "Which app is using the most memory right now?",
    "Check my headset.",
    "One eight five three.",
  ],
  [
    "Keep this running while I switch over to my other screen.",
    "Read that again.",
    "Six zero four three.",
    "Take a look at the latest changes before you run the tests.",
    "What's the temperature?",
    "Nine two eight five.",
    "Check the settings I used the last time this worked.",
    "Are we recording?",
    "Seven three two four.",
    "How do I get back to the chat I was working on?",
    "How much space is left?",
    "Zero five six one.",
  ],
  [
    "Can you check if my clip has any sound this time?",
    "Can you pause?",
    "Three four one seven.",
    "Tell me which program is keeping my graphics card busy.",
    "Any updates?",
    "Five eight six two.",
    "Give me a short version of what you found in the logs.",
    "What's my next step?",
    "Eight one two nine.",
    "Could you tell me if the microphone is picking up the video?",
    "Say it again.",
    "Six four three eight.",
  ]
]

type RoundScore = {
  rounds:number
  baseline:number
  last:number
  check:number
  corrected:number
  retries:number
  recovered:number
}
type VoicePrefs = {
  words:string[][]
  training?:RoundScore
  practice?:RoundScore
  // Older releases saved an incomparable four-line practice score.
  rounds?:number
  last?:number
}

function compareLine(text:string) {
  const digits=["zero","one","two","three","four","five","six","seven","eight","nine"]
  return text.toLowerCase().replace(/\bi['’]m\b/g,"i am").replace(/\bwhat['’]s\b/g,"what is")
    .replace(/\bhead phones\b/g,"headphones").replace(/['’]/g,"").replace(/[0-9]/g,n=>" "+digits[Number(n)]+" ")
    .replace(/[^a-z]+/g," ").trim()
}

// A mismatch hints at the first difference. Never forgive a wrong digit or missing word.
function difference(expected:string, heard:string) {
  const target=expected.split(" ")
  const words=compareLine(heard).split(" ")
  const i=target.findIndex((word,n)=>word!==words[n])
  if(i<0) return "Extra words after the line"
  return words[i] ? "Expected “"+target[i]+"”, heard “"+words[i].slice(0,24)+"”" :
    "Stopped before “"+target[i]+"” · Try a shorter pause"
}

function scoreText(score:RoundScore, total:number, previous?:RoundScore) {
  const label=total===30?"Training":"Practice"
  const change=score.last-score.baseline
  const delta=change>0?"+"+change:String(change)
  const first=label+" "+score.rounds+" · First try "+score.last+"/"+total
  const prior=previous?" · Previous "+previous.last+"/"+total:""
  return first+prior+"\nBaseline "+score.baseline+"/"+total+" ("+delta+") · Final checks "+score.check+"/"+(total===30?10:6)+
    "\nWith Voice words "+score.corrected+"/"+total+" · Retries "+score.retries+" · Recovered "+score.recovered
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

    function audio(out?:string, line?:string) {
      const listening=out===undefined
      setStatus(listening?"Starting mic…":"Speaking")
      return new Promise<string>((resolve,reject)=>{
        const exe=win32.join(process.env.SystemRoot || "C:\\Windows","System32","WindowsPowerShell","v1.0","powershell.exe")
        const proc=spawn(exe,["-NoLogo","-NoProfile","-NonInteractive","-Command",listening?recognize(!!line):synthesize],
          {windowsHide:true,stdio:["pipe","pipe","ignore"],timeout:listening?24000:45000})
        child=proc
        let data=""
        proc.stdout.setEncoding("ascii")
        proc.stdout.on("data",part=>{
          data+=part
          if(data.length>16384) proc.kill()
          if(child===proc && listening && /^READY\r?\n/.test(data)) setStatus(line?"Listening · "+line:"Listening…")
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
      initial:{words:[]} as VoicePrefs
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
    async function practice(ticket:number, mode:"train"|"practice") {
      const key=mode==="train"?"training":"practice"
      const previous=prefs[key]
      const rounds=previous?.rounds??0
      const lines=mode==="train"?trainingLines:practiceSets[rounds%practiceSets.length]!
      const phase=mode==="train"?20:6
      const label=mode==="train"?"Train my voice":"Practice my voice"
      const dialog=ctx.ui.dialog
      const current=()=>!closed && ticket===generation
      const score:RoundScore={rounds:rounds+1,baseline:0,last:0,check:0,corrected:0,retries:0,recovered:0}
      if(!await dialog.confirm({title:label+" · "+lines.length+" lines",
        message:"Windows checks dictation locally. This does not identify your voice. Even approval phrases are only practice. Nothing goes to chat. You can save scores at the end or press Esc to discard.",
        label:{confirm:"Start",cancel:"Cancel"}})) return
      for(const [i,phrase] of lines.entries()) {
        const progress=(i<phase?"Practice ":"Check ")+(i+1)+" of "+lines.length
        let first=true
        while(current()) {
          setStatus(progress)
          if(!await dialog.confirm({title:progress+" · Read after Listening",message:phrase,
            label:{confirm:"Record",cancel:"Discard round"}}) || !current()) return
          let heard=""
          try { heard=await audio(undefined,phrase) }
          catch(e) {
            if(!current()) return
            if(!(e instanceof Error) || e.message!==speechError(true,13)) throw e
          }
          if(!current()) return
          setStatus(progress)
          const expected=compareLine(phrase)
          const matched=compareLine(heard)===expected
          const revised=compareLine(correct(heard))===expected
          if(first) {
            if(matched) { score.last++; if(i>=phase) score.check++ }
            if(revised) score.corrected++
          } else if(matched) score.recovered++
          if(matched) break
          const preview=heard.replace(/[\u0080-\u009f\u202a-\u202e\u2066-\u2069]/g," ").slice(0,110)
          const next=await dialog.select({title:preview?difference(expected,heard):"No speech detected · Check the Windows default microphone",

            options:[
              {title:"Try again",value:"retry",description:phrase},
              {title:"Continue",value:"next",description:revised?"Voice words matched the line":preview?"Heard · "+preview:"Keep the first-try miss"},
              {title:"Discard round",value:"cancel"},
            ]})
          if(!current()) return
          if(next==="next") break
          if(next!=="retry") return
          first=false
          score.retries++
        }
        if(!current()) return
      }
      score.baseline=previous?.baseline??score.last
      if(!current() || !await dialog.confirm({title:"Save scores on this PC?",message:scoreText(score,lines.length,previous)+
        "\nOnly scores are saved. No recordings or transcripts.",label:{confirm:"Save scores",cancel:"Discard"}}) || !current()) return
      await save(d=>{d[key]=score})
      if(!current()) return
      notice("Scores saved. Open My training results to review them.")
      if(score.last<lines.length && await dialog.confirm({title:"Did Windows miss a name?",
        message:"Voice words lets you type a correction for future drafts. Nothing is added automatically.",
        label:{confirm:"Voice words",cancel:"Done"}}) && current()) await words()
    }
    async function results() {
      const text=[]
      if(prefs.training) text.push(scoreText(prefs.training,30))
      if(prefs.practice) text.push(scoreText(prefs.practice,12))
      if(!text.length) text.push("No saved scores yet. Choose Train my voice or Practice my voice.")
      else text.push("The baseline is your first saved round. These are Windows dictation scores, not voice identification.")
      await ctx.ui.dialog.alert({title:"My training results",message:text.join("\n\n")})
    }
    async function forget(ticket:number) {
      if(!await ctx.ui.dialog.confirm({title:"Forget training scores?",
        message:"Delete training and practice scores on this PC. Keep Voice words and all chats.",
        label:{confirm:"Delete scores",cancel:"Cancel"}}) || closed || ticket!==generation) return
      await save(d=>{
        delete d.training
        delete d.practice
        delete d.rounds
        delete d.last
      })
      notice("Training scores removed. Voice words kept.")
    }
    async function act(mode="dictate") {
      if(busy) {stop();notice("Voice stopped. Any submitted task stays in the chat.");return}
      busy=true
      const ticket=++generation
      try {
        if(mode==="train" || mode==="practice") {await practice(ticket,mode);return}
        if(mode==="results") {await results();return}
        if(mode==="forget") {await forget(ticket);return}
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
          title:"Voice draft · "+saved.agent+" · Enter to send · Esc to discard", value:draft,
          description:(draft===heard?"":"Voice words applied · ")+model.providerID+" / "+model.id+(model.variant?" / "+model.variant:"")+" · Sending may share this text online. "+(mode==="quiet"?"Text reply only.":"Windows will read the reply aloud.")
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
          e instanceof Error && /^(Check Windows|Check the default|Install a Windows|Training needs English|I didn't|Couldn’t start)/.test(e.message)?e.message:"Voice failed. Check /voice and try a device test.")
      } finally {if(ticket===generation && !watch) stop()}
    }
    async function menu() {
      if(busy) return act()
      const choice=await ctx.ui.dialog.select({title:"Voice controls · Mic off",options:[
        {title:"Ask now",value:"dictate",description:"Dictate and hear the reply · /dictate"},
        {title:"Train my voice",value:"train",description:"30 lines to check Windows dictation"},
        {title:"Practice my voice",value:"practice",description:"6 practice lines and 6 checks · Compare before saving"},
        {title:"My training results",value:"results",description:"Dictation scores and progress"},
        {title:"Voice words",value:"words",description:"Teach or forget a name or phrase"},
        {title:"Test speaking voice",value:"test",description:"Uses Windows default output"},
        {title:"Test microphone",value:"mic",description:"Check one line without sending it"},
        {title:"Dictate with a text reply",value:"quiet"},
        {title:"Read the last reply",value:"read"},
        {title:"Forget my voice",value:"forget",description:"Remove training scores from this PC · Keep saved words"}
      ]})
      if(choice && !closed && !busy) await act(choice)
    }
    const badge=()=><text fg="#71D9BD" onMouseUp={()=>void menu()}>{status()} · F9</text>
    ctx.ui.slot({append:"home.footer.status",render:badge})
    ctx.ui.slot({append:"prompt.footer.status",render:props=>props.sessionID?badge():null})
    ctx.keymap.layer(()=>({mode:"global",commands:[
      {id:"voice.windows.dictate",title:"Dictate or stop speech",group:"Voice",palette:true,slash:{name:"dictate"},run:()=>act()},
      {id:"voice.windows.menu",title:"Voice controls",group:"Voice",palette:true,bind:"f9",slash:{name:"voice"},run:menu},
      {id:"voice.windows.train",title:"Train my voice",group:"Voice",palette:true,slash:{name:"trainvoice"},run:()=>act("train")},
      {id:"voice.windows.read",title:"Read last reply",group:"Voice",palette:true,slash:{name:"readreply"},run:()=>act("read")}
    ]}))
  }
})
