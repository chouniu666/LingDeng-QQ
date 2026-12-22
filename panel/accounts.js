function localLoginRequest() {
  const u=new URL(location.href);
  return u.pathname==="/" && u.searchParams.get("qq")==="login";
}

function LocalAccounts({api,ready,online}) {
  const h=l.createElement, second=location.port==="5101";
  const {data,error,reload}=xt(()=>api.post("/api/system/qqdesk",{op:"account"}),[],5000);
  const [mode,choose]=l.useState(""), [number,type]=l.useState(""), [sending,save]=l.useState(false);
  const [sent,setSent]=l.useState(""), [failure,fail]=l.useState(""), [source,remember]=l.useState("");
  const bot=data?.bot, live=online||data?.online, bots=data?.bots||[];
  const alt=data?.secondary;
  const panel=new URL("/",location.href);
  panel.port=second?"5099":"5101";
  const [autoOpen]=l.useState(localLoginRequest());
  l.useEffect(()=>{
    if (autoOpen) history.replaceState(history.state,"","/");
  },[autoOpen]);
  const last=sent&&sent===alt?.last?.id?alt.last:data?.last;
  const done=!!sent&&sent===last?.id, waiting=sending||data?.busy||alt?.busy||!!sent&&!done&&!failure;
  const row={display:"flex",gap:10,alignItems:"center",flexWrap:"wrap"};
  const button=(label,run,active=false,disabled=false)=>h("button",{type:"button",
    className:"console-button"+(active?" is-danger":""),disabled:disabled||waiting,onClick:run},label);
  function select(op,n="") {remember(bot);choose(op);type(n);fail("");setSent("");}
  const switching=mode==="switch", clear=mode==="clear";
  const invalid=source!==bot||!bot||!!error||(clear&&number!==bot)||
      (switching&&(!/^[1-9][0-9]{4,10}$/.test(number)||number===bot));
  async function change() {
    if(waiting||!mode||invalid)return;
    save(true);fail("");
    try {
      const body={op:mode,bot};
      if(!second&&["start","stop"].includes(mode))body.secondary=alt.bot;
      if(switching)body.target=number;
      if(clear)body.confirm=number;
      const r=await api.post("/api/system/qqsession/"+bot,body);
      if(!r.success||!r.id)throw Error(r.message||"请求未提交。");
      setSent(r.id);choose("");type("");void reload();
    } catch (e) {fail(e.message||"请刷新并核对账号状态。");}
    finally {save(false);}
  }
  const prompt=mode==="start"?"启动第二个 Linux QQ 客户端 "+alt?.bot+"？主账号保持运行。重启容器后副号仍为关闭状态。":
    mode==="stop"?"停止副号 "+(second?bot:alt?.bot)+" 的 Linux QQ 客户端并保留资料？主账号保持运行。":
    switching?
    "将停止 "+bot+" 并保留资料。"+(bots.includes(number)?"切换到 "+number+"，使用该账号自己的群管配置。":"输入新 QQ 号将创建独立档案，群管理默认关闭。")+"首次登录需扫码。":
    clear?"将退出 "+bot+" 并永久删除该账号的本机 QQ 登录资料、已退出的资料、缓存和聊天记录。保留账号绑定、控制台设置和群管配置。请输入完整 QQ 号确认。":
    "确认退出本机 QQ "+bot+(second?" 并停止副号？":" 并返回扫码页？")+"当前资料将隔离保留，下次需要重新扫码。不会退出手机 QQ。";
  return h("div",{style:{display:"grid",gap:12,minWidth:0}},
    h(_t,{title:"QQ 机器人管理",actions:h("a",{className:"console-button",href:"/settings?tab=actions"},"管理当前账号的群")},
      h("div",{style:row},
        h("strong",{style:{fontSize:"1.1rem",overflowWrap:"anywhere"}},(second?"副号 · ":"主号 · ")+(bot||"读取中…")),
        h("span",{role:"status",style:{fontWeight:600}},waiting?"正在重新启动 QQ…":error?"状态暂不可用":
          live?"已在线":ready?"等待扫码":"正在连接")),
      h("p",{className:"console-muted"},ready&&!live?"请用上方账号扫码确认。":second?"用完可停止副号，释放客户端内存。":"切换主号时保留各账号的资料。副号按需启动。"),
      !second&&alt&&h("div",{style:{...row,marginBottom:12}},
        h("strong",null,"副号 · "+alt.bot),
        h("span",{role:"status"},alt.running?(alt.online?"已在线":"已启动，等待登录或连接"):"已关闭"),
        button(alt.running?"停止副号":"启动副号",()=>select(alt.running?"stop":"start"),false,!!error),
        alt.running&&h("a",{href:panel.href,className:"console-button",target:"_blank",rel:"noopener noreferrer"},"打开副号面板")),
      h("div",{style:row},...bots.filter(n=>n!==bot).map(n=>h("span",{key:n},
        button("切换到 "+n,()=>select("switch",n),false,!!error))),
        second?h("a",{href:panel.href,className:"console-button"},"返回主面板"):button("使用其他 QQ",()=>select("switch"),false,!bot||!!error),
        second&&button("停止副号",()=>select("stop"),false,!bot||!!error),
        button("退出 QQ",()=>select("logout"),false,!bot||!!error),
        button("清除登录记录",()=>select("clear"),false,!bot||!!error)),
      mode&&h("div",{style:{...row,marginTop:14}},
        h("p",{style:{width:"100%",margin:0}},source!==bot?"当前账号已变化，请取消并重新核对。":prompt),
        (clear||switching)&&h("input",{"aria-label":switching?"目标 QQ 号":"输入机器人 QQ 号确认清除",value:number,
          placeholder:"完整机器人 QQ 号",inputMode:"numeric",autoComplete:"off",maxLength:11,
          onChange:e=>type(e.target.value.trim())}),
        button("取消",()=>select("")),button(mode==="start"?"确认启动":mode==="stop"?"确认停止":switching?"确认切换":clear?"永久清除本机资料":"确认退出",change,true,invalid)),
      waiting&&h("p",{role:"status"},"操作期间本页可能短暂断开。停止副号后请返回主面板。其他操作请刷新并核对账号。"),
      done&&h("p",{role:"status"},last.ok?"本机操作完成，请核对账号及在线状态。":"操作未完成，请核对本机资料目录。"),
      (failure||error&&!waiting)&&h("p",{role:"alert"},failure||error)),
    ready&&!live&&!waiting&&!mode&&bot&&!error&&h(en,{key:bot,autoOpen}),
    h("details",{className:"console-muted"},
      h("summary",{style:{cursor:"pointer"}},"登录与 Hermes 命令"),
      h("p",null,"扫码后请等待连接和在线心跳，已在线时二维码会收起。只在可信局域网扫码，或使用本机 SSH 隧道。"),
      h("p",null,"在已绑定的飞书或授权 QQ 私聊使用 /qq 机器人、/qq 切换 QQ号、/qq 退出、/qq 启动副号、/qq 停止副号、/qq qr 副。")));
}
