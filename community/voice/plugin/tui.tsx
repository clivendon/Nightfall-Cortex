import { Plugin } from "@opencode/plugin/tui"
import { createSignal, onCleanup, Show } from "solid-js"
import { connect } from "node:net"
import { spawn, execFile } from "node:child_process"
import { createInterface } from "node:readline"
import { existsSync, readFileSync } from "node:fs"
import { homedir } from "node:os"

const root=homedir()+"/.local/share/larpcode-voice"
const socket=process.env.XDG_RUNTIME_DIR+"/larpcode-voice-portable.sock"
const green="#71D9BD", mute="#94A2B6", main="#F0F3F8"
const service="larpcode-voice.service"
const resolve=(s:string)=>JSON.parse(readFileSync(root+"/"+s+".json","utf8"))
function run(cmd:string,args:string[]) {
  return new Promise<string>((ok,no)=>execFile(cmd,args,{timeout:19000},(e,out)=>e?no(e):ok(String(out).trim())))
}
function query(action="status"):Promise<any> {
  return new Promise(done=>{
    if(!existsSync(socket))return done(null)
    let reply=""
    const client=connect(socket,()=>client.write(action+"\n"))
    const end=(value:any)=>{client.destroy();done(value)}
    client.on("error",()=>end(null))
    client.setTimeout(1000,()=>end(null))
    client.on("data",data=>{
      reply+=data.toString()
      if(reply.includes("\n")){try{end(JSON.parse(reply))}catch{end(null)}}
    })
    client.on("end",()=>end(null))
  })
}

export default Plugin.define({
  id:"larpcode-voice",
  setup(ctx) {
    const [state,set]=createSignal<any>(null)
    const [training,setTraining]=createSignal(false)
    const notice=(message:string)=>ctx.ui.toast.show({message})
    const dialog=ctx.ui.dialog
    const installed=()=>{
      try{return resolve("settings").larpcode_binary?.endsWith("/larpcode-community")}catch{return false}
    }
    const setupHelp=()=>dialog.alert({title:"Voice controls · Setup needed",message:"Run this command in a terminal to choose your microphone and headphones.\n\n~/.local/bin/larpcode-community --setup-voice\n\nSetup leaves the mic off. Return here and choose F9 → Train my voice."})
    let stopped=false, running=false
    async function refresh(){
      if(running || stopped || (!existsSync(socket) && !state()) || !installed())return
      running=true
      try{const data=await query();if(!stopped)set(data)}finally{running=false}
    }
    const timer=setInterval(refresh,420)
    onCleanup(()=>{stopped=true;clearInterval(timer)})
    refresh()
    async function power(on:boolean) {
      await run("/usr/bin/systemctl",["--user",on?"start":"stop",service])
      if(on)for(let n=0;n<24&&!existsSync(socket);n++)await new Promise(r=>setTimeout(r,90))
      await refresh()
      if(on&&!existsSync(socket))throw new Error("Microphone unavailable")
    }
    async function toggle(expected?:boolean){
      if(!installed()){await setupHelp();return}
      if(training())return
      try{
        const current=await query()
        if(stopped||training())return
        if((!current&&existsSync(socket))||(expected!==undefined&&expected!==!!current)){
          notice("Mic status changed or unavailable. Check F9 again.")
          return
        }
        await power(!current)
      }catch{notice("Couldn’t change microphone status. Check your voice setup.")}
    }
    async function train(practiceMode=false){
      if(!installed()){await setupHelp();return}
      if(stopped||training())return
      setTraining(true)
      let current
      try{current=await query()}catch{setTraining(false);notice("Couldn’t check voice activity. Try F9 again.");return}
      if(stopped){setTraining(false);return}
      if(current?.approval||current?.elapsed!=null||/^(Starting|Working|Listening|Checking voice|Transcribing|Thinking|Preparing reply|Speaking|Reply now|Retry)\b/.test(current?.status||"")){
        setTraining(false)
        notice(current?.approval?"Finish the pending voice decision first.":"Wait for the voice task to finish, then try F9 again.")
        return
      }
      if(!current&&existsSync(socket)){setTraining(false);notice("Voice isn’t responding. Try F9 again in a moment.");return}
      const restart=!!current
      try{if(restart)await power(false)}catch{setTraining(false);notice("Close the current voice task first.");return}
      if(stopped){setTraining(false);return}
      const proc=spawn(root+"/.venv/bin/python",["-IB",root+"/train.py",...(practiceMode?["--practice"]:[])],{stdio:["pipe","pipe","ignore"],env:{...process.env,OPENBLAS_NUM_THREADS:"1",OMP_NUM_THREADS:"1"}})
      const [step,update]=createSignal<any>({event:"waiting",message:"Preparing local voice matching…"})
      let saved=false,closed=false,saveRequested=false
      function close(){
        if(closed)return
        closed=true
        if(!saved&&!proc.stdin.destroyed&&!proc.stdin.writableEnded)proc.stdin.end("cancel\n")
        setTraining(false)
        if(!stopped&&(restart||(saved&&!practiceMode)))power(true).catch(()=>notice("Press F9 to start your mic."))
      }
      proc.stdin.on("error",()=>{})
      function failed(message:string){
        if(!closed&&!saved&&step().event!=="error")update({event:"error",message})
      }
      proc.on("error",()=>failed("Could not start voice training. Esc to exit."))
      // Close follows stdout. Keep a final score comparison or enrollment hint visible.
      proc.on("close",()=>failed("Voice training stopped. Esc to exit."))
      createInterface({input:proc.stdout}).on("line",line=>{
        if(closed||step().event==="error")return
        let data:any
        try{data=JSON.parse(line)}catch{return}
        if(typeof data?.event!=="string")return
        if(data.event==="saved"){
          if(practiceMode&&!saveRequested){failed("Unexpected save response. Check your voice profile.");return}
          saved=true
          close()
          dialog.clear()
          notice(practiceMode?"Practice saved on this PC.":"Voice profile saved on this PC. Say Hey Computer.")
          return
        }
        if(data.event==="speak"||data.event==="checking"){
          update({...step(),event:data.event,message:data.event==="speak"?"Listening now. Read the line above.":"Checking your voice…"})
        }else update(data)
      })
      function record(){
        if(closed||step().event!=="line")return
        update({...step(),event:"waiting",message:"Get ready…"})
        proc.stdin.write("record\n")
      }
      const canSave=()=>step().event==="ready"||(!practiceMode&&step().event==="line"&&step().canSave)
      function save(){
        if(closed||!canSave())return
        saveRequested=true
        update({...step(),event:"waiting",message:"Saving profile…"})
        proc.stdin.write("save\n")
      }
      function Trainer(){
        ctx.keymap.layer(()=>({mode:"global",priority:100,commands:[
          {bind:"return",run:()=>!practiceMode&&step().event==="ready"?save():record()},
          {bind:"s",run:save},
          {bind:"escape",run:()=>dialog.clear()}
        ]}))
        return <box paddingLeft={2} paddingRight={2} paddingBottom={1} gap={1}>
          <text fg={green}>{practiceMode?"Voice practice":"Voice training"}   ·   {step().index ? "Line "+step().index+" of "+step().total : "On this PC"}</text>
          <text fg={main}>{step().phrase || (step().event==="ready"?"Your voice match results":"Your voice stays local.")}</text>
          <text fg={step().event==="speak"?green:mute}>{step().message}</text>
          <box flexDirection="row" gap={3}>
            <Show when={step().event==="line"}><text fg={green} onMouseUp={record}>Enter  Record</text></Show>
            <Show when={practiceMode&&step().event==="ready"}><text fg={green}>S  Save practice</text></Show>
            <Show when={!practiceMode&&canSave()}><text fg={green} onMouseUp={save}>{step().event==="ready"?"S  Save and start":"S  Save progress"}</text></Show>
            <text fg={mute} onMouseUp={()=>dialog.clear()}>Esc  Cancel</text>
          </box>
        </box>
      }
      dialog.show(()=><Trainer/>,close)
    }
    async function link(home=false){
      if(!installed()){await setupHelp();return}
      const r=ctx.ui.router.current()
      if(!home && r.type!=="session"){notice("Open a saved chat first.");return}
      try{
        const target=home||r.type!=="session"?"home":r.sessionID
        const label=await run(root+"/.venv/bin/python",["-IB",root+"/link_chat.py",target])
        notice("Voice linked · "+label)
      }catch{notice("Finish this turn and choose a chat with a saved model.")}
    }
    async function voiceChat(){
      if(!installed()){await setupHelp();return}
      try{
        const d=resolve("linked-session")
        if(!ctx.data.session.get(d.id))await ctx.data.session.sync(d.id)
        if(!ctx.data.session.get(d.id))throw new Error()
        if(!ctx.ui.tabs.focus(d.id))ctx.ui.router.navigate({type:"session",sessionID:d.id})
      }catch{notice("Link an existing chat with /linkvoice or create a local Voice chat first.")}
    }
    async function vocabulary(){
      const stored=await query("words")
      if(!stored?.words){notice(stored?.error||"Turn the mic on first.");return}
      const choices=[{title:"Teach a correction",value:"",description:"Names and short phrases, saved on this PC"}]
      for(const [k,v] of Object.entries(stored.words))choices.push({title:k+" → "+v,value:k,description:"Remove this correction"})
      const key=await dialog.select({title:"Voice words",options:choices})
      if(key===undefined || key===null)return
      let pair
      if(key){
        if(!await dialog.confirm({title:"Remove correction?",message:key+" → "+stored.words[key]}))return
        pair=[key,null]
      }else{
        const before=await dialog.prompt({title:"What did it hear?",placeholder:"Misheard name or phrase"})
        if(!before?.trim())return
        const after=await dialog.prompt({title:"What did you mean?",description:before,placeholder:"Correct spelling"})
        if(!after?.trim())return
        pair=[before.trim(),after.trim()]
      }
      const result=await query("words "+JSON.stringify(pair))
      notice(result?.words?"Voice words updated.":result?.error||"Could not update voice words.")
    }
    async function menu(){
      if(!installed()){await setupHelp();return}
      if(training())return
      const d=await query("detail")
      if(stopped||training())return
      let mode="Voice"
      try{mode=resolve("linked-session").mode===3?"local":"external"}catch{}
      const needsMic="Choose Start microphone first"
      const options=[
        {title:"Ask now",value:"ask",description:d?"Skip the wake phrase":needsMic},
        {title:"Train my voice",value:"train",description:"30 lines with a voice match test"},
        {title:"Practice my voice",value:"voice-practice",description:"6 new lines and 6 fresh checks. Compare before saving."},
        {title:"My training results",value:"results",description:d?.updates!=null?d.updates+" automatic updates on this PC":"Voice match scores and progress"},
        {title:"Voice words",value:"words",description:d?"Teach or forget a name or phrase":needsMic},
        {title:"Test speaking voice",value:"test",description:!d?needsMic:d.sound?"Selected headphones":"Choose Speak replies first"},
        {title:d?"Pause microphone":"Start microphone",value:"toggle",description:d?.status||"Listen for the wake phrase"},
        {title:"Open voice chat",value:"open",description:"Linked to "+mode},
        {title:"Use this chat for voice",value:"link",description:"Keep its current model"},
        {title:"Use local Voice chat",value:"home",description:"Uses the local model in settings"},
      ]
      if(d)options.push(
        {title:"Last voice response",value:"detail",description:"Available briefly on this PC"},
        {title:d.sound?"Silence replies":"Speak replies",value:"sound",description:"Headphones only"},
        {title:"Follow-up time",value:"follow",description:d.follow+" seconds"},
        {title:d.cue?"Silence wake chime":"Enable wake chime",value:"cue",description:""},
        {title:"Speaking voice",value:"voice",description:d.voice},
        {title:"Wake phrase",value:"wake",description:d.phrase}
      )
      if(existsSync(root+"/identity/profile.json"))options.push({title:"Forget my voice",value:"forget",description:"Delete the local profile"})
      if(d?.approval)options.unshift({title:"Pending voice decision",value:"pending",description:"See the live code in the linked chat"})
      const action=await dialog.select({title:"Voice controls · "+(d?"Mic on":"Mic off"),options})
      if(!action||stopped||training())return
      try{
        if(!d&&["ask","words","test"].includes(action))notice("Mic off. Choose F9 → Start microphone first.")
        else if(action==="test"&&!d?.sound)notice("Replies are muted. Choose F9 → Speak replies first.")
        else if(action==="toggle")await toggle(!!d)
        else if(action==="words")await vocabulary()
        else if(action==="results")await dialog.alert({title:"Training results",message:await run(root+"/.venv/bin/python",["-IB",root+"/training_result.py"])})
        else if(action==="open"||action==="pending")await voiceChat()
        else if(action==="link"||action==="home")await link(action==="home")
        else if(action==="train")await train()
        else if(action==="voice-practice")await train(true)
        else if(action==="detail")await dialog.alert({title:"Last voice response",message:d?.detail||"No recent response."})
        else if(action==="forget"){
          if(await dialog.confirm({title:"Forget your voice?",message:"Remove all voice training and stop the mic. Your chats stay saved."})){
            await power(false)
            await run(root+"/.venv/bin/python",["-IB",root+"/forget_voice.py"])
            notice("Voice profile deleted. Mic off.")
          }
        }else if(["voice","wake","follow"].includes(action)){
          const choices=action==="voice"?[["Heart","voice-af_heart"],["Bella","voice-af_bella"],["Michael","voice-am_michael"],["Fenrir","voice-am_fenrir"],["Onyx","voice-am_onyx"]]:action==="wake"?[["Hey Computer","computer"],["Hey Jarvis","jarvis"]]:[["Wake word only","follow0"],["6 seconds","follow6"],["15 seconds","follow15"]]
          const choice=await dialog.select({title:"Voice settings",options:choices.map(([title,value])=>({title,value}))})
          if(choice)set(await query(choice))
        }else{
          const result=await query(action)
          if(!result||result.error)notice(result?.error||"Voice isn’t responding. Check F9 again.")
          else set(result)
        }
      }catch{notice("Voice command could not finish. Try F9 again.")}
    }
    const active=()=>state()?.approval
    const clock=(n:number)=>Math.floor(n/60)+":"+String(n%60).padStart(2,"0")
    const here=(id?:string)=>!!active()&&active().session===id
    const num=()=>String(active()?.code||"").split("").join(" ")
    const task=()=>active()?.deny_only?"Say reject + digits":active()?.kind==="send"?"Send message":"Allow once · "+String(active()?.action||"").replaceAll("_"," ").slice(0,23)
    function Decision(props:{id:()=>string}){
      return <Show when={here(props.id())}>
        <box flexDirection="row" gap={2} paddingLeft={1} paddingRight={1} backgroundColor="#142C2D" height={1}>
          <text fg="#FFDA8B" attributes={1}>{num()}</text>
          <text fg="#D4F5ED">{task()}</text>
          <text fg="#90CFC2">{clock(active()?.seconds||0)} left</text>
          <text fg={green}>F9</text>
        </box>
      </Show>
    }
    ctx.ui.slot({append:"session.composer.top",render:props=><Decision id={()=>props.sessionID}/>})
    const status=()=>training()?"Training":state()?.status || "Mic off"
    function Badge(props:{id?:string}){
      return <text fg={active()?"#FFDA8B":state()?green:mute} onMouseUp={()=>void menu()}>
        {here(props.id)?(active().deny_only?"Reject ":"Voice ")+active().code:active()?"Voice approval":status()} · F9
      </text>
    }
    ctx.ui.slot({append:"home.footer.status",render:()=><Badge/>})
    ctx.ui.slot({append:"prompt.footer.status",render:props=><Show when={props.sessionID}><Badge id={props.sessionID}/></Show>})
    ctx.keymap.layer(()=>({mode:"global",commands:[
      {id:"larpvoice.settings",title:"Voice controls",group:"Voice",palette:true,slash:{name:"voice"},bind:"f9",run:menu},
      {id:"larpvoice.mic",title:"Toggle microphone",group:"Voice",palette:true,slash:{name:"mic"},run:()=>toggle()},
      {id:"larpvoice.train",title:"Train my voice",group:"Voice",palette:true,slash:{name:"trainvoice"},run:()=>train()},
      {id:"larpvoice.open",title:"Open voice chat",group:"Voice",palette:true,slash:{name:"voicechat"},run:voiceChat},
      {id:"larpvoice.link",title:"Link voice to this chat",group:"Voice",palette:true,slash:{name:"linkvoice"},run:()=>link(false)}
    ]}))
  }
})
