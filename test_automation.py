import asyncio
import time
import tempfile
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,AsyncMock,patch
from qqdesk.commands import Commands,Refused,Unavailable
from qqdesk.automation import Automation,midnight

BOT,OWNER,G,U="100001","100002","200001","300001"


class TestAutomation(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.api=AsyncMock(side_effect=self.call)
        self.d=Commands(":memory:",{"bot":BOT,"owner":OWNER},self.api)
        self.addCleanup(self.d.db.close)
        self.ws=object()
        self.model=Mock(return_value='{"label":"ad","confidence":99}')
        self.a=Automation(SimpleNamespace(desk=self.d,ws=self.ws,lock=asyncio.Lock()),self.model)
        self.t=int(time.time())
        self.level=19
        self.role="member"
        self.botrole="admin"
        await self.panel("register",name="Demo")
        await self.panel("接管")

    async def panel(self,op,**kw):
        return await self.d.console(dict(owner=OWNER,op=op,g=G,**kw))

    async def call(self,action,**kwargs):
        if action=="get_group_list":
            return [dict(group_id=G,group_name="Demo")]
        if action=="get_group_member_list":
            return [dict(group_id=G,user_id=u,nickname=u,role=r,join_time=self.t)
                    for u,r in ((BOT,self.botrole),(OWNER,"owner"),(U,self.role))]
        if action=="get_stranger_info":
            return dict(user_id=U,qq_level=self.level,level=1)
        if action=="qqdesk_recall_ad":
            return dict(confirmed=not getattr(self,"failed",False))
        if action=="get_group_msg_history":
            return self.pages[kwargs["message_seq"]]
        if action=="send_group_msg" and getattr(self,"lost",False):
            raise Unavailable()
        if action=="send_group_msg":
            return dict(message_id=999)

    def actions(self,action):
        return [c.kwargs for c in self.api.await_args_list if c.args[0]==action]

    def candidate(self,seq=1,**kw):
        p=self.d.policy(G)
        return dict(dict(group_id=G,user_id=U,epoch=p["epoch"],scope=p["scope"],join=self.t,
                         level=2,seq=seq,ref="sample",text="test",time=self.t),**kw)

    async def test_ad(self):
        await self.panel("moderation",scope="new",enforce=True)
        await self.a.review(self.ws,self.candidate())
        await self.a.review(self.ws,self.candidate())
        self.assertEqual(self.actions("set_group_kick"),[dict(user_id=int(U),group_id=int(G),reject_add_request=True)])
        self.assertEqual(self.actions("send_private_msg")[0]["user_id"],int(OWNER))
        self.assertFalse(self.actions("send_group_msg"))
        self.model.assert_called_once()

    async def test_protect(self):
        await self.panel("moderation",scope="all",enforce=True)
        with self.assertRaises(Refused):
            await self.a.review(self.ws,self.candidate(user_id=OWNER))
        self.model.assert_not_called()
        await self.a.review(self.ws,self.candidate(level=1))
        self.role="admin"
        await self.a.review(self.ws,self.candidate(2))
        self.role="member"
        self.model.return_value='{"label":"ad","confidence":96}'
        await self.a.review(self.ws,self.candidate(3))
        self.model.side_effect=TimeoutError()
        for n in range(4,24):
            await self.a.review(self.ws,self.candidate(n))
        self.assertEqual(self.model.call_count,20)
        self.assertFalse(self.actions("set_group_kick"))
        self.assertTrue(self.actions("send_private_msg"))

    async def test_twenty_warning_and_third_violation_after_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"desk.db"
            def reopen():
                self.d=Commands(path,{"bot":BOT,"owner":OWNER},self.api,Path(tmp))
                self.a=Automation(SimpleNamespace(desk=self.d,ws=self.ws,lock=asyncio.Lock()),self.model)
            reopen()
            try:
                await self.panel("register",name="Demo")
                await self.panel("接管")
                await self.panel("moderation",scope="new",enforce=True)
                self.level=20
                for i in (1,1,2):
                    await self.a.review(self.ws,self.candidate(i))
                self.assertEqual(len(self.actions("send_group_msg")),2)
                self.assertFalse(self.actions("set_group_kick"))
                self.d.db.close()
                reopen()
                self.level=21
                await self.a.review(self.ws,self.candidate(3))
                await self.a.review(self.ws,self.candidate(3))
                self.assertEqual([r["seq"] for r in self.actions("qqdesk_recall_ad")],[1,2,3])
                self.assertEqual(len(self.actions("set_group_kick")),1)
                self.assertIn("3/3",self.actions("send_group_msg")[-1]["message"][0]["data"]["text"])
                self.assertEqual(self.model.call_count,3)
            finally:
                self.d.db.close()

    async def test_unknown_profile_never_uses_group_rank(self):
        await self.panel("moderation",scope="all",enforce=True)
        for seq,value in enumerate([0,-1,True,None,"19",999],1):
            self.level=value
            await self.a.review(self.ws,self.candidate(seq))
        self.assertFalse(self.actions("set_group_kick"))
        self.assertEqual([r["seq"] for r in self.actions("qqdesk_recall_ad")],list(range(1,7)))
        self.assertEqual(len(self.actions("send_group_msg")),6)
        for msg in self.actions("send_group_msg"):
            self.assertEqual(msg["group_id"],int(G))
            warning=msg["message"][0]["data"]["text"]
            self.assertIn(U,warning)
            self.assertNotIn("/3",warning)
            self.assertNotIn("test",warning)
        alerts=self.actions("send_private_msg")
        self.assertEqual(len(alerts),6)
        for msg in alerts:
            self.assertEqual(msg["user_id"],int(OWNER))
            body=msg["message"][0]["data"]["text"]
            for detail in ("等级未知","已撤回",G,U,"test"):
                self.assertIn(detail,body)
        self.assertEqual(self.d.db.execute("SELECT n FROM ad_warnings").fetchall(),[(0,)])

    async def test_unknown_warning_keeps_new_member_under_review(self):
        import json
        with tempfile.TemporaryDirectory() as folder:
            self.d.control=Path(folder)
            await self.panel("moderation",scope="new",enforce=True)
            self.level=None
            await self.a.review(self.ws,self.candidate(1))
            policy=json.loads((Path(folder)/f"policy-{BOT}.json").read_text(encoding="utf8"))
            self.assertEqual(policy["groups"][G]["follow"][U],self.t)
            self.level=21
            await self.a.review(self.ws,self.candidate(3))
            self.assertIn("1/3",self.actions("send_group_msg")[-1]["message"][0]["data"]["text"])
            self.assertFalse(self.actions("set_group_kick"))
            await self.panel("moderation",scope="off",enforce=False)
            self.assertFalse(self.d.db.execute("SELECT 1 FROM ad_warnings").fetchone())

    async def test_lookup_timeout_with_two_previous_warnings(self):
        await self.panel("moderation",scope="all",enforce=True)
        self.level=23
        for seq in (1,2):
            await self.a.review(self.ws,self.candidate(seq))
        async def timeout(action,**kw):
            if action=="get_stranger_info":
                raise TimeoutError()
            return await self.call(action,**kw)
        self.api.side_effect=timeout
        for seq in (3,3):
            await self.a.review(self.ws,self.candidate(seq))
        self.assertFalse(self.actions("set_group_kick"))
        self.assertEqual(len(self.actions("send_group_msg")),3)
        self.assertEqual(len(self.actions("send_private_msg")),3)
        self.assertEqual(self.d.db.execute("SELECT n FROM ad_warnings").fetchone(),(2,))
        self.api.side_effect=self.call
        await self.a.review(self.ws,self.candidate(4))
        self.assertEqual(len(self.actions("set_group_kick")),1)

    async def test_unknown_level_reports_failures_privately(self):
        await self.panel("moderation",scope="all",enforce=True)
        self.level=None
        self.failed=True
        await self.a.review(self.ws,self.candidate(1))
        self.assertFalse(self.actions("send_group_msg"))
        self.failed=False
        self.lost=True
        await self.a.review(self.ws,self.candidate(2))
        alerts=self.actions("send_private_msg")
        self.assertEqual(len(alerts),2)
        for msg,expected in zip(alerts,("撤回未确认","警告未确认")):
            self.assertIn(expected,msg["message"][0]["data"]["text"])
            self.assertEqual(msg["user_id"],int(OWNER))
        self.assertFalse(self.actions("set_group_kick"))

    async def test_lost_recall_or_warning_does_not_count(self):
        await self.panel("moderation",scope="all",enforce=True)
        self.level=21
        self.failed=True
        await self.a.review(self.ws,self.candidate(1))
        self.assertFalse(self.actions("send_group_msg"))
        self.failed=False
        self.lost=True
        await self.a.review(self.ws,self.candidate(2))
        self.lost=False
        await self.a.review(self.ws,self.candidate(3))
        self.assertIn("1/3",self.actions("send_group_msg")[-1]["message"][0]["data"]["text"])
        self.assertFalse(self.actions("set_group_kick"))

    async def test_promoted_member_during_review(self):
        await self.panel("moderation",scope="all",enforce=True)
        def changed(*args):
            self.role="admin"
            return '{"label":"ad","confidence":100}'
        self.model.side_effect=changed
        await self.a.review(self.ws,self.candidate())
        self.assertFalse(self.actions("set_group_kick"))
        self.assertFalse(self.actions("qqdesk_recall_ad"))

    async def test_budget_across_clients_groups_and_midnight(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"budget.db"
            second=Commands(":memory:",{"bot":"100009","owner":OWNER},self.api)
            self.d.share_budget(p)
            second.share_budget(p)
            try:
                with patch("time.time",return_value=self.t):
                    for i in range(20):
                        self.assertTrue((self.d if i%2==0 else second).reserve(G,str(i)))
                    self.assertIsNone(second.reserve(G,"2"))
                    self.assertFalse(second.reserve(G,"21"))
                    self.assertTrue(second.reserve("200002","21"))
                with patch("time.time",return_value=midnight(self.t).timestamp()+86400):
                    self.assertTrue(self.d.reserve(G,"22"))
                    self.assertEqual(second.spent(G,time.time()),1)
            finally:
                self.d.budget.close()
                second.budget.close()
                second.db.close()

    async def test_learning_changes_filter_only(self):
        await self.panel("moderation",scope="all",enforce=True)
        await self.a.review(self.ws,self.candidate(1,level=1,pattern="a"*64))
        self.model.return_value='{"label":"normal","confidence":99}'
        await self.a.review(self.ws,self.candidate(2,level=1,exact="b"*64))
        self.model.return_value='{"label":"ad","confidence":99,"regex":".*"}'
        await self.a.review(self.ws,self.candidate(3,pattern="c"*64))
        self.assertEqual(self.d.db.execute("SELECT kind,fingerprint FROM ad_rules ORDER BY kind").fetchall(),
                         [("exceptions","b"*64),("patterns","a"*64)])
        self.assertFalse(self.actions("set_group_kick"))
        self.assertFalse(self.actions("send_group_msg"))
        await self.panel("moderation",scope="off",enforce=False)
        self.assertFalse(self.d.db.execute("SELECT 1 FROM ad_rules").fetchone())

    async def test_lost_role_after_recall(self):
        await self.panel("moderation",scope="all",enforce=True)
        self.level=25
        async def lose(action,**kwargs):
            if action=="qqdesk_recall_ad":
                self.botrole="member"
            return await self.call(action,**kwargs)
        self.api.side_effect=lose
        with self.assertRaises(Refused):
            await self.a.review(self.ws,self.candidate(1))
        self.assertFalse(self.actions("send_group_msg"))
        self.assertFalse(self.actions("set_group_kick"))
        self.assertFalse(self.d.enabled(G))

    async def test_digest(self):
        await self.panel("daily",value="开")
        end=int(midnight(self.t).timestamp())+86400
        def row(seq,t,uid=U,txt="测试"):
            return dict(message_seq=seq,group_id=G,self_id=BOT,user_id=uid,time=t,text=txt)
        self.pages={0:dict(cursor=7,messages=[row(7,end),row(6,end-5,BOT),row(5,end-8),row(5,end-8)]),
                    4:dict(cursor=4,messages=[row(4,end-12,OWNER),row(3,end-13,txt=""),row(2,end-86400),row(1,end-86401)])}
        self.model.return_value="讨论活动"
        await self.a.daily(G,self.t)
        self.assertFalse(self.actions("get_group_msg_history"))
        self.lost=True
        await self.a.daily(G,end)
        await self.a.daily(G,end+900)
        posts=self.actions("send_group_msg")
        self.assertEqual(len(posts),1)
        self.assertEqual(posts[0]["group_id"],int(G))
        text=posts[0]["message"][0]["data"]["text"]
        self.assertIn("2 人 · 4 条",text)
        self.assertIn("3 条",text)
        self.assertIn("讨论活动",text)
        self.assertEqual(len(self.actions("get_group_msg_history")),2)
        self.assertEqual(self.model.call_args.args[1].count("测试"),3)

    async def test_revoke(self):
        await self.panel("daily",value="开")
        await self.panel("moderation",scope="new",enforce=True)
        self.botrole="member"
        await self.a.daily(G,self.t+86400)
        self.assertFalse(self.actions("get_group_msg_history"))
        self.assertFalse(self.d.enabled(G))
        self.assertFalse(self.d.policy(G)["since"])
        self.assertEqual(self.d.policy(G)["scope"],"off")
