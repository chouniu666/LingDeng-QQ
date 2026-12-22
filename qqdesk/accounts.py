"""Private account controls. Account changes use the fixed cold-start worker."""
import json
import os
import re
import secrets
import time
from pathlib import Path

from .core import Refused, require

LOGIN = "http://192.0.2.10:5099/?qq=login"
ROOT = Path("/control")
SECOND = Path("/control2")


def valid(value):
    return isinstance(value,str) and re.fullmatch(r"[1-9][0-9]{4,10}",value)


def registry(seed, root=ROOT):
    file = root/"registry.json"
    data = json.loads(file.read_text()) if file.exists() else dict(active=seed,bots=[seed])
    bots = data["bots"]
    require(isinstance(bots,list) and all(valid(b) for b in bots) and
            data["active"] in bots and len(bots)==len(set(bots)) and 1<=len(bots)<=32,
            "账号目录异常，已暂停操作。")
    return data


def validate(bot,req,bots,owner):
    op = req.get("op")
    require(req.get("bot")==bot and op in ("logout","clear","switch") and
            (op!="clear" or req.get("confirm")==bot),"请确认当前机器人 QQ 号和操作。")
    if op=="switch":
        target=req.get("target")
        require(valid(target),"请输入完整的机器人 QQ 号。")
        require(target!=bot,"该账号已经是当前机器人。")
        require(target!=owner,"授权私聊账号不能作为机器人。")
        require(target in bots or len(bots)<32,"机器人档案已达到上限。")


def account(bot, req, *, change=False, root=ROOT, owner=None, secondary=False):
    queued, working = root/"request.json", root/"working.json"
    busy = queued.exists() or working.exists()
    data = registry(bot,root)
    require(data["active"]==bot,"账号切换中，请稍后刷新。")
    if not change:
        result = root/"result.json"
        last = json.loads(result.read_text()) if result.exists() else {}
        return dict(bot=bot,bots=data["bots"],busy=busy,last={k:last[k] for k in ("ok","id","op") if k in last})
    if secondary:
        running=(root/"running").is_file()
        allowed=("stop","logout","clear") if running else ("start",)
        require(req.get("bot")==bot and req.get("op") in allowed and
                (req["op"]!="clear" or req.get("confirm")==bot),"请核对副号及运行状态。")
    else:
        validate(bot,req,data["bots"],owner)
    require(not busy,"上次操作还未完成，请稍后刷新。")
    nonce = secrets.token_hex(16)
    payload = dict(bot=bot,op=req["op"],id=nonce)
    if req["op"]=="switch":
        payload["target"]=req["target"]
    tmp = root/("."+nonce)
    try:
        with tmp.open("x") as f:
            json.dump(payload,f)
            if secondary:
                tmp.chmod(0o644)  # shared only inside the two-service control directory
            f.flush()
            os.fsync(f.fileno())
        os.link(tmp,queued)
    except FileExistsError:
        raise Refused("已有操作在进行中。")
    finally:
        tmp.unlink(missing_ok=True)
    return dict(bot=bot,id=nonce,busy=True)


class PrivateAccounts:
    def __init__(self,bot,owner,root=ROOT,second=None,root2=SECOND):
        self.bot,self.owner,self.root=bot,owner,root
        self.pending={}
        self.second,self.root2=second,root2

    def other(self):
        if self.second:
            s=account(self.second,{},root=self.root2)
            s["running"]=(self.root2/"running").is_file()
            return s

    def change(self,req):
        if req.get("op") in ("start","stop","logout2"):
            require(self.second and req.get("bot")==self.bot and req.get("secondary")==self.second,
                    "请刷新并核对副号。")
            op="logout" if req["op"]=="logout2" else req["op"]
            return account(self.second,dict(bot=self.second,op=op),change=True,root=self.root2,secondary=True)
        require(not self.second or req.get("target")!=self.second,
                "该号保留为副号。请使用 /qq 启动副号，可同时在线。")
        return account(self.bot,req,change=True,root=self.root,owner=self.owner)

    def run(self,via,txt,tool,online,online2=False):
        require(via in ("neronet","feishu"))
        state=account(self.bot,{},root=self.root)
        second=self.other()
        parts=txt.split()
        require(parts[:1]==["账号"])
        args=parts[1:]
        if not args or args==["列表"]:
            status="变更中" if state["busy"] else ("在线" if online else "未确认在线")
            lines=[f"主机器人 {self.bot} · {status}"]
            lines.extend(f"{b} · 未启动" for b in state["bots"] if b!=self.bot)
            if second:
                status2="变更中" if second["busy"] else ("未启动" if not second["running"] else
                          ("在线" if online2 else "已启动，未确认在线"))
                lines.append(f"副机器人 {self.second} · {status2}")
                lines.append("/qq 启动副号 · /qq 停止副号 · /qq 退出副号 · /qq qr 副")
            if state["last"].get("ok") is False:
                lines.append("上次账号操作未完成，请检查控制台。")
            return "\n".join(lines+["/qq 切换 QQ号 · /qq 退出 · /qq qr · /qq help"])
        if args[0] in ("确认","取消"):
            require(not tool,"请本人在原私聊发送确认或取消指令。")
            if args==["取消"]:
                self.pending.pop(via,None)
                return "已取消当前私聊中的待确认账号操作。"
            p=self.pending.get(via)
            require(p and len(args)==2 and p[0]>time.monotonic() and args[1].isascii()
                    and secrets.compare_digest(p[1],args[1]) and p[3]==(state["last"].get("id"),second and second["last"].get("id")),
                    "确认码无效或已过期，请重新预览。")
            self.pending.clear()
            self.change(p[2])
            if "secondary" in p[2]:
                return ("副号请求已提交，主号继续运行。请用 /qq 机器人 核对。"+
                        ("\nhttp://192.0.2.10:5101/?qq=login" if p[2]["op"]=="start" else ""))
            return "已提交。当前 QQ 私聊将断开，请通过绑定飞书私聊发送 /qq 机器人 核对状态，或打开\n"+LOGIN
        require(not state["busy"],"上次操作还未完成。")
        if len(args)==1 and args[0] in ("启动副号","停止副号","退出副号"):
            require(second and not second["busy"],"副号未配置或正在处理其他操作。")
            op={"启动副号":"start","停止副号":"stop","退出副号":"logout2"}[args[0]]
            require(second["running"]!=(op=="start"),"副号已处于此状态，请用 /qq 机器人 核对。")
            req=dict(op=op,bot=self.bot,secondary=self.second)
            note=f"将{args[0]} {self.second}，主号继续运行。"
            if op=="logout2":
                note+="副号资料将隔离保留，需重新扫码。"
        elif args==["退出"]:
            req=dict(op="logout",bot=self.bot)
            note=f"将退出本机 QQ {self.bot}，隔离保留原资料。下次需要重新扫码。"
        elif args[0]=="切换" and len(args)==2:
            target=args[1]
            require(target!=self.second,"该号保留为副号，请发送 /qq 启动副号。")
            req=dict(op="switch",bot=self.bot,target=target)
            validate(self.bot,req,state["bots"],self.owner)
            label="切换至" if target in state["bots"] else "新建空白档案并切换至"
            note=f"将停止 {self.bot}，保留原资料，{label} {target}。可能需要扫码。"
        else:
            raise Refused("请使用 /qq 机器人、/qq 退出 或 /qq 切换 QQ号。")
        nonce=secrets.token_hex(4)
        self.pending[via]=(time.monotonic()+90,nonce,req,(state["last"].get("id"),second and second["last"].get("id")))
        return note+"\n请本人在 90 秒内于原私聊发送 /qq 确认账号 "+nonce+"\n放弃请发送 /qq 取消账号。"
