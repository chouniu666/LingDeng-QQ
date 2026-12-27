import asyncio
import contextlib
import hmac
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from pathlib import Path

from .automation import Automation
from .accounts import account, registry, PrivateAccounts, SECOND
from .commands import Commands, send
from .companion import Companion, PendingReview, check_input, WZYP_RISK, _without_urls
from .search import SearchReply, intent
from .harness import run as harness_run
from .core import Refused, Rejected, Unavailable

GREETINGS = (
    "欢迎入群，给你留了个前排座！👋", "长安又多了一位少侠，欢迎呀！🏮",
    "新朋友来啦，进来坐坐，喝杯茶 🍵", "叮，队伍里多了位新伙伴！🎉",
    "欢迎欢迎，祝你今天挖宝出好货！🍀", "有缘同游三界，来打个招呼吧～🌙",
    "新伙伴你好呀，聊游戏还是唠家常都行 😄", "给新朋友递个包子，路上辛苦啦！🥟",
)


def model_failure(error):
    """Return a safe, actionable reply without exposing endpoint credentials."""
    if isinstance(error, urllib.error.HTTPError):
        status = error.code
        if status in (401, 403):
            if error.url and error.url.endswith("/responses"):
                return f"服务商拒绝了 OpenAI Responses WebSocket 连接（HTTP {status}）。请确认服务商已为此账号开放 Responses WebSocket 权限。"
            return "模型服务拒绝了请求，请检查灵灯 QQ 面板中的 API 密钥和模型权限。"
        if status == 429:
            return "模型服务当前限流或额度不足，请稍后重试或检查服务额度。"
        if status >= 500:
            # OpenAI-compatible gateways often return a structured error body.
            # Only interpret known machine-readable codes here. Do not echo
            # arbitrary upstream text, which could contain private data.
            try:
                payload = json.loads(error.read(16_384).decode("utf-8", "replace"))
                detail = payload.get("error", {}) if isinstance(payload, dict) else {}
                code = detail.get("code") if isinstance(detail, dict) else None
            except (OSError, ValueError, AttributeError):
                code = None
            if code == "system_cpu_overloaded":
                return "模型服务主机当前 CPU 过载，暂时拒绝生成。请等负载下降后重试，或检查 10.0.0.200:3000 所在服务的 CPU 占用。"
            return f"模型服务暂时异常（HTTP {status}），已自动重试；请检查上游服务状态。"
        return f"模型服务返回 HTTP {status}，请检查 API 地址和模型配置。"
    if isinstance(error, (TimeoutError, urllib.error.URLError, ConnectionError)):
        return "暂时连接不上模型服务，请检查服务状态和网络后重试。"
    if isinstance(error, Unavailable):
        return "问答模型暂不可用，请检查灵灯 QQ 面板中的对话模型、API 地址和密钥。"
    return "问答暂时失败，请稍后重试；管理者可查看机器人日志中的 companion response 记录。"


def companion_error_log_detail(error):
    """Expose only stable, non-secret Responses protocol error codes in logs."""
    if not isinstance(error, RuntimeError):
        return ""
    message = str(error)
    if re.fullmatch(r"Responses WebSocket (?:error|failed)(?:: [A-Za-z0-9_.-]{1,80})?", message):
        return message
    return ""


def welcome(template, previous=None):
    choices = [s.strip() for s in re.split("[|｜]", template or "") if s.strip()]
    if not choices:
        choices = list(GREETINGS)
    elif len(set(choices))==1:
        choices = [choices[0]+" "+emoji for emoji in ("👋","🎉","🍵","🌻","✨","🍀")]
    return secrets.choice([s for s in choices if s!=previous] or choices)


def image_prompt(text):
    """Return the full request when the user clearly asks to create an image."""
    value = text.strip()
    if not value:
        return None
    if re.search(r"(?:有没有|是否有|怎么|如何|为什么|为啥|支持不支持|有无).{0,12}(?:生图|画图|生成.{0,8}(?:图片|图像|照片)|(?:图片|图像|照片).{0,8}生成)", value):
        return None
    if re.match(r"^(?:请|帮我|给我|麻烦|替我)?\s*(?:画图|生图|绘图|做图|画|绘制|生成|创作|制作|做|出)\s*(?:(?:一张|一幅|一个|个|一下|一画)\s*)?(?:图片|图像|照片|相片|海报|插画|头像|壁纸|封面|配图|图画)?\s*$", value):
        return ""
    if re.match(r"^(?:画图|生图|绘图|做图)(?:[：:，,\s]|$)", value):
        return re.sub(r"^(?:画图|生图|绘图|做图)[：:，,\s]*", "", value).strip()
    image = r"(?:图片|图像|照片|相片|海报|插画|头像|壁纸|封面|配图|图画|画面|画|图)"
    create = r"(?:画|绘制|生成|创作|制作|做|出)"
    if re.search(create + r".{0,48}" + image + r"|" + image + r".{0,32}" + create, value):
        return value
    if re.search(r"(?:请|帮我|给我|麻烦|替我)?\s*(?:画|绘制)\s*(?:一张|一幅|一个|个)\s*", value):
        return value
    if (re.search(r"(?:来|给我|我要|我想要|想要|需要).{0,40}" + image, value)
            and not re.search(r"(?:看|查看|找|搜索|现成|已有)", value)):
        return value
    return None


HEALTH = Path("/state/health")
BIND = "172.23.0.3"
PEER = "172.23.0.2"


def incoming(desk, event):
    if (event.get("neronet_backfill") or str(event.get("self_id")) != desk.bot or not isinstance(event.get("time"),int)
            or not -30<=time.time()-event["time"]<=120):
        return
    g, uid = str(event.get("group_id","")), str(event.get("user_id",""))
    if event.get("post_type")=="notice" and desk.enabled(g):
        kind = event.get("notice_type")
        if uid == desk.bot and (kind=="group_decrease" or
                                kind=="group_admin" and event.get("sub_type")=="unset"):
            return ("pause",g,uid,"",str(event["time"]))
        if kind=="group_increase" and uid!=desk.bot and "欢迎" in desk.config(g)["flags"]:
            return ("welcome",g,uid,"",str(event["time"]))
        return
    sender = event.get("sender")
    if (event.get("post_type")!="message" or not isinstance(sender,dict) or
            str(sender.get("user_id"))!=uid or not re.fullmatch("[1-9][0-9]{4,11}",uid) or uid==desk.bot):
        return
    kind = (event.get("message_type"),event.get("sub_type"))
    if kind==("private","friend") and uid==desk.owner and not g:
        g = None
    elif kind!=("group","normal") or event.get("anonymous") or not desk.enabled(g):
        return
    mid = str(event.get("message_id",""))
    parts = event.get("message")
    if not re.fullmatch("-?[0-9]{1,22}",mid) or not isinstance(parts,list) or len(parts)>32:
        return
    if g:
        while parts and isinstance(parts[0],dict) and parts[0].get("type") in ("reply", "text"):
            if parts[0].get("type")=="reply":
                if not isinstance(parts[0].get("data"),dict):
                    return
                parts=parts[1:]
                continue
            data=parts[0].get("data")
            if not isinstance(data,dict) or not isinstance(data.get("text"),str) or data["text"].strip():
                return
            parts=parts[1:]
        if (not parts or not isinstance(parts[0],dict) or parts[0].get("type")!="at"
                or not isinstance(parts[0].get("data"),dict) or str(parts[0]["data"].get("qq"))!=desk.bot):
            return
        parts=parts[1:]
    text = ""
    media = []
    for item in parts:
        if not isinstance(item,dict) or not isinstance(item.get("data"),dict):
            return
        data = item["data"]
        if item.get("type")=="text" and isinstance(data.get("text"),str):
            text += data["text"]
        elif item.get("type")=="at" and g and re.fullmatch("[1-9][0-9]{4,11}",str(data.get("qq"))):
            if not text.strip() or str(data["qq"])==desk.bot:
                return
            text += " "+str(data["qq"])+" "
        elif item.get("type") in ("image", "face", "record"):
            if len(media) >= 4:
                return
            media.append({"type": item["type"], "data": {k:data[k] for k in ("url","file","id","format","md5") if isinstance(data.get(k),(str,int))}})
        elif item.get("type")=="reply":
            continue
        else:
            return
    text = text.strip()
    # Private management QQ messages may be ordinary companion questions.
    # A leading # remains reserved for explicit commands and #精灵.
    if (text or media) and len(text)<=800 and (g is None or not text.startswith(("#","＃"))):
        return ("message",g,uid,text,mid,media)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def complete(prompt,question,limit=1200):
    cfg = json.loads(Path("/config/model.json").read_text())
    base = str(cfg.get("base_url") or "http://10.0.0.200:3000/v1").rstrip("/")
    if not urllib.parse.urlsplit(base).path:
        base += "/v1"
    body = dict(model=cfg["model"],messages=[
        {"role":"system","content":prompt},
        {"role":"user","content":question}],stream=False,max_completion_tokens=limit)
    req = urllib.request.Request(base+"/chat/completions",
        headers={"Authorization":"Bearer "+cfg["key"],"Content-Type":"application/json"},
        data=json.dumps(body).encode())
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with client.open(req,timeout=45) as response:
        result = json.loads(response.read(512000))["choices"][0]["message"]["content"]
    if not isinstance(result,str) or not result.strip():
        raise Unavailable()
    return result.strip()


def answer(question):
    return "答 · " + complete("你在 QQ 群中做单轮问答。简短清晰作答。你不能查看聊天记录、调用工具或执行管理操作。",question)[:1400]


class Service:
    def __init__(self, cfg, db="/state/desk.db", *, secondary=False, other=None):
        self.secondary=secondary
        self.other=other
        self.health=Path("/state2/health") if secondary else HEALTH
        self.token = cfg["token"]
        self.secret = cfg["hermes"]
        self.accounts = PrivateAccounts(cfg["bot"],cfg["owner"],second=other.desk.bot if other else None)
        self.ws = None
        self.desk = Commands(db,cfg,self.call,SECOND if secondary else Path('/control'))
        self.companion = Companion(self, db.rsplit("/",1)[0]+"/companion-"+self.desk.bot+".db")
        if db.startswith("/state"):
            self.desk.share_budget("/state/ad-budget.db")
        self.auto=Automation(self,complete)
        self.lock = asyncio.Lock()
        self.pending, self.asking = {}, {}
        self.greeted = {}
        self.last_welcome = {}
        self.reviews = {}
        self.review_cooldown = {}
        self.seen = deque(maxlen=4096)
        # Keep every accepted @ mention in order. The worker and per-group job
        # chains provide the backpressure without silently dropping questions.
        self.queue = asyncio.Queue()
        self.online = 0
        self.desk.panel=5101 if secondary else 5099

    def overview(self):
        if self.secondary:
            return account(self.desk.bot,{},root=SECOND)
        result=account(self.desk.bot,{})
        with contextlib.suppress(OSError,ValueError,Unavailable):
            result["companion"]=self.companion.settings()
        if self.other:
            status=self.accounts.other()
            status["online"]=status["running"] and time.time()-self.other.online<100
            result["secondary"]=status
        return result

    async def console(self,reader,writer,web=False):
        result = None
        try:
            peer = writer.get_extra_info("peername")[0]
            if web:
                # The reverse proxy already checked the logged-in operator, origin and size.
                if peer != "172.23.0.4":
                    return
                header = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"),4)
                change = header.startswith(b"POST /session HTTP/1.1\r\n")
                if not change and not header.startswith(b"POST /control HTTP/1.1\r\n"):
                    return
                lengths = re.findall(br"(?im)^content-length: *([0-9]+)\r$",header)
                if len(lengths)!=1 or not 1<=int(lengths[0])<=8192:
                    return
                req = json.loads(await asyncio.wait_for(reader.readexactly(int(lengths[0])),4))
                if not isinstance(req,dict):
                    return
                if change:
                    if self.secondary:
                        if req.get("op")=="start":
                            raise Refused("请在主面板启动副号。")
                        result=account(self.desk.bot,req,change=True,root=SECOND,secondary=True)
                    else:
                        result=self.accounts.change(req)
                elif req.get("op")=="account":
                    result=self.overview()
                else:
                    if req.get("op")!="list" and req.get("bot")!=self.desk.bot:
                        raise Refused("账号已变更，请刷新后核对机器人。")
                    op=req.get("op")
                    if op in ("life","companion-save","companion-models","soul-save","soul-restore","soul-reset") and req.get("owner")!=self.desk.owner:
                        raise Refused("管理 QQ 已变更，请刷新。")
                    if op=="companion-models":
                        result=await asyncio.to_thread(self.companion.models,req)
                    else:
                        async with self.lock:
                            if op in ("life","companion-save","soul-save","soul-restore","soul-reset"):
                                if req.get("owner")!=self.desk.owner:
                                    raise Refused("管理 QQ 已变更，请刷新。")
                                if op=="life":
                                    if self.secondary and req.get("feature")!="auto":
                                        raise Refused("仅主号支持主动联系。")
                                    self.companion.life.set(req.get("feature"),req.get("value"))
                                elif op=="companion-save":
                                    saved=self.companion.configure(req)
                                elif op=="soul-save":
                                    saved=self.companion.set_soul(req.get("soul"),"console")
                                elif op=="soul-restore":
                                    saved=self.companion.restore_soul(req.get("revision"))
                                else:
                                    from .companion import PERSONA
                                    saved=self.companion.set_soul(PERSONA,"reset")
                                result=self.desk.overview()
                                result['companion']=saved if op.startswith("soul-") or op=="companion-save" else result.get("companion")
                            else:
                                result=await self.desk.console(req)
                            if op in ("retention","owner"):
                                self.companion.life.version+=1
                                self.companion.life.limit=self.desk.days()
                                self.companion.cleanup()
                            result["life"]=dict(self.companion.life.options(),primary=not self.secondary)
                            if op!="companion-save":
                                with contextlib.suppress(OSError,ValueError,Unavailable):
                                    result["companion"]=self.companion.settings()
            else:
                if peer != "172.23.0.1":
                    return
                env = json.loads(await asyncio.wait_for(reader.readline(),3))
                if not hmac.compare_digest(self.secret,env["secret"]):
                    return
                req = env["body"]
                if req.get("op")=="accounts":
                    result = self.overview()
                else:
                    via, txt = req["via"], req["cmd"]
                    if via not in ("neronet","feishu") or not isinstance(txt,str) or not 1<=len(txt)<=800:
                        return
                    tool = req.get("tool") is not False
                    if txt.split()[:1]==["账号"]:
                        reply=self.accounts.run(via,txt,tool,time.time()-self.online<100,
                                                bool(self.other and time.time()-self.other.online<100))
                    elif txt.split()[:1]==["副"]:
                        if not self.other or not (SECOND/"running").exists():
                            raise Refused("副号已关闭。请先发送 /qq 启动副号。")
                        sub=txt.split(maxsplit=1)
                        cmd=sub[1] if len(sub)>1 else "群管"
                        async with self.other.lock:
                            if cmd.startswith("群列表"):
                                from .core import page
                                groups=await self.other.desk.groups()
                                pg=cmd.split()[1:] or ["1"]
                                reply=page([f"{n} · {g}" for g,n in groups.items()],pg[0])
                            else:
                                reply=await self.other.desk.hermes(via,cmd,tool)
                            if reply:
                                reply="副号 "+self.other.desk.bot+"\n"+re.sub(r"(?<!\S)#(?=[\u4e00-\u9fff])","/qq 副 ",reply)
                    else:
                        async with self.lock:
                            reply = await self.desk.hermes(via,txt,tool)
                    result = dict(reply=reply or "请发送 /qq 管理 群管 查看命令。")
            result.update(success=True, online=time.time()-self.online<100)
        except Refused as e:
            result = dict(success=False,message=str(e))
        except Exception as e:
            print("settings", type(e).__name__)
            result = dict(success=False,message="无法核验，请检查 QQ 在线状态和动作权限。")
        finally:
            if result is not None:
                body=json.dumps(result,ensure_ascii=False).encode()+b"\n"
                if web:
                    writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/json; charset=utf-8\r\nConnection: close\r\n"
                                 + f"Content-Length: {len(body)}\r\n\r\n".encode())
                writer.write(body)
                with contextlib.suppress(OSError):
                    await writer.drain()
            writer.close()

    async def auth(self,ws,request):
        fields = request.headers.get_all("Authorization")
        if (request.path!="/onebot" or ws.remote_address[0]!=PEER
                or len(fields)!=1 or not hmac.compare_digest(fields[0].encode(),("Bearer "+self.token).encode())
                or request.headers.get_all("Origin")
                or request.headers.get_all("X-Self-ID") not in ([],[self.desk.bot])):
            return ws.respond(403,"Forbidden")

    async def call(self,action,**params):
        if not self.ws:
            raise Unavailable()
        echo = secrets.token_hex(16)
        fut = self.pending[echo] = asyncio.get_running_loop().create_future()
        try:
            await self.ws.send(json.dumps(dict(action=action,params=params,echo=echo)))
            result = await asyncio.wait_for(fut,25)
            if result.get("status")=="ok" and result.get("retcode")==0:
                return result.get("data")
            print("action rejected",action)
            raise Rejected()
        except Rejected:
            raise
        except Exception as e:
            print("action unavailable",action,type(e).__name__)
        finally:
            self.pending.pop(echo,None)
        raise Unavailable()

    async def probe(self):
        try:
            groups = await self.desk.groups()
            print("read-only group check OK, count",len(groups))
            if any(item["policy"]["enforce"] for item in self.desk.listed() if item["active"]):
                print("read-only QQ level check",bool(await self.auto.account_level(self.desk.bot)))
        except Exception as e:
            print("group check",type(e).__name__)

    async def receive(self,ws):
        if self.ws:
            return
        self.ws = ws
        print("client attached")
        checked = False
        try:
            async for raw in ws:
                try:
                    e = json.loads(raw)
                except (ValueError,RecursionError):
                    continue
                if not isinstance(e,dict):
                    continue
                echo = e.get("echo")
                if isinstance(echo,str) and echo in self.pending:
                    if not self.pending[echo].done():
                        self.pending[echo].set_result(e)
                elif e.get("meta_event_type")=="heartbeat" and str(e.get("self_id"))==self.desk.bot:
                    if (e.get("status") or {}).get("online") is True:
                        self.online=time.time()
                        self.health.touch()
                        if not checked:
                            checked=True
                            asyncio.create_task(self.probe())
                    else:
                        self.online=0
                        self.health.unlink(missing_ok=True)
                else:
                    if e.get("post_type")=="ad_candidate":
                        self.auto.candidate(e)
                        continue
                    item = incoming(self.desk,e)
                    if item:
                        print("message accepted",item[0],"group" if item[1] else "private",
                              "queue",self.queue.qsize()+1)
                        self.enqueue(item,e["time"])
                    elif (e.get("post_type")=="message" and e.get("message_type")=="group"
                          and any(isinstance(p,dict) and p.get("type")=="at"
                                  and isinstance(p.get("data"),dict)
                                  and str(p["data"].get("qq"))==self.desk.bot
                                  for p in (e.get("message") or []))):
                        print("group mention ignored by inbound filter")
        except Exception as e:
            print("connection ended",type(e).__name__)
        finally:
            self.ws=None
            self.online=0
            self.health.unlink(missing_ok=True)
            self.desk.pending.clear()
            self.reviews.clear()
            for f in list(self.pending.values()):
                if not f.done():
                    f.set_exception(Unavailable())

    def enqueue(self,item,stamp):
        kind,g,u,txt,mid,*rest=item
        key=(kind,g,u,mid)
        if key in self.seen:
            return
        self.seen.append(key)
        if kind=="pause":
            self.desk.pause(g,"机器人离群或失去管理权限")
            return
        now=time.monotonic()
        if not g and u==self.desk.owner:
            self.companion.life.touch("private:"+u,txt,int(time.time()))
        if kind=="welcome":
            if now-self.greeted.get((g,u),-100)<60:
                return
            self.greeted={k:t for k,t in self.greeted.items() if now-t<60}
            self.greeted[g,u]=now
        self.queue.put_nowait((self.ws,stamp,item))

    async def request_review(self, g, u, question):
        # Called under the service lock after a fresh permission check. No raw
        # conversation, attachments, customer identity or order details go to DM.
        owner = self.desk.owner
        if (not g or u==owner or self.secondary or not self.companion.life.options()["initiative"]
                or re.search(r"不要转|别转|别发|不要发|保密|隐私|不用问|别问|不必问|不要问",question)):
            return ""
        now=time.monotonic()
        self.reviews={k:v for k,v in self.reviews.items() if v[0]>now and v[1]==owner}
        self.review_cooldown={k:t for k,t in self.review_cooldown.items() if t>now}
        if (g,u) in self.review_cooldown or len(self.reviews)>=24 or sum(v[2]==g for v in self.reviews.values())>=5:
            return ""
        subject=_without_urls(question)
        labels=re.findall(r"(?i)Plus|Codex|GPT|Pro(?:100|200)?|中转站|兑换卡|订阅|发票|补差|优惠|折扣|退款|退换|质保|售后|开票|价格|标价|资格|续费|地区|库存|有货|故障|适用条件|时长|期限|叠加|升级|购买|套餐",subject)
        topic="、".join(dict.fromkeys(labels[:6])) or "公开商品条款"
        code=secrets.token_hex(4)
        self.review_cooldown[g,u]=now+300
        try:
            await send(self.call,None,owner,f"卡网待核实 {code} · 群 {g}\n咨询主题：{topic}。请核对群中问题。\n30 分钟内私聊我「客服回复 {code} 可公开的答复」将发回原群。发送「客服取消 {code}」可关闭。")
        except (Unavailable,Refused):
            return " 暂时没能确认人工通知是否送达。"
        self.reviews[code]=(now+1800,owner,g,u)
        return f" 已私聊管理 QQ 核实，编号 {code}。"

    async def resolve_review(self, owner, prompt):
        parts=prompt.split(maxsplit=2)
        cancel=parts[0]=="客服取消"
        if len(parts)!=(2 if cancel else 3):
            return "请发「客服回复 编号 可公开的内容」或「客服取消 编号」。"
        code=parts[1].lower()
        row=self.reviews.get(code)
        if not row or row[1]!=owner or owner!=self.desk.owner or row[0]<=time.monotonic():
            return "编号无效、已处理或已过期。"
        _,_,group,user=row
        if cancel:
            del self.reviews[code]
            return "已取消，未向群里发送。"
        body=parts[2].strip()
        check_input(body)
        if len(body)>360 or WZYP_RISK.search(body) or re.search(r"卡密|令牌|付款凭证|订单号|\d{5,}|@|https?://|\[CQ:|二维码|邮箱|手机号|凭证|授权码",body,re.I):
            return "请只写 360 字以内可公开的答复，不要包含个人信息、链接或凭证。"
        if not self.desk.enabled(group):
            return "原群已停管，未发送。"
        _,rows=await self.desk.live(group,"问答")
        if (user not in rows or owner!=self.desk.owner or row[0]<=time.monotonic()
                or not self.companion.life.options()["initiative"]):
            return "权限、成员或有效期已变化，未发送。"
        del self.reviews[code]  # An uncertain delivery must not be retried automatically.
        try:
            await send(self.call,group,user,f"客服答复 · {code}\n{body}")
        except (Unavailable,Refused):
            return "未确认是否送达，请查看原群。为避免重复发送，编号已关闭。"
        return f"答复 {code} 已发回原群。"

    async def model(self,g,u,q,connection,media=(),search=False,voice=False):
        owner=self.desk.owner
        review=False
        try:
            try:
                prepared=[]
                for item in media:
                    if item.get("type")=="record":
                        file=(item.get("data") or {}).get("url") or (item.get("data") or {}).get("file")
                        if not isinstance(file,str) or not file.startswith(("https://","base64://")):
                            raise Refused("没能读取这段语音，发文字给我吧。")
                        transcript=await asyncio.to_thread(self.companion.transcribe_qq,file)
                        q=(q+"\n语音识别文字："+transcript).strip()
                    else:
                        prepared.extend(await asyncio.to_thread(self.companion.convert_media,item))
                scope=self.companion.scope(g,u)
                answer=await asyncio.to_thread(self.companion.complete,scope,q,prepared,search)
                search_images=list(answer.images) if isinstance(answer,SearchReply) else []
                review=isinstance(answer,PendingReview) and not media and not voice
                if review:
                    reply=str(answer)
                elif voice:
                    audio=await asyncio.to_thread(self.companion.speech,answer)
                    reply=[{"type":"text","data":{"text":answer}},{"type":"record","data":{"file":audio}}]
                else:
                    reply=await asyncio.to_thread(self.companion.decorate,scope,q,str(answer))
                    if search_images:
                        parts=reply if isinstance(reply,list) else [{"type":"text","data":{"text":reply}}]
                        reply=parts+[
                            {"type":"image","data":{"file":image}}
                            for image in search_images
                        ]
            except Refused as e:
                reply=str(e)
            except Exception as e:
                status = e.code if isinstance(e, urllib.error.HTTPError) else ""
                detail = companion_error_log_detail(e)
                print("companion response",type(e).__name__,status,detail)
                reply=model_failure(e)
            async with self.lock:
                if self.ws is connection:
                    allowed=u==self.desk.owner
                    if g:
                        _,rows=await self.desk.live(g,"问答")
                        allowed=u in rows
                    if allowed:
                        if review and g and owner==self.desk.owner:
                            reply+=await self.request_review(g,u,q)
                            _,rows=await self.desk.live(g,"问答")
                            if u not in rows or self.ws is not connection:
                                return
                        await send(self.call,g,u,reply)
        except (Unavailable,Refused):
            pass
        finally:
            pass

    async def dispatch(self, ws, item):
        kind,g,u,txt,mid,*extra=item
        key=g or "private:"+u
        media=extra[0] if extra else []
        if kind=="welcome":
            c,rows=await self.desk.live(g,"欢迎")
            if u in rows:
                message=welcome(c["welcome"],self.last_welcome.get(g))
                self.last_welcome[g]=message
                return message
            return
        if not g:
            if u!=self.desk.owner or txt.startswith("/"):
                return
            if txt.split()[:1] in (["客服回复"],["客服取消"]):
                return await self.resolve_review(u,txt)
            if txt.startswith(("#","＃")):
                if not re.match(r"^[#＃]精灵(?:\s|$)",txt):
                    return await self.desk.command(g,u,txt)
                txt=txt[1:]
        else:
            # Image requests must bypass the text-command path. That path
            # reserves an AI quota slot before image intent is detected.
            candidate = re.sub(r"^(?:问|精灵)\s+", "", txt or "").strip()
            image_request = image_prompt(candidate)
            if image_request is not None:
                _,rows=await self.desk.live(g,"问答")
                if u not in rows:
                    raise Refused("当前无法核验你在群内的问答权限，请稍后再试。")
                if not self.companion.settings().get("image_model"):
                    return "生图模型尚未配置。请管理 QQ 在灵灯 QQ 面板的「梦幻精灵」设置中填写图像模型后再试。"
                if not image_request:
                    return "想画什么？请补充画面内容，例如「画图 一只在月光下的橘猫」。"
                txt=candidate
            else:
                result=await self.desk.command(g,u,txt or "请分析附件。")
                if not isinstance(result,tuple):
                    return result
                txt=result[1]
        prompt=re.sub(r"^精灵(?:\s+|$)","",txt).strip()
        parts=prompt.split(maxsplit=1)
        action=parts[0] if parts else ""
        arg=parts[1] if len(parts)>1 else ""
        c=self.companion
        scope=c.scope(g,u)
        check_input(prompt)
        lesson=re.match(r"^(联网学习|学习|进化)\s*[:：]?\s*(.*)$",prompt,re.S)
        if lesson:
            if g:
                return "灵魂学习只接受管理 QQ 私聊，请直接私聊我。"
            if not lesson.group(2).strip():
                return "把要学习的内容写在「学习」或「联网学习」后面。"
            return await asyncio.to_thread(c.learn_soul,lesson.group(2),lesson.group(1)=="联网学习")
        if not g and prompt in ("别主动找我","暂停主动联系","恢复主动联系") and not self.secondary:
            on=prompt=="恢复主动联系"
            c.life.set("initiative",on)
            return "好，有合适的事再找你。" if on else "好，先不打扰你了。"
        if action=="记住" and arg:
            return c.remember(scope,arg)
        if action=="忘记":
            return c.forget(scope,arg)
        if action in ("记忆列表","记忆","整理记忆"):
            c.cleanup()
            values=["固定 · "+v for _,v in c.memory(scope)]+[k+" · "+v for k,v in c.life.facts(scope)]
            return "当前记忆\n"+"\n".join(values) if values else "当前会话没有长期记忆。"
        if not g and prompt in ("停止自动记忆","恢复自动记忆"):
            on=prompt=="恢复自动记忆"
            c.life.set("auto",on)
            return "自动记忆已恢复。" if on else "已暂停自动记忆和主动联系，原有笔记保留至到期。"
        if action=="开发":
            if not g:
                return await asyncio.to_thread(harness_run,arg or "状态")
            return
        image_request=image_prompt(prompt)
        if image_request is not None:
            if not c.settings().get("image_model"):
                return "生图模型尚未配置。请管理 QQ 在灵灯 QQ 面板的「梦幻精灵」设置中填写图像模型后再试。"
            if not image_request:
                return "想画什么？请补充画面内容，例如「画图 一只在月光下的橘猫」。"
            job=self.image(g,u,image_request,ws)
        elif action=="改图" and arg and media:
            job=self.image_edit(g,u,arg,ws,media)
        elif prompt or media:
            q=arg if action in ("语音","看图","听语音") else prompt
            job=self.model(g,u,q or "请分析附件。",ws,media,search=intent(q),voice=action=="语音")
        else:
            return "直接发消息就好。可以看图、听语音、画图、联网，也能查看记忆列表或忘记指定内容。"
        previous=self.asking.get(key)

        async def run_after_previous():
            if previous:
                with contextlib.suppress(Exception, asyncio.CancelledError):
                    await previous
            try:
                print("job started", "image" if image_request is not None else "companion",
                      "group" if g else "private")
                await job
            except Exception as e:
                print("job failed", type(e).__name__)
            finally:
                if self.asking.get(key) is asyncio.current_task():
                    self.asking.pop(key,None)

        self.asking[key]=asyncio.create_task(run_after_previous())

    async def worker(self):
        while True:
            ws,stamp,item=await self.queue.get()
            kind,g,u,*_=item
            try:
                async with self.lock:
                    if ws is not self.ws or (g and not self.desk.enabled(g)):
                        continue
                    try:
                        reply=await self.dispatch(ws,item)
                    except Refused as e:
                        reply=str(e) or "请求未执行。"
                    except Unavailable:
                        reply="当前问答暂时不可用，请稍后重试。"
                    if reply and ws is self.ws and (self.desk.enabled(g) if g else u==self.desk.owner):
                        if g:
                            await self.desk.live(g)
                        await send(self.call,g,u,reply)
            except Exception as e:
                print("command",type(e).__name__)

    async def image(self,g,u,prompt,connection):
        try:
            image=await asyncio.to_thread(self.companion.image,prompt)
            async with self.lock:
                if self.ws is connection and (self.desk.enabled(g) if g else u==self.desk.owner):
                    if g: await self.desk.live(g,"问答")
                    await send(self.call,g,u,[
                        {"type":"image","data":{"file":image}},
                        {"type":"text","data":{"text":"画好了"}},
                    ])
        except Refused as e:
            async with self.lock:
                if self.ws is connection and (self.desk.enabled(g) if g else u==self.desk.owner):
                    await send(self.call,g,u,str(e))
        except Exception:
            async with self.lock:
                if self.ws is connection and (self.desk.enabled(g) if g else u==self.desk.owner):
                    await send(self.call,g,u,"生图服务暂时不可用，请稍后重试或检查图像模型配置。")
        finally:
            pass

    async def image_edit(self,g,u,prompt,connection,media):
        try:
            images=[]
            for item in media:
                images.extend(await asyncio.to_thread(self.companion.convert_media,item))
                if images: break
            if not images:
                raise Refused("请附上一张可读取的图片。")
            image=await asyncio.to_thread(self.companion.image_edit,prompt,images[0])
            async with self.lock:
                if self.ws is connection and (self.desk.enabled(g) if g else u==self.desk.owner):
                    if g: await self.desk.live(g,"问答")
                    caption=self.companion.decorate(self.companion.scope(g,u),"改图","梦幻精灵编辑好了。")
                    parts=caption if isinstance(caption,list) else [{"type":"text","data":{"text":caption}}]
                    parts.append({"type":"image","data":{"file":image}})
                    await send(self.call,g,u,parts)
        except Exception:
            pass
        finally:
            pass


async def main():
    from websockets.asyncio.server import serve
    os.umask(0o077)
    cfg=json.loads(Path("/config/identity.json").read_text())
    seed=cfg["bot"]
    current=registry(seed)["active"]
    db="/state/desk.db" if current==seed else f"/state/desk-{current}.db"
    cfg2=Path("/config2/identity.json")
    other=None
    if cfg2.is_file():
        cfg2=json.loads(cfg2.read_text())
        if cfg2["bot"] in registry(seed)["bots"] or cfg2["bot"]==cfg["owner"]:
            raise Refused("副号不能与主号档案或授权账号相同。")
        other=Service(cfg2,"/state2/desk.db",secondary=True)
        other.health.unlink(missing_ok=True)
    service=Service({**cfg,"bot":current},db=db,other=other)
    service.health.unlink(missing_ok=True)
    async with contextlib.AsyncExitStack() as stack:
        await stack.enter_async_context(await asyncio.start_server(service.console,BIND,16303,limit=8192))
        tasks=[]
        for instance,port in [(service,16302),(other,16312)]:
            if instance is None:
                continue
            async def web(r,w,inst=instance):
                await inst.console(r,w,web=True)
            await stack.enter_async_context(await asyncio.start_server(web,BIND,port+2,limit=8192))
            await stack.enter_async_context(serve(instance.receive,BIND,port,process_request=instance.auth,
                                      compression=None,max_size=2**24,ping_interval=30,ping_timeout=30))
            if not instance.secondary:
                tasks.append(asyncio.create_task(instance.companion.life.clock(instance)))
            tasks.append(asyncio.create_task(instance.worker()))
            tasks.append(asyncio.create_task(instance.auto.clock()))
            tasks.append(asyncio.create_task(instance.auto.worker()))
        print("ready, registered",len(service.desk.listed()))
        try:
            while registry(seed)["active"]==current:
                await asyncio.sleep(1)
                for task in tasks:
                    if task.done():
                        task.result()
                        raise RuntimeError("worker ended")
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
        print("switching account")
