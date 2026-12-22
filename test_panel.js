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
const api={post:async(path,body)=>{
  assert.equal(path,"/api/system/qqdesk");
  calls.push(body.op);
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
  console.log("Settings card: verify, register, activate and select feature OK");
})().catch(err=>{console.error(err);process.exitCode=1;});
