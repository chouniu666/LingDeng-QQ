const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const values=[];
let cursor=0,effect,component;
const N={
  createElement:(tag,props,...children)=>({tag,props:props||{},children}),
  useEffect:cb=>{effect=cb;},
  useState:init=>{
    const i=cursor++;
    if(i>=values.length)values.push(init);
    return [values[i],value=>values[i]=value];
  }
};
const context=vm.createContext({N,y:"section",confirm:()=>true});
vm.runInContext(fs.readFileSync("panel/card.js","utf8"),context);
const calls=[];
const record={success:true,life:{auto:true,news:false,initiative:false,primary:true,days:7},online:true,bot:"100001",owner:"100002",groups:[],flags:["娱乐","问答"],delegate:["禁言"]};
record.companion={provider:"demo",base_url:"https://example.org/v1",model:"gpt-existing",thinking:"medium",memory_days:7,soul:"".padEnd(100,"Dream-fairy soul. "),soul_revisions:[]};
let failSave=true;
const api={post:async(path,body)=>{
  assert.equal(path,"/api/system/qqdesk");
  calls.push(body.op);
  if(body.op==="companion-models"){
    assert.equal(body.base_url,"https://test.example/v1");
    assert.equal(body.key,"example-key");
    return {success:true,models:["gpt-new","gpt-image","deepseek-v4-flash","tripo-3d"],choices:{model:["gpt-new","deepseek-v4-flash"],image_model:["gpt-image"],audio_model:[],tts_model:[]}};
  }
  if(body.op==="companion-save"){
    if(failSave)return {success:false,message:"未通过校验"};
    const {key,owner,bot,op,...saved}=body;
    record.companion={...record.companion,...saved};
  }
  if(body.op==="soul-save"){
    record.companion.soul=body.soul;
    record.companion.soul_revisions=[{id:1,source:"console",created:Math.floor(Date.now()/1000),preview:body.soul.slice(0,50)}];
  }
  if(body.op==="soul-reset")record.companion.soul="".padEnd(100,"Default dream-fairy soul. ");
  if(body.op==="soul-restore")record.companion.soul="".padEnd(100,"Restored dream-fairy soul. ");
  const r={...record};
  if(body.op==="check") r.checked={name:"示例群",id:"100003",role:"管理员",count:3};
  if(body.op==="register"){
    assert.equal(body.name,"示例群");
    record.groups.push({name:body.name,id:body.g,active:false,flags:[],grants:[]});
  }
  if(body.op==="接管")record.groups[0].active=true;
  if(body.op==="开关"){
    assert.equal(body.g,"100003");assert.equal(body.feature,"问答");assert.equal(body.value,"开");
  }
  if(body.op==="daily") assert.equal(body.value,"开");
  if(body.op==="moderation") assert.equal(body.scope,"all");
  return r;
}};
function render(){cursor=0;component=context.LocalQQDesk({api});}
function find(node,pred){
  if(typeof node!=="object"||node===null) return;
  if(node.tag&&pred(node))return node;
  for(const kid of node.children||[]){const result=find(kid,pred);if(result)return result;}
}
function select(label){return find(component,n=>n.props["aria-label"]===label||n.children[0]===label);}
async function click(label){
  const button=select(label);
  assert(button&&!button.props.disabled,label);
  await button.props.onClick();
  await new Promise(resolve=>setImmediate(resolve));
  render();
}
(async()=>{
  render();effect();await new Promise(resolve=>setImmediate(resolve));render();
  assert(!select("接管此群"));
  select("输入完整群号").props.onChange({target:{value:"100003"}});
  render();await click("核验权限");await click("确认登记");
  assert(!select("问答"));
  await click("接管此群");await click("问答");
  assert.deepEqual(calls,["list","check","register","接管","开关"]);
  await click("零点发到本群");
  await select("广告检查范围").props.onChange({target:{value:"all"}});
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(calls.slice(-2),["daily","moderation"]);
  await click("主动私聊管理 QQ");
  assert.equal(calls.at(-1),"life");
  function fill(label,value){field(label).props.onChange({target:{value}});render();}
  function field(label){return find(component,n=>n.props["aria-label"]===label);}
  fill("API 地址","https://test.example/v1");
  fill("API 密钥","example-key");
  fill("对话模型","gpt-manual");
  await click("获取模型列表");
  assert.equal(field("对话模型").props.value,"gpt-manual");
  assert(field("对话模型列表") && field("图像生成与编辑列表"));
  assert(!field("语音识别列表")&&!field("语音合成列表"));
  fill("对话模型列表","deepseek-v4-flash");
  fill("图像生成与编辑列表","gpt-image");
  const save=async()=>{await find(component,n=>n.tag==="form"&&n.props.autoComplete==="off").props.onSubmit({preventDefault(){}});render();};
  await save();
  assert.equal(field("API 密钥").props.value,"example-key");
  assert.equal(field("对话模型").props.value,"deepseek-v4-flash");
  failSave=false;await save();
  assert.equal(field("API 密钥").props.value,"");
  await component.props.actions.props.onClick();
  await new Promise(resolve=>setTimeout(resolve,10));render();
  assert.equal(field("对话模型").props.value,"deepseek-v4-flash");
  assert.equal(field("图像生成与编辑").props.value,"gpt-image");
  const soulField=field("SOUL 人格");
  assert(soulField && soulField.props.value.includes("Dream-fairy soul."));
  soulField.props.onChange({target:{value:"梦幻精灵的灵魂人格：".padEnd(100,"灵")}});
  render();
  assert(field("SOUL 人格").props.value.startsWith("梦幻精灵的灵魂人格："));
  assert.equal(select("保存人格").props.disabled,false);
  await click("保存人格");
  assert(field("SOUL 人格").props.value.startsWith("梦幻精灵的灵魂人格："));
  assert.equal(calls.at(-1),"soul-save");
  await click("恢复默认人格");
  assert.equal(calls.at(-1),"soul-reset");
  console.log("Settings card: model settings, editable SOUL, version-safe reset, group actions OK");
})().catch(err=>{console.error(err);process.exitCode=1;});
