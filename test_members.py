import sys
from pathlib import Path
from types import ModuleType
import unittest
from unittest.mock import AsyncMock

# Import only the pure query modules without requiring a Hermes installation.
pkg = sys.modules["roster_test"] = ModuleType("roster_test")
pkg.__path__ = [str(Path(__file__).parent / "neronet")]
from roster_test.directory import command, feishu_question, validate
from roster_test.members import collect, pages, summary


class Members(unittest.IsolatedAsyncioTestCase):
    def test_commands(self):
        for question in ("必须统计西游相关的群有哪些，以及群成员有哪些？", "西游群成员有哪些",
                         "QQ机器人加入的西游群有哪些人", "查询西游相关群的群成员有哪些",
                         "/qq members 西游", "汇总西游群的成员名单"):
            self.assertEqual(feishu_question(question), dict(view="members", keyword="西游", page=1), question)
        for question in ("群号123456的群成员有哪些", "123456群成员有哪些", "QQ群号为123456成员名单"):
            self.assertEqual(command(question)["keyword"], "123456")
        self.assertEqual(command("西游群的群主是谁")["keyword"], "西游")
        self.assertEqual(command("西游群群主和管理员有哪些")["view"], "admins")
        self.assertEqual(command("西游相关的群有哪些")["view"], "groups")
        self.assertEqual(command("必须统计西游相关的群有哪些，以及群成员有哪些；123456群成员有哪些。")["keyword"], "西游、123456")
        self.assertEqual(command("/qq members 西游 4")["page"], 4)
        self.assertEqual(command("/qq export 西游")["view"], "export")
        self.assertIsNone(feishu_question("飞书研发群成员有哪些"))
        self.assertIsNone(feishu_question("这个群成员有哪些"))
        self.assertEqual(command("/qq members")["view"], "help")
        self.assertEqual(command("/qq members 西游 0")["view"], "help")
        self.assertFalse(validate({"view": "members", "keyword": "100001"}))

    async def test_keyword_and_number(self):
        source = [dict(group_id=123456, group_name="西遊记", member_count=2),
                  dict(group_id=321123, group_name="梦幻西游", member_count=2),
                  dict(group_id=1234567, group_name="其他", member_count=1)]
        async def read(gid):
            return [dict(group_id=gid, user_id=221234, nickname="Somebody", role="admin"),
                    dict(group_id=gid, user_id=gid, nickname="GroupOwner", role="owner")] * 2
        fetch = AsyncMock(side_effect=read)
        report = await collect(source*2, "西游、梦幻", fetch)
        self.assertEqual(fetch.await_count, 2)
        self.assertEqual(report["unique"], 3)
        self.assertEqual(report["total"], 3)
        self.assertEqual(report["counts"], {"owner": 2, "admin": 2})
        self.assertEqual(report["groups"][0]["people"][0]["role"], "owner")
        self.assertNotIn("待核实", summary(report))
        self.assertEqual((await collect(source, "123456", fetch))["unique"], 2)
        self.assertEqual(fetch.await_count, 3)
        for bad in ("", "、", "12345", "不存在"):
            self.assertIn("error", await collect(source, bad, fetch))
        self.assertIn("error", await collect(None, "西游", fetch))
        self.assertEqual(fetch.await_count, 3)

    async def test_paging_and_failure(self):
        source = [dict(group_id=10, group_name="Test Alpha", member_count=2000),
                  dict(group_id=11, group_name="Test Beta", member_count=10)]
        async def fetch(gid):
            if gid == 11:
                raise TimeoutError()
            return [dict(group_id=gid, user_id=200000+i, nickname="[CQ:at,qq=all]\nMEDIA:/secret",
                         role={0: "owner", 1: "admin", 2: "other"}.get(i, "member")) for i in range(2000)] + [
                             dict(group_id=11, user_id=2000999, role="owner"), {}]
        report = await collect(source, "Test", fetch)
        self.assertEqual(report["counts"]["unknown"], 1)
        self.assertEqual(report["unique"], 2000)
        self.assertIn("读取失败", summary(report))
        self.assertIn("待核实", summary(report))
        listing = lambda p: pages(report, dict(view="members", keyword="Test", page=p))
        self.assertEqual(len(listing(1)), 4)
        self.assertIn("继续查看 /qq members Test 4", listing(1)[-1])
        self.assertIn("201999", listing(100)[0])
        self.assertIn("共 101 页", listing(102)[0])
        text = "\n".join(listing(1))
        self.assertNotIn("[CQ:", text)
        self.assertNotIn("MEDIA:", text)
        self.assertNotIn("2000999", text)
        self.assertNotIn("200002", "\n".join(pages(report, dict(view="admins", keyword="Test"))))
        for i in range(1, 102, 3):
            self.assertTrue(all(len(m) < 1800 for m in listing(i)))


if __name__ == "__main__":
    unittest.main()
