const assert=require("node:assert/strict"),vm=require("node:vm"),fs=require("node:fs");
let pos,tree,values=[],record={bot:"100001",bots:["100001","300003"],online:false},sent=[];
const l={
  useEffect:()=>{},
  createElement:(tag,props,...children)=>({tag,props:props||{},children}),
  useState:init=>{
    const i=pos++;
    if(i>=values.length)values.push(init);
    return [values[i],v=>values[i]=v];
  }
};
const location=new URL("http://localhost:5099/");
const c=vm.createContext({l,location,URL,_t:"card",en:"native-qr",xt:()=>({data:record,reload:()=>{}})});
vm.runInContext(fs.readFileSync("panel/accounts.js","utf8"),c);
const api={post:async(path,body)=>{sent.push({path,body});return {success:true,id:"1"};}};
function render(){
  pos=0;tree=c.LocalAccounts({api,ready:!record.online,online:record.online});
}
function find(label,node=tree) {
  if(!node||!node.tag)return;
  if(node.tag===label||node.children[0]===label)return node;
  for(const child of node.children){const hit=find(label,child??null);if(hit)return hit;}
}
async function click(label) {
  const button=find(label);assert(button&&!button.props.disabled,label);
  await button.props.onClick();render();
}
(async()=>{
  render();
  assert(find("native-qr"));
  assert.equal(find("native-qr").props.autoOpen,false);
  location.search="?qq=login";values=[];render();
  assert.equal(find("native-qr").props.autoOpen,true);
  assert(find("切换到 300003"));
  await click("清除登录记录");
  assert(!find("native-qr"));
  assert(find("永久清除本机资料").props.disabled);
  find("input").props.onChange({target:{value:"100002"}});render();
  assert(find("永久清除本机资料").props.disabled);
  find("input").props.onChange({target:{value:record.bot}});render();
  await click("永久清除本机资料");
  assert.equal(sent[0].path,"/api/system/qqsession/"+record.bot);
  assert.equal(sent[0].body.confirm,record.bot);
  record.last={id:"1",ok:true};record.online=true;render();
  assert(!find("native-qr"));
  assert.equal(find("card").props.actions.props.href,"/settings?tab=actions");
  await click("退出 QQ");await click("确认退出");
  assert.equal(sent[1].body.op,"logout");
  await click("切换到 300003");await click("确认切换");
  assert.equal(sent[2].body.target,"300003");
  await click("使用其他 QQ");
  find("input").props.onChange({target:{value:record.bot}});render();
  assert(find("确认切换").props.disabled);
  find("input").props.onChange({target:{value:"400004"}});render();
  await click("确认切换");assert.equal(sent[3].body.target,"400004");
  record.secondary={bot:"500005",running:false};
  render();await click("启动副号");await click("确认启动");
  assert.equal(sent[4].body.secondary,"500005");
  assert.equal(sent[4].body.op,"start");
  record.secondary.running=true;render();await click("停止副号");await click("确认停止");
  assert.equal(sent[5].body.op,"stop");
  location.port="5101";record={bot:"500005",online:false};values=[];render();
  assert(!find("使用其他 QQ"));assert(find("停止副号"));assert(find("native-qr"));
  vm.runInContext(fs.readFileSync("panel/actions.js","utf8"),c);
  for(const a of ["_get_group_notice","_send_group_notice","_del_group_notice"])assert.equal(c.localSelectableAction(a),false);
  for(const a of ["set_group_todo","set_group_leave","get_group_share_link"])assert(c.localSelectableAction(a));
  console.log("Dashboard QR, switching and confirmations OK");
})().catch(err=>{console.error(err);process.exitCode=1;});
