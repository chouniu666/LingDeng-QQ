import json
from pathlib import Path
import tempfile
import unittest

from qqdesk.accounts import account, PrivateAccounts, registry
from qqdesk.core import Refused


class Controls(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.bot="100001"

    def request(self,op,bot="100001",confirm=None,change=True):
        return account(self.bot,dict(op=op,bot=bot,confirm=confirm),change=change,root=self.root)

    def test_read_is_not_a_change(self):
        self.assertFalse(self.request("clear",confirm=self.bot,change=False)["busy"])
        self.assertEqual(list(self.root.iterdir()),[])

    def test_wrong_number_and_bad_operation(self):
        for case in [("logout","100003"),("clear",self.bot,"100003"),("clear",self.bot),("shell",self.bot)]:
            with self.assertRaises(Refused):
                self.request(*case)
        self.assertEqual(list(self.root.iterdir()),[])

    def test_only_one_operation(self):
        r=self.request("clear",confirm=self.bot)
        actual=json.loads((self.root/"request.json").read_text())
        self.assertEqual(actual,dict(id=r["id"],op="clear",bot=self.bot))
        self.assertTrue(self.request("account",change=False)["busy"])
        with self.assertRaises(Refused):
            self.request("logout")
        (self.root/"request.json").rename(self.root/"working.json")
        with self.assertRaises(Refused):
            self.request("logout")

    def test_private_preview(self):
        p=PrivateAccounts(self.bot,"200002",self.root)
        for cmd in ("账号 切换 200002","账号 切换 ../home","账号 切换 100001","账号 清除"):
            with self.assertRaises(Refused):
                p.run("feishu",cmd,False,True)
        r=p.run("feishu","账号 切换 300003",True,True)
        self.assertIn("300003",r)
        self.assertEqual(list(self.root.iterdir()),[])
        confirm="账号 确认 "+r.split("确认账号 ")[1].split()[0]
        for via,tool in [("neronet",False),("feishu",True),("group",False)]:
            with self.assertRaises(Refused):
                p.run(via,confirm,tool,True)
        self.assertFalse(list(self.root.iterdir()))
        p.run("feishu",confirm,False,True)
        req=json.loads((self.root/"request.json").read_text())
        self.assertEqual((req["bot"],req["op"],req["target"]),(self.bot,"switch","300003"))
        (self.root/"request.json").unlink()
        with self.assertRaises(Refused):
            p.run("feishu",confirm,False,True)

    def test_cancel_expire_and_switch(self):
        from unittest.mock import patch
        p=PrivateAccounts(self.bot,"200002",self.root)
        with patch("qqdesk.accounts.time.monotonic",return_value=0):
            p.run("neronet","账号 退出",False,False)
        with patch("qqdesk.accounts.time.monotonic",return_value=91),self.assertRaises(Refused):
            p.run("neronet","账号 确认 "+p.pending["neronet"][1],False,True)
        p.run("feishu","账号 退出",False,True)
        p.run("feishu","账号 取消",False,True)
        self.assertNotIn("feishu",p.pending)
        (self.root/"registry.json").write_text(json.dumps(dict(active="300003",bots=[self.bot,"300003"])))
        with self.assertRaises(Refused):
            p.run("neronet","账号 退出",False,True)
        x=PrivateAccounts("300003","200002",self.root)
        self.assertIn(self.bot+" · 未启动",x.run("feishu","账号 列表",True,False))
        x.run("neronet","账号 退出",True,True)
        x.run("neronet","账号 确认 "+x.pending["neronet"][1],False,True)
        self.assertEqual(json.loads((self.root/"request.json").read_text())["op"],"logout")
        (self.root/"registry.json").write_text(json.dumps(dict(active="../home",bots=["../home"])))
        with self.assertRaises(Refused):
            registry(self.bot,self.root)

    def test_second_is_explicit(self):
        second=self.root/"other"
        second.mkdir()
        p=PrivateAccounts(self.bot,"200002",self.root,"400004",second)
        self.assertIn("未启动",p.run("feishu","账号 列表",True,True))
        for cmd in ("账号 退出副号","账号 停止副号","账号 切换 400004"):
            with self.assertRaises(Refused):
                p.run("feishu",cmd,False,True)
        p.run("feishu","账号 启动副号",True,True)
        self.assertFalse(list(second.iterdir()))
        confirm="账号 确认 "+p.pending["feishu"][1]
        with self.assertRaises(Refused):
            p.run("feishu",confirm,True,True)
        p.run("feishu",confirm,False,True)
        self.assertEqual(json.loads((second/"request.json").read_text())["op"],"start")
        (second/"request.json").unlink()
        (second/"running").touch()
        with self.assertRaises(Refused):
            p.run("feishu","账号 启动副号",False,True)
        self.assertIn("400004 · 在线",p.run("feishu","账号 列表",True,True,True))
        p.run("neronet","账号 停止副号",False,True)
        p.run("neronet","账号 确认 "+p.pending["neronet"][1],False,True)
        self.assertFalse((self.root/"request.json").exists())
        self.assertEqual(json.loads((second/"request.json").read_text())["op"],"stop")
