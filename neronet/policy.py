"""Only pass plain text addressed to the configured account."""
import time


def accept(event, bot, owner):
    if not isinstance(event, dict) or event.get("post_type") != "message":
        return
    if not (bot.isdecimal() and owner.isdecimal() and bot != owner):
        return
    if str(event.get("self_id")) != bot or str(event.get("user_id")) != owner:
        return
    sender = event.get("sender")
    if not isinstance(sender, dict) or str(sender.get("user_id")) != owner:
        return
    stamp = event.get("time")
    if not isinstance(stamp, int) or not -30 <= time.time() - stamp <= 180:
        return
    mid = str(event.get("message_id"))
    if not mid.removeprefix("-").isdecimal():
        return
    parts = event.get("message")
    if not isinstance(parts, list) or not all(isinstance(p, dict) and isinstance(p.get("data"), dict) for p in parts):
        return
    kind = event.get("message_type")
    if kind == "private" and event.get("sub_type") == "friend":
        chat = owner
    else:
        return
    text = "".join(p["data"]["text"] for p in parts if p.get("type") == "text"
                   and isinstance(p["data"].get("text"), str)).strip()
    if text and not text.startswith(("#","＃")) and len(text) <= 12000:
        return chat, mid, text
