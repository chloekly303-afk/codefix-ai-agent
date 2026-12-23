"""
CodeFix 后端服务（FastAPI）。

一条完整的 Skill Pay 闭环：
  创建订单 → 支付宝下单（真实 / 模拟）→ 支付回调 → 永久解锁 → 每次诊断只调用一次 Agent → 报告落库

接口一览：
  GET  /api/health                     健康检查
  GET  /api/config                     价格、支付模式、模型是否就绪
  GET  /api/samples                    内置演示代码
  POST /api/orders                     提交代码并创建订单（返回支付二维码内容）
  GET  /api/orders/{order_id}          查询订单状态（真实支付时前端轮询）
  POST /api/orders/{order_id}/mock-pay 模拟支付成功（仅 mock 模式，本地演示用）
  POST /api/alipay/notify              支付宝异步通知（真实模式回调入口）
  POST /api/orders/{order_id}/diagnose 支付成功后执行诊断（一次订单只调用一次）
  GET  /api/reports/{report_id}        查看单份报告
  GET  /api/history                    历史诊断记录
"""
from __future__ import annotations

import hashlib
import json
import secrets
import threading
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

import agent_core
import config
from alipay_pay import gateway

app = FastAPI(title="CodeFix API", version="1.0.0", description="AI 代码诊断智能体 · Skill Pay")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# 轻量 JSON 存储：订单 + 报告
# ---------------------------------------------------------------------------


class Store:
    """线程安全的 JSON 存储，演示场景足够；生产可替换为 SQLite / MySQL。"""

    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.RLock()
        self.data = {"orders": {}, "reports": {}, "licenses": {}}
        if path.exists():
            try:
                self.data = json.loads(path.read_text(encoding="utf-8"))
                self.data.setdefault("orders", {})
                self.data.setdefault("reports", {})
                self.data.setdefault("licenses", {})
            except (json.JSONDecodeError, OSError):
                # 文件损坏时重建，避免演示被历史数据卡住
                self.data = {"orders": {}, "reports": {}, "licenses": {}}

    def save(self):
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.path)

    def get_order(self, order_id: str) -> dict | None:
        with self.lock:
            return self.data["orders"].get(order_id)

    def put_order(self, order: dict):
        with self.lock:
            self.data["orders"][order["id"]] = order
            self.save()

    def get_report(self, report_id: str) -> dict | None:
        with self.lock:
            return self.data["reports"].get(report_id)

    def put_report(self, report: dict):
        with self.lock:
            self.data["reports"][report["id"]] = report
            self.save()


store = Store(config.STORE_FILE)

# 服务异常退出时可能留下「诊断中」订单，启动时回滚为已支付，允许用户重试且不重复收费
_recovered = False
for _order in store.data["orders"].values():
    if _order.get("status") == "diagnosing":
        _order["status"] = "paid"
        _recovered = True
if _recovered:
    store.save()


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return prefix + datetime.now().strftime("%Y%m%d%H%M%S") + secrets.token_hex(3).upper()


def public_order(order: dict) -> dict:
    """返回给前端的订单视图，不泄漏内部字段。"""
    return {
        "id": order["id"],
        "status": order["status"],
        "amount": order["amount"],
        "subject": order["subject"],
        "language": order.get("language", "python"),
        "created_at": order["created_at"],
        "paid_at": order.get("paid_at"),
        "trade_no": order.get("trade_no", ""),
        "report_id": order.get("report_id"),
        "payment": order.get("payment", {}),
    }


def order_summary(order: dict) -> dict:
    return {
        "amount": order["amount"],
        "trade_no": order.get("trade_no", ""),
        "paid_at": order.get("paid_at"),
        "mode": order.get("pay_source", "mock"),
    }


# ---------------------------------------------------------------------------
# 买断授权：按浏览器客户端 ID 记录，支付成功一次即永久解锁
# ---------------------------------------------------------------------------


def skill_subject() -> str:
    return f"CodeFix 代码诊断 · {config.SKILL_PRICE:g} 元买断"


def client_key(raw: str | None) -> str:
    """客户端标识来自前端 localStorage，通过 X-Client-Id 传入。"""
    return (raw or "").strip()[:64]


def get_license(client_id: str) -> dict | None:
    if not client_id:
        return None
    with store.lock:
        return store.data["licenses"].get(client_id)


def activate_license(client_id: str, order: dict) -> dict | None:
    """支付成功后写入永久授权；没有客户端标识时只保留订单级授权。"""
    if not client_id:
        return None
    record = {
        "unlocked_at": order.get("paid_at") or now_iso(),
        "order_id": order["id"],
        "trade_no": order.get("trade_no", ""),
        "amount": order["amount"],
        "mode": order.get("pay_source", ""),
    }
    with store.lock:
        store.data["licenses"][client_id] = record
        store.save()
    return record


def code_fingerprint(code: str, language: str) -> str:
    payload = f"{language.strip().lower()}\n{code.strip()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def find_cached_report(fingerprint: str) -> dict | None:
    if not fingerprint:
        return None
    with store.lock:
        for report in store.data["reports"].values():
            if report.get("code_hash") == fingerprint:
                return report
    return None


# ---------------------------------------------------------------------------
# 内置演示代码：frontend 直接读取，保证示例与 Agent 修复规则一致
# ---------------------------------------------------------------------------

SAMPLES = [
    {
        "id": "zero-division",
        "title": "成绩统计：除零错误",
        "topic": "Python 基础",
        "expect": "ZeroDivisionError",
        "description": "统计及格人数时计数为 0，求平均分直接除以 0。",
        "code": """scores = [45, 52, 59, 38, 47]
total = sum(scores)
count = 0  # 统计及格人数

for s in scores:
    if s >= 60:
        count += 1

avg = total / count
print(f"平均分：{avg:.1f}")
""",
    },
    {
        "id": "index-error",
        "title": "名单遍历：索引越界",
        "topic": "数据结构",
        "expect": "IndexError",
        "description": "range(len(names) + 1) 多迭代了一次，访问 names[3] 越界。",
        "code": """names = ["Alice", "Bob", "Cindy"]

for i in range(len(names) + 1):
    print(f"{i + 1}. {names[i]}")
""",
    },
    {
        "id": "key-error",
        "title": "学生信息：字典键缺失",
        "topic": "数据结构",
        "expect": "KeyError",
        "description": "读取不存在的 gpa 字段，需要用 get() 提供默认值。",
        "code": """student = {"name": "小明", "score": 88}

print("姓名：", student["name"])
print("绩点：", student["gpa"])
""",
    },
    {
        "id": "type-error",
        "title": "成绩单输出：类型错误",
        "topic": "Python 基础",
        "expect": "TypeError",
        "description": "字符串与整数直接用 + 拼接，Python 不会自动转换类型。",
        "code": """name = "小明"
score = 88

print("姓名：" + name + "，分数：" + score)
""",
    },
    {
        "id": "generator-index",
        "title": "网段计算：生成器不可下标",
        "topic": "计算机网络",
        "expect": "TypeError",
        "description": "ipaddress 的 hosts() 返回生成器，需要先转成 list 再取第一个地址。",
        "code": """import ipaddress

net = ipaddress.ip_network("192.168.1.0/24")
first_host = net.hosts()[0]
print("第一个可用地址：", first_host)
""",
    },
    {
        "id": "file-not-found",
        "title": "实验数据：文件不存在",
        "topic": "操作系统",
        "expect": "FileNotFoundError",
        "description": "读取本地数据文件前没有检查路径，文件缺失时程序直接崩溃。",
        "code": """path = "scores.txt"

with open(path, "r", encoding="utf-8") as f:
    content = f.read()

print("实验数据长度：", len(content))
""",
    },
]


# ---------------------------------------------------------------------------
# 请求模型
# ---------------------------------------------------------------------------


class CreateOrderRequest(BaseModel):
    code: str = Field(..., description="用户粘贴的代码")
    language: str = Field("python", description="语言，演示环境仅支持 python")


# ---------------------------------------------------------------------------
# 基础接口
# ---------------------------------------------------------------------------


@app.get("/api/health")
def health():
    return {"status": "ok", "time": now_iso()}


@app.get("/api/config")
def get_config(x_client_id: str = Header(default="", alias="X-Client-Id")):
    license_info = get_license(client_key(x_client_id))
    return {
        "price": config.SKILL_PRICE,
        "pay_mode": config.PAY_MODE,
        "llm_enabled": bool(config.DEEPSEEK_API_KEY),
        "llm_model": config.DEEPSEEK_MODEL if config.DEEPSEEK_API_KEY else "本地规则引擎",
        "exec_timeout": config.EXEC_TIMEOUT,
        "max_code_length": config.MAX_CODE_LENGTH,
        "unlocked": bool(license_info),
        "license": license_info,
        "track": "Skill Pay",
        "event": "支付宝 PAYATHON 2026",
    }


@app.get("/api/samples")
def get_samples():
    return {"items": SAMPLES}


# ---------------------------------------------------------------------------
# 订单与支付
# ---------------------------------------------------------------------------


@app.post("/api/orders")
def create_order(payload: CreateOrderRequest, x_client_id: str = Header(default="", alias="X-Client-Id")):
    code = payload.code or ""
    if not code.strip():
        raise HTTPException(status_code=400, detail="请先粘贴需要诊断的代码")
    if len(code) > config.MAX_CODE_LENGTH:
        raise HTTPException(status_code=400, detail=f"代码过长，最多 {config.MAX_CODE_LENGTH} 字符")
    if payload.language.lower() != "python":
        raise HTTPException(status_code=400, detail="当前演示版本仅支持 Python 代码")

    order_id = new_id("CF")
    language = payload.language.lower()
    fingerprint = code_fingerprint(code, language)
    key = client_key(x_client_id)
    license_info = get_license(key)
    subject = skill_subject()

    # 已买断：直接创建已支付订单，相同代码命中缓存直接返回旧报告
    if license_info:
        cached = find_cached_report(fingerprint)
        order = {
            "id": order_id,
            "status": "diagnosed" if cached else "paid",
            "amount": config.SKILL_PRICE,
            "subject": "CodeFix 代码诊断 · 已买断，本次免费",
            "language": language,
            "code": code,
            "code_hash": fingerprint,
            "client_id": key,
            "created_at": now_iso(),
            "paid_at": now_iso(),
            "trade_no": license_info.get("trade_no", ""),
            "pay_source": "license",
            "report_id": cached["id"] if cached else None,
            "payment": {},
        }
        store.put_order(order)
        return {"order": public_order(order), "unlocked": True, "cached": bool(cached)}

    try:
        payment = gateway.create_payment(order_id, subject, config.SKILL_PRICE)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"支付宝下单失败：{exc}") from exc

    order = {
        "id": order_id,
        "status": "pending",
        "amount": config.SKILL_PRICE,
        "subject": subject,
        "language": language,
        "code": code,
        "code_hash": fingerprint,
        "client_id": key,
        "created_at": now_iso(),
        "paid_at": None,
        "trade_no": "",
        "pay_source": "",
        "report_id": None,
        "payment": payment,
    }
    store.put_order(order)
    return {"order": public_order(order), "unlocked": False, "cached": False}


@app.get("/api/orders/{order_id}")
def get_order(order_id: str):
    order = store.get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    return {"order": public_order(order)}


@app.post("/api/orders/{order_id}/mock-pay")
def mock_pay(order_id: str, x_client_id: str = Header(default="", alias="X-Client-Id")):
    """
    模拟支付成功。

    仅用于本地演示：走与真实异步通知完全相同的订单状态流转，
    前端点击后即可体验“支付成功 → 永久解锁 → 自动诊断”的完整闭环。
    """
    if config.PAY_MODE != "mock":
        raise HTTPException(status_code=400, detail="当前为真实支付模式，请使用支付宝扫码支付")
    order = store.get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")

    if order["status"] == "pending":
        order["status"] = "paid"
        order["paid_at"] = now_iso()
        order["trade_no"] = order["payment"].get("trade_no") or new_id("MOCK")
        order["pay_source"] = "mock"
        store.put_order(order)

    if order["status"] in ("paid", "diagnosed"):
        activate_license(order.get("client_id") or client_key(x_client_id), order)

    return {"order": public_order(order), "message": "模拟支付成功，已永久解锁，正在进入诊断"}


@app.post("/api/alipay/notify")
async def alipay_notify(request: Request):
    """
    支付宝异步通知（真实模式）。

    接入真实支付时需要：
      1. 在支付宝开放平台配置公网可访问的 ALIPAY_NOTIFY_URL；
      2. 填入 ALIPAY_APP_ID / 应用私钥 / 支付宝公钥；
      3. 将 ALIPAY_MODE 设为 real。
    参数占位与验签逻辑见 alipay_pay.py。
    """
    form = await request.form()
    payload = {key: str(value) for key, value in form.items()}
    out_trade_no = payload.get("out_trade_no", "")
    trade_status = payload.get("trade_status", "")

    if not gateway.verify_notify(dict(payload)):
        return PlainTextResponse("failure", status_code=400)
    if trade_status not in ("TRADE_SUCCESS", "TRADE_FINISHED"):
        return PlainTextResponse("success")

    order = store.get_order(out_trade_no)
    if not order:
        return PlainTextResponse("failure", status_code=404)

    # 金额校验，避免篡改通知金额
    try:
        if abs(float(payload.get("total_amount", "0")) - order["amount"]) > 0.001:
            return PlainTextResponse("failure", status_code=400)
    except ValueError:
        return PlainTextResponse("failure", status_code=400)

    if order["status"] == "pending":
        order["status"] = "paid"
        order["paid_at"] = now_iso()
        order["trade_no"] = payload.get("trade_no", "")
        order["pay_source"] = "alipay"
        store.put_order(order)

    activate_license(order.get("client_id", ""), order)

    return PlainTextResponse("success")


@app.post("/api/orders/{order_id}/diagnose")
async def diagnose_order(order_id: str):
    """
    执行诊断。

    买断约束：支付一次后永久解锁，之后每次诊断不再收费；
    同一段代码（或同一订单）重复请求直接返回缓存报告，不会重复调用模型。
    """
    order = store.get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order["status"] == "pending":
        raise HTTPException(status_code=402, detail="订单尚未支付，请先完成支付")
    if order.get("report_id"):
        report = store.get_report(order["report_id"])
        if report:
            return {"report": report, "cached": True}

    # 相同代码命中历史报告：直接复用，不重复调用 Agent
    fingerprint = order.get("code_hash") or code_fingerprint(
        order.get("code", ""), order.get("language", "python")
    )
    cached = find_cached_report(fingerprint)
    if cached:
        with store.lock:
            current = store.data["orders"].get(order_id)
            if current:
                current["status"] = "diagnosed"
                current["report_id"] = cached["id"]
                current["code_hash"] = fingerprint
                store.save()
        return {"report": cached, "cached": True}

    # 防止重复点击导致并发的两次模型调用
    with store.lock:
        current = store.data["orders"].get(order_id)
        if current.get("status") == "diagnosing":
            raise HTTPException(status_code=409, detail="诊断正在进行中，请稍候")
        current["status"] = "diagnosing"
        order = current
        store.save()

    try:
        result = await run_in_threadpool(agent_core.diagnose, order["code"], order.get("language", "python"))
    except Exception as exc:
        # 诊断失败回滚为已支付，用户可重试，不重复收费
        with store.lock:
            current = store.data["orders"].get(order_id)
            if current:
                current["status"] = "paid"
                store.save()
        raise HTTPException(status_code=500, detail=f"诊断失败：{exc}") from exc

    report = {
        "id": new_id("RPT"),
        "order_id": order["id"],
        "created_at": now_iso(),
        "code_hash": fingerprint,
        "title": result["diagnosis"]["summary"] or "代码诊断报告",
        "payment": order_summary(order),
        **result,
    }

    with store.lock:
        store.data["reports"][report["id"]] = report
        current = store.data["orders"].get(order_id)
        current["status"] = "diagnosed"
        current["report_id"] = report["id"]
        store.save()

    return {"report": report, "cached": False}


# ---------------------------------------------------------------------------
# 报告与历史
# ---------------------------------------------------------------------------


@app.get("/api/reports/{report_id}")
def get_report(report_id: str):
    report = store.get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    return {"report": report}


@app.get("/api/history")
def get_history(limit: int = 50):
    reports = sorted(store.data["reports"].values(), key=lambda item: item["created_at"], reverse=True)
    items = [
        {
            "id": report["id"],
            "order_id": report["order_id"],
            "title": report.get("title", ""),
            "error_type": report.get("error", {}).get("type") or "NoError",
            "language": report.get("language", "python"),
            "engine": report.get("engine"),
            "created_at": report["created_at"],
            "amount": report.get("payment", {}).get("amount"),
            "charged": 0 if report.get("payment", {}).get("mode") == "license" else report.get("payment", {}).get("amount"),
            "verified": report.get("verify", {}).get("ok", False),
        }
        for report in reports[: max(1, min(limit, 100))]
    ]
    return {"items": items, "total": len(reports)}


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


# ---------------------------------------------------------------------------
# 托管打包后的前端（npm run build 后，直接访问 http://127.0.0.1:8000 即可演示）
# ---------------------------------------------------------------------------

if config.FRONTEND_DIST.joinpath("index.html").exists():
    app.mount("/", StaticFiles(directory=str(config.FRONTEND_DIST), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=config.HOST, port=config.PORT, reload=False)
