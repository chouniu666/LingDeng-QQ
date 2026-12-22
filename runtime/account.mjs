import fs from "node:fs";
import path from "node:path";
import {randomUUID} from "node:crypto";
import {spawn,execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";

// The entry point runs once per container boot, before QQ or the display starts.
// Directories and executable are fixed. No Docker control socket is needed.
function directory(root, relative) {
  let dir = root;
  for (const part of relative.split("/")) {
    dir = path.join(dir,part);
    let stat = fs.lstatSync(dir,{throwIfNoEntry:false});
    if (!stat) return false;
    if (!stat.isDirectory()) throw Error("Unexpected profile layout");
  }
  return true;
}

const valid = n=>typeof n==="string" && /^[1-9][0-9]{4,10}$/.test(n);
const read = file=>JSON.parse(fs.readFileSync(file,"utf8"));
function save(file,obj) {
  const tmp=file+"."+randomUUID();
  fs.writeFileSync(tmp,JSON.stringify(obj)+"\n",{flag:"wx",mode:0o600});
  if (file.startsWith("/control2/")) fs.chmodSync(tmp,0o644);
  fs.renameSync(tmp,file);
}

function bound(root) {
  if (!directory(root,"bot")) throw Error("Missing account");
  const n=read(path.join(root,"bot/account-binding.json")).uin;
  if (!valid(n)) throw Error("Invalid binding");
  return n;
}

function registry(base,ctl) {
  const seed=bound(base);
  const file=path.join(ctl,"registry.json");
  const state=fs.existsSync(file)?read(file):{bots:[seed],active:seed};
  if (!Array.isArray(state.bots)||!state.bots.every(valid)||state.bots.length>32||
      state.bots[0]!==seed||!state.bots.includes(state.active)||
      new Set(state.bots).size!==state.bots.length) throw Error("Invalid account list");
  return state;
}

export function currentRoot(base,ctl) {
  const {bots,active}=registry(base,ctl);
  if (active===bots[0]) return base;
  const dest=path.join(base,"profiles",active);
  if (!directory(base,"profiles/"+active)||bound(dest)!==active) throw Error("Account mismatch");
  return dest;
}

function choose(base,ctl,target) {
  const state=registry(base,ctl);
  if (!valid(target)||target===state.active) throw Error("Invalid target");
  if (!state.bots.includes(target)) {
    if (state.bots.length>=32) throw Error("Too many accounts");
    if (!directory(base,"profiles")) fs.mkdirSync(path.join(base,"profiles"),{mode:0o700});
    if (directory(base,"profiles/"+target)) throw Error("Unregistered profile");
    const tmp=fs.mkdtempSync(path.join(base,"profiles",".new-"));
    const config=path.join(tmp,"bot/config");
    const template=path.join(base,"bot/config");
    try {
      fs.mkdirSync(config,{mode:0o700,recursive:true});
      fs.mkdirSync(path.join(tmp,"home"),{mode:0o700});
      // No QQ files, browser sessions, history, group grants or other account databases.
      for (const file of ["runtime.json","webui.json","consent.json"]) {
        fs.copyFileSync(path.join(template,file),path.join(config,file),fs.constants.COPYFILE_EXCL);
      }
      save(path.join(config,"neronet-actions.json"),{profiles:["group-admin"],extraActions:["get_group_share_link","get_group_msg_history","get_stranger_info","get_image","get_record","fetch_ptt_text","qqdesk_recall_ad"]});
      save(path.join(tmp,"bot/account-binding.json"),{uin:target,enrolledPid:null});
      const link=read(path.join(template,"onebot_"+state.bots[0]+".json"));
      const nets=link.networks;
      if (nets.wsClients.map(c=>c.name).sort().join(",")!=="hermes,qqdesk"||
          [nets.httpServers,nets.httpClients,nets.wsServers].some(arr=>arr?.length)) throw Error();
      for (const c of nets.wsClients) {
        const allowed=c.name==="hermes"?"ws://172.23.0.1:16301/onebot":"ws://172.23.0.3:16302/onebot";
        if (!c.enabled||c.url!==allowed) throw Error("Check transport");
      }
      save(path.join(config,"onebot_"+target+".json"),link);
      fs.renameSync(tmp,path.join(base,"profiles",target));
    } catch (error) {
      fs.rmSync(tmp,{recursive:true,force:true});
      throw error;
    }
    state.bots.push(target);
  }
  const root=target===state.bots[0]?base:path.join(base,"profiles",target);
  if ((root!==base&&!directory(base,"profiles/"+target))||bound(root)!==target||
      !directory(root,"bot/config")||!directory(root,"home")||
      !fs.existsSync(path.join(root,"bot/config/onebot_"+target+".json"))) throw Error("Invalid profile");
  save(path.join(ctl,"registry.json"),{...state,active:target});
}

// Keep the stock boot sequence and fixed UID, giving each profile its own home root.
export function launcher(script,root) {
  if (root!=="/second"&&!/^\/data(?:\/profiles\/[1-9][0-9]{4,10})?$/.test(root)||
      !script.includes("BOT=/data/bot")||!script.includes('homeRoot:"/data"')) throw Error("Review entrypoint");
  const second=root==="/second";
  const uid=second?"1001":"1000";
  if (!script.includes("pkill -TERM -x qq")||!script.includes("pgrep -x qq")||
      !script.includes("Xvfb :99 -screen")) throw Error("Review process and display isolation");
  let cmd=script.replaceAll("/data",root)
    .replace("pkill -TERM -x qq","pkill -TERM -u "+uid+" -x qq")
    .replaceAll("pgrep -x qq","pgrep -u "+uid+" -x qq")
    .replace("Xvfb :99 -screen",'Xvfb :99 -auth "$XAUTHORITY" -screen');
  if (second) cmd=cmd.replaceAll(":99",":98").replaceAll("X99","X98").replaceAll("5099","5101");
  return cmd;
}

export function applyRequest(base, ctl, second=false) {
  const next = path.join(ctl,"request.json");
  const busy = path.join(ctl,"working.json");
  const last = path.join(ctl,"result.json");
  if (!fs.existsSync(next) && !fs.existsSync(busy)) return;
  let result = {ok:false};
  if (fs.existsSync(busy)) {
    // A crash during a change must never replay a deletion.
    fs.unlinkSync(busy);
  } else {
    fs.renameSync(next,busy);
    try {
      const data=currentRoot(base,ctl);
      const {bot,op,id,target} = JSON.parse(fs.readFileSync(busy,"utf8"));
      const binding = JSON.parse(fs.readFileSync(path.join(data,"bot/account-binding.json"),"utf8"));
      if (!/^[1-9]\d{4,10}$/.test(bot) || bot!==binding.uin ||
          !(second?["start","stop","logout","clear"]:["logout","clear","switch"]).includes(op) || !/^[a-f0-9]{32}$/.test(id)) throw Error();
      result = {ok:false,id,op};
      const current = path.join(data,"home/.config/QQ");
      const archive = path.join(data,"signed-out");
      const active = directory(data,"home/.config/QQ");
      const saved = directory(data,"signed-out");
      if (op==="start"||op==="stop") {
        // The outer worker only starts a client after an authenticated start request.
      } else if (op==="switch") {
        choose(base,ctl,target);
      } else if (op==="logout") {
        if (active) {
          if (!saved) fs.mkdirSync(archive,{mode:0o700});
          fs.renameSync(current,path.join(archive,randomUUID()));
        }
      } else {
        if (active) fs.rmSync(current,{recursive:true});
        if (saved) fs.rmSync(archive,{recursive:true});
      }
      result.ok=true;
    } catch {
      console.error("Local QQ profile operation failed");
    }
    fs.unlinkSync(busy);
  }
  save(last,result);
  return result;
}

// Each launcher sees only its own Linux user. Never stop the other client's QQ or display.
function leftovers() {
  const uid=process.getuid();
  return fs.readdirSync("/proc").filter(n=>{
    if(!/^[1-9][0-9]*$/.test(n)) return false;
    try {
      return fs.statSync("/proc/"+n).uid===uid &&
        /^(qq|Xvfb)$/.test(fs.readFileSync("/proc/"+n+"/comm","utf8").trim());
    } catch { return false; }
  });
}

async function run(second) {
  process.umask(0o077);
  const base=second?"/second":"/data", ctl=second?"/control2":"/control";
  if (process.getuid()!==(second?1001:1000)) throw Error("Wrong slot user");
  if (leftovers().length) throw Error("Earlier client did not stop");
  const request=applyRequest(base,ctl,second);
  if (second && (!request?.ok||request.op!=="start")) return;
  const root=currentRoot(base,ctl);
  const script=launcher(fs.readFileSync("/usr/local/bin/neronet-entrypoint","utf8"),root);
  const display=second?":98":":99", home=root+"/home";
  fs.mkdirSync(home,{recursive:true,mode:0o700});
  const auth=home+"/.Xauthority";
  fs.writeFileSync(auth,"",{mode:0o600});
  execFileSync("/usr/bin/xauth",["-f",auth,"-q"],{
    input:"add "+display+" . "+execFileSync("/usr/bin/mcookie",{encoding:"utf8"}).trim()+"\n"
  });
  const env={...process.env,HOME:home,DISPLAY:display,XAUTHORITY:auth,
    USER:second?"qqsecond":"neronet",LOGNAME:second?"qqsecond":"neronet"};
  const app=spawn("/bin/bash",["-c",script],{stdio:"inherit",env,detached:true});
  if (second) save(ctl+"/running",{pid:process.pid});
  let closing=false,timeout;
  function stop() {
    if (closing) return;
    closing=true;
    app.kill("SIGTERM");
    timeout=setTimeout(()=>{app.kill("SIGKILL");},70000);
  }
  process.on("SIGTERM",stop);
  process.on("SIGINT",stop);
  const tick=setInterval(()=>{
    const req=fs.statSync(ctl+"/request.json",{throwIfNoEntry:false});
    if (req && Date.now()-req.mtimeMs>=4000) stop();
  },1000);
  const code=await new Promise(resolve=>app.once("exit",resolve));
  clearInterval(tick);
  clearTimeout(timeout);
  try {process.kill(-app.pid,"SIGTERM");} catch {}
  for (let i=0;i<40 && leftovers().length;i++) await new Promise(r=>setTimeout(r,200));
  if (leftovers().length) throw Error("Client still shutting down");
  if (second && closing) applyRequest(base,ctl,true);
  if (!closing && code!==0) process.exitCode=1;
}

if (process.argv[1]===fileURLToPath(import.meta.url)) {
  await run(process.argv[2]==="second");
}
