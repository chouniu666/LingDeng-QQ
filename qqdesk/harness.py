"""Small, owner-only DeepSeek Harness bridge.

It never accepts a shell string. The fixed workspace and fixed subcommands keep
the QQ companion from becoming a remote command runner. If dsh is not installed
the bridge reports that state and the rest of QQ remains available.
"""
import os
import shutil
import subprocess
from pathlib import Path

from .core import Refused


WORKSPACE = Path("/workspace/deepseek-harness")


def run(request):
    request = str(request or "状态").strip()
    exe = shutil.which("dsh") or shutil.which("deepseek-harness")
    if request in ("状态", "status"):
        if not exe:
            return "DeepSeek Harness 未安装。已预留 /workspace/deepseek-harness，QQ 机器人不会自行下载或执行安装。"
        branch = "未知"
        if WORKSPACE.is_dir():
            try:
                branch = subprocess.check_output(["git","-C",str(WORKSPACE),"branch","--show-current"],text=True,timeout=4).strip() or "detached"
            except Exception:
                pass
        return f"DeepSeek Harness 可用 · 工作区 {WORKSPACE} · 分支 {branch}"
    if request in ("检查", "测试"):
        if not exe:
            return "DeepSeek Harness 未安装，无法检查。"
        if not WORKSPACE.is_dir():
            return "DeepSeek Harness 工作区不存在，请先把项目放到 /mnt/user/appdata/neronet/deepseek-harness。"
        try:
            p=subprocess.run([exe,"--profile","headless","--approval-policy","ask","检查当前工作区的测试状态，只报告结果，不修改文件。"],cwd=str(WORKSPACE),capture_output=True,text=True,timeout=120)
            out=(p.stdout or p.stderr).strip()
            return ("Harness 检查结果\n"+out)[:3000] if out else "Harness 没有返回结果。"
        except subprocess.TimeoutExpired:
            return "Harness 检查超过 120 秒，已停止。"
    raise Refused("开发功能只支持「开发 状态」和「开发 检查」，不会从 QQ 执行任意命令。")
