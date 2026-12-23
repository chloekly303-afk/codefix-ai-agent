---
name: codefix-code-diagnosis
description: 诊断 Python 报错代码并给出可运行修复。真实执行用户代码、捕获异常类型与出错行、定位根因、生成修复代码并复跑验证，同时讲解异常原理和课程知识点。适用于学生作业/实验/算法练习报错、看不懂 traceback、需要「改对且讲明白」的场景，也适用于批量排查 ZeroDivisionError、IndexError、KeyError、TypeError、NameError、FileNotFoundError 等常见异常。需要本地 CodeFix 服务（默认 http://127.0.0.1:8000）已启动。
---

# CodeFix 代码诊断技能

## 这个 skill 做什么

CodeFix 是一个面向计算机专业学生的 Python 代码诊断智能体。它不是让模型「猜」错误，而是：

1. 在隔离子进程中**真实运行**用户粘贴的代码，捕获 stdout / stderr / traceback；
2. 解析异常类型、异常信息与出错行号；
3. 定位根因，给出修复策略；
4. 输出**完整可运行的修复代码**，并自动复跑验证异常是否消失；
5. 附上异常原理与课程知识点，帮助学生理解「为什么错」。

技术栈：FastAPI + Vue3，本地服务同时托管前端页面与 JSON API。模型可选 DeepSeek-Coder，未配置密钥时使用内置本地规则引擎（离线可演示）。

## 什么时候使用

- 学生把作业、实验、算法题写完后运行报错，看不懂 traceback；
- 需要快速判断是语法错误、运行时异常还是环境/依赖问题；
- 需要一份可以直接替换运行的修复代码，并确认修复后能跑通；
- 需要把异常和「操作系统 / 计算机网络 / 数据结构」等课程知识点关联起来讲解；
- 批量处理同一类 Python 异常，需要结构化 JSON 结果。

**不适合**：非 Python 代码（当前仅支持 Python）、需要运行任意不可信代码的生产环境、需要账号体系或多租户计费的正式商用场景。

## 前置条件与启动

默认服务地址：`http://127.0.0.1:8000`

```bash
# 健康检查，返回 {"status":"ok",...} 即服务正常
curl http://127.0.0.1:8000/api/health
```

如果服务没有运行，在 CodeFix 项目根目录启动（二选一）：

```bat
:: Windows 一键启动：检查环境、安装依赖、构建前端、启动服务
start.bat
```

```bash
# 手动启动后端（同时托管已构建的前端）
cd CodeFix/backend
python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

> 如果服务已经在运行，不要重复启动，直接调用接口即可。

## 怎么调用

### 方式一：CLI 脚本（推荐）

`scripts/codefix_diagnose.py` 只依赖 Python 标准库，自动完成「下单 → 演示支付 → 诊断 → 打印结果」：

```bash
python scripts/codefix_diagnose.py --file broken.py
python scripts/codefix_diagnose.py --file broken.py --json
python scripts/codefix_diagnose.py --server http://127.0.0.1:8000 --client-id my-demo
```

### 方式二：直接调用 HTTP API

CodeFix 没有单独的 `/api/diagnose` 聚合接口，诊断是三步：

**第 1 步：创建订单**

```http
POST /api/orders
Content-Type: application/json
X-Client-Id: my-demo

{"code": "scores = [45, 52, 59]\ncount = 0\navg = sum(scores) / count\nprint(avg)", "language": "python"}
```

返回：

```json
{
  "order": {
    "id": "CF20261126...",
    "status": "pending",
    "amount": 9.9,
    "subject": "CodeFix 代码诊断 · 9.9 元买断",
    "report_id": null,
    "payment": {"mode": "mock", "qr_code": "..."}
  },
  "unlocked": false,
  "cached": false
}
```

- 未买断：`status=pending`，需先支付；
- 已买断：`status=paid` 或 `diagnosed`，`unlocked=true`，可直接诊断；若 `cached=true`，`order.report_id` 直接指向历史报告。

**第 2 步：完成支付**

演示模式（`pay_mode=mock`）：

```http
POST /api/orders/{order_id}/mock-pay
X-Client-Id: my-demo
```

真实模式（`pay_mode=real`）：让用户扫描 `order.payment.qr_code` 对应的支付宝二维码，轮询订单状态直到 `paid` 或 `diagnosed`：

```http
GET /api/orders/{order_id}
```

**第 3 步：执行诊断**

```http
POST /api/orders/{order_id}/diagnose
X-Client-Id: my-demo
```

返回（节选）：

```json
{
  "cached": false,
  "report": {
    "id": "RPT20261126...",
    "order_id": "CF20261126...",
    "title": "除零错误：除数为 0",
    "error": {
      "type": "ZeroDivisionError",
      "message": "division by zero",
      "line": 3,
      "traceback": "Traceback (most recent call last): ..."
    },
    "execution": {"stdout": "", "stderr": "...", "timed_out": false, "duration_ms": 12},
    "diagnosis": {
      "summary": "除零错误：除数为 0",
      "root_cause": "count 初始化为 0，作为除数时触发 ZeroDivisionError",
      "fix_strategy": "改用 len(scores) 或先判断 count 是否为 0",
      "explanation": "..."
    },
    "fixed_code": "scores = [45, 52, 59]\navg = sum(scores) / len(scores)\nprint(avg)",
    "verify": {"ok": true, "stdout": "52.0\n", "stderr": "", "error_type": "", "timed_out": false},
    "knowledge": [
      {"title": "ZeroDivisionError：除数为零", "cause": "...", "points": ["..."], "tags": ["Python 基础"]}
    ],
    "payment": {"amount": 9.9, "trade_no": "MOCK...", "mode": "mock"}
  }
}
```

关键字段说明：

| 字段 | 含义 |
| --- | --- |
| `error.type` / `message` / `line` | 真实运行捕获的异常类型、信息、出错行 |
| `diagnosis.summary` | 一句话结论 |
| `diagnosis.root_cause` | 根因分析 |
| `diagnosis.fix_strategy` | 修复思路 |
| `diagnosis.explanation` | 面向学生的原理讲解 |
| `fixed_code` | 完整修复代码，可直接替换运行 |
| `verify.ok` | 修复代码复跑是否通过（无异常且未超时） |
| `verify.stdout` | 复跑输出，可用于核对结果 |
| `knowledge[]` | 异常原理 + 课程知识点卡片 |
| `cached` | `true` 表示命中缓存，未重复调用模型 |

**其他接口**

- `GET /api/config`：价格、支付模式、模型状态、当前客户端是否已买断；
- `GET /api/samples`：内置示例代码与预期异常；
- `GET /api/history?limit=50`：历史报告列表；
- `GET /api/reports/{report_id}`：按报告 ID 取完整报告；
- `GET /api/health`：健康检查。

## 价格口径：¥9.9 一次买断、永久使用

- 买断价 **¥9.9**，mock 与真实支付宝两种模式金额一致；
- 支付成功一次后，同一 `X-Client-Id` **永久解锁**，之后发起诊断不再收费，也不再生成支付二维码；
- 未解锁用户调用诊断接口会返回 **402**（订单未支付），这是预期的付费拦截；
- 已解锁用户的订单仍按 ¥9.9 挂牌，但实际扣费为 0（历史统计中 `charged=0`）；
- 同一段代码（`code_hash` 相同）重复提交直接返回历史报告（`cached=true`），不重复调用模型；
- 并发重复诊断返回 **409**。

`X-Client-Id` 就是授权凭证：服务端在 `backend/data/store.json` 的 `licenses` 中按该 ID 记录解锁状态。请使用稳定、私有的 ID，不要公开共享，否则他人可复用你的买断授权。

## 支持的错误类型

内置知识库覆盖以下异常（配置 DeepSeek-Coder 后还可处理更多）：

`ZeroDivisionError`、`IndexError`、`KeyError`、`TypeError`、`NameError`、`AttributeError`、`SyntaxError`、`IndentationError`、`EOFError`、`FileNotFoundError`、`ModuleNotFoundError`、`ConnectionRefusedError`、`RecursionError`、`TimeoutError`、`RuntimeError`。

代码无异常时 `error.type` 为空字符串（历史列表里显示为 `NoError`），仍会给出代码质量建议。知识点会按代码关键字关联「数据结构 / 操作系统 / 计算机网络 / Python 基础」等课程主题。

## 限制与注意事项

- 仅支持 Python；代码长度上限由 `/api/config` 的 `max_code_length` 给出；
- 代码在隔离子进程中执行，有执行超时限制（`exec_timeout`），但不应在生产环境运行完全不可信的代码；
- 未配置 `DEEPSEEK_API_KEY` 时使用本地规则引擎，结论偏模板化；配置后由 DeepSeek-Coder 生成更细的根因与修复；
- 本目录不包含任何密钥、商户证书或构建产物，真实支付宝参数需通过服务端环境变量配置；
- 接口默认只监听本机/局域网，公网访问请自行加反向代理与访问控制。

## 目录结构

```
CodeFix/
├── SKILL.md                     # 本文件：技能说明与调用方式
├── reference.md                 # API 字段与错误类型速查
└── scripts/
    └── codefix_diagnose.py      # 零依赖 CLI：下单 → 演示支付 → 诊断 → 输出
```
