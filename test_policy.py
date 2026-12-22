import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "neronet"))
from policy import accept
from directory import command, directory, feishu_question, group_page, render, validate


def group_text(items, page):
    return render(directory(items, page=page), {})

BOT = "100001"
USER = "200002"
TEXT = {"type": "text", "data": {"text": "hello"}}
AT = {"type": "at", "data": {"qq": BOT}}


def check(**kw):
    msg = {"time": int(time.time()), "message_id": 7, "self_id": int(BOT), "post_type": "message",
           "message_type": "private", "sub_type": "friend", "user_id": int(USER),
           "sender": {"user_id": int(USER)}, "message": [TEXT]}
    return accept({**msg, **kw}, BOT, USER)


class Policy(unittest.TestCase):
    def test_lists(self):
        for q in ("你开入了哪些群？", "你加入了哪些群？", "你加了哪些QQ群", "/groups", "群列表", "你在哪些群里？"):
            self.assertEqual(group_page(q), 1)
        self.assertEqual(group_page("/groups 2"), 2)
        self.assertIsNone(group_page("请发送文件到群"))
        self.assertIsNone(group_page("你好"))
        items = [{"group_id": 1200+i, "group_name": "Test\nName"} for i in range(16)]
        self.assertNotIn("1215", group_text(items, 1))
        self.assertIn("Test Name（1215）", group_text(items, 2))
        self.assertIn("/groups 2", group_text(items, 1))
        self.assertNotEqual(group_text(None, 1), group_text([], 1))

    def test_owner(self):
        self.assertEqual(check(), (USER, "7", "hello"))
        self.assertIsNone(check(message_type="group", group_id=123, message=[AT, TEXT]))
        for txt in ("#问 hi", " ＃确认 12345 secret"):
            self.assertIsNone(check(message=[{"type":"text","data":{"text":txt}}]))

    def test_routing(self):
        for q in ("你加入了哪些群？", "你开入了哪些群？", "/groups", "/qq groups"):
            self.assertEqual(command(q), {"view": "groups", "page": 1})
        for q in ("你一共加了多少个群？", "你加了几个群", "/qq count"):
            self.assertEqual(command(q), {"view": "count"})
        for q in ("帮我入群", "你在群里吗", "你好", "/sethome", "查一下飞书群"):
            self.assertIsNone(command(q))
        for q in ("/qq", "/qq send 1234 hello", "/qq find", "/groups 0", "/qq top -1", "/qq help"):
            self.assertEqual(command(q)["view"], "help")
        self.assertEqual(command("/qq find Book club 2"), {"view": "groups", "page": 2, "keyword": "Book club"})
        self.assertEqual(command("/qq find 123456")["keyword"], "123456")
        self.assertEqual(command("你的QQ号是多少？"), {"view": "status"})

    def test_directory(self):
        rows = [{"group_id": 101, "group_name": "Book a", "member_count": 21, "group_all_shut": -1},
                {"group_id": 102, "group_name": "BOOK b", "member_count": 32, "group_all_shut": 0},
                {"group_id": 103, "group_name": "Other", "group_all_shut": None}]
        self.assertEqual(directory(rows + rows, "count", "book"), {"view": "count", "matched": 2, "total": 3})
        self.assertEqual(directory(rows, keyword="10")["matched"], 0)
        self.assertEqual(directory(rows, keyword="102")["rows"][0]["muted"], False)
        self.assertEqual(directory(rows, "muted")["matched"], 1)
        self.assertEqual(directory(rows, "muted")["unknown"], 1)
        self.assertEqual(directory(rows, "top")["rows"][0]["id"], "102")
        self.assertEqual(directory(rows, "top")["unknown"], 1)
        self.assertIn("error", directory(rows, page=2))
        self.assertIn("error", directory(rows + [{}]))
        self.assertIn("error", directory(None))
        self.assertNotIn("rows", directory(rows, "count"))
        self.assertNotIn("[CQ", group_text([{"group_id": 101, "group_name": "[CQ:at,qq=all]"}], 1))

    def test_feishu_question(self):
        for text in ("qq机器人加入了哪些群？", "QQ 机器人加入了哪些群？", "请问 QQ bot 加入了哪些群？", "NeroNet机器人加入了哪些群", "QQ群列表", "你不能发送 /groups查询吗？"):
            self.assertEqual(feishu_question(text), {"view": "groups", "page": 1})
        self.assertEqual(feishu_question("QQ机器人一共加了多少个群？"), {"view": "count"})
        self.assertEqual(feishu_question("QQ机器人在线吗？"), {"view": "status"})
        for text in ("你加了哪些群？", "飞书群列表", "请把群列表发到 QQ", "加入QQ群 1234", "帮我统计QQ和飞书的群", "机器人状态"):
            self.assertIsNone(feishu_question(text))

    def test_args(self):
        for args in ({"view": "top", "page": True}, {"view": "groups", "page": 0},
                     {"view": "status", "keyword": "x"}, {"view": "groups", "keyword": " "},
                     {"view": "groups", "action": "get_friend_list"}, {"view": "send"}, {"view": "count", "page": 2},
                     {"view": "groups", "user_id": USER}, {}, None):
            self.assertFalse(validate(args))
        for q in ("/qq groups", "/qq find 123456", "/qq muted 2", "/qq count", "/qq top", "/qq status"):
            self.assertTrue(validate(command(q)))

    def test_block(self):
        for change in [
            dict(user_id=101, sender={"user_id": 101}),
            dict(user_id=BOT, sender={"user_id": BOT}), dict(self_id=123),
            dict(post_type="message_sent"), dict(sender={"user_id": 101}),
            dict(message_type="group", group_id=123),
            dict(message_type="group", group_id=123, message=[{"type":"at","data":{"qq":"all"}}, TEXT]),
            dict(message_type="group", group_id=123, user_id=101, sender={"user_id":101}, message=[AT,TEXT]),
            dict(message=[{"type": "image", "data": {}}]), dict(sub_type="group"), dict(time=0)
        ]:
            with self.subTest(change=change):
                self.assertIsNone(check(**change))


if __name__ == "__main__":
    unittest.main()
