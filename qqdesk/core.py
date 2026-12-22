"""Group permissions are local, separate from the model and the transport."""
import json
import os
import secrets
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone

ROLES = {"admin": "管理员", "owner": "群主", "member": "普通成员"}
DELEGATE = ("禁言", "全员禁言", "移出", "名片", "改群名")
OWNER_ONLY = ("管理员", "头衔", "解散")
FLAGS = ("问答", "签到", "娱乐", "欢迎", "群规") + DELEGATE + OWNER_ONLY
ACTIONS = {"禁言": "禁言", "解禁": "禁言", "全员禁言": "全员禁言", "移出": "移出",
           "名片": "名片", "改群名": "改群名", "设管理": "管理员", "撤管理": "管理员",
           "头衔": "头衔", "解散": "解散"}
FUN = {"签到": "签到", "排行": "签到", "骰子": "娱乐", "选择": "娱乐", "猜数": "娱乐",
       "问": "问答", "群规": "群规", "菜单": None}
HELP = """群管 · 管理 QQ 或已绑定的 Hermes 私聊
在对应机器人的控制台 → 动作权限 → 动作档案 登记群号后，逐群开启
#身份 群号  ·  #控制台
#已管群  ·  #接管 群号  ·  #停管 群号
#设置 群号  ·  #开关 群号 功能 开/关
#授权 群号 功能 QQ号  ·  #撤权 群号 功能 QQ号
#群规设置 群号 内容  ·  #欢迎词 群号 内容
#日志 群号  ·  #管理帮助  ·  #邀请帮助
#玩法  查看群成员命令。所有群默认关闭。"""
ADMIN_HELP = """私聊示例，替换群号和 QQ号
#禁言 群号 QQ号 10分钟  ·  #解禁 群号 QQ号
#全员禁言 群号 开/关  ·  #移出 群号 QQ号
#名片 群号 QQ号 新名片  ·  #改群名 群号 新群名
以上类别可以授权，群内用 @机器人 代替 #，省去群号，可用 @成员
仅限最高权限私聊或管理 QQ 私聊，要求机器人是群主
#设管理 群号 QQ号  ·  #撤管理 群号 QQ号
#头衔 群号 QQ号 头衔  ·  #解散 群号
先开对应功能。解散另需原生「解散群」档案。按预览确认，90 秒有效。"""
INVITE_HELP = """跨群邀请独立开关，仅需机器人已加入两群。先在控制台启用或私聊 #跨群邀请 开
#候选 来源群号 目标群号 [页] [关键词]
#邀请 来源群号 目标群号 QQ号 [QQ号...]
最多选 5 人。确认后分别私发目标群加群链接，由对方申请。非好友可能无法送达。
#邀请链接 目标群号  只给管理 QQ 查看链接"""
PLAY = {"签到": "@机器人 签到 · @机器人 排行", "娱乐": "@机器人 骰子 · @机器人 选择 火锅 烧烤 · @机器人 猜数 50",
        "问答": "@机器人 你的问题（不读取其他会话）", "群规": "@机器人 群规"}
TZ = timezone(timedelta(hours=8))


class Refused(Exception):
    pass


class Unavailable(Exception):
    pass


class Rejected(Unavailable):
    """An explicit failure response. Timeouts must never trigger a second send."""


def require(ok, msg="参数有误，请查看 #群管"):
    if not ok:
        raise Refused(msg)


def number(s):
    require(bool(re.fullmatch(r"[1-9][0-9]{4,11}", str(s))), "请填写完整群号或 QQ 号。")
    return str(s)


def clean(s, n=80):
    return " ".join(str(s).split()).replace("[", "［").replace("]", "］")[:n]


def page(rows, p, size=10):
    total = max(1, (len(rows)+size-1)//size)
    require(str(p).isdigit() and len(str(p)) < 6 and 1 <= int(p) <= total, f"页码范围 1 到 {total}")
    start = (int(p)-1)*size
    return f"共 {len(rows)} 条 · {p}/{total} 页\n" + "\n".join(rows[start:start+size])


def switch(value):
    require(value in ("开", "关"), "请填写 开 或 关")
    return value == "开"


def today():
    return datetime.now(TZ).date().isoformat()


class Desk:
    def __init__(self, path, config, api, control=None):
        self.control=control
        self.bot, self.owner = number(config["bot"]), number(config["owner"])
        require(self.bot != self.owner)
        self.api = api
        self.db = sqlite3.connect(path)
        self.budget=self.db
        self.db.executescript("""
            PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS policy(g TEXT PRIMARY KEY, since INTEGER DEFAULT 0,
                scope TEXT DEFAULT 'off', enforce INTEGER DEFAULT 0, epoch TEXT DEFAULT '');
            CREATE TABLE IF NOT EXISTS delivery(g TEXT PRIMARY KEY, day TEXT, result TEXT);
            CREATE TABLE IF NOT EXISTS reviews(g TEXT, mid TEXT, ts INTEGER, PRIMARY KEY(g,mid));
            CREATE TABLE IF NOT EXISTS ad_warnings(g TEXT, uid TEXT, joined INTEGER, n INTEGER,
                PRIMARY KEY(g,uid));
            CREATE TABLE IF NOT EXISTS ad_rules(g TEXT, kind TEXT, fingerprint TEXT, expires INTEGER,
                PRIMARY KEY(g,kind,fingerprint));
            CREATE TABLE IF NOT EXISTS ad_seen(g TEXT, mid TEXT, ts INTEGER, PRIMARY KEY(g,mid));
            CREATE TABLE IF NOT EXISTS options(k TEXT PRIMARY KEY, v INTEGER);
            CREATE TABLE IF NOT EXISTS admin(id INTEGER PRIMARY KEY, uid TEXT);
            CREATE TABLE IF NOT EXISTS groups(g TEXT PRIMARY KEY, label TEXT, active INTEGER,
                flags TEXT, rules TEXT DEFAULT '', welcome TEXT DEFAULT '');
            CREATE TABLE IF NOT EXISTS grants(g TEXT, feature TEXT, uid TEXT, PRIMARY KEY(g,feature,uid));
            CREATE TABLE IF NOT EXISTS checks(g TEXT, uid TEXT, day TEXT, PRIMARY KEY(g,uid,day));
            CREATE TABLE IF NOT EXISTS invited(g TEXT, uid TEXT, ts INTEGER, PRIMARY KEY(g,uid));
            CREATE TABLE IF NOT EXISTS audit(g TEXT, ts INTEGER, uid TEXT, event TEXT);
            CREATE TABLE IF NOT EXISTS quota(g TEXT, day TEXT, uid TEXT, ts INTEGER);
        """)
        self.pending, self.games = {}, {}
        self.revoked = {}
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO admin VALUES(1,?)", (self.owner,))
        self.owner = number(self.db.execute("SELECT uid FROM admin WHERE id=1").fetchone()[0])
        require(self.owner != self.bot)
        self.sync()

    def days(self):
        return (self.db.execute("SELECT v FROM options WHERE k='days'").fetchone() or (7,))[0]

    def share_budget(self,path):
        # Both slots (including switched accounts) debit one daily allowance per group.
        self.budget=sqlite3.connect(path)
        with self.budget:
            self.budget.execute("CREATE TABLE IF NOT EXISTS reviews(g TEXT,mid TEXT,ts INTEGER,PRIMARY KEY(g,mid))")
            self.budget.executemany("INSERT OR IGNORE INTO reviews VALUES(?,?,?)",
                                    self.db.execute("SELECT * FROM reviews WHERE ts>=?",(int(time.time())-86400,)))

    def spent(self,g,now):
        start=int(datetime.fromtimestamp(now,TZ).replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
        return self.budget.execute("SELECT count(*) FROM reviews WHERE g=? AND ts>=?",(g,start)).fetchone()[0]

    def reserve(self,g,mid):
        now=int(time.time())
        with self.budget:
            self.budget.execute("BEGIN IMMEDIATE")
            self.budget.execute("DELETE FROM reviews WHERE ts<?",(now-86400,))
            if self.budget.execute("SELECT 1 FROM reviews WHERE g=? AND mid=?",(g,mid)).fetchone():
                return None
            if self.spent(g,now)>=20:
                return False
            self.budget.execute("INSERT INTO reviews VALUES(?,?,?)",(g,mid,now))
            return True

    def forget_ads(self,g):
        self.db.execute("DELETE FROM ad_warnings WHERE g=?",(g,))
        self.db.execute("DELETE FROM ad_rules WHERE g=?",(g,))

    def policy(self,g):
        row=self.db.execute("SELECT since,scope,enforce,epoch FROM policy WHERE g=?",(g,)).fetchone()
        since,scope,enforce,epoch=row or (0,"off",0,"")
        delivery=self.db.execute("SELECT day,result FROM delivery WHERE g=?",(g,)).fetchone()
        last=self.db.execute("SELECT ts,event FROM audit WHERE g=? AND event LIKE '广告%' ORDER BY rowid DESC LIMIT 1",(g,)).fetchone()
        used=self.spent(g,time.time())
        learned=self.db.execute("SELECT count(*) FROM ad_rules WHERE g=? AND expires>?",(g,int(time.time()))).fetchone()[0]
        warned=self.db.execute("SELECT count(*) FROM ad_warnings WHERE g=? AND n BETWEEN 0 AND 2",(g,)).fetchone()[0]
        return dict(since=since,scope=scope,enforce=bool(enforce),epoch=epoch,
                    usage=f"今日复核 {used}/20 · 有效筛选规则 {learned} 条 · 已警告 {warned} 人",
                    delivery=" · ".join(delivery) if delivery else "",
                    review=f"{datetime.fromtimestamp(last[0],TZ):%m-%d %H:%M} · {last[1]}" if last else "")

    def sync(self):
        if self.control is None:
            return
        groups={g:dict(since=since,scope=scope,epoch=epoch,enforce=bool(auto))
                for g,since,scope,epoch,auto in self.db.execute(
            "SELECT g,coalesce(since,0),coalesce(scope,'off'),coalesce(epoch,''),coalesce(enforce,0) "
            "FROM groups LEFT JOIN policy USING(g) WHERE active=1")}
        for g,uid,joined in self.db.execute("SELECT g,uid,joined FROM ad_warnings WHERE n BETWEEN 0 AND 2"):
            if g in groups and groups[g]["scope"]=="new" and uid!=self.owner:
                groups[g].setdefault("follow",{})[uid]=joined
        for g,kind,key,expiry in self.db.execute("SELECT * FROM ad_rules WHERE expires>?",(int(time.time()),)):
            if g in groups and kind in ("patterns","exceptions"):
                groups[g].setdefault(kind,{})[key]=expiry
        target=self.control/("policy-"+self.bot+".json")
        tmp=self.control/(".policy-"+secrets.token_hex(10))
        try:
            with tmp.open("x",encoding="utf8") as f:
                json.dump(dict(bot=self.bot,owner=self.owner,days=self.days(),groups=groups),f)
            # The secondary worker reads this non-secret file via its private control directory.
            os.chmod(tmp,0o644 if self.control.name=="control2" else 0o600)
            os.replace(tmp,target)
        finally:
            tmp.unlink(missing_ok=True)

    def audit(self, g, u, event):
        with self.db:
            self.db.execute("INSERT INTO audit VALUES(?,?,?,?)", (g, int(time.time()), u, event))
            self.db.execute("DELETE FROM audit WHERE rowid <= (SELECT max(rowid)-2000 FROM audit)")

    def config(self, g):
        row = self.db.execute("SELECT label,active,flags,rules,welcome FROM groups WHERE g=?", (g,)).fetchone()
        if row:
            return dict(policy=self.policy(g),id=g, name=row[0], active=bool(row[1]), flags=json.loads(row[2]), rules=row[3],
                        welcome=row[4], grants=list(self.db.execute("SELECT feature,uid FROM grants WHERE g=?", (g,))))

    def listed(self):
        return [self.config(g) for g, in self.db.execute("SELECT g FROM groups ORDER BY g")]

    def enabled(self, g):
        return bool(self.db.execute("SELECT 1 FROM groups WHERE g=? AND active=1", (g,)).fetchone())

    def pause(self, g, reason, remove=False):
        with self.db:
            self.db.execute("UPDATE groups SET active=0, flags='[]' WHERE g=?", (g,))
            self.db.execute("DELETE FROM grants WHERE g=?", (g,))
            self.db.execute("DELETE FROM policy WHERE g=?", (g,))
            self.forget_ads(g)
            if remove:
                self.db.execute("DELETE FROM groups WHERE g=?", (g,))
                self.db.execute("DELETE FROM checks WHERE g=?", (g,))
        self.sync()
        self.revoked[g] = self.revoked.get(g, 0) + 1
        self.games.pop(g, None)
        self.pending = {k:v for k,v in self.pending.items() if v[1] != g}
        self.audit(g, self.owner if reason in ("停管", "取消登记") else self.bot, reason)

    async def groups(self):
        data = await self.api("get_group_list", no_cache=True)
        if not isinstance(data, list):
            raise Unavailable()
        return {str(r["group_id"]): clean(r.get("group_name") or "未命名") for r in data
                if isinstance(r, dict) and str(r.get("group_id", "")).isdigit()}

    async def members(self, g):
        data = await self.api("get_group_member_list", group_id=int(g), no_cache=True)
        if not isinstance(data, list) or not data:
            raise Unavailable()
        members = {}
        for r in data:
            if not isinstance(r, dict) or str(r.get("group_id")) != g:
                raise Unavailable()
            uid = str(r.get("user_id"))
            if not uid.isascii() or not uid.isdecimal() or uid in members:
                raise Unavailable()
            members[uid] = r
        return members

    async def verify(self, g, joined=False, admin=True):
        number(g)
        version = self.revoked.get(g)
        name = None
        if joined:
            name = (await self.groups()).get(g)
            if name is None:
                if self.enabled(g):
                    self.pause(g, "已不在群中")
                raise Refused("未在机器人已加入的群中找到该群号。")
        rows = await self.members(g)
        require(version == self.revoked.get(g), "群权限刚刚发生变化，请重新核验。")
        role = rows.get(self.bot, {}).get("role")
        if role not in ("admin", "owner"):
            if self.enabled(g):
                self.pause(g, "机器人无管理权限，自动停管")
            require(not admin and role == "member", "机器人不是群主或管理员，禁止登记和操作。")
        return name, role, rows

    def invitations(self):
        return bool(self.db.execute("SELECT 1 FROM options WHERE k='invite' AND v=1").fetchone())

    def overview(self):
        return dict(days=self.days(),invite=self.invitations(), groups=self.listed(), flags=FLAGS, delegate=DELEGATE, owner=self.owner, bot=self.bot)

    async def console(self, req):
        # Group registration is available only through the authenticated panel.
        op = req.get("op")
        if op == "list":
            return self.overview()
        require(req.get("owner") == self.owner, "管理 QQ 已变更，请刷新。")
        if op == "retention":
            days=req.get("days")
            require(type(days) is int and 0<=days<=365 and req.get("previous")==self.days(),"保留天数需为 0 到 365。设置已变更时请刷新。")
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO options VALUES('days',?)",(days,))
                self.sync()
            self.audit("-",self.owner,"文字保留天数 "+str(days))
            return self.overview()
        if op == "invite":
            on = switch(req.get("value"))
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO options VALUES('invite',?)", (int(on),))
            self.pending = {k:v for k,v in self.pending.items() if v[2] != "邀请"}
            self.audit("-",self.owner,"跨群邀请 " + req["value"])
            return self.overview()
        if op == "owner":
            uid = number(req.get("uid"))
            require(uid not in (self.owner, self.bot) and req.get("confirm") == uid, "新管理 QQ 填写有误或两次不一致。")
            with self.db:
                self.db.execute("UPDATE admin SET uid=? WHERE id=1", (uid,))
                self.db.execute("DELETE FROM ad_warnings WHERE uid=?",(uid,))
                self.db.execute("DELETE FROM grants WHERE uid IN (?,?)", (self.owner,uid))
            self.pending.clear()
            self.audit("-", self.owner, "更换管理 QQ " + uid)
            self.owner = uid
            self.sync()
            return self.overview()
        g = number(req.get("g"))
        if op in ("check","register"):
            name, role, rows = await self.verify(g, joined=True)
            if op == "register":
                require(req.get("name") == name, "群名已变更，请重新核验。")
                require(not self.config(g), "已登记，无需重复操作。")
                with self.db:
                    self.db.execute("INSERT INTO groups(g,label,active,flags) VALUES(?,?,0,'[]')", (g, name))
                self.audit(g, self.owner, "控制台登记 · 未启用")
            return dict(self.overview(), checked=dict(id=g, name=name, role=ROLES[role], count=len(rows),
                                                       registered=bool(self.config(g))))
        self.settings(g)
        if op in ("daily","moderation"):
            c=self.settings(g)
            require(c["active"],"请先接管本群。")
            if op=="daily":
                on=switch(req.get("value"))
                if on:
                    await self.live(g)
                since=(c["policy"]["since"] or int(time.time())) if on else 0
                label="群内日报 "+req["value"]
                sql="INSERT INTO policy(g,since) VALUES(?,?) ON CONFLICT(g) DO UPDATE SET since=excluded.since"
                args=(g,since)
            else:
                scope,auto=req.get("scope"),req.get("enforce")
                require(scope in ("off","new","all") and type(auto) is bool and (scope!="off" or not auto))
                if scope!="off":
                    await self.live(g)
                label="广告检查 "+{"off":"关闭","new":"新成员前两条","all":"全员轻筛"}[scope]+(" · 按 QQ 等级处置" if auto else "")
                sql="""INSERT INTO policy(g,scope,enforce,epoch) VALUES(?,?,?,?)
                       ON CONFLICT(g) DO UPDATE SET scope=excluded.scope,enforce=excluded.enforce,epoch=excluded.epoch"""
                prev=c["policy"]
                args=(g,scope,int(auto),prev["epoch"] if scope==prev["scope"] else secrets.token_hex(12))
            with self.db:
                if op=="moderation" and scope=="off":
                    self.forget_ads(g)
                self.db.execute(sql,args)
                self.sync()
            self.audit(g,self.owner,label)
        elif op == "remove":
            require(req.get("confirm")==g)
            self.pause(g, "取消登记", remove=True)
        elif op in ("接管","停管"):
            await self.setup(op,g,[])
        elif op == "开关":
            await self.setup(op,g,[req.get("feature"),req.get("value")])
        elif op in ("授权","撤权"):
            await self.setup(op,g,[req.get("feature"),number(req.get("uid"))])
        elif op in ("群规设置","欢迎词"):
            require(isinstance(req.get("value"),str))
            await self.setup(op,g,[req["value"]])
        else:
            raise Refused("不支持的操作")
        return self.overview()

    def settings(self, g):
        c = self.config(g)
        require(c, "请先在控制台「动作档案」核验并登记该群号。")
        return c

    async def live(self, g, feature=None):
        c = self.settings(g)
        require(c["active"], "尚未接管，请私聊发送 #接管 群号")
        require(not feature or feature in c["flags"], f"该群未开启「{feature}」。")
        _, role, rows = await self.verify(g)
        require(self.enabled(g), "该群已停管。")
        require(feature not in OWNER_ONLY or role == "owner", "此操作要求机器人是群主。")
        return c, rows

    async def setup(self, cmd, g, args):
        if cmd == "身份":
            require(not args)
            name, role, rows = await self.verify(g, joined=True, admin=False)
            return f"{name}（{g}） · {ROLES[role]} · 返回 {len(rows)} 人"
        c = self.settings(g)
        if cmd == "设置":
            require(not args)
            grants = "、".join(f"{f}→{u}" for f,u in c["grants"])
            return (f"{c['name']}（{g}） · " + ("已接管" if c["active"] else "待接管") +
                    "\n已开：" + ("、".join(c["flags"]) or "无") +
                    "\n已关：" + "、".join(f for f in FLAGS if f not in c["flags"]) +
                    "\n授权：" + (grants or "无") +
                    "\n日报：" + ("开" if c["policy"]["since"] else "关") + " " + c["policy"]["delivery"] +
                    "\n广告检查：" + {"off":"关闭","new":"新成员前两条","all":"全员轻筛"}[c["policy"]["scope"]] +
                    (" · 按 QQ 等级处置" if c["policy"]["enforce"] else "") + f" · 文字保留 {self.days()} 天" +
                    "\n" + c["policy"]["usage"])
        if cmd == "日志":
            require(not args)
            rows = self.db.execute("SELECT ts,uid,event FROM audit WHERE g=? ORDER BY rowid DESC LIMIT 10", (g,))
            return "\n".join(f"{datetime.fromtimestamp(t,TZ):%m-%d %H:%M} {u} {e}" for t,u,e in rows) or "暂无记录"
        if cmd == "停管":
            require(not args)
            self.pause(g, "停管")
            return f"{g} 已停管，开关及授权已清空。机器人仍在群内。"
        if cmd == "接管":
            require(not args)
            name, role, _ = await self.verify(g, joined=True)
            with self.db:
                self.db.execute("UPDATE groups SET active=1,label=? WHERE g=?", (name,g))
            self.sync()
            self.audit(g, self.owner, "接管")
            return f"已接管 {name}（{g}） · {ROLES[role]}\n用 #设置 {g} 查看开关。"
        require(c["active"], "请先 #接管 群号")
        if cmd == "开关":
            require(len(args)==2 and args[0] in FLAGS, "请用 #设置 群号 查看可选功能")
            f, on = args[0], switch(args[1])
            flags = set(c["flags"])
            _, role, _ = await self.verify(g)
            if on:
                require(f not in OWNER_ONLY or role == "owner", "此功能仅限机器人为群主。")
                flags.add(f)
            else:
                flags.discard(f)
                self.pending = {k:v for k,v in self.pending.items() if v[1] != g}
            with self.db:
                self.db.execute("UPDATE groups SET flags=? WHERE g=?", (json.dumps(sorted(flags)), g))
        elif cmd in ("授权", "撤权"):
            require(len(args)==2 and args[0] in DELEGATE, "仅可授权 " + "、".join(DELEGATE))
            f, uid = args[0], number(args[1])
            require(uid not in (self.bot, self.owner))
            _, rows = await self.live(g)
            if cmd == "授权":
                require(uid in rows, "授权对象不在群内。")
                with self.db:
                    self.db.execute("INSERT OR IGNORE INTO grants VALUES(?,?,?)", (g,f,uid))
            else:
                with self.db:
                    self.db.execute("DELETE FROM grants WHERE g=? AND feature=? AND uid=?", (g,f,uid))
        elif cmd in ("群规设置", "欢迎词"):
            await self.live(g)
            value = " ".join(args)
            require(1 <= len(value) <= 400, "内容需为 1 到 400 字。")
            if cmd=="欢迎词" and value.strip()=="默认":
                value=""
            with self.db:
                self.db.execute("UPDATE groups SET rules=? WHERE g=?" if cmd=="群规设置" else
                                "UPDATE groups SET welcome=? WHERE g=?", (clean(value,400),g))
        else:
            raise Refused("请发送 #群管 查看命令。")
        label = cmd + (" " + " ".join(args) if cmd in ("授权","撤权","开关") else "")
        self.audit(g,self.owner,label)
        return f"{g} 已更新 · {label}"
