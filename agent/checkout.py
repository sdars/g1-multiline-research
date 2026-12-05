#!/usr/bin/env python3
"""Play 收银台辅助驱动。

前置：`agent/trials.py --launch` 已把固定顺序的 4 项试用拉进收银台。

默认只做界面校验和动作预演；加 --execute 才真正点击“订阅”。
密码只从环境变量 GOOGLE_ACCOUNT_PASSWORD 读取，不落盘、不打印、不写报告。
"""

import argparse
import os
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

import frida
import trials

SERIAL = os.environ.get("ADB_SERIAL", trials.SERIAL)
PLAY = "com.android.vending"
ONE = "com.google.android.apps.subscriptions.red"
PASSWORD_ENV = "GOOGLE_ACCOUNT_PASSWORD"
SETPW = Path(__file__).resolve().with_name("setpw.c.js")
FRIDA_PORT = 27042


def adb(*args, timeout=30):
    return subprocess.run(
        ["adb", "-s", SERIAL] + list(args),
        check=False, capture_output=True, text=True, timeout=timeout,
    )


def dump_ui():
    remote = "/sdcard/checkout_ui.xml"
    adb("shell", "uiautomator dump %s" % remote, timeout=25)
    result = adb("exec-out", "cat", remote, timeout=25)
    try:
        return ET.fromstring(result.stdout)
    except ET.ParseError:
        return None


def labels(root):
    if root is None:
        return []
    rows = []
    for node in root.iter("node"):
        text = (node.get("text") or "").strip()
        desc = (node.get("content-desc") or "").strip()
        class_name = node.get("class") or ""
        clickable = node.get("clickable") == "true"
        bounds = parse_bounds(node.get("bounds") or "")
        if text or desc:
            rows.append({
                "text": text, "desc": desc, "class": class_name,
                "clickable": clickable, "bounds": bounds,
            })
    return rows


def parse_bounds(raw):
    match = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", raw)
    if not match:
        return None
    return tuple(int(value) for value in match.groups())


def all_text(root):
    return "\n".join(
        item["text"] or item["desc"] for item in labels(root)
    )


def find_label(root, value, prefer_button=False):
    matches = [
        item for item in labels(root)
        if item["text"] == value or item["desc"] == value
    ]
    if prefer_button:
        buttons = [item for item in matches if "Button" in item["class"]]
        if buttons:
            matches = buttons
    matches = [item for item in matches if item["bounds"]]
    if not matches:
        return None
    if prefer_button:
        return max(matches, key=lambda item: item["bounds"][1])
    return matches[0]


def tap(item):
    x1, y1, x2, y2 = item["bounds"]
    x, y = (x1 + x2) // 2, (y1 + y2) // 2
    print("[tap] %s @ %d,%d" % (item["text"] or item["desc"], x, y), flush=True)
    adb("shell", "input", "tap", str(x), str(y), timeout=15)


def wait_for_label(values, timeout=60):
    values = set(values)
    deadline = time.time() + timeout
    root = None
    while time.time() < deadline:
        root = dump_ui()
        current = labels(root)
        for item in current:
            if item["text"] in values or item["desc"] in values:
                return root, item
        time.sleep(1)
    return root, None


def wait_for_text(predicate, timeout=60):
    deadline = time.time() + timeout
    root = None
    while time.time() < deadline:
        root = dump_ui()
        if predicate(all_text(root)):
            return root
        time.sleep(1)
    return root


def is_pro_plan_text(text):
    # Compose 会把标题拆成 "Google AI" / "Pro" / "(5 TB)" 三个节点。
    name_ok = "Google AI Pro" in text or ("Google AI" in text and "Pro" in text)
    return "当前方案" in text and "5 TB" in text and name_ok


def ensure_frida():
    adb("forward", "tcp:%d" % FRIDA_PORT, "tcp:%d" % FRIDA_PORT, timeout=15)
    if adb("shell", "pidof fs166", timeout=15).stdout.strip():
        return
    adb("shell", "su -c 'setsid /data/local/tmp/fs166 -l 0.0.0.0:%d >/dev/null 2>&1 &'" % FRIDA_PORT, timeout=20)
    for _ in range(20):
        if adb("shell", "pidof fs166", timeout=10).stdout.strip():
            return
        time.sleep(0.5)
    raise RuntimeError("frida-server 未启动")


def set_password():
    password = os.environ.get(PASSWORD_ENV, "")
    if not password:
        print("[password] 未设置 %s，停止在密码页；设置后重跑本脚本。" % PASSWORD_ENV, flush=True)
        return False
    if not SETPW.is_file():
        raise RuntimeError("缺少 %s" % SETPW)
    pid_text = adb("shell", "pidof %s" % PLAY, timeout=15).stdout.split()
    if not pid_text:
        raise RuntimeError("Play 进程不存在")
    ensure_frida()
    remote = frida.get_device_manager().add_remote_device("127.0.0.1:%d" % FRIDA_PORT)
    session = remote.attach(int(pid_text[0]))
    messages = []
    script = session.create_script(SETPW.read_text(encoding="utf-8"), runtime="v8")
    script.on("message", lambda message, _data: messages.append(message))
    script.load()
    time.sleep(1)
    script.exports_sync.setpw(password)
    time.sleep(1)
    session.detach()
    payloads = [message.get("payload") or {} for message in messages]
    return any(
        payload.get("ev") == "setpw_done" and int(payload.get("hits") or 0) > 0
        for payload in payloads
    )


def validate_cart(root):
    text = all_text(root)
    bullets = text.count("• Google AI Pro (5 TB)")
    checks = {
        "four_bullets": bullets == 4,
        "today_zero": "今天" in text and "US$0.00" in text,
        "extra_item": "以及另外 1 个" in text,
    }
    print("[cart] %s" % checks, flush=True)
    return all(checks.values())


def is_final_page(root):
    text = all_text(root)
    return (
        "通过 Play 订阅" in text
        and text.count("Google AI Pro (5 TB)") >= 4
        and "以及另外 1 个" in text
    )


def save_evidence(root, tag):
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    base = (Path(__file__).resolve().parent.parent / "tmp/逆向分析"
            / datetime.now(UTC).strftime("%Y-%m-%d") / "pro-trials"
            / (tag + "-" + stamp))
    base.mkdir(parents=True, exist_ok=True)
    # 不保存密码页的原始 UI；只在页面不含密码提示时落盘。
    text = all_text(root)
    email = trials.account_email()
    if email:
        text = text.replace(email, trials.masked_account(email))
    if "输入您的密码" not in text:
        raw = ET.tostring(root, encoding="unicode")
        if email:
            raw = raw.replace(email, trials.masked_account(email))
        (base / "ui.xml").write_text(raw, encoding="utf-8")
    with open(base / "screen.png", "wb") as target:
        subprocess.run(
            ["adb", "-s", SERIAL, "exec-out", "screencap", "-p"],
            check=False, stdout=target, timeout=30,
        )
    (base / "summary.md").write_text(
        "# %s\n\n```text\n%s\n```\n" % (tag, text),
        encoding="utf-8",
    )
    print("[evidence] %s" % base, flush=True)
    return base


def is_post_purchase(root):
    text = all_text(root)
    return any(state in text for state in (
        "付款成功", "正在处理", "要启用购物身份验证设置吗？", "开启备用付款方式？"
    ))


def finish_after_purchase(root):
    # 购买成功后的两个推荐弹窗：关闭它们，不影响已成交订单。
    for label in ("不用了", "确定", "管理", "关闭"):
        root = dump_ui()
        item = find_label(root, label, prefer_button=True)
        if item:
            tap(item)
            time.sleep(1)

    root = dump_ui()
    if "开启备用付款方式？" in all_text(root):
        adb("shell", "input", "keyevent", "4", timeout=15)
        time.sleep(1)

    adb("shell", "am start -n %s/.LauncherActivity" % ONE, timeout=20)
    root = wait_for_text(is_pro_plan_text, timeout=60)
    text = all_text(root)
    if not is_pro_plan_text(text):
        raise RuntimeError("Google One 首页未读到 Pro 方案；请人工复核")
    save_evidence(root, "plan")
    return 0


def execute():
    root = dump_ui()
    if root is None:
        raise RuntimeError("无法读取当前页面")
    text = all_text(root)
    if is_pro_plan_text(text):
        print("[info] Google One 已是 Pro，跳过重复购买", flush=True)
        save_evidence(root, "plan-already-active")
        return 0
    if is_post_purchase(root):
        print("[info] 已处于付款后页面，跳过订阅点击", flush=True)
        save_evidence(root, "payment")
        return finish_after_purchase(root)
    if not is_final_page(root):
        if not validate_cart(root):
            raise RuntimeError("当前页面不是四项、今日 US$0.00 的收银台；停止")
        subscribe = find_label(root, "订阅", prefer_button=True)
        if not subscribe:
            raise RuntimeError("找不到“订阅”按钮")
        tap(subscribe)
        time.sleep(3)
        root = dump_ui()
        if not is_final_page(root):
            raise RuntimeError("第一次点击后未进入最终确认页；停止")
    print("[info] 已在最终确认页，点击“订阅”", flush=True)
    subscribe = find_label(root, "订阅", prefer_button=True)
    if not subscribe:
        raise RuntimeError("最终确认页找不到“订阅”按钮")
    tap(subscribe)
    time.sleep(4)

    success_states = {"付款成功", "正在处理", "要启用购物身份验证设置吗？", "开启备用付款方式？"}
    root, _ = wait_for_label({"输入您的密码"} | success_states, timeout=30)
    text = all_text(root)
    if "输入您的密码" in text:
        print("[password] 需要 Play 购买验证", flush=True)
        if not set_password():
            return 10
        root = dump_ui()
        verify = find_label(root, "验证", prefer_button=True)
        if not verify:
            raise RuntimeError("密码页找不到“验证”按钮")
        tap(verify)
        root, _ = wait_for_label(success_states, timeout=90)
        text = all_text(root)

    if not any(state in text for state in success_states):
        raise RuntimeError("未观察到付款成功/处理中；停止，不要重复提交")
    save_evidence(root, "payment")
    return finish_after_purchase(root)


def main(argv=None):
    parser = argparse.ArgumentParser(description="在已拉起的 Play 收银台继续确认购买")
    parser.add_argument("--execute", action="store_true", help="真正点击两处订阅并处理密码页")
    parser.add_argument("--ui-file", default=None, help="用保存的 UI XML 做离线预演")
    args = parser.parse_args(argv)

    if args.ui_file:
        root = ET.parse(args.ui_file).getroot()
        print("[cart] valid=%s" % validate_cart(root), flush=True)
        subscribe = find_label(root, "订阅", prefer_button=True)
        print("[dry-run] 将点击：%s" % (subscribe or "未找到"), flush=True)
        return 0
    if not args.execute:
        root = dump_ui()
        print("[dry-run] 当前为收银台：%s" % validate_cart(root), flush=True)
        print("[dry-run] 加 --execute 才会点击“订阅”。", flush=True)
        return 0
    try:
        return execute()
    except Exception as exc:
        print("[X] %s" % exc, flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
