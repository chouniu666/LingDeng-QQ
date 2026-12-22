import asyncio
import json
import time
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock

from qqdesk.companion import Companion
from qqdesk.life import CST, DAY, bulletin
from qqdesk.service import Service, welcome


class CompanionLife(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = int(datetime.now(CST).replace(hour=12, minute=0, second=0).timestamp())
        desk = SimpleNamespace(owner="100002",bot="100001",days=lambda:7)
        self.s = SimpleNamespace(desk=desk,ws=object(),secondary=False,asking={},lock=asyncio.Lock(),
                                 online=self.now,call=AsyncMock(),last_welcome={})
        self.c = self.s.companion = Companion(self.s,":memory:")
        self.c._api = lambda: ({"model":"gpt-test","thinking":"low"},"")
        self.life = self.c.life
        self.scope = self.c.scope(None,desk.owner)
        self.life.set("initiative",True)
        self.addCleanup(self.c.close)

    def test_personal_corrections_and_private_boundaries(self):
        requests = []
        def model(path,body,timeout):
            requests.append(body)
            return dict(choices=[dict(message=dict(content='收到啦\n@@{"facts":{"区服":"我在虚构服"}}'))])
        self.c._request = model
        self.assertEqual(self.c.complete(self.scope,"我玩大唐官府"),"收到啦")
        self.assertEqual(self.life.facts(self.scope),[("门派","我玩大唐官府")])
        self.c.complete(self.scope,"我现在转到龙宫了")
        self.assertEqual(self.life.facts(self.scope),[("门派","我现在转到龙宫了")])
        self.assertNotIn("大唐",str(self.c.recent(self.scope)))
        self.c.complete("group:100003:100002","我玩大唐")
        self.assertNotIn("我现在转到龙宫了",json.dumps(requests[-1],ensure_ascii=False))
        self.assertEqual(self.life.facts("group:100003:100002"),[])
        self.c.complete(self.scope,"我不玩龙宫了")
        self.assertEqual(self.life.facts(self.scope),[])
        self.assertEqual(len(requests),4)

    def test_decay_and_manual_notes(self):
        now = int(time.time())
        self.c.remember(self.scope,"固定的偏好")
        for _ in range(2):
            self.life.learn(self.scope,"我喜欢捉鬼",dict(facts={"偏好":"我喜欢捉鬼"}),now)
        self.assertEqual(self.c.db.execute("select hits,expires from facts").fetchone(),(2,now+60*DAY))
        with patch("time.time",return_value=now+61*DAY):
            self.c.cleanup()
            self.assertFalse(self.life.facts(self.scope))
        self.assertTrue(self.c.memory(self.scope))
        self.c.forget(self.scope)
        self.assertFalse(self.c.memory(self.scope))

    def test_no_learning_sensitive_guesses_or_commands(self):
        for value in ["我的密码是123", "我玩大唐吗？", "我朋友喜欢师门", "我叫小丁，别记", "他说我玩大唐"]:
            self.life.learn(self.scope,value,{"facts":{"偏好":value}},self.now)
        self.assertFalse(self.life.facts(self.scope))
        self.life.learn(self.scope,"我玩龙宫",{},self.now)
        self.life.limit=0
        self.c.cleanup()
        self.assertFalse(self.life.facts(self.scope))

    def plan(self):
        text="我今晚准备去打帮战"
        self.life.learn(self.scope,text,dict(plan=text,minutes=60),self.now-3700)

    async def test_only_current_admin_once(self):
        self.plan()
        self.life.decide=lambda *args:"帮战打得怎么样啦？"
        with patch("time.time",return_value=self.now):
            await self.life.tick(self.s,self.now)
            await self.life.tick(self.s,self.now)
        self.s.call.assert_awaited_once()
        self.assertEqual(self.s.call.await_args.args,("send_private_msg",))
        self.assertEqual(self.s.call.await_args.kwargs["user_id"],100002)
        self.assertEqual(self.c.recent(self.scope)[-1][1],"帮战打得怎么样啦？")

    async def test_changed_owner_during_generation(self):
        def change(*args):
            self.s.desk.owner="100009"
            return "帮战怎么样了？"
        self.plan()
        self.life.decide=change
        with patch("time.time",return_value=self.now):
            await self.life.tick(self.s,self.now)
        self.s.call.assert_not_awaited()

    async def test_silent_when_busy_closed_or_skipped(self):
        self.plan()
        self.life.touch(self.scope,"晚安",self.now)
        with patch.object(self.life,"decide",return_value="") as decide:
            await self.life.tick(self.s,self.now)
            decide.assert_not_called()
            self.c.db.execute("UPDATE rhythm SET quiet=0")
            self.s.secondary=True
            await self.life.tick(self.s,self.now)
            decide.assert_not_called()
            self.s.secondary=False
            await self.life.tick(self.s,self.now)
            decide.assert_called_once()
            self.life.set("initiative",False)
            self.plan()
            self.assertEqual(self.c.db.execute("SELECT COUNT(*) FROM plans").fetchone()[0],0)
        self.s.call.assert_not_awaited()

    async def test_welcome_and_direct_commands(self):
        self.s.desk.live=AsyncMock(return_value=({"welcome":""},{"100005":{}}))
        msg=("welcome","100004","100005","","1")
        a=await Service.dispatch(self.s,self.s.ws,msg)
        b=await Service.dispatch(self.s,self.s.ws,msg)
        self.assertNotEqual(a,b)
        self.assertEqual(welcome("甲|乙","甲"),"乙")
        self.assertIsNone(await Service.dispatch(self.s,self.s.ws,("welcome","100004","100006","","1")))
        for txt in ["记住 我喜欢喝茶","记忆列表","忘记 喝茶","别主动找我"]:
            reply=await Service.dispatch(self.s,self.s.ws,("message",None,"100002",txt,"1",[]))
            self.assertTrue(reply)
        self.assertFalse(self.life.options()["initiative"])
        self.assertFalse(self.c.memory(self.scope))
        self.assertIsNone(await Service.dispatch(self.s,self.s.ws,("message",None,"100005","记忆列表","1",[])))

    async def test_only_retry_text_on_explicit_rejection(self):
        from qqdesk.commands import send
        from qqdesk.core import Rejected, Unavailable
        api = AsyncMock(side_effect=[Rejected(),None])
        parts=[{"type":"text","data":{"text":"你好"}},{"type":"face","data":{"id":"14"}}]
        await send(api,None,"100002",parts)
        self.assertEqual(api.await_args.kwargs["message"],parts[:1])
        unavailable=AsyncMock(side_effect=Unavailable())
        with self.assertRaises(Unavailable):
            await send(unavailable,None,"100002",parts)
        unavailable.assert_awaited_once()

    def test_bulletin_public_source_only(self):
        path="/wh/20261218/4907_1323267.html"
        with patch("qqdesk.life.fetch",side_effect=['href="//xyq.163.com'+path+'"','<div class="artText"><p>龙宫新玩法</p><div class="artRemark">']) as fetch:
            url,body=bulletin("",["龙宫"])
            self.assertEqual(url,path)
            self.assertIn("龙宫新玩法",body)
            self.assertNotIn("龙宫",str(fetch.call_args_list))
        with patch("qqdesk.life.fetch",return_value='href="//xyq.163.com.invalid'+path+'"') as fetch:
            self.assertEqual(bulletin("",["龙宫"]),("",""))
            fetch.assert_called_once()
