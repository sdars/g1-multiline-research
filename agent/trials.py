#!/usr/bin/env python3
"""Google AI Pro 免费试用固定顺序叠加。

顺序是外部实测约束，不能按试用时长重新排序：
  2 个月 -> 3 个月(Play) -> 12 个月 -> 18 个月

18 个月档必须位于第 4 位；任何一项缺失都停止，不生成缩短后的购物车。
本脚本只负责查询 offer 和拉起 Play 收银台，不自动确认付款。
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

import driver
import frida

# (productId, 期望 offerId, 展示时长, 免费期 billing period)
TRIAL_ORDER = [
    ("g1.2tb.ai.2months_eft", "eft-2months", "2 个月", "P2M"),
    ("g1.play.2tb.ai", "eft-3mo", "3 个月", "P3M"),
    ("g1.2tb.ai.12months_eft", "eft-12months", "12 个月", "P1Y"),
    ("g1.2tb.ai.18months_eft", "eft-18months", "18 个月", "P1Y6M"),
]

PROBE = Path(__file__).resolve().parent.parent / "probe" / "probe_generic.c.js"
SERIAL = os.environ.get("ADB_SERIAL", driver.SERIAL)
driver.SERIAL = SERIAL


class FullProbe:
    """直接注入带 Java bridge 的完整探针，结构化收发 Billing 查询。"""

    def __init__(self, timeout=90):
        self.timeout = timeout
        self.events = []
        self.session = None
        self.script = None

    def _on_message(self, message, _data):
        if message.get("type") == "error":
            self.events.append({"ev": "error", "message": message.get("stack")})
        else:
            self.events.append(message.get("payload") or {})

    def __enter__(self):
        if not PROBE.is_file():
            raise RuntimeError("缺少完整探针：%s" % PROBE)
        dev = driver.Device()
        pid = dev.preflight()
        remote = frida.get_device_manager().add_remote_device("127.0.0.1:27042")
        self.session = remote.attach(pid)
        self.script = self.session.create_script(PROBE.read_text(encoding="utf-8"), runtime="v8")
        self.script.on("message", self._on_message)
        self.script.load()
        self.wait("ready", self.timeout)
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            if self.session:
                self.session.detach()
        except Exception:
            pass

    def wait(self, event, timeout=None, after=0):
        deadline = time.time() + (timeout or self.timeout)
        while time.time() < deadline:
            for item in self.events[after:]:
                if item.get("ev") == "error":
                    raise RuntimeError("探针错误：%s" % item.get("message"))
                if item.get("ev") == event:
                    return item
            time.sleep(0.25)
        raise TimeoutError("等待探针事件超时：%s" % event)

    def command(self, message):
        self.script.post({"type": "cmd", **message})

    def details(self, ids):
        mark = len(self.events)
        self.command({"op": "details", "ids": ids})
        event = self.wait("details", 75, mark)
        return event.get("rows") or [], event.get("unfetched") or []


def select_trials(rows):
    """按固定顺序选每个 SKU 的免费期 offer。"""
    selected = []
    errors = []
    for product, expected_offer, label, expected_period in TRIAL_ORDER:
        offers = [row for row in rows if row.get("id") == product]
        candidates = []
        for row in offers:
            phases = row.get("phases") or []
            if not phases:
                continue
            first = phases[0]
            try:
                micros = int(first.get("micros") or -1)
            except (TypeError, ValueError):
                continue
            if micros != 0:
                continue
            if str(first.get("period") or "") != expected_period:
                continue
            candidates.append(row)

        exact = [row for row in candidates if str(row.get("offer") or "") == expected_offer]
        if exact:
            chosen = exact[0]
        elif candidates:
            chosen = candidates[0]
        else:
            errors.append("%s 缺少 %s 免费试用 offer" % (product, expected_period))
            continue
        selected.append({
            "product": product,
            "offer": str(chosen.get("offer") or "(base)"),
            "label": label,
            "phases": chosen.get("phases"),
            "token": str(chosen.get("token")),
        })
    return selected, errors


def print_scan(selected, unfetched):
    print("\n固定叠加顺序（不可重排）：", flush=True)
    for index, item in enumerate(selected, 1):
        phases = " -> ".join(
            "%s/%s" % (phase.get("price") or phase.get("micros"), phase.get("period"))
            for phase in (item.get("phases") or [])
        )
        print("  %d. %-30s %-14s %-9s %s" % (
            index, item["product"], item["offer"], item["label"], phases,
        ), flush=True)
        print("     token=%s..." % item["token"][:24], flush=True)
    if unfetched:
        print("  未返回商品：%s" % ", ".join(map(str, unfetched)), flush=True)


def adb(*args, timeout=30):
    return subprocess.run(
        ["adb", "-s", SERIAL] + list(args),
        check=False, capture_output=True, text=True, timeout=timeout,
    )


def account_email():
    result = adb("shell", "dumpsys account", timeout=20)
    match = re.search(r"Account \{name=([^,]+), type=com\.google\}", result.stdout or "")
    return match.group(1).strip() if match else ""


def masked_account(email):
    if not email:
        return "unknown"
    local, _, domain = email.partition("@")
    return "%s***@%s" % (local[:1], domain or "unknown")


def load_ui(path):
    try:
        return ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None


def ui_texts(path):
    root = load_ui(path)
    if root is None:
        return []
    return [
        (node.get("text") or "").strip()
        for node in root.iter("node")
        if (node.get("text") or "").strip()
    ]


def play_iab_order():
    """从 Finsky 的 iabData Intent 日志读取真实下单顺序。"""
    result = adb("logcat", "-d", "-t", "1200", timeout=30)
    lines = [line for line in (result.stdout or "").splitlines() if "iabData:subs:" in line]
    if not lines:
        return []
    line = lines[-1]
    return re.findall(r"subs:com\.google\.android\.apps\.subscriptions\.red:(g1\.[^,\s]+)", line)


def evaluate_checkout_texts(texts, order, products):
    """收银台可能停在购物车、最终确认页，或已经自动进入处理页。"""
    order_ok = len(order) == 4 and order[-1] == "g1.2tb.ai.18months_eft"
    products_ok = order == products
    final_page = any("通过 Play 订阅" in text for text in texts)
    paid = any(text in ("付款成功", "正在处理") for text in texts)
    item_count = sum(1 for text in texts if text == "Google AI Pro (5 TB)")
    extra = any("以及另外 1 个" in text for text in texts)
    if final_page:
        return {
            "checkout_page": True,
            "four_items": item_count >= 4 and extra,
            "fourth_is_18": order_ok,
            "products_match": products_ok,
        }
    if paid:
        return {
            "payment_page": True,
            "fourth_is_18": order_ok,
            "products_match": products_ok,
        }
    bullets = sum(1 for text in texts if text == "• Google AI Pro (5 TB)")
    return {
        "checkout_page": True,
        "four_items": bullets == 4 and extra,
        "today_zero": "US$0.00" in texts and "今天" in texts,
        "fourth_is_18": order_ok,
        "products_match": products_ok,
    }


def capture_evidence(products):
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    base = (Path(__file__).resolve().parent.parent / "tmp/逆向分析"
            / datetime.now(UTC).strftime("%Y-%m-%d") / "pro-trials" / stamp)
    base.mkdir(parents=True, exist_ok=True)
    remote = "/sdcard/pro_trials_checkout.xml"
    adb("shell", "uiautomator dump %s" % remote, timeout=30)
    adb("pull", remote, str(base / "checkout-ui.xml"), timeout=30)
    with open(base / "checkout.png", "wb") as target:
        subprocess.run(
            ["adb", "-s", SERIAL, "exec-out", "screencap", "-p"],
            check=False, stdout=target, timeout=30,
        )

    email = account_email()
    ui_path = base / "checkout-ui.xml"
    if email:
        ui_path.write_text(
            ui_path.read_text(encoding="utf-8", errors="replace").replace(
                email, masked_account(email)
            ),
            encoding="utf-8",
        )
    texts = ui_texts(ui_path)
    order = play_iab_order()
    checks = evaluate_checkout_texts(texts, order, products)
    report = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "account": masked_account(email),
        "products": products,
        "play_iab_order": order,
        "checks": checks,
        "checkout_texts": texts,
        "evidence": {
            "ui": str(base / "checkout-ui.xml"),
            "screenshot": str(base / "checkout.png"),
        },
    }
    (base / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n[verify] 页面=%s 四项/支付=%s 18个月第4位=%s" % (
        "final" if "checkout_page" in checks and not checks.get("today_zero", False) else "cart/payment",
        checks.get("four_items", checks.get("payment_page")),
        checks["fourth_is_18"],
    ), flush=True)
    print("[evidence] %s" % base, flush=True)
    return base, checks


def launch_fixed(selected):
    products = [item["product"] for item in selected]
    tokens = [item["token"] for item in selected]
    print("\n[launch] %d 项，顺序=%s" % (len(products), products), flush=True)
    result = driver.launch([], products, [None] * len(products), 0, "", tokens)
    print("[launch] code=%s msg=%s" % (result.get("code"), result.get("msg")), flush=True)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="按固定顺序叠加 Google AI Pro 免费试用")
    parser.add_argument("--launch", action="store_true", help="查询通过后拉起 Play 收银台")
    parser.add_argument("--json", action="store_true", help="输出结构化结果（token 脱敏）")
    args = parser.parse_args(argv)

    products = [item[0] for item in TRIAL_ORDER]
    selected = None
    with FullProbe() as probe:
        rows, unfetched = probe.details(products)
        selected, errors = select_trials(rows)
        if errors:
            for error in errors:
                print("[X] %s" % error, file=sys.stderr, flush=True)
            print("[X] 四项不完整，禁止拉起收银台", file=sys.stderr, flush=True)
            return 1
        if [item["product"] for item in selected] != products:
            print("[X] 内部顺序校验失败", file=sys.stderr, flush=True)
            return 1
        if selected[-1]["product"] != "g1.2tb.ai.18months_eft":
            print("[X] 18 个月档不在第 4 位，停止", file=sys.stderr, flush=True)
            return 1

        print_scan(selected, unfetched)
        if args.json:
            print(json.dumps([
                {k: v for k, v in item.items() if k != "token"}
                for item in selected
            ], ensure_ascii=False, indent=2), flush=True)
        if not args.launch:
            print("\n[scan] 仅查询，未拉起收银台。加 --launch 执行。", flush=True)
            return 0

    result = launch_fixed(selected)
    if result.get("code") == 0:
        time.sleep(4)
        _, checks = capture_evidence(products)
        if not all(checks.values()):
            return 3
    return 0 if result.get("code") == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
