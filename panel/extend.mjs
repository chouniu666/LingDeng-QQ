import {readFileSync as read, writeFileSync as write} from 'node:fs';

// Build the two local views. Nothing writes to the original installation.
const ui = "/opt/neronet/NeroNet/webui/assets/settings-page-D2Lskla9.js";
const q = String.fromCharCode(96);
const anchor = "(0,P.jsxs)(y,{title:"+q+"动作档案"+q+",actions:";
const data = read(ui, "utf8");
if (data.split(anchor).length !== 2 || !data.includes("let e=v(),t=b(()=>e.get("+q+"/api/system/actions"))
  throw Error("Unexpected NeroNet source. Review integration before updating.");
const card = read("/opt/desk/card.js","utf8");
const candidates="f=[...new Set([...l.candidates,...u?.extraActions??[]])].sort()";
const saving="{profiles:n,extraActions:i}";
if ([candidates,saving].some(x=>data.split(x).length!==2)) throw Error("Review action policy editor");
const settings=data.replace(candidates,candidates+".filter(localSelectableAction)")
  .replace(saving,"{profiles:n,extraActions:i.filter(localSelectableAction)}");
write("/tmp/desk-settings.js", settings.replace(anchor, () => "(0,P.jsx)(LocalQQDesk,{api:e}),"+anchor)+"\n"+card+"\n"+read("/opt/desk/actions.js","utf8")+"\n");

const index = read("/opt/neronet/NeroNet/webui/assets/index-Dnjq3bfw.js","utf8");
const first = "children:[(0,p.jsx)(A,{kind:"+q+"error"+q+",children:n.error&&"+q+"运行状态读取失败";
const qr = "l&&a?.loginQr&&(0,p.jsx)(en,{})";
if ([first,qr,"function en(){let e=b()","function an(){let e=b(),t=rn()"].some(x=>index.split(x).length!==2))
  throw Error("Review the overview and native QR component before updating");
const accounts = read("/opt/desk/accounts.js","utf8");
const start="function en(){let e=b(),[t,n]=(0,l.useState)(!1)";
const redirect="if(a.current&&window.location.pathname==="+q+"/"+q+"&&O.defaultRoute";
const retry="if(e instanceof h&&e.status===404){c(!0),n(!1);return}";
if ([start,redirect,retry].some(x=>index.split(x).length!==2)) throw Error("Review login QR lifecycle");
const updated = index
  .replace(redirect,redirect.replace("if(","if(!localLoginRequest()&&"))
  .replace(start,"function en({autoOpen=false}){let e=b(),[t,n]=(0,l.useState)(autoOpen)")
  .replace(retry,"i(null);"+retry)
  .replace(qr+",","").replace(first,()=>first.replace("children:[",
    "children:[(0,p.jsx)(LocalAccounts,{api:e,ready:!!a?.loginQr,online:c}),"));
write("/tmp/desk-index.js", updated+"\n"+accounts+"\n");

const logs=read("/opt/neronet/NeroNet/webui/assets/logs-CTrFUT7k.js","utf8");
const toolbar="children:[v.map(e=>(0,_.jsxs)";
const reset="q=()=>i.get("+q+"/api/logs?";
const clear=".then(e=>{if(F.current)return K(";
if([toolbar,reset,clear].some(x=>logs.split(x).length!==2)) throw Error("Review the logs component");
const shortcuts=`children:[
  (0,_.jsx)("button",{className:"console-button",onClick:()=>{E("");w(new Set(["warn","error"]))},children:"警告和错误 · "+a.filter(t=>["warn","error"].includes(t.level)).length}),
  (0,_.jsx)("button",{className:"console-button",onClick:()=>{E("");w(new Set(["error"]))},children:"仅错误 · "+a.filter(t=>t.level==="error").length}),
  (0,_.jsx)("button",{className:"console-button",onClick:()=>{E("");w(new Set(v))},children:"全部级别"}),
  x&&(0,_.jsx)("button",{className:"console-button",onClick:()=>void q(),children:"重新读取"}),
  (0,_.jsxs)("details",{style:{width:"100%"},children:[
    (0,_.jsx)("summary",{style:{cursor:"pointer"},children:"灵灯 QQ · 怎样判断要不要处理？"}),
    (0,_.jsx)("p",{children:"连接中断后若已有恢复记录，可观察后续心跳。若反复断开，请检查 QQ 是否在线和群管服务状态。未识别通知表示部分字段未处理，若影响收发，请记录时间和事件名称。分享日志前请移除账号、消息内容与凭据。"})
  ]}),
  v.map(e=>(0,_.jsxs)`;
write("/tmp/desk-logs.js",logs.replace(toolbar,()=>shortcuts).replace(clear,'.then(e=>{S("");if(F.current)return K('));
