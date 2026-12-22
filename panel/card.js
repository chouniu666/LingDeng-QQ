function LocalQQDesk({api}) {
  const h=N.createElement, state=N.useState;
  const [data,setData]=state(null), [busy,setBusy]=state(false), [error,setError]=state(""),
        [notice,setNotice]=state(""), [gid,setGid]=state(""), [checked,setChecked]=state(null),
        [picked,pick]=state(""), [first,setFirst]=state(""), [second,setSecond]=state(""),
        [delegate,grant]=state("禁言"), [who,setWho]=state(""), [provider,setProvider]=state(""),
        [base,setBase]=state(""), [model,setModel]=state(""), [thinking,setThinking]=state("medium"),
        [imageModel,setImageModel]=state(""), [audioModel,setAudioModel]=state(""), [ttsModel,setTtsModel]=state(""),
        [memoryDays,setMemoryDays]=state(7), [web,setWeb]=state(true), [key,setKey]=state(""), [models,setModels]=state([]);
  async function run(op,args={},success="") {
    if (busy) return;
    setBusy(true);setError("");setNotice("");
    try {
      const r=await api.post("/api/system/qqdesk",{op,bot:data?.bot,owner:data?.owner,...args},{acceptErrors:true});
      if(!r.success) throw Error(r.message||"请刷新后重试");
      setData(r);
      if(r.companion && (op==='list'||op==='companion-save')){setProvider(r.companion.provider||"");setBase(r.companion.base_url||"");setModel(r.companion.model||"");setThinking(r.companion.thinking||"medium");setImageModel(r.companion.image_model||"");setAudioModel(r.companion.audio_model||"");setTtsModel(r.companion.tts_model||"");setMemoryDays(r.companion.memory_days??7);setWeb(r.companion.web!==false);}
      setChecked(r.checked||null);
      if(op==="register") {pick(args.g);setGid("");}
      if(op==="owner") {setFirst("");setSecond("");}
      if(op==="授权") setWho("");
      setNotice(success);
    } catch (e) {
      setChecked(null);setError(String(e.message||"操作未完成，请刷新。"));
      if(op!=="list") {
        try {
          const info=await api.post("/api/system/qqdesk",{op:"list"});
          if(info.success) setData(info);
        } catch {}
      }
    } finally {setBusy(false);}
  }
  N.useEffect(()=>{void run("list");},[]);
  async function loadModels(){
    if(busy)return;setBusy(true);setError("");
    try{const r=await api.post("/api/system/qqdesk",{op:"companion-models",bot:data?.bot,owner:data?.owner},{acceptErrors:true});
      if(!r.success)throw Error(r.message||"无法读取模型列表");setModels((r.models||[]).filter(x=>x.toLowerCase().startsWith("gpt-")));
      const available=(r.models||[]).filter(x=>x.toLowerCase().startsWith("gpt-"));
      if(available.length&&!available.includes(model))setModel(available[0]);setNotice("已读取 GPT 模型列表。");
    }catch(e){setError(String(e.message||"无法读取模型列表。"));}finally{setBusy(false);}
  }
  const row={display:"flex",gap:10,alignItems:"center",flexWrap:"wrap"},
        stack={display:"grid",gap:12,minWidth:0},
        box={...stack,border:"1px solid #8794a54d",borderRadius:12,padding:15},
        field={background:"transparent",border:"1px solid #8794a580",borderRadius:8,padding:"9px 11px",font:"inherit",color:"inherit",minWidth:0,maxWidth:"100%"},
        dim={opacity:.76,lineHeight:1.6,fontSize:"13px",margin:0};
  const btn=(title,fn,primary=false,disabled=false)=>h("button",{type:"button",className:"console-button"+(primary?" is-primary":""),onClick:fn,disabled:busy||disabled},title),
        inp=(label,value,update)=>h("input",{"aria-label":label,placeholder:label,value,inputMode:"numeric",maxLength:12,style:{...field,width:165},disabled:busy,onChange:e=>update(e.target.value.replace(/\D/g,""))}),
        line=(...kids)=>h("div",{style:row},...kids),
        hint=text=>h("p",{style:dim},text),
        toggle=(label,on,fn)=>h("button",{type:"button",role:"switch","aria-checked":on,disabled:busy,onClick:fn,
          style:{...field,...row,cursor:busy?"wait":"pointer",justifyContent:"space-between",background:on?"#10b98118":"transparent",borderColor:on?"#10b981":"#8794a566"}},
          label,h("strong",{style:{color:on?"#10b981":"inherit",opacity:on?1:.6}},on?"已开":"关闭")),
        gidOK=/^[1-9]\d{4,11}$/.test(gid), g=data?.groups.find(x=>x.id===picked)||data?.groups[0];
  const choose=(op,extra={},msg)=>run(op,{g:g.id,...extra},msg||"已保存，即时生效。");
  function manage(){
    if(!g) return hint("暂未登记群。只有机器人已担任群主或管理员的群才能登记。");
    const policy=g.policy||{scope:"off"};
    const moderation=(scope,enforce)=>{
      if(enforce&&!confirm("本地规则与 GPT 同时确认广告后，低于 20 级立即移出，20 级及以上撤回并警告，累计三次移出。等级未知时撤回并警告，私聊提醒管理 QQ，不计入移出次数。移出时请求拒绝再入群。确认应用到 "+g.id+"？"))return;
      choose("moderation",{scope,enforce});
    };
    const textField=(label,value,op)=>h("form",{style:row,key:g.id+op+value,onSubmit:e=>{
      e.preventDefault();choose(op,{value:e.currentTarget.elements.content.value});
    }},h("input",{name:"content",placeholder:label,"aria-label":label,maxLength:400,required:true,defaultValue:value,style:{...field,flex:"1 1 200px"}}),
       h("button",{type:"submit",disabled:busy,className:"console-button"},"保存"+label));
    return h("div",{style:box},
      line(h("select",{"aria-label":"已登记的群",style:{...field,flex:"1 1 220px"},value:g.id,onChange:e=>{pick(e.target.value);setWho("");setNotice("");}},
        data.groups.map(x=>h("option",{key:x.id,value:x.id},(x.active?"管理中 · ":"待接管 · ")+x.name+"  "+x.id))),
        btn(g.active?"停止管理":"接管此群",()=>{if(!g.active||confirm("停管将清空本群开关和授权，机器人仍在群内。"))choose(g.active?"停管":"接管")},!g.active),
        btn("取消登记",()=>{if(confirm("取消登记 "+g.id+" 并清空该群开关、授权和签到记录？"))choose("remove",{confirm:g.id},"已移除登记，未退出 QQ 群。")})),
      g.active?h("div",{style:stack},hint("开关仅影响选中的群。变更立即生效。管理员、头衔和解散要求机器人是群主。解散还需下方原生「解散群」档案，默认不开启。"),
        h("div",{style:{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(134px,1fr))",gap:8}},
          ...data.flags.map(f=>{let on=g.flags.includes(f);return toggle(f,on,()=>{
            if(on||!["解散","管理员","移出","问答"].includes(f)||confirm("确认在 "+g.id+" 开启"+f+"？"+(f==="问答"?"群成员可使用模型额度。":"")))
              choose("开关",{feature:f,value:on?"关":"开"});
          });})),
        hint("所有人在群里都要先用 QQ 的 @ 选中机器人，再输入菜单、签到、管理命令或问题。管理 QQ 也一样。"),
        h("div",{style:box},
          line(h("strong",null,"群聊日报"),toggle("零点发到本群",!!policy.since,()=>{
            if(policy.since||confirm("每天零点读取 "+g.id+" 前一天可见聊天，文字交给模型服务总结，并将摘要和发言榜发回本群？"))
              choose("daily",{value:policy.since?"关":"开"});
          })),
          hint("北京时间 00:00 读取上一日的可见记录。发言最多的 10 人上榜，图片和语音只计条数。无发言时跳过。"),
          policy.delivery&&hint(policy.delivery)),
        h("div",{style:box},
          line(h("strong",null,"广告检查"),h("select",{"aria-label":"广告检查范围",style:field,value:policy.scope,disabled:busy,
            onChange:e=>moderation(e.target.value,e.target.value!=="off"&&!!policy.enforce)},
            h("option",{value:"off"},"关闭"),h("option",{value:"new"},"新成员前两条及已警告成员"),h("option",{value:"all"},"全员文字轻筛"))),
          hint("管理 QQ 豁免。只在本机命中规则时送模型复核，每群每天上限 20 条。图片和语音不识别。"),
          policy.scope!=="off"&&hint(policy.usage||""),
          policy.scope!=="off"&&toggle("按 QQ 等级自动处置高置信广告",!!policy.enforce,()=>moderation(policy.scope,!policy.enforce)),
          hint("低于 20 级立即移出。20 级及以上撤回并警告，同群累计三次移出，均请求拒绝再入群。等级未知时撤回并在群内警告，私聊提醒管理 QQ，不计入移出次数。"),
          hint("本群根据 GPT 复核结果更新筛选规则，命中学习规则只触发复核。关闭广告检查将清空警告和学习规则。"),
          hint("疑似广告和处置结果私发管理 QQ，附可疑文字，供手动举报。群主和管理员只提醒。"),
          policy.review&&hint(policy.review)),
        h("strong",null,"指定群内命令的执行人"),
        hint("按功能授权给本群成员。未授权时，仅管理 QQ 和已绑定的 Hermes 私聊可操作。"),
        line(h("select",{"aria-label":"授权类别",style:field,value:delegate,onChange:e=>grant(e.target.value)},data.delegate.map(f=>h("option",{key:f},f))),
             inp("成员 QQ 号",who,setWho),btn("添加授权",()=>choose("授权",{feature:delegate,uid:who}),false,!who)),
        ...g.grants.map(([f,u])=>line(f+" · "+u,btn("撤权",()=>choose("撤权",{feature:f,uid:u})))),
        textField("群规",g.rules,"群规设置"),textField("欢迎词",g.welcome,"欢迎词"),hint("多条欢迎语用 | 隔开。输入「默认」恢复随机欢迎语和表情。")
      ):hint("登记后默认停用。可用管理 QQ 私聊发送 #接管 "+g.id+"，再按需开启功能。")
    );
  }
  return h(y,{title:"QQ 群管理",actions:btn("刷新",()=>run("list"))},
    h("div",{style:stack,"data-qqdesk":"1"},
      error&&h("strong",{role:"alert",style:{color:"#e06450"}},error),
      h("div",{"aria-live":"polite"},busy?"正在核验…":notice),
      data&&h("div",{style:stack},
        line(h("strong",null,"机器人 "+data.bot),data.online?"已连接":"等待连接","管理 QQ "+data.owner),
        h("details",{style:box},h("summary",{style:{cursor:"pointer"}},"更改管理 QQ"),
          hint("新账号需是机器人好友。旧账号失去群管入口，已绑定的 Hermes 最高权限私聊不变。"),
          line(inp("新管理 QQ",first,setFirst),inp("再输入一次",second,setSecond),
               btn("保存管理 QQ",()=>{if(confirm("确认将管理 QQ 改为 "+first+"？"))run("owner",{uid:first,confirm:second},"管理 QQ 已更改。")},true,!first||first!==second))),
        h("strong",null,"登记管理群"),
        line(inp("输入完整群号",gid,v=>{setGid(v);setChecked(null);}),btn("核验权限",()=>run("check",{g:gid}),true,!gidOK)),
        checked&&line(checked.name+"（"+checked.id+"） · "+checked.role+" · "+checked.count+" 人",
          checked.registered?"已登记":btn("确认登记",()=>run("register",{g:checked.id,name:checked.name},"已登记，所有功能仍关闭。"),true)),
        manage(),
        h("div",{style:box},h("strong",null,"本机记录 · 当前机器人"),
          h("form",{style:row,key:data.bot+"-"+data.days,onSubmit:e=>{
            e.preventDefault();
            const days=Number(e.currentTarget.elements.days.value);
            if(days<data.days&&!confirm("缩短期限将清理过期的机器人文字记录，无法恢复。确认修改？"))return;
            run("retention",{days,previous:data.days},"保留设置已保存。");
          }},"文字保留",h("input",{name:"days",type:"number",min:0,max:365,step:1,required:true,"aria-label":"文字保留天数",
          defaultValue:data.days??7,disabled:busy,style:{...field,width:85}}),"天",
          h("button",{type:"submit",disabled:busy,className:"console-button"},"保存期限")),
          hint("0 天即不留文字。NeroNet 每小时清理过期文字和聊天附件。普通群聊和日报素材不另存。Linux QQ 自带的消息库与此设置独立。")),
        data.life&&h("div",{style:box},
          h("strong",null,"灵灯 QQ · 梦幻精灵"),
          line(toggle("私聊自动记忆",data.life.auto,()=>run("life",{feature:"auto",value:!data.life.auto},"记忆设置已更新。")),
               data.life.primary&&toggle("主动私聊管理 QQ",data.life.initiative,()=>run("life",{feature:"initiative",value:!data.life.initiative},"主动联系设置已更新。")),
               data.life.primary&&toggle("关注游戏维护公告",data.life.news,()=>run("life",{feature:"news",value:!data.life.news},"公告设置已更新。"))),
          hint(data.life.days?"短期对话保留 "+data.life.days+" 天。自动笔记按类别合并，3 至 90 天后过期。可私聊发送「记忆列表」或「忘记 关键词」。":"文字保留为零，短期对话、自动记忆和主动联系均已暂停。"),
          data.life.primary&&hint("仅在开启自动记忆时，精灵可于北京时间 08:00 至 23:00 之间私聊当前管理 QQ。有值得跟进的事才联系，不设每日次数上限。公告还需要开启联网搜索。")),
        h("div",{style:box},toggle("跨群邀请 · 私聊独立开关",data.invite,()=>run("invite",{value:data.invite?"关":"开"},"邀请开关已更新。")),
        hint("只要求机器人加入两群，无需管理员身份。仅限私聊选人并确认发送加群链接。不会开启任何群的管理功能。")),
        h("details",{style:box},
          h("summary",{style:{cursor:"pointer"}},"梦幻精灵 · QQ 专用 AI"),
          hint("管理 QQ 直接发私聊即可。群中需要 @机器人。与 Hermes 和飞书会话、工具、记忆分开。群内仍需先在上方开启问答。"),
          hint("思考等级右侧的数字是短期记忆天数，实际保留期取它与全局保留天数的较小值。"),
          h("input",{style:field,placeholder:"提供商名称",value:provider,onChange:e=>setProvider(e.target.value)}),
          h("input",{style:field,placeholder:"OpenAI 兼容 API 地址",value:base,onChange:e=>setBase(e.target.value)}),
          h("input",{style:field,type:"password",autoComplete:"new-password",placeholder:"API key（留空沿用当前密钥）",value:key,onChange:e=>setKey(e.target.value)}),
          h("input",{style:field,placeholder:"对话模型（只填 GPT 模型）",value:model,onChange:e=>setModel(e.target.value)}),
          line(btn("读取模型列表",loadModels),h("select",{"aria-label":"思考等级",style:field,value:thinking,onChange:e=>setThinking(e.target.value)},["none","low","medium","high"].map(x=>h("option",{key:x},x))),
               h("input",{"aria-label":"短期记忆天数",style:{...field,width:90},type:"number",min:0,max:365,value:memoryDays,onChange:e=>setMemoryDays(Number(e.target.value))}),
               toggle("联网搜索",web,()=>setWeb(!web))),
          h("input",{style:field,placeholder:"图像模型（留空即不启用画图）",value:imageModel,onChange:e=>setImageModel(e.target.value)}),
          h("input",{style:field,placeholder:"语音识别模型",value:audioModel,onChange:e=>setAudioModel(e.target.value)}),
          h("input",{style:field,placeholder:"语音合成模型",value:ttsModel,onChange:e=>setTtsModel(e.target.value)}),
          h("button",{type:"button",className:"console-button is-primary",disabled:busy,onClick:()=>{run("companion-save",{provider,base_url:base,model,thinking,image_model:imageModel,audio_model:audioModel,tts_model:ttsModel,memory_days:memoryDays,web,key},"梦幻精灵配置已保存。");setKey("");}},"保存梦幻精灵配置"),
          hint("支持看图、发图、听语音、说语音、图文混合、联网搜索和长期记忆。画图调用 /v1/images/generations，未配置图像模型时不可用。思考等级只传给兼容服务，不改变 Hermes。私聊可用「#精灵 开发 状态」或「#精灵 开发 检查」连接固定工作区，不执行任意命令。")),
        hint("管理 QQ 直接私聊精灵，发送 #群管 查看命令。用 /hermes 加问题单独找 Hermes。已绑定的 Hermes 私聊可发送 /qq 管理 群管。下方为原有的 NeroNet 动作档案。")
      )));
}
