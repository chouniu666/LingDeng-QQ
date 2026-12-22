"""Excel export used by the running gateway. No formulas or links from QQ text."""
from collections import Counter
from io import BytesIO
from .members import ROLES


def workbook(report, admins_only=False):
    import xlsxwriter
    output = BytesIO()
    with xlsxwriter.Workbook(output, {"in_memory": True, "strings_to_formulas": False,
                                      "strings_to_urls": False, "strings_to_numbers": False}) as book:
        groups, counts = report["groups"], report["counts"]
        base = dict(font_name="Microsoft YaHei", font_size=10, valign="vcenter", font_color="#17364A")

        def style(**kw):
            return book.add_format({**base, **kw})

        title = style(bg_color="#12324B", font_color="#FFFFFF", bold=True, font_size=15, indent=1)
        note = style(bg_color="#E7F3F4", font_color="#154E57", indent=1)
        column = style(bg_color="#126865", font_color="#FFFFFF", bold=True, align="center")
        role_color = {"owner": ("#FDE9C2", "#844709"), "admin": ("#D2F0E8", "#085342"),
                      "unknown": ("#FBE3E3", "#993331")}
        badges = {r: style(bg_color=bg, font_color=fg, bold=True, align="center")
                  for r, (bg, fg) in role_color.items()}
        normal = [style(bg_color=color, indent=1) for color in ("#FFFFFF", "#F2F7FA")]
        numeric = [style(bg_color=color, num_format="#,##0", align="center") for color in ("#FFFFFF", "#F2F7FA")]
        warn = style(font_color="#923B1B", bg_color="#FFF2DB", indent=1)
        keyword = report["keyword"]
        stamp = report["time"]
        label = f"群名关键词或完整群号「{keyword}」   ·   {stamp} 北京时间   ·   QQ / NeroNet"
        title_text = (f"已加入 {report['total']} 个群，匹配 {len(groups)} 个群    |    "
                      f"实取 {sum(counts.values()):,} 人次    |    去重 {report['unique']:,} 个 QQ 账号")
        n_warn = sum(bool(g["warning"]) for g in groups)
        note_text = (f"群主 {counts['owner']} 人次    管理员 {counts['admin']} 人次    "
                     f"普通成员 {counts['member']:,} 人次    身份未知 {counts['unknown']} 人次    "
                     f"待核实 {n_warn} 群    ·    未读取到的名单不计入人次")

        def sheet(name, heading, subtitle, headers, widths, rows):
            ws = book.add_worksheet(name)
            ws.hide_gridlines(2)
            ws.set_zoom(90)
            ws.set_tab_color("#126865" if name == "群汇总" else "#29789D")
            ws.set_column(0, 0, 2.5)
            for j, width in enumerate(widths, 1):
                ws.set_column(j, j, width)
            ws.set_row(0, 7)
            for i, value, fmt, h in [(1, heading, title, 36), (2, label, note, 24), (3, subtitle, note, 24)]:
                ws.merge_range(i, 1, i, len(headers), value, fmt)
                ws.set_row(i, h)
            ws.write_row(5, 1, headers, column)
            ws.set_row(5, 26)
            ws.freeze_panes(6, 3)
            last = 5
            for i, row in enumerate(rows, 6):
                last = i
                ws.set_row(i, 22)
                for j, v in enumerate(row, 1):
                    if type(v) is int:
                        ws.write_number(i, j, v, numeric[i % 2])
                    else:
                        fmt = normal[i % 2]
                        if j == 3 and name != "群汇总":
                            fmt = badges.get(v, fmt)
                            v = ROLES[v]
                        elif name == "群汇总" and j == len(headers) and v != "人数相符":
                            fmt = warn
                        ws.write_string(i, j, v, fmt)
            if last > 5:
                ws.autofilter(5, 1, last, len(headers))
            else:
                ws.merge_range(6, 1, 6, len(headers), "未取得相应成员记录，请查看群汇总中的核对结果。", warn)
            ws.set_landscape()
            ws.fit_to_pages(1, 0)
            ws.repeat_rows(1, 5)

        def totals():
            for g in groups:
                n = g["counts"]
                owner = "、".join((m["card"] or m["name"] or m["qq"]) for m in g["people"] if m["role"] == "owner")
                metrics = ["—"] * 5 if g["failed"] else [len(g["people"]), *(n[r] for r in ROLES)]
                yield [g["name"], g["id"], owner or "待核实", g["members"] if g["members"] is not None else "—",
                       *metrics, g["warning"] or "人数相符"]

        sheet("群汇总", title_text, note_text,
              ["群名", "群号", "群主名片或昵称", "目录人数", "实取人数", "群主", "管理员", "普通成员", "身份未知", "核对结果"],
              [36, 17, 25, 14, 14, 11, 12, 14, 14, 40], totals())
        appearances = Counter(m["qq"] for g in groups for m in g["people"])

        def details(managers):
            for g in groups:
                for m in g["people"]:
                    if not managers or m["role"] in ("owner", "admin"):
                        yield [g["name"], g["id"], m["role"], m["qq"], m["card"], m["name"], appearances[m["qq"]]]

        for managers in ([True] if admins_only else [True, False]):
            name = "群主与管理员" if managers else "成员明细"
            sheet(name, f"{name}    |    " + title_text.split("    |    ")[0],
                  "用表头筛选群号或身份。每个账号在同一群只记一次，出现群数按本次成功取得的各群记录计算。",
                  ["群名", "群号", "身份", "QQ 号", "群名片", "QQ 昵称", "出现群数"],
                  [38, 17, 16, 18, 36, 36, 15], details(managers))
    return output.getvalue()
