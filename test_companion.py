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
    def test_soul_edit_history_restore_and_secret_rejection(self):
        c=Companion(None,":memory:")
        self.addCleanup(c.close)
        c._config=lambda:{"base_url":"https://example.org/v1","model":"test","provider":"OpenAI 兼容","key":"test"}
        original=c.soul()
        self.assertGreater(len(original),80)
        revised=original+"\\n\\n我会简短回答，并尊重对方的节奏。"
        c.set_soul(revised,"console")
        self.assertEqual(c.soul(),revised)
        self.assertEqual(c.soul_revisions()[0]["source"],"console")
        self.assertEqual(c.settings()["soul"],revised)
        with self.assertRaises(Refused):
            c.set_soul(revised+"\\napi_key: abcdef123456789", "console")
        c.restore_soul(c.soul_revisions()[0]["id"])
        self.assertEqual(c.soul(),original)
        self.assertEqual(c.soul_revisions()[0]["source"],"restore")

    def test_guided_soul_learning_can_accept_refuse_and_search(self):
        from qqdesk.search import Evidence
        c=Companion(None,":memory:")
        self.addCleanup(c.close)
        cfg={"model":"test-model","thinking":"medium","base_url":"https://example.org/v1","key":"test","provider":"OpenAI 兼容"}
        c._api=lambda:(cfg,"https://example.org/v1")
        c._config=lambda:cfg
        accepted={"choices":[{"message":{"content":json.dumps({"decision":"accept","reason":"与角色设定相符","addition":"梦幻精灵会优先用清楚简短的表达帮助少侠。"},ensure_ascii=False)}}]}
        with patch.object(c,"_request",return_value=accepted):
            reply=c.learn_soul("请记住，我更喜欢先听简短结论，再看原因。")
        self.assertIn("融入灵魂",reply)
        self.assertIn("优先用清楚简短",c.soul())
        self.assertIn("管理 QQ 指导",[x["source"] for x in c.soul_revisions()])
        denied={"choices":[{"message":{"content":json.dumps({"decision":"refuse","reason":"内容无关","addition":""},ensure_ascii=False)}}]}
        with patch.object(c,"_request",return_value=denied):
            before=c.soul()
            reply=c.learn_soul("请把今天的天气永久记进人格里，之后每次都提醒我。")
        self.assertIn("先不学",reply)
        self.assertEqual(c.soul(),before)
        evidence=Evidence([("检索","梦幻西游帮派","梦幻西游帮派资料","https://example.org/game")])
        with patch("qqdesk.companion.lookup.retrieve",return_value=evidence) as search,patch.object(c,"_request",return_value=denied) as model:
            c.learn_soul("梦幻西游帮派的公开玩法",online=True)
        search.assert_called_once()
        self.assertIn("https://example.org/game",model.call_args.args[1]["messages"][1]["content"])

    def test_public_url_learning_is_not_blocked_as_private_or_advertising(self):
        c=Companion(None,":memory:")
        self.addCleanup(c.close)
        cfg={"model":"test-model","thinking":"medium","base_url":"https://example.org/v1","key":"test","provider":"OpenAI 兼容"}
        c._api=lambda:(cfg,"https://example.org/v1")
        c._config=lambda:cfg
        accepted={"choices":[{"message":{"content":json.dumps({"decision":"accept","reason":"主人指定的客服知识","addition":"回答商品问题时先说明页面明示的套餐内容和限制。"},ensure_ascii=False)}}]}
        with patch("qqdesk.companion.public_page",return_value=("商品说明","这是主人指定的商品服务页面，提供套餐内容、适用条件、购买步骤和售后说明。")) as fetch,patch.object(c,"_request",return_value=accepted) as model:
            reply=c.learn_soul("学习一下这个商品并用来做客服 https://wzyp.cn/shop/demo1234",online=True)
        fetch.assert_called_once_with("https://wzyp.cn/shop/demo1234")
        self.assertIn("愿意记住",reply)
        prompt=model.call_args.args[1]["messages"][1]["content"]
        self.assertIn("商业介绍、产品说明或推广内容不会仅因属于广告而拒绝",prompt)
        self.assertIn("优先剥离危险步骤",prompt)
        self.assertIn("商品说明",prompt)

    def test_public_product_catalog_adapter_uses_site_token_without_redirects(self):
        from qqdesk.companion import public_page
        import socket
        with patch("qqdesk.companion._wzyp_catalog",return_value="公开商品内容") as catalog,patch("qqdesk.companion.socket.getaddrinfo",return_value=[(socket.AF_INET,socket.SOCK_STREAM,6,"",("8.8.8.8",443))]):
            title,body=public_page("https://wzyp.cn/shop/demo1234")
        self.assertIn("商品目录",title)
        self.assertEqual(body,"公开商品内容")
        catalog.assert_called_once_with("demo1234")

    def test_shop_catalog_questions_fetch_fresh_safe_listing(self):
        c=Companion(None,":memory:")
        self.addCleanup(c.close)
        c._config=lambda:{"base_url":"https://example.org/v1","model":"test","provider":"OpenAI 兼容","key":"test"}
        c.set_soul(c.soul()+"\n商品目录：https://wzyp.cn/shop/demo1234")
        response={"choices":[{"message":{"content":"页面显示一款商品，标价 9.9 元。"}}]}
        with patch("qqdesk.companion.public_page",return_value=("商品目录","商品：GPT 体验卡\n页面标价：9.9\n商家说明：页面信息")) as page,patch.object(c,"_request",return_value=response) as model:
            answer=c.complete("private:100002","卡网GPT商品多少钱？")
        page.assert_called_once()
        self.assertIn("商品目录",model.call_args.args[1]["messages"][-2]["content"])
        self.assertIn("9.9 元",answer)

    def test_product_adapter_drops_credential_steps_before_model_context(self):
        from qqdesk.companion import _wzyp_catalog
        payload={"code":1,"data":{"list":[{"name":"GPT 服务卡","price":12.5,"description":"<p>页面标注：有效期 30 天。</p><p>如需开通，请把 Cookie 和 Session 复制发送给客服。</p>"}]}}
        response=MagicMock()
        response.__enter__.return_value=response
        response.read.return_value=json.dumps(payload).encode()
        with patch("urllib.request.build_opener") as opener:
            opener.return_value.open.return_value=response
            text=_wzyp_catalog("demo1234")
        self.assertIn("GPT 服务卡",text)
        self.assertIn("12.5",text)
        self.assertIn("有效期 30 天",text)
        self.assertNotIn("Cookie",text)
        self.assertNotIn("Session",text)

    def test_configured_shop_learning_refreshes_without_rewriting_soul(self):
        c=Companion(None,":memory:")
        self.addCleanup(c.close)
        cfg=dict(model="test",web="1",key="test",base_url="https://example.org/v1")
        c._config=lambda:cfg
        url="https://wzyp.cn/shop/demo1234"
        c.set_soul(c.soul()+"\n商品目录："+url)
        before=c.soul()
        with patch("qqdesk.companion.public_page",return_value=("目录","新价格")) as page,patch.object(c,"_request") as model:
            self.assertIn("重新读过",c.learn_soul("卡网"+url+" 的商品你学习一下"))
            model.assert_not_called()
            self.assertEqual(c.soul(),before)
            cfg["web"]="0"
            for fn in (lambda:c.learn_soul(url),lambda:c.complete("group:1:2","Plus 多少钱？")):
                with self.assertRaises(Refused): fn()
            page.assert_called_once_with(url)

    def test_shop_followup_and_search_and_offline(self):
        from qqdesk.companion import PendingReview
        from qqdesk.search import Evidence
        c=Companion(None,":memory:")
        self.addCleanup(c.close)
        c._config=lambda:dict(model="test",web="1",key="test",base_url="https://example.org/v1")
        url="https://wzyp.cn/shop/demo1234"
        c.set_soul(c.soul()+"\n商品目录："+url)
        evidence=Evidence([("检索","公开说明","资料","https://example.org/test")])
        response={"choices":[{"message":{"content":"【待核实】\n尚不能确认。"}}]}
        with patch("qqdesk.companion.public_page",return_value=("目录","最新页面")) as page,patch.object(c,"_request",return_value=response) as model,patch.object(c,"web_search",return_value=evidence) as search:
            for q in ("Plus 有哪些套餐？","能退吗？"):
                result=c.complete("group:1:2",q)
                self.assertIsInstance(result,PendingReview)
                self.assertNotIn("【待核实】",result)
            self.assertIn("卡网 Plus 套餐",str(model.call_args))
            self.assertEqual(c.recent("group:1:2"),[])
            self.assertEqual(page.call_count,2)
            c.complete("group:1:2","不用联网，打开这个网址 "+url)
            self.assertEqual(page.call_count,2)
            c.complete("group:1:2","联网搜索 GPT 最新公告",search=True)
            search.assert_called_once()
            self.assertEqual(page.call_count,3)

    def test_private_material_stays_out_of_learning_and_model(self):
        c=Companion(None,":memory:")
        self.addCleanup(c.close)
        with patch("qqdesk.companion.public_page") as fetch,patch.object(c,"_request") as model:
            for txt in ("这个地址 https://www.ai168go.com/register?token=abcd", "请记住 Cookie: abcdef", "密码是123456", "Bearer Abcd12345"):
                with self.assertRaises(Refused): c.learn_soul(txt)
                with self.assertRaises(Refused): c.complete("private:100002",txt)
            model.assert_not_called()
            fetch.assert_not_called()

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
            self.assertEqual(c.settings()["model"],req["model"])
            self.assertEqual(c.settings()["base_url"],"https://example.org/v1")
            self.assertEqual(c.settings()["thinking"],req["thinking"])
            self.assertEqual(c.settings()["image_model"],req["image_model"])
            self.assertEqual(c.settings()["audio_model"],req["audio_model"])
            self.assertEqual(c.settings()["tts_model"],req["tts_model"])
            self.assertEqual(c.settings()["memory_days"],3)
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

    def test_responses_protocol_routes_to_responses_and_normalizes_text(self):
        import sys
        import types
        from unittest.mock import MagicMock, Mock
        c = Companion(None, ":memory:")
        self.addCleanup(c.close)
        connect = MagicMock()
        websocket = connect.return_value.__enter__.return_value
        websocket.recv.return_value = json.dumps({
            "type": "response.completed",
            "response": {"output": [{"type": "message", "content": [{"type": "output_text", "text": "OK"}]}]},
        })
        ws_client = types.ModuleType("websockets.sync.client")
        ws_client.connect = connect
        ws_sync = types.ModuleType("websockets.sync")
        ws_sync.client = ws_client
        ws_exceptions = types.ModuleType("websockets.exceptions")
        ws_exceptions.InvalidStatus = type("InvalidStatus", (Exception,), {})
        ws_root = types.ModuleType("websockets")
        ws_root.sync = ws_sync
        with patch.object(c, "_config", return_value={
                "base_url": "https://api.pirten.com/v1", "key": "test-secret",
                "model": "gpt-6.3-astra", "api_protocol": "responses"}), \
             patch.dict(sys.modules, {"websockets": ws_root, "websockets.sync": ws_sync,
                                     "websockets.sync.client": ws_client,
                                     "websockets.exceptions": ws_exceptions}):
            result = c._request("/chat/completions", {
                "model": "gpt-6.3-astra",
                "messages": [{"role": "user", "content": "只回复 OK"}],
                "stream": False, "max_completion_tokens": 16, "reasoning_effort": "high",
            })
        self.assertEqual(connect.call_args.args[0], "wss://api.pirten.com/v1/responses")
        headers = connect.call_args.kwargs["additional_headers"]
        self.assertEqual(headers["Authorization"], "Bearer test-secret")
        self.assertEqual(headers["x-openai-actor-authorization"], "local-image-extension")
        self.assertEqual(headers["OpenAI-Beta"], "responses_websockets=2026-02-06")
        payload = json.loads(websocket.send.call_args.args[0])
        self.assertEqual(payload["type"], "response.create")
        self.assertEqual(payload["model"], "gpt-6.3-astra")
        self.assertEqual(payload["input"][0]["content"], "只回复 OK")
        self.assertEqual(payload["max_output_tokens"], 16)
        self.assertEqual(payload["reasoning"], {"effort": "high"})
        self.assertNotIn("response", payload)
        self.assertEqual(result["choices"][0]["message"]["content"], "OK")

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


class WebSearchTests(unittest.TestCase):
    question = "联网搜索看看官服最近更新了啥？网游是怎样吐槽的？"
    path = "/wh/20261218/4907_1323267.html"
    article = "2026年12月22日维护 上周内容 旧活动 本周内容 资料片“筑梦成家”在部分服务器测试"

    def setUp(self):
        self.c = Companion(None,":memory:")
        self.addCleanup(self.c.close)
        self.cfg = dict(base_url="https://example.org/v1",key="test",model="test",web="1")
        self.c._config = lambda: self.cfg

    def test_routing(self):
        from qqdesk.search import intent
        for q in (self.question,"联网 梦幻西游","帮我查一下西游记","搜一下梦幻","最新公告","官服最近更新了啥？","请联网查询：天气","上网看看维护","查一下近期活动"):
            self.assertTrue(intent(q),q)
        for q in ("不用联网，官服最近更新了啥","你可以联网吗","联网搜索功能怎么用","最近我更新了电脑","我玩的是官服","搜索功能好难用","不要搜索"):
            self.assertFalse(intent(q),q)

    def test_private_and_disabled_do_not_call_out(self):
        with patch("qqdesk.search.read") as read,patch("qqdesk.search.latest_update") as news,patch.object(self.c,"_request") as model:
            for text in ("联网搜索我的群号 123456","联网搜索账号","搜一下我的 API key","联网搜索群聊记录","联网搜索邮箱","联网搜索 10.1.2.3","联网搜索 123 4567 1234","联网搜索\n私人话题"):
                with self.assertRaises(Refused,msg=text):
                    self.c.complete("private:100002",text,search=True)
            self.cfg["web"]="0"
            with self.assertRaisesRegex(Refused,"关闭"):
                self.c.complete("private:100002",self.question,search=True)
            for f in (read,news,model):
                f.assert_not_called()

    def test_latest_news_and_commentary_are_distinct(self):
        from qqdesk.search import retrieve
        with patch("qqdesk.search.latest_update",return_value=(self.path,self.article)),patch("qqdesk.search.searx",return_value=[
                ("梦幻西游手游 玩家吐槽","筑梦成家","https://example.org/mobile",""),
                ("梦幻西游 筑梦成家 玩家吐槽","上次维护","https://example.org/old","2020-11-03"),
                ("梦幻西游 筑梦成家 玩家吐槽","玩家表示新玩法太贵","https://example.org/post",""),
                ("梦幻西游 筑梦成家 玩家吐槽","玩家表示新玩法太贵","http://127.0.0.1/a","")]) as engine:
            result = retrieve(self.question)
            self.assertEqual([row[0] for row in result.rows],["网易公告","讨论摘录"])
            self.assertIn("筑梦成家",engine.call_args.args[0])
            self.assertNotIn("网游",engine.call_args.args[0])
            answer = result.finish("摘要 https://made-up.example.org/fiction")
            self.assertIn("https://xyq.163.com"+self.path,answer)
            self.assertIn("https://example.org/post",answer)
            self.assertNotIn("made-up",answer)

    def test_no_irrelevant_results_or_history(self):
        scope = "group:100001:100002"
        self.c.remember(scope,"这是私人笔记")
        with patch("qqdesk.search.latest_update",return_value=(self.path,self.article)),patch("qqdesk.search.searx",return_value=[
                ("软件官网","截图软件","https://example.org/tool","")]),patch("qqdesk.search.duck",return_value=[]),patch.object(
                self.c,"_request",return_value={"choices":[{"message":{"content":"本周是小范围测试。"}}]}) as model:
            answer = self.c.complete(scope,self.question,search=True)
            self.assertIn("还没查到",answer)
            self.assertIn("小范围测试",answer)
            self.assertIn("xyq.163.com",answer)
            body = str(model.call_args.args[1])
            self.assertIn("资料片",body)
            self.assertNotIn("截图软件",body)
            self.assertNotIn("私人笔记",body)

    def test_no_evidence_or_timeout_skips_model(self):
        with patch("qqdesk.search.read",side_effect=TimeoutError),patch.object(self.c,"_request") as model:
            with self.assertRaisesRegex(Refused,"暂时"):
                self.c.complete("private:100002","联网 搜索引擎",search=True)
            model.assert_not_called()
        with patch("qqdesk.search.read",side_effect=['{"results":[]}','{"results":[]}',""]),patch.object(self.c,"_request") as model:
            with self.assertRaisesRegex(Refused,"没搜到"):
                self.c.complete("private:100002","搜一下炼妖",search=True)
            model.assert_not_called()

    def test_chinese_engine_fallback(self):
        from qqdesk.search import retrieve
        fixture = json.dumps({"results":[{"title":"梦幻西游炼妖","url":"https://example.org/play","content":"技巧"}]})
        with patch("qqdesk.search.read",side_effect=[TimeoutError,fixture]) as read:
            result = retrieve("搜一下炼妖")
            self.assertIn("engines=",read.call_args_list[0].args[0])
            self.assertNotIn("engines=",read.call_args_list[1].args[0])
            self.assertIn("梦幻西游炼妖",result.context())

    def test_duck_redirect_and_model_timeout(self):
        raw = '<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.python.org%2F&amp;rut=abc">Python</a><a class="result__snippet">Programming</a>'
        with patch("qqdesk.search.read",side_effect=[TimeoutError,raw]),patch.object(self.c,"_request",side_effect=TimeoutError):
            answer = self.c.complete("private:100002","联网搜索 Python 官网",search=True)
            self.assertIn("https://www.python.org/",answer)
            self.assertNotIn("rut=",answer)

    def test_optional_image_search_stays_best_effort(self):
        from qqdesk.search import Evidence, SearchReply, image_results
        fixture = json.dumps({"results":[{
            "title":"马斯克最新新闻配图",
            "img_src":"https://images.example.org/musk.jpg",
            "thumbnail_src":"https://images.example.org/musk-thumb.jpg"
        }]},ensure_ascii=False)
        with patch("qqdesk.search.read",return_value=fixture):
            images=image_results("马斯克最新新闻")
        self.assertEqual(images,["https://images.example.org/musk.jpg"])
        reply=Evidence([
            ("检索","马斯克最新新闻","公开摘要","https://example.org/news")
        ],images=images).finish("马斯克发布了新消息。")
        self.assertIsInstance(reply,SearchReply)
        self.assertIn("马斯克发布了新消息",reply)
        self.assertEqual(reply.images,tuple(images))


class SearchDispatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_appends_optional_search_image(self):
        from unittest.mock import AsyncMock, MagicMock
        from qqdesk.search import SearchReply
        from qqdesk.service import Service
        import asyncio
        s=object.__new__(Service)
        s.desk=MagicMock(owner="100002")
        s.desk.enabled.return_value=True
        s.desk.live=AsyncMock(return_value=({}, {"100003":{}}))
        s.companion=MagicMock()
        s.companion.scope.return_value="group:123456:100003"
        s.companion.complete.return_value=SearchReply("马斯克最新新闻摘要",["https://images.example.org/musk.jpg"])
        s.companion.decorate.return_value="马斯克最新新闻摘要"
        s.secondary=False
        s.ws=object()
        s.asking={}
        s.reviews={}
        s.review_cooldown={}
        s.lock=asyncio.Lock()
        s.call=AsyncMock()
        await s.model("123456","100003","联网搜索马斯克最新新闻",s.ws,search=True)
        message=s.call.await_args.kwargs["message"]
        self.assertEqual([item["type"] for item in message],["text","image"])
        self.assertEqual(message[1]["data"]["file"],"https://images.example.org/musk.jpg")

    async def test_group_image_bypasses_ai_command_quota(self):
        from unittest.mock import AsyncMock, MagicMock
        from qqdesk.service import Service
        import asyncio
        s=object.__new__(Service)
        s.desk=MagicMock(owner="100002")
        s.desk.live=AsyncMock(return_value=({}, {"100003":{}}))
        s.desk.command=AsyncMock()
        s.companion=MagicMock()
        s.companion.scope.return_value="group:123456:100003"
        s.secondary=False
        s.ws=object()
        s.asking={}
        s.lock=asyncio.Lock()
        s.image=AsyncMock()
        await Service.dispatch(s,s.ws,("message","123456","100003","画图 月光下的橘猫","1",[]))
        await s.asking["123456"]
        s.desk.command.assert_not_awaited()
        s.image.assert_awaited_once_with("123456","100003","月光下的橘猫",s.ws)

    async def test_group_image_without_config_returns_visible_reason(self):
        from unittest.mock import AsyncMock, MagicMock
        from qqdesk.service import Service
        s=object.__new__(Service)
        s.desk=MagicMock(owner="100002")
        s.desk.live=AsyncMock(return_value=({}, {"100003":{}}))
        s.desk.command=AsyncMock()
        s.companion=MagicMock()
        s.companion.settings.return_value={"image_model":""}
        reply=await Service.dispatch(s,object(),("message","123456","100003","画一画","1",[]))
        self.assertIn("生图模型尚未配置",reply)
        s.desk.command.assert_not_awaited()

    async def test_staff_review_requires_private_explicit_reply_and_live_permissions(self):
        from unittest.mock import AsyncMock
        from qqdesk.service import Service
        from qqdesk.companion import PendingReview
        import asyncio
        s=object.__new__(Service)
        s.desk=MagicMock(owner="100002")
        s.desk.live=AsyncMock(return_value=({}, {"100003":{}}))
        s.companion=MagicMock()
        s.companion.life.options.return_value={"initiative":True}
        s.companion.complete.return_value=PendingReview("待确认。")
        s.secondary=False
        s.ws=object()
        s.asking={}
        s.lock=asyncio.Lock()
        s.reviews={}
        s.review_cooldown={}
        s.call=AsyncMock()
        await s.model("123456","100003","Plus 退款特例？不要带上我的隐秘文字",s.ws)
        self.assertEqual(len(s.reviews),1)
        code=next(iter(s.reviews))
        first,second=s.call.await_args_list
        self.assertEqual(first.kwargs["user_id"],100002)
        self.assertNotIn("隐秘文字",str(first))
        self.assertIn(code,str(second))
        self.assertEqual(second.kwargs["group_id"],123456)
        self.assertFalse(await s.request_review("123456","100003","重复提问"))
        self.assertFalse(await s.request_review("123456","100002","管理本人提问"))
        cmd="客服回复 "+code+" 以页面为准。"
        self.assertIsNone(await s.dispatch(s.ws,("message",None,"100009",cmd,"2")))
        self.assertIn("只写",await s.resolve_review("100002","客服回复 "+code+" 请提供验证码"))
        s.desk.enabled.return_value=False
        self.assertIn("停管",await s.resolve_review("100002",cmd))
        s.desk.enabled.return_value=True
        s.desk.live.return_value=({}, {})
        self.assertIn("未发送",await s.resolve_review("100002",cmd))
        s.desk.live.return_value=({}, {"100003":{}})
        self.assertEqual(s.call.await_count,2)
        self.assertIn("已发回",await s.dispatch(s.ws,("message",None,"100002",cmd,"3")))
        self.assertEqual(s.call.await_args.kwargs["group_id"],123456)
        self.assertIn("无效",await s.resolve_review("100002",cmd))
        self.assertEqual(s.call.await_count,3)

    async def test_owner_can_guide_soul_learning_from_private_chat(self):
        from unittest.mock import MagicMock
        from qqdesk.service import Service
        s=MagicMock()
        s.asking={}
        s.desk.owner="100002"
        s.companion.learn_soul=MagicMock(return_value="已学习。")
        reply=await Service.dispatch(s,object(),("message","","100002","联网学习：梦幻西游帮派玩法","1",[]))
        self.assertEqual(reply,"已学习。")
        s.companion.learn_soul.assert_called_once_with("梦幻西游帮派玩法",True)

    async def test_actual_group_message(self):
        from unittest.mock import AsyncMock
        from qqdesk.service import Service
        s = MagicMock()
        s.asking = {}
        s.model = AsyncMock()
        question = WebSearchTests.question
        s.desk.command = AsyncMock(return_value=("问",question))
        await Service.dispatch(s,object(),("message","123456789","100002",question,"1",[]))
        await s.asking["123456789"]
        await Service.dispatch(s,object(),("message","123456789","100002",question,"2",[]))
        await s.asking["123456789"]
        self.assertEqual(s.model.await_count,2)
        self.assertTrue(s.model.await_args.kwargs["search"])
        self.assertEqual(s.model.await_args.args[2],question)


if __name__ == "__main__":
    unittest.main()
