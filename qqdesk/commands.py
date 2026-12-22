import re
import secrets
import time
from urllib.parse import urlsplit

from .core import (
    ACTIONS, ADMIN_HELP, DELEGATE, FUN, HELP, INVITE_HELP, PLAY, Desk, Refused,
    Rejected, Unavailable, clean, number, page, require, switch, today,
)


def name(row):
    return clean(row.get("card") or row.get("nickname") or "未命名", 28)


async def send(api, chat, user, text):
    dst = {"group_id": int(chat)} if chat else {"user_id": int(user)}
    if isinstance(text,list):
        msg=[]
        for item in text[:16]:
            if not isinstance(item,dict) or item.get("type") not in ("text","image","record","face") or not isinstance(item.get("data"),dict):
                continue
            data=dict(item["data"])
            if item["type"]=="text":
                data["text"]=str(data.get("text","" )).replace("[CQ:", "［CQ:")[:1700]
            msg.append({"type":item["type"],"data":data})
        if not msg:
            return
    else:
        msg = [{"type": "text", "data": {"text": str(text).replace("[CQ:", "［CQ:")[:1700]}}]
    action="send_group_msg" if chat else "send_private_msg"
    try:
        await api(action, message=msg, **dst)
    except Rejected:
        plain=[item for item in msg if item["type"]=="text"]
        if not plain or len(plain)==len(msg):
            raise
        await api(action, message=plain, **dst)


class Commands(Desk):
    def preview(self, chat, user, g, cmd, args, label):
        nonce = secrets.token_hex(4)
        self.pending[(self.channel,user)] = (time.monotonic()+90, g, cmd, args, nonce)
        self.audit(g, user, "预览 " + cmd)
        prefix = "确认解散" if cmd=="解散" else "确认"
        tag = "@机器人 " if chat else "#"
        return f"{label}\n90 秒内原会话发送 {tag}{prefix} {g} {nonce}\n或发送 {tag}取消"

    async def hermes(self,via,txt,tool):
        require(via in ("neronet","feishu"))
        txt = txt.strip().lstrip("#＃").strip()
        require(txt and len(txt)<=800)
        cmd = txt.split()[0]
        if tool:
            require(cmd not in ("确认","确认解散","取消","管理QQ"),"请由用户本人直接发送命令。")
            if cmd in ("禁言","解禁","名片","接管","停管","开关","授权","撤权","跨群邀请","群规设置","欢迎词"):
                return "待用户本人确认。请直接发送 #" + clean(txt,800)
        return await self.command(None,self.owner,"#"+txt,via)

    async def command(self, chat, user, text, via=None):
        if chat and text.lstrip().startswith(("#","＃")):
            return
        parts = (text if chat else text[1:]).split()
        if not parts or (not chat and user != self.owner):
            return
        self.channel = via or chat
        cmd, args = parts[0], parts[1:]
        if chat and not self.enabled(chat):
            return
        if cmd == "取消":
            return "已取消。" if self.pending.pop((self.channel,user), None) else None
        confirmed = cmd in ("确认","确认解散")
        if confirmed:
            p = self.pending.pop((self.channel,user), None)
            require(p and p[0] > time.monotonic() and args == [p[1],p[4]] and
                    (cmd=="确认解散") == (p[2]=="解散"), "确认码有误或已失效。")
            _,g,cmd,args,_ = p
        elif chat:
            if cmd in FUN:
                return await self.play(chat,user,cmd,args)
            if cmd not in ACTIONS:
                if cmd in ("群管","授权","开关","接管","停管","管理QQ","跨群邀请","邀请","日报","设置","日志"):
                    return
                return await self.play(chat,user,"问",parts)
            g = chat
        else:
            help_text = {"群管": HELP, "帮助": HELP, "管理帮助": ADMIN_HELP, "邀请帮助": INVITE_HELP,
                         "玩法": "@机器人 菜单\n" + "\n".join(PLAY.values()),
                         "控制台": f"NeroNet → 动作权限 → 动作档案\nhttp://192.0.2.10:{getattr(self,'panel',5099)}/settings?tab=actions"}
            if cmd in help_text:
                return help_text[cmd]
            if cmd == "跨群邀请":
                require(len(args)==1)
                await self.console(dict(op="invite",owner=user,value=args[0]))
                return "跨群邀请已" + args[0]
            if cmd == "管理QQ" and via:
                require(len(args)==2,"管理QQ 新QQ号 再次输入新QQ号")
                await self.console(dict(op="owner",owner=user,uid=args[0],confirm=args[1]))
                return "群管 QQ 已变更。Hermes 最高权限账号保持不变。"
            if cmd == "已管群":
                p = args.pop() if args and args[-1].isdigit() and len(args[-1])<5 else 1
                key = " ".join(args).lower()
                rows = [f"{c['id']} {c['name']} · " + ("接管中" if c["active"] else "待接管") for c in self.listed()]
                return page([r for r in rows if key in r.lower()],p)
            require(args, "请发送 #群管 查看命令。")
            if cmd in ("邀请","候选"):
                require(len(args)>=2, INVITE_HELP)
                g = number(args.pop(1))
            else:
                g = number(args.pop(0))
        if cmd in ("邀请","候选","邀请链接"):
            require(not chat and user == self.owner)
            return await self.invite(g, cmd, args, confirmed)
        if cmd in ACTIONS:
            return await self.moderate(chat,user,g,cmd,args,confirmed)
        require(not chat and user == self.owner)
        return await self.setup(cmd,g,args)

    async def moderate(self, chat, user, g, cmd, args, confirmed):
        f = ACTIONS[cmd]
        c = self.settings(g)
        if chat:
            if g != chat or f not in DELEGATE or (user != self.owner and (f,user) not in c["grants"]):
                return
        else:
            require(user == self.owner)
        _, rows = await self.live(g,f)
        if chat:
            require(user in rows, "发送者不在群内。")
        original = list(args)
        args = list(args)
        label = f"{cmd} · {c['name']}（{g}）"
        params = dict(group_id=int(g))
        if cmd not in ("解散","全员禁言","改群名"):
            require(args)
            target = number(args.pop(0))
            role = rows.get(target,{}).get("role")
            require(target not in (user,self.bot,self.owner) and role == ("admin" if cmd=="撤管理" else "member"),
                    "对象不在群中、角色不符或受保护。")
            params["user_id"] = int(target)
            label += f"\n对象 {name(rows[target])}（{target}）"
        if cmd in ("禁言","解禁"):
            seconds = 0
            if cmd=="禁言":
                match = re.fullmatch(r"([1-9]\d{0,6})(秒|分钟|分|小时|天)?", args.pop(0) if args else "")
                require(match,"示例：#禁言 QQ号 10分钟")
                seconds = int(match[1])*{"秒":1,"分":60,"分钟":60,"小时":3600,"天":86400,None:60}[match[2]]
                require(1<=seconds<=2592000, "禁言时长需在 1 秒到 30 天之间。")
                label += f" · {seconds} 秒"
            action, params["duration"] = "set_group_ban", seconds
        elif cmd=="全员禁言":
            require(args)
            label += " · " + args[0]
            action, params["enable"] = "set_group_whole_ban", switch(args.pop(0))
        elif cmd=="移出":
            action, params["reject_add_request"] = "set_group_kick", False
        elif cmd in ("设管理","撤管理"):
            action, params["enable"] = "set_group_admin", cmd=="设管理"
        elif cmd=="解散":
            action, params["is_dismiss"] = "set_group_leave", True
            label += "\n将解散整个群，此操作不可撤销！"
        else:
            action, key, size = {"名片":("set_group_card","card",60),"改群名":("set_group_name","group_name",60),
                                 "头衔":("set_group_special_title","special_title",30)}[cmd]
            value = " ".join(args)
            require(1<=len(value)<=size and clean(value,size)==value)
            label += "\n新值 " + value
            params[key] = value
            args = []
        require(not args)
        if not confirmed and cmd not in ("禁言","解禁","名片"):
            return self.preview(chat,user,g,cmd,original,label)
        self.audit(g,user,"发起 " + cmd + " " + str(params.get("user_id","")))
        if cmd == "解散":
            # Never retry an uncertain dismissal. Clear authorization before submitting it.
            self.pause(g,"解散前停管")
        try:
            await self.api(action,**params)
        except Unavailable:
            self.audit(g,user,cmd+" 未确认")
            raise Refused("没有收到成功回执，请先在 QQ 核实结果。")
        self.audit(g,user,cmd+" 成功")
        return "收到成功回执 · " + label.split("\n将解散")[0]

    async def link(self,g):
        value = await self.api("get_group_share_link",group_id=int(g))
        url = value.get("url") if isinstance(value,dict) else None
        require(isinstance(url,str) and re.fullmatch(r"https://[a-zA-Z0-9.-]+\.qq\.com/[^\s\\]{1,650}",url)
                and urlsplit(url).hostname.endswith(".qq.com"),"未获得可用的 QQ 加群链接。")
        return url

    async def invite(self,g,cmd,args,confirmed):
        require(self.invitations(), "跨群邀请未开启。")
        groups = await self.groups()
        require(g in groups, "机器人未加入目标群。")
        current = await self.members(g)
        require(self.bot in current,"目标群中未找到机器人。")
        if cmd == "邀请链接":
            require(not args)
            return await self.link(g)
        src = number(args[0])
        require(src != g, "请选择不同的来源群和目标群。")
        require(src in groups and g in groups, "仅限机器人已加入的群。")
        source = await self.members(src)
        require(self.bot in source,"未在来源群查到机器人。")
        choices = {u:name(r) for u,r in source.items() if u not in current and u not in (self.bot,self.owner)}
        if cmd=="候选":
            key = " ".join(args[2:]).lower()
            return "尚不在目标群的成员\n" + page([f"{u} {n}" for u,n in choices.items()
                                            if key in u or key in n.lower()], args[1] if len(args)>1 else 1)
        users = [number(a) for a in args[1:]]
        require(1<=len(users)<=5 and len(set(users))==len(users), "请选择 1 到 5 名不同成员。")
        require(all(u in choices for u in users),"有账号不在候选中，请刷新。")
        recent = {u for u, in self.db.execute("SELECT uid FROM invited WHERE g=? AND ts>?", (g,time.time()-86400))}
        require(not recent.intersection(users), "部分对象在 24 小时内已尝试邀请。")
        if not confirmed:
            label = f"将私发加群链接 · {groups[src]}（{src}）→ {groups[g]}（{g}）\n" + "\n".join(
                f"{u} {choices[u]}" for u in users)
            return self.preview(None,self.owner,g,cmd,args,label)
        link = await self.link(g)
        res = []
        for u in users:
            try:
                members = await self.members(src)
                latest = await self.members(g)
                require(self.bot in members and self.bot in latest and u in members)
                if u in latest:
                    res.append(u+" 已在群中，跳过")
                    continue
                with self.db:
                    self.db.execute("INSERT OR REPLACE INTO invited VALUES(?,?,?)",(g,u,int(time.time())))
                await send(self.api,None,u,f"邀请你加入 {groups[g]}（{g}）。如愿意，可点击链接申请加入。\n{link}")
                result = "已提交"
            except Refused:
                result = "群成员变化，已跳过"
            except Unavailable:
                result = "失败或未确认"
            self.audit(g,self.owner,"邀请 "+u+" "+result)
            res.append(u+" "+result)
        return "私发链接结果（对方仍需自行申请）\n" + "\n".join(res)

    async def play(self,g,u,cmd,args):
        c = self.settings(g)
        if FUN[cmd] and FUN[cmd] not in c["flags"]:
            return
        _, rows = await self.live(g,FUN[cmd])
        if u not in rows:
            return
        if cmd=="菜单":
            lines = [text for f,text in PLAY.items() if f in c["flags"]]
            lines += ["@机器人 "+f for f in DELEGATE if f in c["flags"] and (u==self.owner or (f,u) in c["grants"])]
            return "本群已开通\n" + "\n".join(lines) if lines else "本群暂无已开启的功能。"
        if cmd=="群规":
            return c["rules"] or "暂未设置群规。"
        if cmd=="签到":
            with self.db:
                new = self.db.execute("INSERT OR IGNORE INTO checks VALUES(?,?,?)",(g,u,today())).rowcount
            n = self.db.execute("SELECT count(*) FROM checks WHERE g=? AND uid=?",(g,u)).fetchone()[0]
            return ("签到成功" if new else "今天已签到") + f" · 累计 {n} 天"
        if cmd=="排行":
            top = self.db.execute("SELECT uid,count(*) FROM checks WHERE g=? GROUP BY uid ORDER BY 2 DESC,1 LIMIT 10",(g,))
            return "累计签到榜\n" + ("\n".join(f"{name(rows[i])} · {n} 天" for i,n in top if i in rows) or "暂无记录")
        if cmd=="骰子":
            return f"🎲 {secrets.randbelow(6)+1} 点"
        if cmd=="选择":
            require(2<=len(args)<=10 and all(len(a)<=20 for a in args),"示例：@机器人 选择 火锅 烧烤")
            return "我选 " + clean(secrets.choice(args))
        if cmd=="猜数":
            require(len(args)==1 and re.fullmatch("[0-9]{1,3}",args[0]) and 1<=int(args[0])<=100,"请猜 1 到 100 的整数。")
            answer = self.games.setdefault(g, secrets.randbelow(100)+1)
            if int(args[0])==answer:
                self.games.pop(g)
                return "猜中了！再发 @机器人 猜数 50 开始下一轮。"
            return "再大一点" if int(args[0])<answer else "再小一点"
        question = " ".join(args)
        require(1<=len(question)<=500,"请在 @机器人 后输入 1 到 500 字。")
        self.reserve_ai(g,u,question)
        return ("ask",question)

    def reserve_ai(self,g,u,question):
        require(1<=len(question)<=500,"请在 @机器人 后输入 1 到 500 字。")
        now = int(time.time())
        with self.db:
            self.db.execute("DELETE FROM quota WHERE ts<?",(now-86400,))
            count, last = self.db.execute("SELECT count(*),max(CASE WHEN uid=? THEN ts END) FROM quota WHERE g=? AND day=?",
                                          (u,g,today())).fetchone()
            require(count<30 and now-(last or 0)>=60,"每群每天最多 30 次，每人每分钟 1 次。")
            self.db.execute("INSERT INTO quota VALUES(?,?,?,?)",(g,today(),u,now))
