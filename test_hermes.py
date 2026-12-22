"""Run inside the Hermes image after installation. No messages or live QQ requests."""
import asyncio
import importlib
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace

from hermes_cli.config import load_config_readonly
from hermes_cli.plugins import discover_plugins, get_plugin_command_handler
from hermes_cli.plugin_command_dispatch import invoke_plugin_command
from gateway.run_inbound_consumer import run_post_admission_hook
from gateway.session import SessionSource
from gateway.session_context import set_session_vars, clear_session_vars
from tools.registry import registry
from tools.skills_tool import skill_view, skills_list
from tools.toolsets import _get_platform_tools, resolve_toolset


def call(**context):
    tokens = set_session_vars(**context)
    try:
        return json.loads(registry.dispatch("qq_lookup", {"view": "count"}))
    finally:
        clear_session_vars(tokens)


async def main():
    cfg = load_config_readonly()
    discover_plugins()
    name = "neronet:qq-bot"
    info = json.loads(skill_view(name))
    assert info.get("success") and "qq_lookup" in info["content"], info.get("error")
    assert name in skills_list()
    print("Hermes skill discovery and rendering OK")
    available = _get_platform_tools(cfg, "neronet")
    assert "skills" in available and "neronet_qq" in available
    assert {"qq_lookup","qq_manage"}.issubset(resolve_toolset("neronet_qq"))
    assert "neronet_qq" in _get_platform_tools(cfg, "feishu")
    for surface in ("cli", "api_server"):
        assert "neronet_qq" not in _get_platform_tools(cfg, surface), surface
    print("QQ toolset and default platform boundaries OK")
    plugin = importlib.import_module("hermes_plugins.neronet")
    adapter = object.__new__(plugin.QQ)
    adapter.bot, adapter.owner = "100001", "200002"
    adapter.ws, adapter.heartbeat = object(), None
    adapter.gateway_loop = asyncio.get_running_loop()
    adapter.roster_tasks = {}
    adapter.roster_cache = {}
    adapter.read_groups = AsyncMock(return_value=[{"group_id": 101, "group_name": "Example"}])
    args = {"view": "status"}
    assert (await adapter.query(args))["online"] is None
    event = dict(meta_event_type="heartbeat", self_id=100001, time=int(time.time()), status={"online": True})
    adapter.on_meta({**event, "self_id": 300003})
    assert (await adapter.query(args))["online"] is None
    adapter.on_meta(event)
    assert (await adapter.query(args))["online"] is True
    qr = await adapter.query({"view":"qr"})
    assert qr["online"] is True and "无需" in qr["message"] and qr["login_page"].endswith(":5099/?qq=login")
    assert "error" in await adapter.query({"view":"qr","keyword":"other"})
    assert not set(qr).intersection({"image","token","code"})
    adapter.heartbeat = (time.monotonic() - 80, True)
    assert (await adapter.query(args))["online"] is None
    adapter.on_meta({**event, "status": {"online": False}})
    assert (await adapter.query(args))["online"] is False
    adapter.opts={"peer":"local","token":"fake"}
    ws=SimpleNamespace(remote_address=("local",0),respond=lambda *a:a)
    headers={"Authorization":["Bearer fake"],"X-Self-ID":["100001"]}
    req=SimpleNamespace(path="/onebot",headers=SimpleNamespace(get_all=lambda name: headers.get(name,[])))
    with patch.object(plugin,"accounts",new=AsyncMock(return_value={"bot":"300003","bots":["100001","300003"]})):
        old=adapter.ws
        adapter.ws=None
        assert (await adapter.query(args))["bot"]=="300003"
        assert (await adapter.auth(ws,req))[0]==403
        headers["X-Self-ID"]=["300003"]
        assert await adapter.auth(ws,req) is None and ws.selected_bot=="300003"
        adapter.ws=old
    print("Heartbeat freshness and account checks OK")
    dm = dict(platform="neronet", chat_type="dm", chat_id=adapter.owner, user_id=adapter.owner,
              actor_id=adapter.owner, cron_session="")
    with patch("gateway.outbound.senders._live_adapter", return_value=(object(), adapter)):
        for change in (dict(platform="feishu"), dict(chat_type="group"), dict(chat_id="g-1"),
                       dict(actor_id="300003"), dict(user_id="300003"), dict(cron_session="1"),
                       dict(user_id="300003", chat_id="300003", actor_id="300003")):
            denied = await asyncio.to_thread(call, **{**dm, **change})
            assert "error" in denied and "matched" not in denied
        assert "error" in await asyncio.to_thread(call)
        adapter.read_groups.assert_not_called()
        result = await asyncio.to_thread(call, **dm)
        assert result == {"view": "count", "total": 1, "matched": 1}, result
        adapter.read_groups.assert_awaited_once()
    print("Hermes tool dispatch across threads and all denial tests OK")
    await test_feishu(adapter)
    adapter.read_groups.reset_mock()
    adapter.inbox = asyncio.Queue()
    adapter.groups = {}
    adapter.send, adapter.handle_message = AsyncMock(), AsyncMock()
    worker = asyncio.create_task(adapter.consume())
    try:
        for target in ("g-1", adapter.owner):
            adapter.inbox.put_nowait((target, "1", "/groups"))
            await asyncio.wait_for(adapter.inbox.join(), 3)
        replies = adapter.send.await_args_list
        assert len(replies) == 2 and "Example" not in replies[0].args[1] and "Example" in replies[1].args[1]
        assert adapter.read_groups.await_count == 1
        adapter._read_list.reset_mock()
        adapter.inbox.put_nowait(("g-1", "2", "Example群成员有哪些"))
        await asyncio.wait_for(adapter.inbox.join(), 3)
        assert "Example" not in adapter.send.await_args.args[1]
        adapter._read_list.assert_not_called()
        adapter.inbox.put_nowait((adapter.owner, "3", "/qq members 101"))
        await asyncio.wait_for(adapter.inbox.join(), 3)
        await asyncio.gather(*list(adapter.roster_tasks.values()))
        assert "群主｜" in adapter.send.await_args.args[1]
        assert adapter.send.await_args.args[0] == adapter.owner
        adapter.handle_message.assert_not_called()
    finally:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
    print("Private/group command routing without a model OK")


async def test_feishu(adapter):
    from gateway.config import Platform
    from hermes_plugins.neronet import lookup as lookup_module
    from hermes_plugins.neronet.lookup import DENIED, feishu_permitted
    from hermes_plugins.neronet.directory import HELP
    pin = {"chat_id": "oc_test", "user_id": "tenant_user"}
    dm = dict(platform="feishu", chat_type="dm", actor_id=pin["user_id"], **pin)
    def source(**changes):
        return SessionSource(**{**pin, "platform": Platform("feishu"), "chat_type": "dm", **changes})

    async def receive(text, **changes):
        event = SimpleNamespace(message_id="test", text=text)
        return await run_post_admission_hook(SimpleNamespace(), event, source(**changes), "test")

    async def slash(name, args, **changes):
        cb = get_plugin_command_handler(name)
        assert cb is not None
        return await invoke_plugin_command(cb, args, source=source(**changes), platform="feishu")

    question = "qq机器人加入了哪些群？"
    adapter.read_groups.reset_mock()
    with TemporaryDirectory() as root, patch.object(lookup_module, "get_hermes_home", return_value=Path(root)), \
            patch("gateway.outbound.senders._live_adapter", return_value=(object(), adapter)):
        path = Path(root) / "neronet-feishu.json"
        assert not feishu_permitted(pin["chat_id"], pin["user_id"])
        path.write_text(json.dumps(pin), encoding="utf-8")
        path.chmod(0o644)
        assert not feishu_permitted(pin["chat_id"], pin["user_id"])
        path.chmod(0o600)
        assert feishu_permitted(pin["chat_id"], pin["user_id"])
        with patch.object(lookup_module,"control",new=AsyncMock(return_value="local-only")) as control:
            assert await slash("qq","管理 已管群")=="local-only"
            assert await slash("qq","管理 已管群",chat_type="group")==DENIED
            assert await slash("qq","管理 已管群",user_id="stranger")==DENIED
            control.assert_awaited_once_with("feishu","已管群")
            for msg,cmd in [("机器人","账号 列表"),("启动副号","账号 启动副号"),("副 群列表","副 群列表"),("切换 300003","账号 切换 300003"),("退出","账号 退出"),
                            ("确认账号 0000aaaa","账号 确认 0000aaaa"),("取消账号","账号 取消")]:
                assert await slash("qq",msg)=="local-only"
                control.assert_awaited_with("feishu",cmd)
                assert await slash("qq",msg,chat_type="group")==DENIED
                assert await slash("qq",msg,user_id="other")==DENIED
            assert (await receive("QQ机器人有哪些？"))==(True,"local-only")
            for changes,allowed in (({},True),({"actor_id":"stranger"},False),({"chat_type":"group"},False)):
                tokens=set_session_vars(**{**dm,**changes})
                try:
                    output=json.loads(await lookup_module.manage_tool({"cmd":"已管群"}))
                    assert output["reply"] == ("local-only" if allowed else DENIED)
                finally:
                    clear_session_vars(tokens)
        print("QQ admin Feishu slash and session boundaries OK")
        for change in (dict(chat_type="group"), dict(user_id="someone_else"), dict(chat_id="oc_elsewhere")):
            assert (await receive(question, **change)) == (True, DENIED)
            assert await slash("groups", "", **change) == DENIED
            assert (await asyncio.to_thread(call, **{**dm, **change})) == {"error": DENIED}
        for change in (dict(actor_id="other"), dict(platform="api_server"), dict(cron_session="1"),
                       dict(user_id="other", actor_id="other")):
            assert await asyncio.to_thread(call, **{**dm, **change}) == {"error": DENIED}
        assert await receive("你加入了哪些飞书群？") == (False, None)
        assert await slash("qq", "help") == HELP
        for txt in ("获取QQ登录二维码", "QQ机器人登录二维码", "/qq qr"):
            handled,reply=await receive(txt)
            assert handled and ":5099/?qq=login" in reply and "base64" not in reply
            assert await receive(txt,chat_type="group")== (True,DENIED)
        assert ":5099/?qq=login" in await slash("qq","qr")
        plugin=importlib.import_module("hermes_plugins.neronet")
        with patch.object(plugin,"accounts",new=AsyncMock(return_value={"secondary":{"bot":"400004","running":False}})):
            reply=await slash("qq","qr 副")
            assert ":5101/?qq=login" in reply and "启动副号" in reply
        assert await slash("qq","qr",user_id="stranger")==DENIED
        assert await slash("qq","qr",is_bot=True)==DENIED
        assert await lookup_module.feishu_reply({"view":"qr"},{**dm,"actor_id":"stranger"})==DENIED
        print("Login links only, pinned private caller and both slots OK")
        assert await slash("groups", "", is_bot=True) == DENIED
        adapter.read_groups.assert_not_called()
        handled, reply = await receive(question)
        assert handled and "Example" in reply
        assert "Example" in await slash("groups", "")
        assert "Example" in await slash("qq", "find 101")
        assert "Example" not in await slash("groups", "2")
        result = await asyncio.to_thread(call, **dm)
        assert result == {"view": "count", "total": 1, "matched": 1}, result
        assert adapter.read_groups.await_count == 5
        adapter.read_groups.return_value = [{"group_id": 101, "group_name": "Example", "member_count": 1}]
        adapter._read_list = AsyncMock(return_value=[
            {"group_id": 101, "user_id": 123456, "role": "owner", "nickname": "=1+2"}])
        target = SimpleNamespace(send=AsyncMock(return_value=SimpleNamespace(success=True)))
        uploaded = []
        async def document(chat_id, file_path, file_name):
            from openpyxl import load_workbook
            assert chat_id == pin["chat_id"] and file_name.endswith(".xlsx")
            uploaded.append(Path(file_path))
            book = load_workbook(file_path)
            assert len(book.worksheets) == 3
            assert book.worksheets[2]["G7"].data_type == "s"
            assert book.worksheets[2]["G7"].value == "=1+2"
            book.close()
            return SimpleNamespace(success=True)
        target.send_document = AsyncMock(side_effect=document)
        def resolve(platform, chat_id=None):
            assert (platform.value, chat_id) in [("neronet", None), ("feishu", pin["chat_id"])]
            return (object(), target if platform.value == "feishu" else adapter)
        with patch("gateway.outbound.senders._live_adapter", side_effect=resolve):
            for change in (dict(chat_type="group"), dict(user_id="other"), dict(chat_id="oc_other")):
                assert await receive("Example群成员有哪些", **change) == (True, DENIED)
                assert await slash("qq", "export 101", **change) == DENIED
            adapter._read_list.assert_not_called()
            handled, response = await receive("Example群成员有哪些")
            assert handled and "正在核对" in response, response
            await asyncio.gather(*list(adapter.roster_tasks.values()))
            assert "群主｜" in target.send.await_args.kwargs["content"]
            adapter._read_list.assert_awaited_once_with("get_group_member_list", {"group_id": 101, "no_cache": True}, 45)
            assert "正在核对" in await slash("qq", "export 101")
            await asyncio.gather(*list(adapter.roster_tasks.values()))
            assert uploaded and not uploaded[0].exists()
            assert "Excel" in target.send.await_args.kwargs["content"], target.send.await_args
            first = adapter._read_list.return_value
            adapter._read_list.return_value = first + [
                dict(group_id=101, user_id=200000+i, nickname="Test", role="member") for i in range(80)]
            await receive("Example群成员有哪些")
            await asyncio.gather(*list(adapter.roster_tasks.values()))
            assert len(uploaded) == 2 and not uploaded[-1].exists()
            assert "Excel" in target.send.await_args.kwargs["content"]
            requests = adapter._read_list.await_count
            await slash("qq", "members Example 4")
            await asyncio.gather(*list(adapter.roster_tasks.values()))
            assert "200079" in target.send.await_args.kwargs["content"]
            assert adapter._read_list.await_count == requests
            assert "error" in await adapter.roster("neronet", {"keyword": "Example", "page": 4})
            adapter._read_list.return_value = first
            target.send_document.side_effect = OSError()
            await slash("qq", "export 101")
            await asyncio.gather(*list(adapter.roster_tasks.values()))
            assert "群主｜" in target.send.await_args.kwargs["content"]
            assert "error" in await lookup_module.lookup({"view": "members", "keyword": "101"})
            print("Direct member routes, file and text fallback, private chat boundaries OK")
    print("Feishu admission, slash commands, tool, sender and chat boundaries OK")


if __name__ == "__main__":
    asyncio.run(main())
