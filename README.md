# CodeFix · AI 代码诊断智能体

> 支付宝 **PAYATHON 2026** · 赛道 **Skill Pay** · 交付形态 **网页应用**
>
> 粘贴 Python 报错代码 → 支付 ¥9.9 一次买断 → 智能体真实运行、定位 bug、自动修复并**复跑验证** → 交付一份可追溯的诊断报告。

[![Live Demo](https://img.shields.io/badge/在线预览-演示汇报-0f766e)](https://chloekly303-afk.github.io/codefix-ai-agent/)
![Vue](https://img.shields.io/badge/Vue-3-42b883)
![FastAPI](https://img.shields.io/badge/FastAPI-Python%203.10+-009688)
![License](https://img.shields.io/badge/License-MIT-blue)

---

## 在线预览

| 内容 | 地址 |
| --- | --- |
| 演示汇报（静态页，GitHub Pages） | https://chloekly303-afk.github.io/codefix-ai-agent/ |

> 网页应用本体是 Vue3 + FastAPI 全栈项目，需要后端真实执行 Python 代码，因此不在 Pages 上运行，按下方「快速开始」本地一键启动即可完整演示。

![首页](codefix-demo-report/assets/homepage_viewport.jpg)

## 核心能力

- **沙箱真实运行**：用户代码写入独立临时目录、由隔离子进程执行，捕获完整 traceback，解析异常类型、消息与出错行号——不是"只看代码猜问题"。
- **修复后复跑验证**：修复代码会再次真实执行，只有复跑通过，报告才标记「✓ 复跑验证通过」。
- **Skill Pay 闭环**：¥9.9 一次买断 → 服务端校验已解锁才允许调用 Agent → 支付一次永久解锁，重复查看只读缓存，不重复扣费、不重复消耗模型额度。
- **双引擎容错**：DeepSeek 优先分析；无 API Key 时自动降级本地规则引擎，覆盖除零、越界、字典键缺失、类型错误、文件不存在、连接拒绝、超时等 12 类常见教学异常。
- **知识点绑定**：报告自动关联 Python 基础、数据结构、操作系统、计算机网络知识点卡片。
- **可追溯**：订单与报告持久化，历史记录可回看、可对账。

![诊断报告](codefix-demo-report/assets/diagnosis_report.jpg)

## 技术栈

| 层 | 技术 |
| --- | --- |
| 前端 | Vue 3（Composition API）、Vue Router（hash）、Vite、qrcode |
| 后端 | Python 3.10+、FastAPI、Uvicorn、Pydantic、httpx |
| 大模型 | DeepSeek（`DEEPSEEK_API_KEY` 可选，缺失时自动降级本地规则引擎） |
| 支付 | 支付宝当面付 `alipay.trade.precreate` + 异步通知 RSA2 验签（`mock` / `real` 双模式） |
| 存储 | JSON 文件持久化（线程安全写入，接口已隔离，可平滑替换数据库） |

## 快速开始

环境要求：Python 3.10+、Node.js 18+。

```powershell
# 一键启动（Windows）：安装后端依赖 → 构建前端 → 启动服务 → 打开浏览器
cd CodeFix
.\start.ps1        # 或直接双击 start.bat

# 浏览器访问 http://127.0.0.1:8000
```

手动执行：

```powershell
cd CodeFix

# 1. 后端依赖
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# 2. 前端构建
cd frontend; npm install; npm run build; cd ..

# 3. 启动（FastAPI 同时托管前端与 API）
cd backend
..\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

可选环境变量（不配置也能完整演示）：

```powershell
$env:DEEPSEEK_API_KEY="sk-..."   # 不配置则走本地规则引擎
$env:ALIPAY_MODE="mock"          # mock / real
$env:CODEFIX_PRICE="9.9"
```

## 目录结构

```
黑客松/
├── CodeFix/                     # 网页应用主体（Vue3 前端 + FastAPI 后端）
│   ├── frontend/                # Vue3 SPA：首页 / 代码输入 / 报告 / 历史
│   ├── backend/                 # FastAPI：订单状态机、诊断、支付回调、知识点
│   ├── start.bat / start.ps1    # Windows 一键启动
│   └── README.md                # 完整技术文档（架构、API、演示脚本、答辩稿）
├── codefix-demo-report/         # 演示汇报静态页（GitHub Pages 部署来源）
├── 2026-11-18/payathon-submission/  # 参赛材料：作品简介、使用说明、截图、Skill 包
└── 选定赛道.docx                # 赛题与赛道说明
```

## 文档

- [完整技术文档（架构 / 接口 / 现场演示脚本 / 答辩口播稿）](CodeFix/README.md)
- [演示汇报（端到端验证结果）](https://chloekly303-afk.github.io/codefix-ai-agent/)
- [参赛材料目录](2026-11-18/payathon-submission/outputs/00-提交清单.md)

## 已知边界

- 代码执行为「超时 + 独立临时目录 + 环境变量隔离」的基础沙箱，适合比赛演示与教学；公网部署需升级为容器级隔离。
- 当前仅支持 Python，复杂 bug 建议配置 DeepSeek Key。
- 存储为本地 JSON 文件，生产环境建议替换为数据库并补充用户体系与订单对账。

## License

[MIT](LICENSE) © 2026 Chloe
