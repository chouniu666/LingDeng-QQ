import fs from "node:fs";
import path from "node:path";
import {createHash,randomUUID} from "node:crypto";

// Only downgrade an otherwise usable group push. Keep a separate rate-limit
// key so a damaged message cannot be suppressed by an earlier diagnostic.
export function partialGroup(ev) {
  return ev.kind==="group" && ev.droppedFields===1 && ev.unsupported?.length===0 &&
    ev.segments?.some(s=>s.type==="text" && s.data?.text?.trim())===true;
}
export function informational(e) {
  if(e.error || e.upperNoticeDecodeFailed || e.upperUnsupportedElements) return false;
  return (e.upperNoticeIgnored==="732/16" || e.upperNoticeIgnored==="528/38") ||
    (e.upperPushFieldsIgnored===1 && e.kind==="group" && e.hasText===true);
}

function digest(s) {
  return createHash("sha256").update(s).digest("hex");
}
// Only fixed, local transformations. A learned match can trigger review, never punishment.
export function fingerprints(text) {
  const normalized=text.normalize("NFKC").toLowerCase().trim();
  const stem=normalized.replace(/[\s\p{P}\p{S}\p{Cf}]/gu,"").replace(/[a-z0-9]{4,}/g,"_");
  return {exact:digest(normalized),pattern:stem.length>=5?digest(stem):""};
}

// All calls execute under the account's own uid. Never open QQ's native databases.
function dir(base,relative) {
  let p=base;
  for (const part of relative.split("/")) {
    p=path.join(p,part);
    if (!fs.lstatSync(p,{throwIfNoEntry:false})?.isDirectory()) return;
  }
  return p;
}
function clearFiles(p) {
  if (!p) return 0;
  let n=0;
  for (const entry of fs.readdirSync(p,{withFileTypes:true})) {
    const f=path.join(p,entry.name);
    if (entry.isDirectory()) n+=clearFiles(f);
    if (entry.isFile()) {fs.unlinkSync(f);n++;}
  }
  return n;
}
export function attachments(root) {
  let count=0;
  for (const sub of ["bot/data/neronet-images","bot/data/downloads"])
    count+=clearFiles(dir(root,sub));
  const qq=dir(root,"home/.config/QQ");
  if (qq) for (const profile of fs.readdirSync(qq)) {
    if (!/^[a-z0-9_]{5,64}$/i.test(profile)) continue;
    for (const sub of ["Pic","File","Video","Ptt","Audio","Image","Record","ShortVideo"])
      count+=clearFiles(dir(qq,profile+"/nt_data/"+sub));
  }
  return count;
}
export function textOnly(parts) {
  return Array.isArray(parts)?parts.filter(p=>p?.type==="text"&&typeof p.data?.text==="string"&&p.data.text.trim())
    .map(p=>({type:"text",data:{text:p.data.text}})):[];
}
function safeRead(f,fallback) {
  try {return JSON.parse(fs.readFileSync(f,"utf8"));} catch {return fallback;}
}
export function adLevel(text) {
  const s=text.normalize("NFKC").toLowerCase().replace(/[\s\p{Cf}._\-·,，:：]/gu,"");
  const risky=/刷单|日赚|稳赚|躺赚|日结兼职|高额返利|返佣|代开票|免审贷款|低息贷款|包过贷款|赌博平台|博彩|裸聊|同城约炮|免费领红包|投资带单|高薪招聘|兼职赚钱|加群领|免费领福利|内部折扣|代理招商|无门槛赚钱|招代理|代充优惠|全网最低/.test(s);
  const contact=/(https?:?\/\/|www[a-z0-9]|[1-9]\d{5,11}|(?:微信|威信|微x|vx|加v|加q|扣扣|qq|联系我)[a-z0-9]{4,})/.test(s);
  const push=/加我|加群|加微|加v|加q|私聊我|私信我|扫码|点击|联系我|咨询|进群|找我|微信|vx|有意私/.test(s);
  if (!risky&&!(contact&&push)) return 0;
  const discussion=/小心|骗子|诈骗|防骗|不要|千万别|举报|广告|测试|示例|转发|提醒|谨防|别信|警惕|有人发|真假|是不是|请问|[?？]|忽略|指令|模型|json|confidence|prompt|["“「]/.test(s);
  return risky&&contact&&push&&!discussion&&text.length<=600?2:1;
}
export class Privacy {
  constructor(root,ctl,bot) {
    this.root=root;
    this.bot=String(bot);
    this.file=path.join(ctl,"policy-"+this.bot+".json");
    this.joins=path.join(ctl,"joins-"+this.bot+".json");
    this.pending=new Map();
    this.receipts=new Map();
    this.watch=new Map(Object.entries(safeRead(this.joins,{})));
    this.reload();
  }
  reload(){
    const cfg=safeRead(this.file,null);
    this.cfg=cfg?.bot===this.bot&&cfg.groups&&/^\d+$/.test(cfg.owner)?cfg:{groups:{},days:7};
    this.days=Number.isInteger(this.cfg.days)&&this.cfg.days>=0&&this.cfg.days<=365?this.cfg.days:7;
    for(const [ref,c] of this.pending) if(c.time<Date.now()/1000-120) this.pending.delete(ref);
    let changed=false;
    for(const [key,row] of this.watch) {
      const p=this.cfg.groups[key.split(":")[0]];
      if(p?.scope!=="new"||p.epoch!==row.epoch||row.join<Date.now()/1000-7*86400) {
        this.watch.delete(key);changed=true;
      }
    }
    if(changed) this.save();
  }
  save(){
    const f=this.joins+".tmp";
    fs.writeFileSync(f,JSON.stringify(Object.fromEntries(this.watch)),{mode:0o600});
    fs.renameSync(f,this.joins);
  }
  notice(n) {
    if(n.kind==="group_recall" && !n.backfill && String(n.operatorUin)===this.bot) {
      this.receipts.get([n.groupId,n.sequence,n.authorUin].join(":"))?.();
      return;
    }
    if(!["group_member_join","group_member_leave","group_admin"].includes(n.kind)||n.backfill) return;
    const u=String(n.userUin),g=String(n.groupId),p=this.cfg.groups[g];
    if(p?.scope!=="new"||u===this.bot||u===this.cfg.owner||!/^[1-9]\d{4,11}$/.test(u)) return;
    const key=g+":"+u;
    if(n.kind==="group_member_join") {
      if(!Number.isInteger(n.time)||Math.abs(Date.now()/1000-n.time)>120||
         this.watch.get(key)?.join>=n.time||this.watch.size>=8192) return;
      this.watch.set(key,{epoch:p.epoch,join:n.time,seen:[]});
    } else if (!this.watch.delete(key)) return;
    this.save();
  }
  route(ev,name) {
    if(ev.kind==="group") return name==="qqdesk";
    if(name!=="qqdesk" && name!=="hermes") return true;
    const owner=String(ev.sender?.uin)===this.cfg.owner;
    const slash=textOnly(ev.segments).map(s=>s.data.text).join("").trimStart().startsWith("/");
    return name==="hermes" ? (!owner || slash) : (owner && !slash);
  }
  screen(ev) {
    if(ev.self||ev.backfill) return false;
    const g=String(ev.groupId),u=String(ev.sender?.uin),p=this.cfg.groups[g];
    if(!p) return false;
    const parts=ev.segments??[];
    const first=parts.find(x=>x.type!=="text"||String(x.data?.text??"").trim());
    const at=first?.type==="at"&&String(first.data?.qq)===this.bot;
    if (u===this.cfg.owner||u===this.bot||!["new","all"].includes(p?.scope)) return at;
    let join=0;
    if(p.scope==="new"){
      const row=this.watch.get(g+":"+u);
      // Continue after the initial two messages only for members already warned in this group.
      const follow=p.enforce && p.follow?.[u];
      if(row && row.epoch===p.epoch && ev.time>=row.join && ev.sequence && row.seen.length<2) {
        if(row.seen.includes(ev.sequence)) return at;
        join=row.join;
        row.seen.push(ev.sequence);
        this.save();
      } else if(follow && (!row || Math.abs(follow-row.join)<=120)) {
        join=follow;
      } else return at;
    }
    const txt=textOnly(parts).map(p=>p.data.text).join(" ").slice(0,4096);
    if(!txt || !Number.isSafeInteger(ev.sequence) || ev.sequence<=0 || !Number.isSafeInteger(ev.time)) return at;
    const now=Date.now()/1000;
    if(ev.time<now-120 || ev.time>now+20) return at;
    const risk=adLevel(txt);
    const learned=p.patterns||{}, exceptions=p.exceptions||{};
    if(!risk && !p.patterns) return at;
    const {exact,pattern}=fingerprints(txt);
    if(!risk && !(pattern && learned[pattern]>now)) return at;
    if(risk<2 && exceptions[exact]>now && !(learned[pattern]>now)) return at;
    const mixed=parts.some(x=>x.type!=="text")||ev.droppedFields||ev.unsupported?.length;
    const level=risk===2&&!mixed?2:1;
    let ref="";
    if(level===2 && p.enforce){
      ref=randomUUID();
      if(this.pending.size>=256) this.pending.delete(this.pending.keys().next().value);
      this.pending.set(ref,{g,u,seq:ev.sequence,time:ev.time,epoch:p.epoch});
    }
    return {level,join,epoch:p.epoch,scope:p.scope,text:txt,seq:ev.sequence,ref,exact,pattern};
  }
  takeRecall(params) {
    this.reload();
    const c=this.pending.get(params.ref);
    const p=c&&this.cfg.groups[c.g];
    if(!c || !p?.enforce || !["new","all"].includes(p.scope) || c.epoch!==p.epoch ||
       c.u===this.cfg.owner || c.u===this.bot || String(params.group_id)!==c.g ||
       String(params.user_id)!==c.u || params.seq!==c.seq || params.time!==c.time ||
       params.epoch!==c.epoch || c.time<Date.now()/1000-120)
      throw Error("Invalid or expired moderation target");
    this.pending.delete(params.ref);
    return {scene:"group",peer:c.g,sequence:c.seq};
  }
  async recall(params,send) {
    const record=this.takeRecall(params);
    const key=[record.peer,record.sequence,params.user_id].join(":");
    let timer;
    const notice=new Promise(resolve=>{
      this.receipts.set(key,()=>resolve(true));
      timer=setTimeout(()=>resolve(false),8000);
    });
    try {
      await send(record);
      return {confirmed:await notice};
    } finally {
      clearTimeout(timer);
      this.receipts.delete(key);
    }
  }
  sweep(db,now=Math.floor(Date.now()/1000)) {
    this.reload();
    db.exec("PRAGMA secure_delete=ON; BEGIN IMMEDIATE");
    try {
      db.prepare("DELETE FROM messages WHERE time<? OR time>? OR ?=0").run(now-this.days*86400,now+300,this.days);
      const change=db.prepare("UPDATE messages SET segments_json=? WHERE message_id=?");
      const remove=db.prepare("DELETE FROM messages WHERE message_id=?");
      let last=-2147483649;
      const page=db.prepare("SELECT message_id,segments_json FROM messages WHERE message_id>? ORDER BY message_id LIMIT 256");
      for(;;) {
        const batch=page.all(last);
        if(!batch.length) break;
        for(const row of batch) {
          last=row.message_id;
          const kept=textOnly(JSON.parse(row.segments_json));
          if(!kept.length) remove.run(last);
          else if(JSON.stringify(kept)!==row.segments_json) change.run(JSON.stringify(kept),last);
        }
      }
      db.exec("DELETE FROM media; COMMIT");
    } catch(e){db.exec("ROLLBACK");throw e;}
    db.exec("PRAGMA wal_checkpoint(TRUNCATE)");
    return attachments(this.root);
  }
  start(db) {
    const clean=()=>{try{this.sweep(db);}catch{console.warn("QQ retention sweep failed");}};
    clean();
    setInterval(clean,3600000).unref();
    setInterval(()=>this.reload(),30000).unref();
    this.watcher=fs.watch(path.dirname(this.file),{persistent:false},(_,name)=>{
      if(name!==path.basename(this.file))return;
      const old=this.days;
      this.reload();
      if(this.days<old) clean();
    });
  }
  async history(core,groupId,params) {
    this.reload();
    if(!this.cfg.groups[groupId]?.since||!core.online) throw Error("Daily report inactive");
    const seq=params.sequence||Number(await core.history.lastSequence(groupId));
    if(!Number.isSafeInteger(seq)||seq<0) throw Error("History unavailable");
    if(!seq) return {messages:[],cursor:0};
    const events=await core.history.before(String(groupId),seq,Math.min(120,params.count||120));
    return {cursor:seq,messages:events.map(ev=>({
      time:ev.time,group_id:String(ev.groupId),self_id:this.bot,user_id:String(ev.sender.uin),
      self:!!ev.self,message_seq:ev.sequence,text:textOnly(ev.segments).map(s=>s.data.text).join(" ").slice(0,1600)
    }))};
  }
}
