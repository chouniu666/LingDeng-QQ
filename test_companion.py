import sqlite3
import tempfile
import unittest
from pathlib import Path

from qqdesk.companion import Companion
from qqdesk.service import incoming


class Desk:
    bot = "100001"
    owner = "100002"

    def enabled(self, group):
        return group == "123456789"

    def config(self, group):
        return {"flags": ["问答"]}


class CompanionTests(unittest.TestCase):
    def test_group_requires_real_mention_and_private_owner_accepts_media(self):
        desk = Desk()
        base = {
            "post_type": "message", "message_type": "group", "sub_type": "normal",
            "self_id": desk.bot, "time": __import__("time").time().__int__(),
            "group_id": "123456789", "user_id": "100002",
            "message_id": "1", "sender": {"user_id": "100002"},
        }
        event = {**base, "message": [{"type": "text", "data": {"text": "你好"}}]}
        self.assertIsNone(incoming(desk, event))
        event["message"] = [
            {"type": "at", "data": {"qq": desk.bot}},
            {"type": "text", "data": {"text": "你好"}},
        ]
        self.assertEqual(incoming(desk, event)[0], "message")
        private = {**base, "message_type": "private", "sub_type": "friend",
                   "group_id": "", "user_id": desk.owner, "sender": {"user_id": desk.owner},
                   "message": [{"type": "text", "data": {"text": "看图"}},
                               {"type": "image", "data": {"url": "https://qpic.cn/a.png"}}]}
        self.assertEqual(incoming(desk, private)[0], "message")
        private["message"] = [{"type": "text", "data": {"text": "你好，直接聊天"}}]
        self.assertEqual(incoming(desk, private)[0], "message")
        private["message"] = [{"type": "text", "data": {"text": "#群管"}}]
        self.assertEqual(incoming(desk, private)[0], "message")

    def test_configure_rejects_non_gpt_and_limits_memory(self):
        with tempfile.TemporaryDirectory() as td:
            c = Companion(None, ":memory:")
            c._api = lambda: ({"key": "test-key", "model": "gpt-4o-mini",
                               "base_url": "http://192.0.2.10:3000/v1"}, "http://192.0.2.10:3000/v1")
            with self.assertRaises(Exception):
                c.configure({"base_url": "http://192.0.2.10:3000/v1", "model": "deepseek-chat",
                             "thinking": "low", "memory_days": 7})
            result = c.configure({"base_url": "http://192.0.2.10:3000/v1", "model": "gpt-4o-mini",
                                  "thinking": "low", "memory_days": 7, "web": True})
            self.assertEqual(result["model"], "gpt-4o-mini")
            self.assertEqual(result["memory_days"], 7)
            c.db.close()

    def test_soul_mood_memory_and_compact_decoration(self):
        with tempfile.TemporaryDirectory() as td:
            c = Companion(None, str(Path(td) / "companion.db"))
            scope = c.scope(None, "100002")
            c.remember(scope, "喜欢梦幻西游")
            self.assertEqual(c.memory(scope)[0][1], "喜欢梦幻西游")
            answer = c._short_answer("这是一个很长的回答。" * 200)
            self.assertLessEqual(len(answer), 620)
            decorated = c.decorate(scope, "谢谢你，太好了", "太好了，我也很开心！")
            self.assertIsInstance(decorated, list)
            self.assertEqual(decorated[0]["type"], "text")
            self.assertTrue(any(x["type"] == "face" for x in decorated))
            c.close()


if __name__ == "__main__":
    unittest.main()
