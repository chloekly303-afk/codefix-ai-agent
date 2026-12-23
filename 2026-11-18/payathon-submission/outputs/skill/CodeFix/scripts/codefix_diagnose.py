#!/usr/bin/env python3
"""CodeFix 代码诊断 CLI（零第三方依赖）。

流程：提交代码 → 演示支付（或等待扫码）→ 执行诊断 → 输出结论与修复代码。

用法：
    python codefix_diagnose.py --file broken.py
    python codefix_diagnose.py --code "print(1/0)" --json
    python codefix_diagnose.py --file broken.py --server http://127.0.0.1:8000

说明：价格为 ¥9.9 一次买断。首次调用会自动完成演示支付并永久解锁；
之后同一 client-id 再调用不再收费。真实支付模式下会打印二维码内容并轮询订单状态。
"""

import argparse
import hashlib
import json
import socket
import sys
import time
import urllib.error
import urllib.request

try:  # Windows 控制台默认 GBK，避免中文输出报错
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def default_client_id():
    """按机器 + 用户生成稳定标识，作为买断授权凭证。"""
    import getpass

    raw = f"{socket.gethostname()}:{getpass.getuser()}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return f"codefix-cli-{digest}"


def call(server, method, path, client_id, payload=None, timeout=30):
    url = server.rstrip("/") + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    request.add_header("X-Client-Id", client_id)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            detail = json.loads(body).get("detail", body)
        except Exception:
            detail = body
        raise SystemExit(f"接口 {path} 返回 {exc.code}：{detail}")
    except urllib.error.URLError as exc:
        raise SystemExit(
            f"无法连接 CodeFix 服务（{url}）：{exc.reason}\n"
            "请先启动服务：在 CodeFix 目录运行 start.bat，"
            "或 cd backend && python -m uvicorn main:app --host 0.0.0.0 --port 8000"
        )


def wait_for_payment(server, order, client_id, pay_timeout):
    """真实支付模式：等待扫码完成。"""
    payment = order.get("payment") or {}
    qr_code = payment.get("qr_code", "")
    print("需要支付 ¥%.1f，请用支付宝扫描以下内容完成支付：" % float(order["amount"]))
    print(qr_code or "（服务端未返回二维码内容）")
    print(f"订单号：{order['id']}，等待支付结果（最长 {pay_timeout} 秒）…")
    deadline = time.time() + pay_timeout
    while time.time() < deadline:
        time.sleep(3)
        latest = call(server, "GET", f"/api/orders/{order['id']}", client_id)["order"]
        if latest.get("status") in ("paid", "diagnosed"):
            print("支付成功，已永久解锁。")
            return latest
        print(".", end="", flush=True)
    raise SystemExit("等待支付超时，请重新运行脚本。")


def print_report(report, cached):
    diagnosis = report.get("diagnosis") or {}
    error = report.get("error") or {}
    verify = report.get("verify") or {}
    execution = report.get("execution") or {}
    payment = report.get("payment") or {}

    print("=" * 64)
    print("CodeFix 诊断报告 · %s" % report.get("id", ""))
    print("=" * 64)
    print("引擎：%s" % report.get("engine_label", report.get("engine", "")))
    if error.get("type"):
        line = f"，第 {error['line']} 行" if error.get("line") else ""
        print("异常：%s: %s%s" % (error["type"], error.get("message", ""), line))
    else:
        print("异常：未捕获到异常（NoError）")
    print("\n结论：%s" % diagnosis.get("summary", ""))
    print("根因：%s" % diagnosis.get("root_cause", ""))
    print("修复策略：%s" % diagnosis.get("fix_strategy", ""))

    if diagnosis.get("explanation"):
        print("\n原理讲解：\n%s" % diagnosis["explanation"])

    print("\n修复代码：\n" + "-" * 64)
    print(report.get("fixed_code", ""))
    print("-" * 64)
    print("复跑验证：%s" % ("通过 ✓" if verify.get("ok") else "未通过"))
    if verify.get("stdout"):
        print("复跑输出：%s" % verify["stdout"].rstrip())
    if execution.get("stdout") and not verify.get("stdout"):
        print("原始输出：%s" % execution["stdout"].rstrip())

    knowledge = report.get("knowledge") or []
    if knowledge:
        print("\n知识点：")
        for card in knowledge:
            print("· %s" % card.get("title", ""))
            for point in card.get("points", [])[:4]:
                print("  - %s" % point)

    mode = {"mock": "演示支付", "alipay": "支付宝支付", "license": "买断授权（本次免费）"}.get(
        payment.get("mode"), payment.get("mode", "")
    )
    print(
        "\n计费：%s · 本次扣费 ¥%s · 报告缓存：%s"
        % (mode, "0.0" if payment.get("mode") == "license" else payment.get("amount"), "是" if cached else "否")
    )


def main():
    parser = argparse.ArgumentParser(description="CodeFix Python 报错代码诊断")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", "-f", help="待诊断的 Python 文件路径")
    source.add_argument("--code", "-c", help="直接传入代码字符串")
    parser.add_argument("--server", default="http://127.0.0.1:8000", help="CodeFix 服务地址")
    parser.add_argument("--client-id", default=default_client_id(), help="买断授权标识")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON")
    parser.add_argument("--pay-timeout", type=int, default=300, help="真实支付等待秒数")
    args = parser.parse_args()

    if args.file:
        with open(args.file, "r", encoding="utf-8") as handle:
            code = handle.read()
    else:
        code = args.code

    if not code or not code.strip():
        raise SystemExit("代码为空，无法诊断。")

    created = call(
        args.server,
        "POST",
        "/api/orders",
        args.client_id,
        {"code": code, "language": "python"},
    )
    order = created["order"]

    if not created.get("unlocked"):
        payment = order.get("payment") or {}
        if payment.get("mode") == "mock":
            call(args.server, "POST", f"/api/orders/{order['id']}/mock-pay", args.client_id)
            print("演示支付完成，已永久解锁。")
        else:
            wait_for_payment(args.server, order, args.client_id, args.pay_timeout)

    result = call(
        args.server,
        "POST",
        f"/api/orders/{order['id']}/diagnose",
        args.client_id,
        timeout=180,
    )

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_report(result["report"], bool(result.get("cached")))


if __name__ == "__main__":
    main()
