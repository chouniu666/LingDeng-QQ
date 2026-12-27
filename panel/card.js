function LocalQQDesk({api}) {
  const h=N.createElement, state=N.useState;
  const [data,setData]=state(null), [busy,setBusy]=state(false), [error,setError]=state(""),
        [notice,setNotice]=state(""), [gid,setGid]=state(""), [checked,setChecked]=state(null),
        [picked,pick]=state(""), [first,setFirst]=state(""), [second,setSecond]=state(""),
        [delegate,grant]=state("禁言"), [who,setWho]=state(""), [provider,setProvider]=state(""),
        [base,setBase]=state(""), [model,setModel]=state(""), [protocol,setProtocol]=state("chat_completions"), [thinking,setThinking]=state("medium"),
        [imageModel,setImageModel]=state(""), [audioModel,setAudioModel]=state(""), [ttsModel,setTtsModel]=state(""),
        [memoryDays,setMemoryDays]=state(7), [web,setWeb]=state(true), [key,setKey]=state(""), [models,setModels]=state({}),
        [soul,setSoul]=state(""),
        [fetchMsg,setFetchMsg]=state(""), [saveMsg,setSaveMsg]=state(""), [dirty,setDirty]=state(false);
  async function run(op,args={},success="") {
    if (busy) return;
    setBusy(true);setError("");setNotice("");
    try {
      const r=await api.post("/api/system/qqdesk",{op,bot:data?.bot,owner:data?.owner,...args},{acceptErrors:true});
      if(!r.success) throw Error(r.message||"请刷新后重试");
      if(["companion-save","soul-save","soul-reset","soul-restore"].includes(op)&&!r.companion) throw Error("未取得保存结果，请重新读取。");
      setData(r);
      if(op==="companion-save"||op==="list"){
        setDirty(false);setKey("");
        if(op==="list"){setModels({});setFetchMsg("");setSaveMsg("");}
        else setSaveMsg("已保存并回读 · "+r.companion.model+" · 下次对话生效");
      }
      if(r.companion && (op==='list'||op==='companion-save')){setProvider(r.companion.provider||"");setBase(r.companion.base_url||"");setModel(r.companion.model||"");setProtocol(r.companion.api_protocol||"chat_completions");setThinking(r.companion.thinking||"medium");setImageModel(r.companion.image_model||"");setAudioModel(r.companion.audio_model||"");setTtsModel(r.companion.tts_model||"");setMemoryDays(r.companion.memory_days??7);setWeb(r.companion.web!==false);}
      if(r.companion && ["list","soul-save","soul-reset","soul-restore"].includes(op)) setSoul(r.companion.soul||"");
      setChecked(r.checked||null);
      if(op==="register") {pick(args.g);setGid("");}
      if(op==="owner") {setFirst("");setSecond("");}
      if(op==="授权") setWho("");
      setNotice(success);
    } catch (e) {
      setChecked(null);setError(String(e.message||"操作未完成，请刷新。"));
      if(op==="companion-save"){setSaveMsg("保存失败 · "+(e.message||"请重试"));return;}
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
    if(busy)return;
    setBusy(true);setError("");setModels({});setFetchMsg("正在读取模型列表…");
    try{
      const r=await api.post("/api/system/qqdesk",{op:"companion-models",bot:data.bot,owner:data.owner,base_url:base,key},{acceptErrors:true});
      if(!r.success||!r.choices)throw Error(r.message||"服务未返回模型列表");
      const c=r.choices;
      const listed=new Set(Object.values(c).flat());
      const other=r.models.filter(id=>!listed.has(id));
      setModels({...c,other});
      const found=[["model","对话"],["image_model","图像"],["audio_model","识别"],["tts_model","合成"]]
        .filter(([k])=>c[k]?.length).map(([k,label])=>label+" "+c[k].length);
      if(other.length)found.push("其他 "+other.length);
      setFetchMsg("已读取 "+r.models.length+" 个模型 · "+(found.join("  /  ")||"没有匹配项，可手动填写"));
    }catch(e){setFetchMsg("读取失败 · "+(e.message||"请稍后重试"));}
    finally{setBusy(false);}
  }
  function edit(setter,source=false){
    return e=>{
      setter(e.target.value);setDirty(true);setSaveMsg("");
      if(source){setModels({});setFetchMsg("");}
    };
  }
  function modelField(label,kind,value,setter){
    const options=models[kind]||[];
    return h("div",{className:"ld-model"},
      h("label",null,label,h("input",{"aria-label":label,placeholder:kind==="model"?"输入对话模型 ID":"留空关闭，可手动输入 ID",
        value,onChange:edit(setter),disabled:busy,spellCheck:false,autoComplete:"off"})),
      options.length>0&&h("select",{"aria-label":label+"列表",value:options.includes(value)?value:"",disabled:busy,onChange:edit(setter)},
        h("option",{value:"",disabled:true},"选择模型（"+options.length+"）"),
        ...options.map(id=>h("option",{key:id,value:id},id))));
  }
  function save(e){
    e.preventDefault();
    if(busy)return;
    setSaveMsg("正在保存并核对…");
    return run("companion-save",{provider,base_url:base,model,api_protocol:protocol,thinking,image_model:imageModel,audio_model:audioModel,
      tts_model:ttsModel,memory_days:memoryDays===""?null:Number(memoryDays),web,key},"梦幻精灵配置已保存。");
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
            if(policy.since||confirm("每天零点读取 "+g.id+" 前一天可见聊天，文字交给模型服务总结，将摘要、匿名短句、活跃时段和发言榜发回本群？"))
              choose("daily",{value:policy.since?"关":"开"});
          })),
          hint("北京时间 00:00 发送《灵灯夜话》。本地排版，文字总结含话题、匿名金句与随笔。活跃时段和发言榜按可见记录统计，图片和语音只计条数。无发言时跳过。"),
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
  return h(y,{title:"QQ 群管理",actions:btn("刷新",()=>{if(!dirty||confirm("放弃未保存的模型修改并重新读取？"))run("list")})},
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
        h("details",{className:"ld-ai",id:"lingdeng-ai"},
          h("summary",null,"梦幻精灵 · QQ 专用 AI",h("span",null,dirty?"待保存":data.companion?.model||"设置模型")),
          h("form",{onSubmit:save,autoComplete:"off"},
            hint("仅用于梦幻精灵。管理 QQ 可以直接私聊，群聊需开启问答并 @机器人。"),
            h("div",{className:"ld-connect"},
              h("label",null,"提供商",h("input",{"aria-label":"提供商",placeholder:"OpenAI 兼容",value:provider,disabled:busy,onChange:edit(setProvider)})),
              h("label",null,"API 地址",h("input",{"aria-label":"API 地址",placeholder:"https://…/v1",value:base,disabled:busy,spellCheck:false,onChange:edit(setBase,true)})),
              h("label",null,"API 协议",h("select",{"aria-label":"API 协议",value:protocol,disabled:busy,onChange:edit(setProtocol,true)},
                h("option",{value:"chat_completions"},"OpenAI Chat Completions"),h("option",{value:"responses"},"OpenAI Responses"))),
              h("label",null,"API 密钥",h("input",{"aria-label":"API 密钥",type:"password",autoComplete:"new-password",placeholder:"原地址留空沿用",value:key,disabled:busy,onChange:edit(setKey,true)}))),
            line(btn("获取模型列表",loadModels,false,!base.trim()),h("span",{role:fetchMsg.startsWith("读取失败")?"alert":"status"},fetchMsg||"按用途显示可选模型，获取列表不会改变已填内容。")),
            h("div",{className:"ld-fields"},
              modelField("对话模型","model",model,setModel),
              modelField("图像生成与编辑","image_model",imageModel,setImageModel),
              modelField("语音识别","audio_model",audioModel,setAudioModel),
              modelField("语音合成","tts_model",ttsModel,setTtsModel)),
            !!models.other?.length&&h("details",{className:"ld-other-models"},
              h("summary",null,"其他模型（"+models.other.length+"）"),
              hint("这里包括其他用途和未识别的型号。如已确认支持对话，可手填模型 ID。"),
              h("div",{style:{overflowWrap:"anywhere"}},models.other.join(" · "))),
            hint("对话支持 DeepSeek、Claude、Gemini、GPT 等。列表按服务标记与名称分类，实际可用性取决于服务。"),
            h("div",{className:"ld-options"},
              h("label",null,"思考等级",h("select",{"aria-label":"思考等级",disabled:busy,value:thinking,onChange:edit(setThinking)},
                ...[["none","默认"],["low","低"],["medium","中"],["high","高"]].map(([id,title])=>h("option",{key:id,value:id},title+" · "+id)))),
              h("label",null,"短期记忆天数",h("input",{"aria-label":"短期记忆天数",disabled:busy,type:"number",min:0,max:365,required:true,value:memoryDays,onChange:edit(setMemoryDays)})),
              toggle("联网搜索",web,()=>{setWeb(!web);setDirty(true);setSaveMsg("");})),
            hint("记忆天数受全局保留期限限制。GPT 和 o 系列可设置思考等级，其他模型使用服务默认值。"),
            h("div",{className:"ld-save"},
              h("button",{type:"submit",className:"console-button is-primary",disabled:busy},"保存梦幻精灵配置"),
              h("span",{role:saveMsg.startsWith("保存失败")?"alert":"status"},saveMsg||(dirty?"修改尚未保存":""))))),
        h("details",{className:"ld-soul",open:false},
          h("summary",null,"梦幻精灵 · SOUL 人格与学习",h("span",null,(data.companion?.soul_revisions||[]).length+" 个历史版本")),
          hint("灵魂只属于当前主 QQ，和 Hermes / 飞书隔离。管理 QQ 私聊可发送「学习 内容」或「联网学习 公开主题」。精灵会自行判断接受或拒绝，接受后会写入这里。建议先核对历史与来源，再手动编辑。"),
          h("label",null,"当前 SOUL",h("textarea",{"aria-label":"SOUL 人格",value:soul,disabled:busy,maxLength:6000,rows:12,spellCheck:false,onChange:e=>setSoul(e.target.value),style:{...field,width:"100%",resize:"vertical",lineHeight:1.65}})),
          line(btn("保存人格",()=>run("soul-save",{soul},"SOUL 人格已保存。"),true,!soul.trim()),
            btn("恢复默认人格",()=>{if(confirm("用默认人格替换当前 SOUL？现有内容会保留在历史版本中。"))void run("soul-reset",{},"已恢复默认人格。");})),
          (data.companion?.soul_revisions||[]).length>0&&h("details",null,
            h("summary",null,"人格版本历史（最多 20 条）"),
            h("ol",{className:"ld-soul-history"},...(data.companion.soul_revisions||[]).map(r=>h("li",{key:r.id},
              h("span",null,new Date(r.created*1000).toLocaleString()+" · "+r.source+" · "+r.preview),
              btn("恢复此版",()=>{if(confirm("恢复该历史版本？当前内容会进入历史。"))void run("soul-restore",{revision:r.id},"已恢复历史人格。");})))))),
        hint("管理 QQ 直接私聊精灵，发送 #群管 查看命令。用 /hermes 加问题单独找 Hermes。已绑定的 Hermes 私聊可发送 /qq 管理 群管。下方为原有的 NeroNet 动作档案。")
      )));
}
