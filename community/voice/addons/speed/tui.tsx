import {Plugin} from "@opencode/plugin/tui"
import {createSignal,onCleanup} from "solid-js"

function characters(m:any){
  let n=0
  for(const p of m.content||[]){
    if(p.type==="reasoning" || p.type==="text")n+=p.text?.length||0
    if(p.type==="tool" && p.state?.input)n+=JSON.stringify(p.state.input).length
  }
  return n
}
function rate(rows:any[],now:number){
  const latest=rows.filter(m=>m.type==="assistant" && m.time?.created).sort((a,b)=>b.time.created-a.time.created).slice(0,12)
  let last="",ratio=0,total=0
  for(const m of latest){
    const t=m.time, end=t.streamed || (t.completed && m.finish!=="tool-calls"?t.completed:0)
    const count=Number(m.tokens?.output||0)+Number(m.tokens?.reasoning||0)
    if(!end || !t.firstToken || end-t.firstToken<80 || count<3 || m.error)continue
    if(!last)last=(count*1000/(end-t.firstToken)).toFixed(1)
    if(m.model?.id===latest[0].model?.id){
      const chars=characters(m)
      if(chars>=count && chars<=8*count){ratio+=chars;total+=count}
    }
  }
  const head=latest[0]
  if(head && !head.time.completed && !head.time.streamed && head.time.firstToken){
    const seconds=(now-head.time.firstToken)/1000
    const chars=characters(head)
    if(seconds>.28 && chars>=12){
      const est=chars/(total?ratio/total:3.5)
      return {value:"≈"+(Math.max(est,0)/seconds).toFixed(1),label:"Live"}
    }
  }
  return {value:last||"—",label:"Last"}
}
export default Plugin.define({
  id:"larpcode-rate",
  setup(ctx){
    function Speed(props:{id:()=>string}){
      const [speed,setSpeed]=createSignal({value:"—",label:"Last"})
      function tick(){
        try{
          const rows=ctx.data.session.message.list(props.id())
          const result=rate(rows.slice(-65),Date.now())
          if(result.label!==speed().label || result.value!==speed().value)setSpeed(result)
        }catch{}
      }
      tick()
      const timer=setInterval(tick,300)
      onCleanup(()=>clearInterval(timer))
      return <box flexDirection="row" gap={1} height={1}>
        <text fg="#71D9BD" attributes={1}>{speed().value} tok/s</text>
        <text fg="#94A2B6">{speed().label}</text>
      </box>
    }
    ctx.ui.slot({prepend:"sidebar.content",render:props=><Speed id={()=>props.sessionID}/>})
  }
})
