// Local-only routing for one explicitly configured Ollama provider.
import {Plugin} from "@opencode/plugin"
import {spawn} from "node:child_process"
import {homedir} from "node:os"
import {existsSync,readFileSync,renameSync,writeFileSync} from "node:fs"
import {createHash,randomUUID} from "node:crypto"

const root=homedir()+"/.local/share/larpcode-voice/auto"
const venv=root+"/../.venv/bin/python"
type Choice={route:string,intent?:string,required?:boolean}
type Job={at:number,previous?:string,input?:{text:string,files:boolean},choice?:Promise<Choice>,checked?:number}
const blocked:Choice={route:"blocked"}
function call(input:object):Promise<Choice>{
  return new Promise(resolve=>{
    let out=""
    const p=spawn(existsSync(venv)?venv:"python3",["-IB",root+"/dispatch.py"],{
      cwd:root,stdio:["pipe","pipe","ignore"],timeout:11000,
    })
    p.on("error",()=>resolve(blocked))
    p.stdout.setEncoding("utf8")
    p.stdout.on("data",s=>{out+=s})
    p.on("close",()=>{try{resolve(JSON.parse(out))}catch{resolve(blocked)}})
    p.stdin.on("error",()=>resolve(blocked))
    p.stdin.end(JSON.stringify(input))
  })
}
function badge(sid:string,route:string){
  if(!process.env.XDG_RUNTIME_DIR)return
  try{
    const f=process.env.XDG_RUNTIME_DIR+"/larp-auto-"+createHash("sha256").update(sid).digest("hex").slice(0,16)
    const tmp=f+"."+randomUUID()
    writeFileSync(tmp,JSON.stringify({route,at:Date.now()}),{mode:0o600})
    renameSync(tmp,f)
  }catch{}
}
export default Plugin.define({
  id:"larpcode-auto",
  async setup(ctx){
    const config=JSON.parse(readFileSync(root+"/settings.json","utf8"))
    const {provider,side,coder}=config
    if(provider!=="local-auto")throw Error("Auto requires the dedicated local-auto provider")
    const jobs=new Map<string,Job>()
    const targets=[side,coder]
    const matches=(e:any)=>{
      if(e.model.providerID!==provider)return false
      if(!targets.some(t=>t.model===e.model.id))throw Error("Unknown Auto model. Check the configured local tags.")
      return true
    }
    const url=(service:any)=>"http://127.0.0.1:"+service.port+"/v1"
    await ctx.session.hook("prompt",e=>{
      const now=Date.now()
      for(const [id,j] of jobs)if(now-j.at>30*60000)jobs.delete(id)
      const previous=jobs.get(e.sessionID)?.previous
      const files=!!(e.prompt.files?.length||e.prompt.agents?.length||e.prompt.skills?.length)
      // Prompt events have no provider ID. Defer all GPU and model queries until
      // a matching primary request, then drop this bounded in-memory excerpt.
      jobs.set(e.sessionID,{at:now,previous,input:{text:e.prompt.text.slice(0,24000),files}})
    })
    async function select(sid:string){
      let j=jobs.get(sid)
      if(!j){
        j={at:Date.now(),choice:call({config})}
        jobs.set(sid,j)
      }
      if(!j.choice){
        j.choice=call({config,...j.input,previous:j.previous}).catch(()=>blocked)
        delete j.input
      }
      let d=await j.choice
      // Both endpoints can restart during a long tool call. Recheck the selected
      // endpoint, preserving the user's first instruction and any game fallback.
      j.checked??=Date.now()
      if(["coder","side","busy","unverified"].includes(d.route) && Date.now()-j.checked>1500){
        const prior=d
        j.choice=call({config,guard:prior.route==="coder"}).then(check=>({
          ...prior,route:check.route==="side"&&prior.route!=="coder"?prior.route:check.route
        }))
        d=await j.choice
        j.checked=Date.now()
      }
      if(jobs.get(sid)!==j)throw Error("Auto request changed. Check the latest message.")
      if(d.route==="incompatible"){
        badge(sid,"Check GPU request")
        throw Error("Choose one GPU. Auto's coding route only accepts plain text.")
      }
      if(d.required && (d.route==="busy"||d.route==="unverified")){
        badge(sid,d.route==="busy"?"Coder busy · paused":"Check coding GPU")
        throw Error("The requested coding GPU is busy or unverified. Retry later or ask to use the assistant GPU.")
      }
      if(!["coder","side","busy","unverified"].includes(d.route)){
        badge(sid,"Check local servers")
        throw Error("Cannot verify local Ollama. Check the Auto settings and both server environments.")
      }
      if(d.intent!=="monitor")j.previous=d.intent
      return d.route
    }
    await ctx.session.hook("experimental.model.resolve",async e=>{
      if(!matches(e)){
        if(e.kind==="primary")jobs.delete(e.sessionID)
        return
      }
      const big=e.kind==="primary" && await select(e.sessionID)==="coder"
      e.model={...e.model,id:big?coder.model:side.model}
    })
    await ctx.session.hook("model.request",e=>{
      if(matches(e))e.baseURL=url(e.model.id===coder.model?coder:side)
    })
    await ctx.session.hook("http.request",async e=>{
      if(!matches(e))return
      const dest=new URL(e.request.url)
      if(e.request.method!=="POST"||dest.search||dest.hash||!targets.some(t=>url(t)===dest.origin+"/v1")||dest.pathname!=="/v1/chat/completions"){
        throw Error("Unexpected local Ollama endpoint")
      }
      const primary=e.kind==="primary"
      const route=primary?await select(e.sessionID):(await call({config})).route
      if(!primary && route!=="side")throw Error("Cannot verify local assistant")
      const target=route==="coder"?coder:side
      // A cached payload can disagree with both the model event and the URL.
      const body=await e.request.clone().json().catch(()=>null)
      if(typeof body?.model!=="string"||!targets.some(t=>t.model===body.model))throw Error("Unexpected model")
      if(dest.port!==String(target.port)||body.model!==target.model){
        body.model=target.model
        dest.port=String(target.port)
        const headers=new Headers(e.request.headers)
        headers.delete("host")
        headers.delete("content-length")
        e.request=new Request(dest,{method:e.request.method,body:JSON.stringify(body),headers,signal:e.request.signal})
      }
      if(primary)badge(e.sessionID,route==="coder"?"Local coder":route==="busy"?"Assistant · coder busy":
        route==="unverified"?"Assistant · check coder":"Local assistant")
    })
    await ctx.session.hook("experimental.idle",e=>{
      const j=jobs.get(e.sessionID)
      if(j && !e.background.length)jobs.set(e.sessionID,{at:Date.now(),previous:j.previous,choice:Promise.resolve(blocked)})
    })
  }
})
