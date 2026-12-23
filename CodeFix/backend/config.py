"""
全局配置。

所有敏感参数都通过环境变量注入，代码中不硬编码密钥。
比赛演示默认使用 mock（本地模拟支付），评委可以完整体验“一次买断 → 永久使用”的
Skill Pay 业务闭环；接入真实支付宝时只需把 ALIPAY_MODE 设为 real 并填入应用参数。
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
STORE_FILE = DATA_DIR / "store.json"

HOST = os.getenv("CODEFIX_HOST", "0.0.0.0")
PORT = int(os.getenv("CODEFIX_PORT", "8000"))

# 前端地址：Vite 开发服务器默认 5173；打包后由 FastAPI 托管同端口
FRONTEND_URL = os.getenv("CODEFIX_FRONTEND_URL", "http://127.0.0.1:5173")

# 已打包的前端目录（存在时由 FastAPI 直接托管，一条命令即可演示）
FRONTEND_DIST = Path(
    os.getenv("CODEFIX_FRONTEND_DIST", str(BASE_DIR.parent / "frontend" / "dist"))
)

# AI 技能买断价（元）：支付一次，永久使用
SKILL_PRICE = float(os.getenv("CODEFIX_PRICE", "9.90"))

# 单次提交代码的最大长度，避免超长输入拖垮演示
MAX_CODE_LENGTH = int(os.getenv("CODEFIX_MAX_CODE_LENGTH", "20000"))

# 支付模式：mock = 本地演示模拟支付；real = 走支付宝开放平台真实接口
PAY_MODE = os.getenv("ALIPAY_MODE", "mock").strip().lower()

# ===== 支付宝开放平台参数（PAY_MODE=real 时必须替换） =====
ALIPAY_APP_ID = os.getenv("ALIPAY_APP_ID", "")
ALIPAY_APP_PRIVATE_KEY = os.getenv("ALIPAY_APP_PRIVATE_KEY", "")
ALIPAY_PUBLIC_KEY = os.getenv("ALIPAY_PUBLIC_KEY", "")
ALIPAY_GATEWAY = os.getenv("ALIPAY_GATEWAY", "https://openapi.alipay.com/gateway.do")
ALIPAY_NOTIFY_URL = os.getenv(
    "ALIPAY_NOTIFY_URL", "http://127.0.0.1:8000/api/alipay/notify"
)
ALIPAY_RETURN_URL = os.getenv("ALIPAY_RETURN_URL", f"{FRONTEND_URL}/#/report")

# ===== DeepSeek-Coder =====
# 未配置 key 时自动使用本地规则引擎，演示不会被凭证卡住。
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
# deepseek-chat 为当前开放平台通用对话模型（Coder 能力已合并），如账号有专属模型可自行覆盖
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
DEEPSEEK_TIMEOUT = int(os.getenv("DEEPSEEK_TIMEOUT", "45"))

# 单次代码执行超时时间（秒）
EXEC_TIMEOUT = int(os.getenv("CODEFIX_EXEC_TIMEOUT", "6"))
# 修复代码复跑超时时间（秒）
VERIFY_TIMEOUT = int(os.getenv("CODEFIX_VERIFY_TIMEOUT", "5"))
