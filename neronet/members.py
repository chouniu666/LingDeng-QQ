"""Read rosters of joined groups. No platform calls, credentials or delivery here."""
import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone
import re
import unicodedata

ROLES = {"owner": "群主", "admin": "管理员", "member": "普通成员", "unknown": "身份未知"}
RANK = {role: n for n, role in enumerate(ROLES)}
VIEWS = ("members", "admins", "export")
SIZE = 20
BATCH = 3
BUSY = "上一份 QQ 名单仍在核对，请稍后再查。"
INVALID = "请指定群名关键词或完整群号，例如 /qq members 西游 或 /qq members 123456。"


def clean(value):
    if not isinstance(value, str):
        return ""
    return "".join(c for c in " ".join(value.split()) if unicodedata.category(c)[0] != "C")[:128]


def plain(value):
    return value.translate(str.maketrans("[]<>:\x60*@/\\|_", "［］＜＞：｀＊＠／＼｜＿"))


def parse_group(group, rows):
    seen, issues = {}, []
    if not isinstance(rows, list):
        issues.append("读取失败")
    else:
        skipped = 0
        for row in rows:
            if (not isinstance(row, dict) or str(row.get("group_id")) != group["id"]
                    or not re.fullmatch("[1-9][0-9]{0,14}", str(row.get("user_id")))):
                skipped += 1
                continue
            uid = str(row["user_id"])
            role = str(row.get("role"))
            if role not in ROLES:
                role = "unknown"
            if uid in seen:
                if seen[uid]["role"] != role:
                    seen[uid]["role"] = "unknown"
                continue
            seen[uid] = dict(qq=uid, role=role, name=clean(row.get("nickname")), card=clean(row.get("card")))
        if skipped:
            issues.append(f"跳过 {skipped} 条异常记录")
        if group["members"] is None:
            issues.append("目录人数未知")
        elif len(seen) != group["members"]:
            issues.append(f"目录 {group['members']} 人，实取 {len(seen)} 人")
    people = sorted(seen.values(), key=lambda m: (RANK[m["role"]], int(m["qq"])))
    counts = Counter(m["role"] for m in people)
    if isinstance(rows, list):
        if counts["owner"] != 1:
            issues.append("群主身份待核实")
        if counts["unknown"]:
            issues.append(f"{counts['unknown']} 人身份待核实")
    return dict(**group, people=people, counts=counts, warning="，".join(issues), failed=not isinstance(rows, list))


async def collect(groups, keyword, fetch):
    from .directory import joined_groups, matches, normalized
    if not isinstance(keyword, str) or len(keyword) > 64 or not keyword.isprintable():
        return {"error": INVALID}
    terms = {normalized(k) for k in re.split(r"[，,、|｜]", keyword)} - {""}
    if not terms:
        return {"error": INVALID}
    try:
        joined = joined_groups(groups)
    except ValueError as exc:
        return {"error": str(exc)}
    selected = [g for g in joined.values() if any(matches(g, k) for k in terms)]
    selected.sort(key=lambda g: int(g["id"]))
    if not selected:
        return {"error": f"机器人已加入的 {len(joined)} 个 QQ 群中未找到匹配项。群号需完整输入。"}
    limit = asyncio.Semaphore(2)

    async def one(group):
        async with limit:
            try:
                rows = await fetch(int(group["id"]))
            except (OSError, asyncio.TimeoutError):
                rows = None
            return parse_group(group, rows)

    data = await asyncio.gather(*(one(g) for g in selected))
    counts = sum((g["counts"] for g in data), Counter())
    unique = len({m["qq"] for g in data for m in g["people"]})
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
    return dict(groups=data, total=len(joined), counts=counts, unique=unique, time=now, keyword=keyword)


def summary(report):
    c, groups = report["counts"], report["groups"]
    lines = [f"QQ 已加入 {report['total']} 群，匹配 {len(groups)} 群。"
             f"实取 {sum(c.values())} 人次，按 QQ 号去重后 {report['unique']} 个账号。",
             f"群主 {c['owner']} · 管理员 {c['admin']} · 普通成员 {c['member']} · 身份未知 {c['unknown']}（人次）"]
    warnings = sum(bool(g["warning"]) for g in groups)
    if warnings:
        lines.append(f"其中 {warnings} 个群的数据待核实，统计仅含已读到的记录。")
    for g in groups[:8]:
        n = g["counts"]
        line = f"{plain(g['name'])}（{g['id']}）"
        if not g["failed"]:
            line += f" {len(g['people'])} 人，群主 {n['owner']}，管理员 {n['admin']}"
        if g["warning"]:
            line += " · " + g["warning"]
        lines.append(line)
    if len(groups) > 8:
        lines.append(f"另有 {len(groups)-8} 个群，按群号排列。")
    return "\n".join(lines)


def pages(report, args):
    """Each page keeps its group context. Bound both page size and sends per request."""
    if "error" in report:
        return [report["error"]]
    admins = args["view"] == "admins"
    page = args.get("page", 1)
    overview = summary(report)
    chunks = []
    for g in report["groups"]:
        people = [m for m in g["people"] if not admins or m["role"] in ("owner", "admin")]
        label = f"{plain(g['name'])}（{g['id']}）"
        if g["warning"]:
            label += " · " + g["warning"]
        if not people:
            chunks.append((label, []))
        for i in range(0, len(people), SIZE):
            chunks.append((label, people[i:i+SIZE]))
    if not 1 <= page <= len(chunks):
        return [f"名单共 {len(chunks)} 页，请检查页码。"]
    out = [overview] if page == 1 else []
    for i in range(page-1, min(page-1+BATCH, len(chunks))):
        label, people = chunks[i]
        lines = [f"第 {i+1}/{len(chunks)} 页 · {label}"]
        for m in people:
            value = m["card"] or m["name"] or "未设置昵称"
            display = value[:23] + "…" if len(value) > 24 else value
            lines.append(f"{ROLES[m['role']]}｜{plain(display)}｜{m['qq']}")
        if not people:
            lines.append("本群暂无可显示的记录。")
        if i+1 == page-1+BATCH and i+1 < len(chunks):
            op = "admins" if admins else "members"
            key = args["keyword"].translate(str.maketrans("[]<>:\x60", "［］＜＞：｀"))
            lines.append(f"继续查看 /qq {op} {key} {i+2}")
        out.append("\n".join(lines))
    if len(out) == 2 and page == 1 and len(overview + out[1]) < 1180:
        return ["\n\n".join(out)]
    return out
