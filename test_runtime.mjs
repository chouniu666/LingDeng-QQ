import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {applyRequest,currentRoot,launcher} from "./runtime/account.mjs";
const root=fs.mkdtempSync(path.join(os.tmpdir(),"test-qq-"));
const profile=root+"/home/.config/QQ";
const ctl=root+"/control";
function apply(op,bot="100001",target){
  fs.writeFileSync(ctl+"/request.json",JSON.stringify({op,bot,target,id:"a".repeat(32)}));
  applyRequest(root,ctl);
  return JSON.parse(fs.readFileSync(ctl+"/result.json")).ok;
}
try {
  for (const p of [profile,ctl,root+"/bot",root+"/other"]) fs.mkdirSync(p,{recursive:true});
  fs.writeFileSync(root+"/bot/account-binding.json",JSON.stringify({uin:"100001"}));
  fs.writeFileSync(profile+"/fixture","ok");
  assert(!apply("clear","100002"));
  assert(!apply("restart"));
  assert(fs.existsSync(profile+"/fixture"));
  const conf=path.join(root,"bot/config");
  fs.mkdirSync(conf);
  for(const f of ["webui","webui-sessions","runtime","consent"])fs.writeFileSync(path.join(conf,f+".json"),"{}");
  fs.writeFileSync(path.join(conf,"onebot_100001.json"),JSON.stringify({networks:{wsClients:[
    {name:"qqdesk",enabled:true,url:"ws://172.23.0.3:16302/onebot"},
    {name:"hermes",enabled:true,url:"ws://172.23.0.1:16301/onebot"}]}}));
  assert(!apply("switch","100001","../other"));
  assert(!apply("switch","100001","100001"));
  assert(apply("switch","100001","300003"));
  const other=currentRoot(root,ctl);
  assert.equal(other,path.join(root,"profiles/300003"));
  assert(fs.existsSync(path.join(other,"bot/config/onebot_300003.json")));
  assert(!fs.existsSync(path.join(other,"bot/config/webui-sessions.json")));
  assert(!fs.existsSync(path.join(other,"home/.config/QQ")));
  assert(!apply("logout","100001"));
  assert(apply("clear","300003"));
  assert(fs.existsSync(profile+"/fixture"));
  assert(apply("switch","300003","100001"));
  assert.equal(currentRoot(root,ctl),root);
  const fragment=' pkill -TERM -x qq; pgrep -x qq; Xvfb :99 -screen';
  const script='BOT=/data/bot homeRoot:"/data"'+fragment;
  assert(launcher(script,"/data/profiles/300003").startsWith('BOT=/data/profiles/300003/bot homeRoot:"/data/profiles/300003"'));
  const second=launcher(script,"/second");
  for(const part of ["pkill -TERM -u 1001 -x qq","Xvfb :98 -auth","pgrep -u 1001 -x qq","BOT=/second/bot"])assert(second.includes(part));
  assert.throws(()=>launcher(script,"/data/../tmp"));
  assert(apply("logout"));
  assert(!fs.existsSync(profile));
  const dir=fs.readdirSync(root+"/signed-out")[0];
  assert.equal(fs.readFileSync(root+"/signed-out/"+dir+"/fixture","utf8"),"ok");
  fs.mkdirSync(profile);
  fs.writeFileSync(root+"/other/fixture","keep");
  if(process.platform!=="win32"){
    fs.symlinkSync(root+"/other",profile+"/link","dir");
  }
  assert(apply("clear"));
  assert(!fs.existsSync(root+"/signed-out")&&!fs.existsSync(profile));
  assert(fs.existsSync(root+"/other/fixture"));
  assert(fs.existsSync(root+"/bot/account-binding.json"));
  if(process.platform!=="win32"){
    fs.symlinkSync(root+"/other",profile,"dir");
    assert(!apply("clear"));
    assert(fs.existsSync(root+"/other/fixture"));
  }
  console.log("Profile isolation, account checks, logout and clear OK");
} finally {fs.rmSync(root,{recursive:true,force:true});}
