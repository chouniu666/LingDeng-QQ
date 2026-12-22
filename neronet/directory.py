"""Private, read-only views of NeroNet's group directory. No network or model access here."""
import re
import unicodedata

HELP = """QQ 机器人 · 授权 QQ 或飞书私聊
/qq status  查看机器人账号、连接和最近心跳
/qq 机器人  全部账号及当前状态
/qq 启动副号 · /qq 停止副号 · /qq 退出副号
/qq qr 副  副号扫码入口
/qq 副 群列表 1 · /qq 副 群管  副号群列表及管理命令
/qq 切换 QQ号  主号切换至已有账号，或新建档案并切换
/qq 退出  退出本机 QQ，保留原资料
/qq 取消账号  取消待确认的账号操作
/qq qr  打开当前账号的扫码登录页
换号和退出须本人在原私聊确认。掉线后请使用绑定的飞书私聊。
/qq count  统计已加入的群
/groups 2  查看群列表第 2 页，每页 15 个
/qq find 读书  按群名查找，可加页码
/qq find 123456  按完整群号查详情
/qq members 西游  按群名查成员，可用顿号分隔多个关键词
/qq members 123456  按完整群号查成员，末尾可加页码
/qq admins 西游  只列群主和管理员
/qq export 西游  在飞书私聊导出 Excel 文件
大名单在飞书私聊发文件，QQ 私聊分批发送，按提示继续。
/qq top  按人数从多到少排列
/qq muted  查看明确开启全员禁言的群
/qq help  查看用法
也可以问“QQ 机器人加入了哪些群？”或“QQ 机器人加了多少个群？”
私聊使用 /qq 管理 群管。管理 QQ 也可私聊 #群管。"""
PRIVATE = "群目录和账号信息仅可用授权账号私聊查询。请私聊发送 /qq help。"
ERROR = "未能读取 QQ 群列表，请检查 NeroNet 连接和只读权限。"
SIZE = 15


def group_page(text):
    q = re.sub(r"[？?。！!]+$", "", text.strip()).strip()
    cmd = re.fullmatch(r"(?:/groups|/群列表|群列表)(?:\s+([1-9][0-9]{0,4}))?", q, re.I)
    if cmd:
        return int(cmd[1] or 1)
    q = re.sub(r"\s+", "", q)
    if re.fullmatch(r"(?:请问|请|查看|查询|列出|告诉我|看看|显示|帮我查一下|查一下)?(?:你|(?:这个)?(?:QQ|NeroNet)?(?:机器人|bot)|你现在|你目前|这个QQ|这个账号)?(?:都|一共|现在|目前|已经)?(?:加入|加|开入|参加|所在|在|有|进入)(?:了|的|过)?(?:哪些|什么|几个|多少个?|所有|全部|所有的|全部的)(?:QQ)?群(?:聊|组)?(?:列表|里|里面|呢|吗)?", q, re.I):
        return 1
    if q in ("你所在的群列表", "列出群列表", "查看群列表", "查询群列表", "QQ群列表", "你加入的群", "你加的群", "机器人加入的群"):
        return 1


def roster_question(text):
    if len(text) > 256 or re.search(r"飞书|微信|钉钉|转发|群发|发送到|发给|踢出|禁言|^/", text):
        return None
    q = re.sub(r"\s+", "", text).rstrip("？?。！!")
    if re.search(r"[；;]", q):
        parts = [roster_question(s) for s in re.split(r"[；;]", q) if s]
        if parts and all(p and p["view"] == "members" for p in parts):
            keys = "、".join(p["keyword"] for p in parts)
            if len(keys) <= 64:
                return {"view": "members", "keyword": keys, "page": 1}
        return None
    q = re.sub(r"^(?:请问|请你|请|帮我|帮忙|需要|必须|麻烦|查一下|看看|查询|查看|查查|统计|汇总|列出|导出|显示|一下|告诉我|机器人|NeroNet|QQ|bot|你|已加入的|加入的|所在的|群名中包含|群名包含|群名含|群号为|群号是|群号|群名|[:：])+", "", q, flags=re.I)
    search = re.fullmatch(r"(.+?)(?:相关|有关)的?(?:QQ)?群(?:聊|组)?(?:都)?有哪些", q, re.I)
    if search and len(search[1]) <= 64:
        return {"view": "groups", "keyword": search[1].strip("“”「」\""), "page": 1}
    q = re.sub(r"(?:相关|有关)?的?(?:QQ)?群(?:聊|组)?(?:都)?有哪些(?!人)[，,？?]?(?:以及|还有|和|及|并列出|分别)?(?:各个?|每个|这些)?", "群", q, flags=re.I)
    q = re.sub(r"群(?:里|内|中)?的?群(?=成员|主|管理员|友)", "群", q)
    q = re.sub(r"群(?:里|内|中)?(?:都)?(?:有哪些人|有谁|都有谁)$", "群成员有哪些", q)
    m = re.fullmatch(r"(.+?)(?:相关|有关)?的?(?:QQ)?群(?:聊|组)?(?:里|内|里面)?的?(?:所有|全部)?"
                     r"(成员|群员|人员|友|主(?:和|及|、)?(?:群?管理员)?|管理员|管理层)"
                     r"(?:信息|列表|名单|明细|清单)?(?:都)?(?:有哪些人?|有谁|是谁|都有谁|有多少人?|是多少|都有哪几位)?(?:呢|吗)?", q, re.I)
    if not m:
        m = re.fullmatch(r"([0-9]{5,12})的?(成员|管理员|群主)(?:名单|列表|有哪些|有谁|是谁)?", q)
    if not m:
        return None
    key = m[1].strip("“”「」『』‘’\"'《》")
    if key in ("这", "这个", "本", "当前", "那个", "所有", "全部", "各", "哪些", "每个", "我们", "你们", "该"):
        return None
    if not key or len(key) > 64 or not key.isprintable():
        return {"view": "help"}
    view = "members" if m[2] in ("成员", "群员", "人员", "友") else "admins"
    return {"view": view, "keyword": key, "page": 1}


def command(text):
    """Return None for regular conversations. Invalid bot commands never fall through to the agent."""
    q = text.strip()
    short = re.sub(r"[\s？?。！!]+", "", q).lower()
    if re.fullmatch(r"(?:请|请你|麻烦|帮我|请帮我)?(?:显示|获取|查看|打开|发我|给我|发给我|刷新)?(?:主)?(?:qq|neronet)(?:机器人|bot)?的?(?:登录|登陆|扫码登录|扫码登陆)?二维码", short):
        return {"view": "qr"}
    if short in ("qq帮助", "机器人帮助", "/qqhelp", "qq机器人帮助"):
        return {"view": "help"}
    if short in ("qq状态", "机器人状态", "qq机器人状态", "你的qq号是多少", "机器人qq号是多少", "你的qq在线吗", "qq机器人在线吗", "qq机器人账号是多少", "qq机器人现在在线吗"):
        return {"view": "status"}
    if short in ("群数量", "群总数", "群统计", "你有多少个群聊", "qq机器人群数量", "qq机器人群总数"):
        return {"view": "count"}
    if short in ("qq机器人群列表", "qq机器人加入的群", "查看qq群列表", "查看qq机器人群列表"):
        return {"view": "groups", "page": 1}
    page = group_page(q)
    if page:
        return {"view": "count"} if re.search(r"几个|多少", short) else {"view": "groups", "page": page}
    if not re.match(r"^/(?:qq|groups|群列表)(?:\s|$)", q, re.I):
        return roster_question(q)
    tokens = q.split()
    if tokens[0].lower() == "/qq" and len(tokens) >= 2:
        op, args = tokens[1].lower(), tokens[2:]
        if op in ("qr","login","二维码","扫码","登录"):
            if not args or args in (["主"],["主机器人"]):
                return {"view":"qr"}
            if args in (["副"],["副机器人"],["secondary"]):
                return {"view":"qr_secondary"}
            return {"view":"help"}
        if op in ("members", "admins", "export"):
            page = 1
            if len(args) > 1 and re.fullmatch(r"-?[0-9]+", args[-1]):
                if not re.fullmatch("[1-9][0-9]{0,4}", args[-1]):
                    return {"view": "help"}
                page = int(args.pop())
            key = " ".join(args)
            if key and key.isprintable() and len(key) <= 64 and (op != "export" or page == 1):
                return {"view": op, "keyword": key, "page": page}
            return {"view": "help"}
        if op in ("status", "count", "help") and not args:
            return {"view": op}
        if op in ("groups", "muted", "top", "find"):
            page = 1
            if len(args) > int(op == "find") and re.fullmatch("[1-9][0-9]{0,4}", args[-1]):
                page = int(args.pop())
            if op == "find" and args and len(" ".join(args)) <= 64:
                return {"view": "groups", "keyword": " ".join(args), "page": page}
            if op != "find" and not args:
                return {"view": op, "page": page}
    return {"view": "help"}


def feishu_question(text):
    """Keep ordinary Feishu questions about its own groups out of the QQ directory."""
    if len(text) > 256:
        return None
    if re.fullmatch(r"(?:你|请你)?(?:不能|能不能|能|可以|能否)?(?:帮我|代我)?(?:发送|发|用|执行)?/groups(?:查询|查一下)?(?:吗)?[？?。！!]*",
                    re.sub(r"\s+", "", text), re.I):
        return {"view": "groups", "page": 1}
    if not re.search(r"qq|neronet", text, re.I):
        return roster_question(text.strip())
    return command(text)


def validate(args):
    if not isinstance(args, dict) or args.keys() - {"view", "keyword", "page"}:
        return False
    view, page, key = args.get("view"), args.get("page", 1), args.get("keyword", "")
    if view in ("qr","qr_secondary"):
        return set(args)=={"view"}
    return (view in ("count", "status", "groups", "top", "muted")
            and type(page) is int and 1 <= page <= 99999
            and isinstance(key, str) and len(key) <= 64 and (not key or key.isprintable() and bool(key.strip()))
            and (view != "status" or not key) and (view not in ("count", "status") or page == 1))


def safe_name(name):
    if not isinstance(name, str):
        return "未命名群"
    s = " ".join(name.split())
    s = "".join(c for c in s if unicodedata.category(c)[0] != "C")
    return s.translate(str.maketrans("[]<>:\x60", "［］＜＞：｀"))[:60] or "未命名群"


def number(n):
    return n if type(n) is int and 0 <= n < 10**8 else None


def joined_groups(items):
    if not isinstance(items, list):
        raise ValueError(ERROR)
    groups = {}
    for row in items:
        if not isinstance(row, dict) or not re.fullmatch("[1-9][0-9]{0,14}", str(row.get("group_id"))):
            raise ValueError("群列表格式异常，无法准确统计。")
        gid = str(row["group_id"])
        mute = row.get("group_all_shut")
        groups[gid] = dict(id=gid, name=safe_name(row.get("group_name")),
                           members=number(row.get("member_count")), capacity=number(row.get("max_member_count")),
                           muted=(mute == -1) if type(mute) is int and mute in (-1, 0) else None)
    return groups


def normalized(key):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", key).casefold()).replace("遊", "游")


def matches(row, key):
    return row["id"] == key if key.isdecimal() else key in normalized(row["name"])


def directory(items, view="groups", keyword="", page=1):
    try:
        groups = joined_groups(items)
    except ValueError as exc:
        return {"error": str(exc)}
    key = normalized(keyword)
    rows = [r for r in groups.values() if matches(r, key)]
    result = {"view": view, "total": len(groups)}
    if view == "muted":
        result["unknown"] = sum(r["muted"] is None for r in rows)
        rows = [r for r in rows if r["muted"] is True]
    if view == "top":
        result["unknown"] = sum(r["members"] is None for r in rows)
        rows = [r for r in rows if r["members"] is not None]
    result["matched"] = len(rows)
    if view == "count":
        return result
    rows.sort(key=lambda r: (-r["members"] if view == "top" else 0, int(r["id"])))
    pages = max(1, (len(rows) + SIZE - 1) // SIZE)
    if page > pages:
        return {"error": f"页码超出范围，共 {pages} 页。"}
    return dict(result, page=page, pages=pages, rows=rows[(page-1)*SIZE:page*SIZE])


def render(result, args):
    if "error" in result:
        return result["error"]
    view = result["view"]
    if view in ("qr","qr_secondary"):
        return result["message"]+"\n"+result["login_page"]
    if view == "status":
        link = "已连接" if result["connected"] else "未连接"
        state = {True: "在线", False: "离线", None: "暂无法确认"}[result["online"]]
        age = result["heartbeat_seconds_ago"]
        when = f"{age} 秒前" if age is not None else "尚未收到"
        return f"机器人 QQ {result['bot']}｜NeroNet {link}\nQQ {state}，最近心跳{when}。"
    total = result["total"]
    if not total:
        return "机器人当前没有加入 QQ 群。"
    title = f"机器人已加入 {total} 个 QQ 群"
    if view == "count":
        return title + "。"
    key = args.get("keyword", "")
    if key or view != "groups":
        label = {"top": "按人数降序", "muted": "全员禁言", "groups": "查询匹配"}[view]
        title += f"，{label} {result['matched']} 个"
    if result.get("unknown"):
        title += f"（另有 {result['unknown']} 个状态未知，未计入筛选）"
    page, pages = result["page"], result["pages"]
    lines = [f"{title}（第 {page}/{pages} 页）"]
    for r in result["rows"]:
        line = f"{r['name']}（{r['id']}）"
        if key or view == "top":
            capacity = r["capacity"] or "?"
            line += f" {r['members']}/{capacity} 人" if r["members"] is not None else " 人数未知"
        if key:
            line += {True: " 全员禁言", False: " 未开启全员禁言", None: " 禁言状态未知"}[r["muted"]]
        lines.append(line)
    if page < pages:
        cmd = "/qq find " + key if key else "/groups" if view == "groups" else "/qq " + view
        lines.append(f"下一页 {cmd} {page+1}")
    return "\n".join(lines)
