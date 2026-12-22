"""A local text-only Hermes platform. No generic OneBot action tool."""
import asyncio
from collections import deque
import hmac
import json
import logging
import re
import time
import uuid
from http import HTTPStatus
from hermes_constants import get_hermes_home
from gateway.config import Platform
from gateway.platforms.base import BasePlatformAdapter, SendResult
from gateway.platforms.event import MessageEvent, MessageType
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed
from .policy import accept
from .directory import HELP, PRIVATE, command, directory, render, validate
from .lookup import register_lookup, management, control, accounts
from . import members

log = logging.getLogger(__name__)


def settings():
    return json.loads((get_hermes_home() / "neronet-local.json").read_text(encoding="utf-8"))


def seed():
    try:
        s = settings()
        bot, owner = s["bot"], s["owner"]
        if len(s["token"]) >= 40 and bot.isdecimal() and owner.isdecimal() and bot != owner:
            return {"allow_from": [owner], "group_allow_from": [], "allowed_users": [owner]}
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        pass
    return None


class QQ(BasePlatformAdapter):
    allow_from_covers_groups = True

    def __init__(self, config, **kwargs):
        super().__init__(config=config, platform=Platform("neronet"))
        self.opts = settings()
        self.owner = self.opts["owner"]
        self.bot = self.opts["bot"]
        self.config.extra.update(seed())
        self.ws = self.listener = None
        self.pending = {}
        self.recent = deque(maxlen=512)
        self.groups = {}
        self.inbox = asyncio.Queue(maxsize=32)
        self.worker = None
        self.gateway_loop = None
        self.heartbeat = None
        self.roster_cache = {}
        self.roster_tasks = {}

    async def auth(self, ws, request):
        fields = request.headers.get_all("Authorization")
        if (request.path != "/onebot" or ws.remote_address[0] != self.opts["peer"]
                or len(fields) != 1 or not hmac.compare_digest(fields[0].encode(), ("Bearer " + self.opts["token"]).encode())
                or request.headers.get_all("Origin")):
            return ws.respond(HTTPStatus.FORBIDDEN, "Forbidden")
        state = await accounts()
        bot = state.get("bot")
        if (not isinstance(bot,str) or not re.fullmatch("[1-9][0-9]{4,10}",bot) or bot==self.owner
                or bot not in state.get("bots",[]) or state.get("busy") or self.ws is not None
                or request.headers.get_all("X-Self-ID") not in ([], [bot])):
            return ws.respond(HTTPStatus.FORBIDDEN, "Forbidden")
        ws.selected_bot = bot

    async def connect(self, *, is_reconnect=False):
        self.gateway_loop = asyncio.get_running_loop()
        self.listener = await serve(self.receive, self.opts["bind"], self.opts["port"],
                                    process_request=self.auth, compression=None, max_size=2**23,
                                    ping_interval=30, ping_timeout=30)
        self.worker = asyncio.create_task(self.consume())
        self._mark_connected()
        log.info("NeroNet listener ready, awaiting selected QQ account")
        return True

    async def disconnect(self):
        self.gateway_loop = None
        jobs = list(self.roster_tasks.values())
        for job in jobs:
            job.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        self.roster_cache.clear()
        if self.listener:
            self.listener.close()
            await self.listener.wait_closed()
            self.listener = None
        if self.worker:
            self.worker.cancel()
            await asyncio.gather(self.worker, return_exceptions=True)
        self._mark_disconnected()

    async def receive(self, ws):
        if self.ws is not None:
            await ws.close(1008)
            return
        if self.bot != ws.selected_bot:
            self.recent.clear()
            self.groups.clear()
            self.roster_cache.clear()
        self.bot = ws.selected_bot
        self.ws = ws
        self.heartbeat = None
        log.info("NeroNet client attached")
        probe = None
        marker = get_hermes_home() / ".neronet-check-groups"
        if marker.is_file():
            marker.unlink()
            probe = asyncio.create_task(self.read_groups(check=True))
        try:
            async for raw in ws:
                try:
                    ev = json.loads(raw)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(ev, dict):
                    continue
                if ev.get("post_type") == "meta_event":
                    self.on_meta(ev)
                    continue
                echo = ev.get("echo")
                if isinstance(echo, str) and echo in self.pending:
                    fut = self.pending[echo]
                    if not fut.done():
                        fut.set_result(ev)
                    continue
                data = accept(ev, self.bot, self.owner)
                if not data or data[:2] in self.recent or self.inbox.full():
                    continue
                self.recent.append(data[:2])
                self.inbox.put_nowait(data)
        except ConnectionClosed:
            pass
        finally:
            self.ws = None
            self.heartbeat = None
            self.roster_cache.clear()
            for job in list(self.roster_tasks.values()):
                job.cancel()
            while not self.inbox.empty():
                self.inbox.get_nowait()
                self.inbox.task_done()
            if probe is not None and not probe.done():
                probe.cancel()
            for fut in list(self.pending.values()):
                if not fut.done():
                    fut.set_exception(ConnectionError("Disconnected"))
            log.info("NeroNet client detached")

    async def consume(self):
        while True:
            chat, mid, text = await self.inbox.get()
            try:
                group = chat.startswith("g-")
                cmd = management(text)
                if cmd is not None and chat == self.owner:
                    await self.send(chat,await control("neronet",cmd))
                    continue
                args = command(text)
                if group:
                    self.groups[chat] = time.monotonic()
                if args is not None:
                    if group:
                        reply = PRIVATE
                    elif args["view"] == "help":
                        reply = HELP
                    elif args["view"] in members.VIEWS:
                        if not self.start_roster("neronet", self.qq_roster, args):
                            await self.send(chat, members.BUSY)
                        continue
                    else:
                        reply = render(await self.query(args), args)
                    sent = await self.send(chat, reply)
                    if not sent.success:
                        log.warning("NeroNet command reply not confirmed")
                    continue
                source = self.build_source(chat_id=chat, chat_name=chat, chat_type="group" if group else "dm",
                                           user_id=self.owner, user_name=self.owner, message_id=chat + ":" + mid)
                await self.handle_message(MessageEvent(source=source, text=text, message_type=MessageType.TEXT,
                                                       message_id=chat + ":" + mid))
            except Exception as exc:
                log.warning("NeroNet dispatch failed (%s)", type(exc).__name__)
            finally:
                self.inbox.task_done()

    def on_meta(self, event):
        status = event.get("status")
        if (event.get("meta_event_type") == "heartbeat" and str(event.get("self_id")) == self.bot
                and isinstance(status, dict) and type(status.get("online")) is bool
                and type(event.get("time")) is int and -10 <= time.time() - event["time"] <= 75):
            if self.heartbeat is None:
                log.info("NeroNet first heartbeat received: online=%s", status["online"])
            self.heartbeat = (time.monotonic() - max(0, time.time() - event["time"]), status["online"])

    async def query(self, args):
        if not validate(args):
            return {"error": HELP}
        if args["view"]=="qr_secondary":
            info=(await accounts()).get("secondary")
            if not info:
                return {"error":"暂时无法确认副号配置，请先发送 /qq 机器人。"}
            note=("已在线，无需扫码。" if info.get("online") else
                  "请打开副号面板核对并扫码。" if info.get("running") else
                  "默认关闭。请先发送 /qq 启动副号 并确认。")
            return dict(view="qr_secondary",login_page="http://192.0.2.10:5101/?qq=login",
                        message=f"副号 {info['bot']}。{note}")
        if args["view"]=="qr":
            status=await self.query({"view":"status"})
            if "error" in status:
                return status
            note=("已在线，无需再次扫码。" if status["online"] is True else
                  "请在可信局域网打开登录页，按提示验证管理密码并扫码。")
            return dict(view=args["view"],login_page="http://192.0.2.10:5099/?qq=login",
                        online=status["online"],message=f"当前机器人 {status['bot']}。{note}")
        if args["view"] == "status":
            bot=self.bot
            if self.ws is None:
                state=await accounts()
                if not state.get("bot"):
                    return {"error":"机器人账号暂无法确认，请稍后重试 /qq 机器人。"}
                bot=state["bot"]
            beat = self.heartbeat
            age = int(time.monotonic() - beat[0]) if beat else None
            online = beat[1] if self.ws and beat and age <= 75 else None
            return dict(view="status", bot=bot, connected=self.ws is not None,
                        online=online, heartbeat_seconds_ago=age)
        return directory(await self.read_groups(), **args)

    def start_roster(self, origin, function, *args):
        if origin in self.roster_tasks:
            return False

        async def run():
            try:
                await function(*args)
            except Exception as exc:
                log.warning("NeroNet private report failed (%s)", type(exc).__name__)
            finally:
                self.roster_tasks.pop(origin, None)

        self.roster_tasks[origin] = asyncio.create_task(run())
        return True

    async def roster(self, origin, args):
        key = args["keyword"]
        if args.get("page", 1) > 1:
            _, cached = self.roster_cache.get(origin, (None, None))
            from .directory import normalized
            if cached and normalized(cached["keyword"]) == normalized(key):
                return cached
            return {"error": "翻页所需的名单已过期，请重新查询第一页。"}

        async def fetch(group_id):
            return await self._read_list("get_group_member_list", {"group_id": group_id, "no_cache": True}, 45)

        try:
            report = await asyncio.wait_for(members.collect(await self.read_groups(), key, fetch), timeout=180)
        except asyncio.TimeoutError:
            return {"error": "查询超时。请用更具体的关键词或群号缩小范围。"}
        if "error" not in report:
            token = object()
            self.roster_cache[origin] = (token, report)

            def expire():
                if self.roster_cache.get(origin, (None,))[0] is token:
                    self.roster_cache.pop(origin, None)

            asyncio.get_running_loop().call_later(600, expire)
        return report

    async def qq_roster(self, args):
        if args["view"] == "export":
            await self.send(self.owner, "请在绑定的飞书私聊使用 /qq export 导出文件。QQ 私聊使用 /qq members 加群号或关键词查看分批名单。")
            return
        report = await self.roster("neronet", args)
        for i, message in enumerate(members.pages(report, args)):
            if i:
                await asyncio.sleep(1.2)
            if not (await self.send(self.owner, message)).success:
                log.warning("NeroNet command reply not confirmed")
                break

    async def read_groups(self, *, check=False):
        rows = await self._read_list("get_group_list", {}, 15)
        if check and rows is not None:
            counts = directory(rows, "count")
            top, muted = directory(rows, "top"), directory(rows, "muted")
            log.info("NeroNet group list check: total=%s ranked=%s mute_unknown=%s",
                     counts.get("total"), top.get("matched"), muted.get("unknown"))
        return rows

    async def _read_list(self, action, params, timeout):
        if action not in ("get_group_list", "get_group_member_list"):
            raise ValueError("Unknown directory action")
        if self.ws is None:
            return None
        echo = uuid.uuid4().hex
        fut = self.pending[echo] = asyncio.get_running_loop().create_future()
        try:
            await self.ws.send(json.dumps({"action": action, "params": params, "echo": echo}))
            result = await asyncio.wait_for(fut, timeout=timeout)
            rows = result.get("data")
            if result.get("retcode") == 0 and result.get("status") == "ok" and isinstance(rows, list):
                return rows
            log.warning("NeroNet %s rejected: %s", action, result.get("retcode"))
        except (ConnectionClosed, OSError, asyncio.TimeoutError):
            log.warning("NeroNet %s connection unavailable", action)
        finally:
            self.pending.pop(echo, None)
        return None

    async def send(self, chat_id, content, reply_to=None, metadata=None):
        chat = str(chat_id)
        if chat == self.owner:
            target, action = {"user_id": int(chat)}, "send_private_msg"
        else:
            return SendResult(success=False, error="Destination denied")
        if not self.ws:
            return SendResult(success=False, error="NeroNet offline")
        echo = uuid.uuid4().hex
        fut = self.pending[echo] = asyncio.get_running_loop().create_future()
        try:
            msg = [{"type": "text", "data": {"text": content}}]
            await self.ws.send(json.dumps({"action": action, "params": {**target, "message": msg}, "echo": echo}))
            result = await asyncio.wait_for(fut, timeout=20)
            if result.get("retcode") == 0 and result.get("status") == "ok":
                return SendResult(success=True, message_id=str((result.get("data") or {}).get("message_id", echo)))
            return SendResult(success=False, error="OneBot rejected message")
        except (ConnectionClosed, OSError, asyncio.TimeoutError):
            return SendResult(success=False, error="OneBot delivery unconfirmed")
        finally:
            self.pending.pop(echo, None)

    async def get_chat_info(self, chat_id):
        return {"name": str(chat_id), "type": "group" if str(chat_id).startswith("g-") else "dm"}


def register(ctx):
    register_lookup(ctx)
    ctx.register_platform(name="neronet", label="NeroNet QQ", adapter_factory=QQ,
                          check_fn=lambda: True, validate_config=lambda config: bool(seed()),
                          is_connected=lambda config: bool(seed()), env_enablement_fn=seed,
                          allowed_users_env="NERONET_ALLOWED_USERS", allow_all_env="NERONET_ALLOW_ALL_USERS",
                          required_env=[], max_message_length=1800, allow_update_command=False,
                          platform_hint="QQ 纯文字。通过 qq_manage 的账号 列表核对全部机器人。群目录默认主号，副号用副 群列表和副 群管。切换、退出、启停副号须本人私聊确认。涉及此机器人账号、状态、群目录、群成员或操作时先用 skill_view 读取 neronet:qq-bot。仅在授权好友私聊用 qq_lookup 查当前数据。成员名单由私聊 /qq members 和 /qq admins 直接处理，飞书私聊可用 /qq export。授权私聊通过 qq_manage 查询和预览群管操作。确认命令只能用户本人发送。工具不可用时提示私聊命令。不得用终端、文件、数据库或通用发送工具查询 QQ。不要输出 CQ 控制码。")
