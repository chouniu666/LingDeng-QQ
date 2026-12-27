import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from qqdesk.commands import Commands, Refused, Unavailable
from qqdesk.service import companion_error_log_detail, image_prompt, incoming, model_failure

BOT, OWNER, A, B, USER, OTHER = ("100001","100002","200001","200002","300001","300002")
CFG={"owner":OWNER, "bot":BOT}


class TestDesk(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.roles={A:"admin",B:"member"}
        self.members={A:[USER,OTHER],B:[USER]}
        self.api=AsyncMock(side_effect=self.reply)
        self.d=Commands(":memory:",CFG,self.api)
        self.addCleanup(self.d.db.close)

    async def reply(self,action,**kw):
        if action=="get_group_list":
            self.assertTrue(kw["no_cache"])
            return [dict(group_id=int(g),group_name="Test"+g) for g in self.roles]
        g=str(kw.get("group_id"))
        if action=="get_group_member_list":
            self.assertTrue(kw["no_cache"])
            return [dict(group_id=int(g),user_id=int(u),nickname="Member",role=self.roles[g] if u==BOT else "member")
                    for u in [BOT,OWNER]+self.members[g]]
        if action=="get_group_share_link":
            return {"url":"https://qm.qq.com/q/demo"}
        return None

    def writes(self):
        return [c for c in self.api.await_args_list if c.args[0].startswith(("send_","set_"))]

    def test_model_failure_messages_are_actionable_and_secret_safe(self):
        import urllib.error
        self.assertIn("API 密钥",model_failure(urllib.error.HTTPError(
            "https://private.example/v1/chat/completions",401,"unauthorized",{},None)))
        self.assertIn("Responses WebSocket",model_failure(urllib.error.HTTPError(
            "wss://private.example/v1/responses",403,"forbidden",{},None)))
        self.assertIn("限流",model_failure(urllib.error.HTTPError(
            "https://private.example/v1/chat/completions",429,"limited",{},None)))
        self.assertIn("HTTP 503",model_failure(urllib.error.HTTPError(
            "https://private.example/v1/chat/completions",503,"upstream",{},None)))
        import io
        overload = urllib.error.HTTPError(
            "https://private.example/v1/chat/completions",503,"upstream",{},
            io.BytesIO(b'{"error":{"message":"system cpu overloaded","code":"system_cpu_overloaded"}}'))
        self.assertIn("CPU 过载",model_failure(overload))
        self.assertIn("10.0.0.200:3000",model_failure(urllib.error.HTTPError(
            "https://private.example/v1/chat/completions",503,"upstream",{},
            io.BytesIO(b'{"error":{"code":"system_cpu_overloaded"}}'))))
        self.assertIn("连接不上",model_failure(TimeoutError()))
        self.assertIn("对话模型",model_failure(Unavailable()))

    def test_companion_log_detail_only_exposes_protocol_codes(self):
        self.assertEqual(companion_error_log_detail(RuntimeError("Responses WebSocket failed: model_not_found")),
                         "Responses WebSocket failed: model_not_found")
        self.assertEqual(companion_error_log_detail(RuntimeError("Responses WebSocket error")),
                         "Responses WebSocket error")
        self.assertEqual(companion_error_log_detail(RuntimeError("token=secret")), "")
        self.assertEqual(companion_error_log_detail(ValueError("private response body")), "")

    def test_image_prompt_routing(self):
        for text in (
            "画一张月光下的橘猫",
            "画图 月光下的橘猫",
            "生成一张海报",
            "生成赛博朋克城市的图片",
            "给我一张雪山照片",
            "我想要一幅水彩画",
        ):
            self.assertIsNotNone(image_prompt(text), text)
        for text in ("画一张", "画图", "画一画", "生成一张", "生成一张图片"):
            self.assertEqual(image_prompt(text), "", text)
        for text in ("有没有生图功能", "如何生成图片", "看图"):
            self.assertIsNone(image_prompt(text), text)

    async def dm(self,text,uid=OWNER):
        return await self.d.command(None,uid,"#"+text)

    async def panel(self,op,g=A,**opts):
        return await self.d.console(dict(owner=self.d.owner,op=op,g=g,**opts))

    async def setup_group(self,*features):
        tested = await self.panel("check")
        self.assertFalse(tested["checked"]["registered"])
        await self.panel("register",name="Test"+A)
        self.assertFalse(self.d.enabled(A))
        await self.dm("接管 "+A)
        for f in features:
            await self.dm(f"开关 {A} {f} 开")

    async def test_empty_and_only_web(self):
        self.assertEqual(self.d.listed(),[])
        self.assertFalse(self.d.invitations())
        self.assertIsNone(await self.d.command(A,USER,"问 hi"))
        self.api.assert_not_awaited()
        for cmd in ("接管 "+A,"登记 "+A,"禁言 "+A+" "+USER+" 1分钟"):
            with self.assertRaises(Refused):
                await self.dm(cmd)
            with self.assertRaises(Refused):
                await self.d.hermes("feishu",cmd,False)
        for op in ("check","register","接管"):
            with self.assertRaises(Refused):
                await self.panel(op,B,name="Test"+B)
        self.assertFalse(self.writes())

    async def test_role_changes(self):
        await self.panel("check")
        self.roles[A]="member"
        with self.assertRaises(Refused):
            await self.panel("register",name="Test"+A)
        self.roles[A]="admin"
        await self.setup_group("问答","签到")
        self.roles[A]="member"
        with self.assertRaises(Refused):
            await self.d.command(A,USER,"签到")
        self.assertFalse(self.d.enabled(A))
        self.assertEqual(self.d.config(A)["flags"],[])
        self.assertIsNone(await self.d.command(A,USER,"问 hi"))
        self.assertFalse(self.writes())

    async def test_panel_and_transfer(self):
        await self.setup_group("禁言")
        await self.panel("授权",feature="禁言",uid=USER)
        await self.panel("owner",uid=USER,confirm=USER)
        self.assertIsNone(await self.dm("停管 "+A))
        self.assertTrue(self.d.enabled(A))
        self.assertFalse(self.d.config(A)["grants"])
        await self.d.hermes("feishu","停管 "+A,False)
        self.assertFalse(self.d.enabled(A))
        await self.panel("remove",confirm=A)
        self.assertFalse(self.d.listed())

    async def test_fun_and_ai(self):
        await self.setup_group("签到","娱乐")
        play=lambda text:self.d.command(A,USER,text)
        self.assertIsNone(await play("问 hi"))
        self.assertIn("成功",await play("签到"))
        self.assertIn("已签到",await play("签到"))
        self.assertIn("1 天",await play("排行"))
        self.assertIn("点",await play("骰子"))
        self.assertIn("我选",await play("选择 一 二"))
        await self.panel("开关",feature="问答",value="开")
        self.assertEqual(await play("问 hi"),("ask","hi"))
        self.assertEqual(await play("问 again"),("ask","again"))
        self.assertFalse(self.writes())

    async def test_grants_and_protected(self):
        await self.setup_group("禁言","移出")
        mute=f"禁言 {OTHER} 5分钟"
        self.assertIsNone(await self.d.command(A,USER,mute))
        await self.dm(f"授权 {A} 禁言 {USER}")
        self.assertIsNone(await self.d.command(A,USER,"移出 "+OTHER))
        for u in (OWNER,BOT,USER):
            with self.assertRaises(Refused):
                await self.d.command(A,USER,f"禁言 {u} 5分钟")
        await self.d.command(A,USER,mute)
        self.assertEqual(len(self.writes()),1)
        self.api.assert_awaited_with("set_group_ban",group_id=int(A),user_id=int(OTHER),duration=300)
        await self.dm(f"撤权 {A} 禁言 {USER}")
        self.assertIsNone(await self.d.command(A,USER,mute))

    async def test_owner_only_and_confirmation(self):
        await self.setup_group()
        for f in ("管理员","解散","头衔"):
            with self.assertRaises(Refused):
                await self.dm(f"开关 {A} {f} 开")
        self.roles[A]="owner"
        await self.dm(f"开关 {A} 解散 开")
        await self.dm("解散 "+A)
        code=self.d.pending[(None,OWNER)][4]
        self.assertFalse(self.writes())
        self.assertIsNone(await self.dm(f"确认解散 {A} {code}",USER))
        with self.assertRaises(Refused):
            await self.d.hermes("feishu",f"确认解散 {A} {code}",False)
        self.roles[A]="admin"
        with self.assertRaises(Refused):
            await self.dm(f"确认解散 {A} {code}")
        self.assertFalse(self.writes())
        self.roles[A]="owner"
        await self.dm("解散 "+A)
        code=self.d.pending[(None,OWNER)][4]
        await self.dm(f"确认解散 {A} {code}")
        self.api.assert_awaited_with("set_group_leave",group_id=int(A),is_dismiss=True)
        self.assertFalse(self.d.enabled(A))
        with self.assertRaises(Refused):
            await self.dm(f"确认解散 {A} {code}")

    async def test_hermes(self):
        await self.setup_group("移出","禁言")
        await self.d.hermes("neronet",f"禁言 {A} {USER} 5分钟",True)
        await self.d.hermes("neronet",f"移出 {A} {USER}",True)
        code=self.d.pending[("neronet",OWNER)][4]
        for via,tool in (("neronet",True),("feishu",False)):
            with self.assertRaises(Refused):
                await self.d.hermes(via,f"确认 {A} {code}",tool)
        self.assertFalse(self.writes())
        await self.d.hermes("neronet",f"确认 {A} {code}",False)
        self.api.assert_awaited_with("set_group_kick",group_id=int(A),user_id=int(USER),reject_add_request=False)

    async def test_cross_invite_unmanaged_member(self):
        self.roles[A]="member"
        with self.assertRaises(Refused):
            await self.dm(f"邀请 {A} {B} {OTHER}")
        await self.panel("invite",value="开")
        candidates=await self.dm(f"候选 {A} {B}")
        self.assertIn(OTHER,candidates)
        self.assertNotIn(USER,candidates)
        for suffix in (USER,OTHER+" "+OTHER,"123456"):
            with self.assertRaises(Refused):
                await self.dm(f"邀请 {A} {B} {suffix}")
        await self.dm(f"邀请 {A} {B} {OTHER}")
        self.assertFalse(self.writes())
        code=self.d.pending[(None,OWNER)][4]
        await self.dm(f"确认 {B} {code}")
        self.assertEqual(len(self.writes()),1)
        self.assertEqual(self.writes()[0].kwargs["user_id"],int(OTHER))
        self.assertEqual(self.writes()[0].kwargs["message"][0]["type"],"text")
        self.assertFalse(self.d.listed())
        with self.assertRaises(Refused):
            await self.dm(f"邀请 {A} {B} {OTHER}")

    async def test_lost_permission_and_pending(self):
        await self.setup_group("移出")
        await self.dm(f"移出 {A} {USER}")
        code=self.d.pending[(None,OWNER)][4]
        self.api.side_effect=Unavailable()
        with self.assertRaises(Unavailable):
            await self.dm(f"确认 {A} {code}")
        self.assertFalse(self.writes())

    async def test_events(self):
        e=dict(post_type="message",time=int(time.time()),self_id=int(BOT),user_id=int(USER),message_id=-42,
               sender=dict(user_id=int(USER)),message_type="group",sub_type="normal",group_id=int(A),
               message=[dict(type="text",data=dict(text="＃签到"))])
        self.assertIsNone(incoming(self.d,e))
        await self.setup_group("签到")
        at=dict(type="at",data=dict(qq=int(BOT)))
        def txt(t):
            return dict(type="text",data=dict(text=t))
        for u in (USER,OWNER):
            for parts in ([txt("签到")],[txt("#签到")],[txt("@"+BOT+" 签到")],[at],[at,txt(" #签到")],
                          [at,txt("＃签到")],[txt("hello"),at,txt("签到")],
                          [dict(type="at",data=dict(qq="all")),txt("签到")],
                          [dict(type="at",data=dict(qq=OTHER)),txt("签到")]):
                self.assertIsNone(incoming(self.d,dict(e,user_id=int(u),sender=dict(user_id=int(u)),message=parts)))
        e["message"]=[txt(" "),at,txt("\u00a0签到")]
        self.assertEqual(incoming(self.d,e)[1:4],(A,USER,"签到"))
        quoted=[dict(type="reply",data=dict(id="123456")),at,txt(" 画一画")]
        self.assertEqual(incoming(self.d,dict(e,message=quoted))[1:4],(A,USER,"画一画"))
        quoted_after=[at,dict(type="reply",data=dict(id="123456")),txt(" 画一画")]
        self.assertEqual(incoming(self.d,dict(e,message=quoted_after))[1:4],(A,USER,"画一画"))
        self.assertIsNone(await self.d.command(A,OWNER,"#签到"))
        self.assertNotIn("#",await self.d.command(A,OWNER,"菜单"))
        for changes in (dict(sender={}),dict(self_id=2),dict(user_id=int(OTHER)),dict(group_id=int(B)),
                        dict(anonymous={1:1}),dict(time=0),dict(neronet_backfill=True),dict(sub_type="anonymous")):
            self.assertIsNone(incoming(self.d,{**e,**changes}))
        self.assertEqual(incoming(self.d,dict(e,post_type="notice",notice_type="group_admin",sub_type="unset",
                                             user_id=int(BOT)))[0],"pause")

    async def test_persistence(self):
        with tempfile.TemporaryDirectory() as root:
            file=Path(root)/"test.db"
            service=Commands(file,CFG,self.api)
            await service.console(dict(op="owner",owner=OWNER,uid=USER,confirm=USER))
            service.db.close()
            service=Commands(file,CFG,self.api)
            self.assertEqual(service.owner,USER)
            service.db.close()
