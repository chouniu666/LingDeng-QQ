import fs from "node:fs";
const file="/opt/neronet/NeroNet/app/index.mjs";
let s=fs.readFileSync(file,"utf8");
function replace(a,b){
  if(s.includes(b)) return;
  if(s.split(a).length!==2) throw Error("Review NeroNet 2.3.2 hook: "+a.slice(0,52));
  s=s.replace(a,()=>b);
}
function replaceAll(a,b){
  if(!s.includes(a)){if(s.includes(b)) return;throw Error("Review NeroNet 2.3.2 hook: "+a.slice(0,52));}
  s=s.split(a).join(b);
}
// The bundled runtime belongs to the upstream project. Check and announce
// LingDeng-QQ releases under this fork's version instead of upstream updates.
replace('version: "2.3.2"', 'version: "1.2.11"');
replace('version: "1.2.8"', 'version: "1.2.11"');
replace('version: "1.2.9"', 'version: "1.2.11"');
replace('version: "1.2.10"', 'version: "1.2.11"');
replace("https://api.github.com/repos/RinkaSK/NeroNet/releases/latest",
        "https://api.github.com/repos/chouniu666/LingDeng-QQ/releases/latest");
replaceAll("https://github.com/RinkaSK/NeroNet/releases",
           "https://github.com/chouniu666/LingDeng-QQ/releases");
if(!s.includes('const privacyRoot=path64.dirname(home3);')){
const anchor='const images = new ImageCache({ dir: path64.join(home3, "data", "neronet-images")';
replace(anchor,`const privacyRoot=path64.dirname(home3);
            const qqPrivacy=new LocalPrivacy(privacyRoot,privacyRoot==="/second"?"/control2":"/control",client.uin);
            qqPrivacy.start(index.db);
            index.localPrivacy=qqPrivacy;
            `+anchor);
replace("core.strictSegments = config.messages?.strictSegments === true;",`core.localPrivacy=qqPrivacy;
            core.strictSegments = config.messages?.strictSegments === true;`);
replace("if (ev.droppedFields) {",`if (ev.kind === "group") {
                    const take=core2.localPrivacy?.screen(ev);
                    if (!take) return;
                    if (typeof take==="object") {
                        if (take.ref && ev.sender.uid) core2.index.learnUid(ev.sender.uin,ev.sender.uid);
                        core2.emit("adCandidate",{post_type:"ad_candidate",time:ev.time,self_id:String(core2.selfUin),
                            group_id:String(ev.groupId),user_id:String(ev.sender.uin),...take});
                        return;
                    }
                }
                if (ev.droppedFields) {`);
replace("this.onNotice = (n2) => {",`core2.on("adCandidate",e=>{
                    for (const sink of this.#sinks()) if(sink.cfg.name==="qqdesk") sink.deliver(e);
                });
                this.onNotice = (n2) => {
                    core2.localPrivacy?.notice(n2);`);
replace('const format2 = sink.cfg.messageFormat === "string"',`if(!this.core.localPrivacy.route(ev,sink.cfg.name)) continue;
                    const format2 = sink.cfg.messageFormat === "string"`);
replace("sink.deliver(cache.get(format2));",`const outgoing=cache.get(format2);
                    if(sink.cfg.name==="hermes" && outgoing.message_type==="private" && Array.isArray(outgoing.message)) {
                        const line=localText(outgoing.message).map(p=>p.data.text).join("").trim();
                        if(/^\\/hermes\\s+\\S/i.test(line)){
                            const text=line.replace(/^\\/hermes\\s+/i,"");
                            sink.deliver({...outgoing,raw_message:text,message:[{type:"text",data:{text}}]});
                            continue;
                        }
                    }
                    sink.deliver(outgoing);`);
replace("const unsupported = [...policy.actions].filter((name) => !Object.hasOwn(actions, name)).sort();",
        "const unsupported = [...policy.actions].filter((name) => name!==DISMISS_GROUP && !Object.hasOwn(actions, name)).sort();");
replace('core2.log.limited("upperPushFieldsIgnored", { upperPushFieldsIgnored: ev.droppedFields, kind: ev.kind });',
        'const hasText=localPartial(ev); core2.log.limited(hasText?"upperGroupExtra":"upperPushFieldsIgnored", { upperPushFieldsIgnored: ev.droppedFields, kind: ev.kind, hasText });');
replace("const level = CLIENT_NOTICE.test(key) ||",
        'const level = (localInfo(e) || (key==="oneBotReverseConnected" && e.afterFailures>0) || (key==="stopped" && e.stopped===true && e.cleanupFailed===false)) ? "info" : CLIENT_NOTICE.test(key) ||');
replace("const events = await core2.groupHistory(gid2, historyPage(p2));",`if (p2.daily===true) return await core2.localPrivacy.history(core2,gid2,historyPage(p2));
            const events = await core2.groupHistory(gid2, historyPage(p2));`);
replace("        delete_msg: async (p2) => {",`        qqdesk_recall_ad: async (p2) => wrap(async () => {
            if(!core2.online) throw Error("QQ offline");
            return await core2.localPrivacy.recall(p2,rec=>recallMessage(core2.transport,rec));
        }),
        delete_msg: async (p2) => {`);
replace("const found = this.sql.byKey.get(key);",`if (this.localPrivacy) {
                    const segments=localText(record4.segments);
                    if (!this.localPrivacy.days || !segments.length || record4.time<Date.now()/1000-this.localPrivacy.days*86400)
                        return -(this.localSkipped=(this.localSkipped||0)%2000000000+1);
                    record4={...record4,segments};
                }
                const found = this.sql.byKey.get(key);`);
replace("const { file, keep, self: self2 } = mediaKey(this.findMedia(m.file) ?? void 0,",`if(this.localPrivacy) return m.file;
                const { file, keep, self: self2 } = mediaKey(this.findMedia(m.file) ?? void 0,`);
}
const privacyImport='import {Privacy as LocalPrivacy,textOnly as localText,informational as localInfo,partialGroup as localPartial} from "./local-privacy.mjs";';
if(!s.includes(privacyImport)) s+='\n'+privacyImport+'\n';
fs.writeFileSync(file,s);
