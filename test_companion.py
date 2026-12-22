import sqlite3
import json
from unittest.mock import patch, MagicMock
from qqdesk.core import Refused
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

    def test_persistence_and_request(self):
        defaults=json.dumps(dict(key="initial-key",model="gpt-initial",base_url="https://example.org/v1"))
        with tempfile.TemporaryDirectory() as td,patch.object(Path,"read_text",return_value=defaults):
            path=str(Path(td)/"settings.db")
            c=Companion(None,path)
            req=dict(base_url="https://example.org/",model="gpt-manual",thinking="low",memory_days=3,
                     web=True,image_model="image-v1",audio_model="speech/stt",tts_model="custom-tts")
            for edit in [dict(model=""),dict(model="abc xyz"),dict(model="doubao-seedance-2"),dict(model="gpt-image-2"),dict(memory_days=366),
                         dict(base_url="https://example.org/?key=bad"),dict(base_url="https://other.example.org")]:
                with self.assertRaises(Refused):
                    c.configure({**req,**edit})
                self.assertEqual(c.settings()["model"],"gpt-initial")
            result=c.configure(req)
            self.assertNotIn("key",result)
            c.close()
            c=Companion(None,path)
            self.assertEqual(result,c.settings())
            self.assertEqual(c.settings(),{**req,"provider":"OpenAI 兼容","base_url":"https://example.org/v1"})
            with patch.object(c,"_request",return_value={"choices":[{"message":{"content":"收到"}}]}) as post:
                c.complete("private:100002","hello")
                self.assertEqual(post.call_args.args[1]["model"],"gpt-manual")
                self.assertEqual(post.call_args.args[1]["reasoning_effort"],"low")
                post.return_value={"data":[{"b64_json":"aA=="}]}
                c.image("sample")
                self.assertEqual(post.call_args.args[1]["model"],"image-v1")
            c.close()

    def test_chat_aliases_persist_and_use_compatible_settings(self):
        default=dict(base_url="https://example.org/v1",key="initial-key",model="gpt-initial")
        with tempfile.TemporaryDirectory() as td,patch.object(Path,"read_text",return_value=json.dumps(default)):
            path=str(Path(td)/"models.db")
            for model in ("deepseek-v4-flash","relay/claude-sonnet-4-6","gemini-3-flash","my-local-model"):
                c=Companion(None,path)
                c.configure(dict(base_url=default["base_url"],model=model,thinking="high"))
                c.close()
                c=Companion(None,path)
                self.assertEqual(c.settings()["model"],model)
                with patch.object(c,"_request",return_value={"choices":[{"message":{"content":"收到"}}]}) as post:
                    c.complete("private:100002","你好")
                    body=post.call_args.args[1]
                    self.assertEqual(body["model"],model)
                    self.assertIn("max_tokens",body)
                    self.assertNotIn("reasoning_effort",body)
                    self.assertNotIn("max_completion_tokens",body)
                c.close()

    def test_models_preview_and_failure(self):
        c=Companion(None,":memory:")
        self.addCleanup(c.close)
        default=dict(base_url="https://original.example/v1",key="initial-key",model="gpt-original")
        with patch.object(Path,"read_text",return_value=json.dumps(default)),patch("urllib.request.build_opener") as client:
            ids=["gpt-test","gpt-image-2","gpt-test","whisper-1","gpt-4o-transcribe","gpt-mini-tts","test-voice","gpt-realtime","seedream-5"]
            resp=client.return_value.open.return_value.__enter__.return_value
            ids+=["deepseek-v4-flash","claude-sonnet-4-6","gemini-3-flash","gemini-3-image","Qwen3-32B",
                  "gemini-embedding-2","doubao-seedance-2","tripo-3d-3.1","text-embedding-3","deepseek-reranker","gpt-audio"]
            rows=[dict(id=x) for x in ids]+[dict(id="custom",supported_endpoint_types=["/v1/chat/completions"])]
            resp.read.return_value=json.dumps(dict(data=rows)).encode()
            with self.assertRaises(Refused):
                c.models({"base_url":"https://other.example"})
            client.assert_not_called()
            reply=c.models({"base_url":"https://other.example","key":"new-test-key"})
            req=client.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url,"https://other.example/v1/models")
            self.assertEqual(req.get_header("Authorization"),"Bearer new-test-key")
            self.assertEqual(reply["choices"],dict(model=["Qwen3-32B","claude-sonnet-4-6","custom","deepseek-v4-flash","gemini-3-flash","gpt-test"],
                 image_model=["gemini-3-image","gpt-image-2","seedream-5"],
                 audio_model=["gpt-4o-transcribe","whisper-1"],tts_model=["gpt-mini-tts"]))
            self.assertNotIn("new-test-key",str(reply))
            resp.read.return_value=b"{}"
            with self.assertRaises(Refused):
                c.models()
            self.assertEqual(c._api()[0],default)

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
