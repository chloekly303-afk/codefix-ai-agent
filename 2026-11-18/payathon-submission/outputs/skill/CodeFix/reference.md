# CodeFix API 速查

服务地址：`http://127.0.0.1:8000`，所有接口返回 JSON。

## 通用约定

| 项目 | 说明 |
| --- | --- |
| 请求头 | `Content-Type: application/json`；`X-Client-Id: <稳定标识>`（买断授权凭证，建议 8 位以上随机串） |
| 价格 | ¥9.9 一次买断，mock / real 两种模式一致 |
| 授权 | 同一 `X-Client-Id` 支付成功一次即永久解锁；后续诊断不再付费 |
| 缓存 | 同一段代码（`code_hash` 相同）返回历史报告，`cached=true` |
| 并发 | 同一订单并发诊断返回 409 |
| 超时 | 代码执行与修复复跑各有超时，超时在 `execution.timed_out` / `verify.timed_out` 标记 |

## 接口列表

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| GET | `/api/health` | 健康检查 |
| GET | `/api/config` | 价格、支付模式、模型状态、当前客户端买断状态 |
| GET | `/api/samples` | 内置示例代码 |
| POST | `/api/orders` | 提交代码创建订单 |
| GET | `/api/orders/{order_id}` | 查询订单状态 |
| POST | `/api/orders/{order_id}/mock-pay` | 演示模式：模拟支付成功并永久解锁 |
| POST | `/api/alipay/notify` | 支付宝异步通知（服务端回调，无需客户端调用） |
| POST | `/api/orders/{order_id}/diagnose` | 执行诊断（买断后不再收费） |
| GET | `/api/reports/{report_id}` | 获取完整报告 |
| GET | `/api/history?limit=50` | 历史报告列表 |

## POST /api/orders

请求：

```json
{"code": "print(1 / 0)", "language": "python"}
```

响应：

```json
{
  "order": {
    "id": "CF...",
    "status": "pending",
    "amount": 9.9,
    "subject": "CodeFix 代码诊断 · 9.9 元买断",
    "language": "python",
    "created_at": "2026-11-26T10:00:00+08:00",
    "paid_at": null,
    "trade_no": "",
    "report_id": null,
    "payment": {
      "mode": "mock",
      "trade_no": "MOCK...",
      "qr_code": "https://qr.alipay.com/codefix-demo/CF...?amount=9.90",
      "subject": "CodeFix 代码诊断 · 9.9 元买断",
      "amount": 9.9,
      "tip": "演示模式：点击「模拟支付成功」即可完成支付回调，不会产生真实扣款。"
    }
  },
  "unlocked": false,
  "cached": false
}
```

- `unlocked=true` 表示该客户端已买断，此时 `order.status` 为 `paid` 或 `diagnosed`，`payment` 为空，可直接诊断；
- `cached=true` 时 `order.report_id` 指向可复用的历史报告。

## POST /api/orders/{order_id}/diagnose

无请求体。返回：

```json
{
  "cached": false,
  "report": {
    "id": "RPT...",
    "order_id": "CF...",
    "created_at": "2026-11-26T10:00:05+08:00",
    "title": "除零错误：除数为 0",
    "language": "python",
    "engine": "local-rules",
    "engine_label": "本地规则引擎（演示模式）",
    "llm_error": "",
    "original_code": "print(1 / 0)",
    "error": {"type": "ZeroDivisionError", "message": "division by zero", "line": 1, "traceback": "..."},
    "execution": {"stdout": "", "stderr": "...", "timed_out": false, "duration_ms": 10},
    "diagnosis": {
      "summary": "除零错误：除数为 0",
      "root_cause": "除数为 0",
      "fix_strategy": "检查除数或改用安全除法",
      "explanation": "..."
    },
    "fixed_code": "print(0)",
    "verify": {"ok": true, "stdout": "0\n", "stderr": "", "error_type": "", "timed_out": false, "duration_ms": 9},
    "knowledge": [{"title": "...", "cause": "...", "points": ["..."], "tags": ["Python 基础"]}],
    "payment": {"amount": 9.9, "trade_no": "MOCK...", "paid_at": "...", "mode": "mock"}
  }
}
```

`payment.mode` 取值：`mock`（演示支付）、`alipay`（真实支付）、`license`（买断授权，本次 0 元）。

## 常见状态码

| 状态码 | 含义 |
| --- | --- |
| 400 | 代码为空 / 超长 / 非 Python |
| 402 | 订单未支付，诊断被拦截 |
| 404 | 订单或报告不存在 |
| 409 | 同一订单诊断进行中 |
| 502 | 支付宝预下单失败 |

## 支持的错误类型

| 异常 | 典型原因 |
| --- | --- |
| `ZeroDivisionError` | 除数为 0 |
| `IndexError` | 列表/元组下标越界 |
| `KeyError` | 字典键不存在 |
| `TypeError` | 类型不匹配或不可调用 |
| `NameError` | 变量/函数未定义 |
| `AttributeError` | 对象没有该属性或方法 |
| `SyntaxError` | 语法错误 |
| `IndentationError` | 缩进错误 |
| `EOFError` | 输入意外结束 |
| `FileNotFoundError` | 文件路径不存在 |
| `ModuleNotFoundError` | 模块未安装或名称错误 |
| `ConnectionRefusedError` | 目标端口未监听或被拒绝 |
| `RecursionError` | 递归过深或缺少终止条件 |
| `TimeoutError` | 操作超时 |
| `RuntimeError` | 其他运行时错误 |
| `NoError` | 历史列表对「无异常」的展示标签；报告里 `error.type` 为空字符串 |

## curl 示例

```bash
CID="demo-$(date +%s)"
# 1. 下单
curl -s -X POST http://127.0.0.1:8000/api/orders \
  -H "Content-Type: application/json" -H "X-Client-Id: $CID" \
  -d '{"code":"print(1/0)","language":"python"}'
# 2. 演示支付（真实模式改为扫码并轮询 GET /api/orders/{id}）
curl -s -X POST http://127.0.0.1:8000/api/orders/<订单号>/mock-pay -H "X-Client-Id: $CID"
# 3. 诊断
curl -s -X POST http://127.0.0.1:8000/api/orders/<订单号>/diagnose -H "X-Client-Id: $CID"
```
