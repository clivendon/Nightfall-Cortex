import {Plugin} from "@opencode/plugin/tui"
import {createSignal,onCleanup,Show} from "solid-js"
import {readFileSync} from "node:fs"
import {createHash} from "node:crypto"
export default Plugin.define({
 id:"larpcode-auto",
 setup(ctx){
   function Route(props:{id:()=>string}){
     const [label,set]=createSignal("")
     const update=()=>{
       try{
         const key=createHash("sha256").update(props.id()).digest("hex").slice(0,16)
         const {route,at}=JSON.parse(readFileSync(process.env.XDG_RUNTIME_DIR+"/larp-auto-"+key,"utf8"))
         set(Date.now()-at<300000?route:"")
       }catch{set("")}
     }
     update()
     const timer=setInterval(update,950)
     onCleanup(()=>clearInterval(timer))
     return <Show when={label()}><text fg="#71D9BD">{label()}</text></Show>
   }
   ctx.ui.slot({append:"prompt.footer.status",render:props=><Show when={props.sessionID}><Route id={()=>props.sessionID}/></Show>})
 }
})
