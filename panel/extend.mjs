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
// Keep the upstream license, authorship statements, API names and version.
function brand(source) {
  const start=source.indexOf("D={name:"+q+"NeroNet"+q);
  const end=source.indexOf("character:{",start);
  if(start<0||end<0||!source.includes("ownershipStatement:")) throw Error("Review branding and notices");
  const lamp="/lingdeng/lingdeng.svg";
  const props={name:"灵灯 QQ",shortName:"灵灯",tagline:"机器人控制台",edition:"机器人控制台",
    title:"灵灯 QQ · 管理控制台",description:"账号连接、群管理与梦幻精灵",logo:lamp,logoDark:lamp,
    favicon:lamp,faviconDark:lamp,accent:"#9b550e",revision:"灵灯 QQ  /  1.2.10"};
  const out=source.slice(0,start)+"D={..."+JSON.stringify(props)+","+source.slice(end);
  return out.replaceAll("/brand/neronet/login.webp","/lingdeng/moon.svg")
    .replace(/\/brand\/neronet\/[a-z]+\.webp/g,lamp)
    .replace("i.type="+q+"image/webp"+q,"i.type="+q+"image/svg+xml"+q)
    .replace("#e18b9e","#ffcb79").replace("#241e21","#0c1524").replace("#faf6ef","#f4f7fb")
    .replace("无法连接 NeroNet","无法连接灵灯 QQ")
    .replace("NeroNet 角色展示","灵灯标记")
    .replace("children:[n.name,"+q+" · "+q+",n.revision]","children:n.revision")
    .replace("数据目录（默认是 NeroNet 文件夹里的 data）","机器人数据目录")
    .replace(/alt:`[^`]*NeroNet 角色`/g,'alt:"灵灯"')
    .replaceAll("children:"+q+"NeroNet"+q,'children:"灵灯 QQ"')
    .replace("NeroNet 主题","灵灯 QQ 主题").replace("米白 · 梅红","夜蓝 · 暖金")
    .replace("浅色 · 米白","浅色 · 云白").replace("深色 · 暖灰","深色 · 夜蓝")
    .replace("显示角色","显示导航灯笼")
    .replace("角色随页面切换，使用独立区域展示。","控制左上角的灯笼图标。")
    .replace("十一款页面角色","灵灯图案").replace("页面角色","灯笼与月色")
    .replace("Object.entries(He).map",'Object.entries({moon:{image:"/lingdeng/moon.svg",alt:"夜色中的灯笼",label:"登录页插画"},logo:{image:D.logo,alt:D.name,label:"灵灯 QQ"}}).map')
    .replace("children:n.revision",'children:[n.revision,(0,p.jsx)("a",{href:"https://github.com/chouniu666/LingDeng-QQ",target:"_blank",rel:"noopener noreferrer",children:"LingDeng-QQ 项目"})]');
}
write("/tmp/desk-index.js", brand(updated)+"\n"+accounts+"\n");

const logs=read("/opt/neronet/NeroNet/webui/assets/logs-CTrFUT7k.js","utf8");
const toolbar="children:[v.map(e=>(0,_.jsxs)";
const reset="q=()=>i.get("+q+"/api/logs?";
const clear=".then(e=>{if(F.current)return K(";
if([toolbar,reset,clear].some(x=>logs.split(x).length!==2)) throw Error("Review the logs component");
const shortcuts=`children:[
  (0,_.jsxs)("div",{className:"ld-metrics",children:[
    ...[["全部记录",v,"all"],["警告和错误",["warn","error"],"warn"],["仅错误",["error"],"error"],["兼容性提示",["info"],"diag"]].map(([label,levels,kind])=>{
      const diagnostic=kind==="diag";
      const search=diagnostic?"ignored":"";
      const count=a.filter(t=>levels.includes(t.level)&&(!search||t.line.toLowerCase().includes(search))).length;
      return (0,_.jsxs)("button",{type:"button",className:"ld-metric "+kind,
        "aria-pressed":T===search&&C.size===levels.length&&levels.every(k=>C.has(k)),
        onClick:()=>{E(search);w(new Set(levels))},children:[label,(0,_.jsx)("strong",{children:count})]},kind);
    })
  ]}),
  x&&(0,_.jsx)("button",{className:"console-button",onClick:()=>void q(),children:"重新读取"}),
  (0,_.jsxs)("details",{className:"ld-help",children:[
    (0,_.jsx)("summary",{children:"如何看待通知和警告？"}),
    (0,_.jsx)("p",{children:"732/16、528/38 表示没有生成可处理事件的通知。群消息仅跳过一个字段且正文可读时也归入兼容性提示。重复计数表示同类日志已合并。解码失败、无法提取正文或连接反复中断仍需检查。动作档案保存后需重启，梦幻精灵模型保存后下次对话即生效。"})
  ]}),
  v.map(e=>(0,_.jsxs)`;
write("/tmp/desk-logs.js",logs.replace(toolbar,()=>shortcuts)
  .replace("应用日志（内存中保留最近的记录；日志文件见“存储与备份”）。","实时查看最近的运行记录。历史文件可在「存储与备份」中查找。")
  .replace('placeholder:'+q+'搜索'+q,'placeholder:"搜索事件或关键词"').replace(clear,'.then(e=>{S("");if(F.current)return K('));
