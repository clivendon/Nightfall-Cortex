"""Run the TypeScript routing hooks in memory with a simulated host and guard."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Optional Node.js test')
class Plugin(unittest.TestCase):
    def test_transport(self):
        command = ['node', '--input-type=module']
        if subprocess.run(command + ['-e', 'import {stripTypeScriptTypes} from "node:module"'],
                          capture_output=True).returncode:
            self.skipTest('Node.js 22.13 or newer required')
        js = """
import {stripTypeScriptTypes} from "node:module"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
const config=JSON.parse(readFileSync("settings.example.json","utf8"))
const src=readFileSync("server.ts","utf8").replace(/^import .*$/gm,"")
    .replace("export default Plugin.define", "return Plugin.define")
    .replace("function call(input:object)", "function unused(input:object)")
    .replace("function badge(", "function unusedBadge(")
const code=stripTypeScriptTypes("function plugin(){"+src+"\\n}")
const hooks={}
let clock=0, decision="coder",required=false,calls=0
const plugin=Function("Plugin","homedir","readFileSync","call","badge","Date",code+"; return plugin()")(
  {define:x=>x},()=>"",()=>JSON.stringify(config),async data=>{
    ++calls
    if(data.text==="continue")assert.equal(data.previous,"code")
    return {route:decision,required,intent:decision==="side"?"monitor":"code"}
  },()=>{},{now:()=>clock}
)
await plugin.setup({session:{hook:(k,f)=>{hooks[k]=f}}})
const e={sessionID:"sample",kind:"primary",model:{providerID:config.provider,id:config.side.model}}
const prompt=async text=>{await hooks.prompt({...e,prompt:{text}});await hooks["experimental.model.resolve"](e)}
const checkBody=async (target,stale)=>{
  const endpoint="http://127.0.0.1:"+target.port+"/v1/chat/completions"
  const send=body=>new Request(endpoint,{method:"POST",headers:{"content-type":"application/json"},body})
  const original={model:target.model,stream:true,messages:[{role:"user",content:"test"}]}
  for(const model of [target.model,stale.model]){
    const request=e.request=send(JSON.stringify({...original,model}))
    await hooks["http.request"](e)
    assert.equal(e.request.url,endpoint)
    if(model===target.model)assert.equal(e.request,request)
    assert.deepEqual(await e.request.json(),original)
  }
  for(const url of ["https://remote.invalid/v1/chat/completions",endpoint+"?redirect=1",endpoint+"/other"]){
    e.request=new Request(url,{method:"POST",body:JSON.stringify(original)})
    await assert.rejects(()=>hooks["http.request"](e),/Unexpected local Ollama endpoint/)
  }
  for(const raw of ['{"model":"unexpected"}','{}','null','{"model":123}','[','private input']){
    e.request=send(raw)
    await assert.rejects(()=>hooks["http.request"](e),{message:"Unexpected model"})
  }
}
await prompt("review")
assert.equal(e.model.id,config.coder.model)
await checkBody(config.coder,config.side)
hooks["model.request"](e)
assert.equal(e.baseURL,"http://127.0.0.1:"+config.coder.port+"/v1")
e.request=new Request(e.baseURL+"/chat/completions",{method:"POST",body:JSON.stringify({model:e.model.id})})
clock=1900
decision="busy"
await hooks["http.request"](e)
assert.equal(new URL(e.request.url).port,String(config.side.port))
assert.equal((await e.request.json()).model,config.side.model)
decision="side"
await prompt("monitor")
assert.equal(e.model.id,config.side.model)
await checkBody(config.side,config.coder)
e.kind="secondary"
await checkBody(config.side,config.coder)
e.kind="primary"
decision="coder"
await prompt("continue")
assert.equal(e.model.id,config.coder.model)
decision="blocked"
await assert.rejects(()=>prompt("anything"))
decision="coder"
required=true
await prompt("coding GPU")
decision="busy"
clock+=2000
await assert.rejects(()=>hooks["experimental.model.resolve"](e),/requested coding GPU/)
decision="unverified"
await assert.rejects(()=>prompt("coding GPU"),/requested coding GPU/)
required=false
decision="side"
await prompt("assistant GPU")
decision="blocked"
clock+=2000
await assert.rejects(()=>hooks["experimental.model.resolve"](e),/Cannot verify local Ollama/)
decision="incompatible"
await assert.rejects(()=>prompt("both GPUs"),/Choose one GPU/)
const other={...e,model:{providerID:"different",id:"other"}}
const count=calls
await hooks.prompt({...other,prompt:{text:"review my project"}})
await hooks["experimental.model.resolve"](other)
assert.equal(other.model.id,"other")
assert.equal(calls,count)
await assert.rejects(()=>hooks["experimental.model.resolve"]({...e,model:{providerID:config.provider,id:"unknown"}}),/Unknown Auto/)
"""
        subprocess.run(command, input=js, text=True, cwd=Path(__file__).parent, check=True, timeout=10)
