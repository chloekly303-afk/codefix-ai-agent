"""
支付宝支付对接模块（Skill Pay：AI 技能一次买断、永久使用）。

两种模式：
1. mock（默认）：本地生成一笔演示订单 + 二维码内容，前端点击“模拟支付成功”后触发
   与真实异步通知完全一致的订单状态流转，支付成功后永久解锁，方便评委现场体验完整闭环。
2. real：使用支付宝开放平台「当面付 - 预下单」接口生成真实二维码，并校验异步通知签名。
   接入步骤见 README「接入真实支付宝」章节。

安全说明：本文件不包含任何密钥，全部从环境变量读取（见 config.py）。
"""
import uuid
from datetime import datetime

import config


class AlipayGateway:
    """支付宝支付网关封装。"""

    def __init__(self):
        self.mode = config.PAY_MODE

    # ------------------------------------------------------------------
    # 下单：返回二维码内容，前端直接渲染成二维码图片
    # ------------------------------------------------------------------
    def create_payment(self, order_id: str, subject: str, amount: float) -> dict:
        if self.mode == "real":
            return self._create_real_payment(order_id, subject, amount)
        return self._create_mock_payment(order_id, subject, amount)

    def _create_mock_payment(self, order_id: str, subject: str, amount: float) -> dict:
        """演示模式：生成一段可识别的二维码内容，不产生真实扣款。"""
        trade_no = "MOCK" + datetime.now().strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:6].upper()
        qr_code = f"https://qr.alipay.com/codefix-demo/{order_id}?amount={amount:.2f}"
        return {
            "mode": "mock",
            "trade_no": trade_no,
            "qr_code": qr_code,
            "subject": subject,
            "amount": amount,
            "tip": "演示模式：点击「模拟支付成功」即可完成支付回调，不会产生真实扣款。",
        }

    def _create_real_payment(self, order_id: str, subject: str, amount: float) -> dict:
        """
        真实模式：调用支付宝当面付预下单接口（需要 pip install alipay-sdk-python）。

        需要替换的参数（环境变量）：
          ALIPAY_APP_ID、ALIPAY_APP_PRIVATE_KEY、ALIPAY_PUBLIC_KEY
          ALIPAY_NOTIFY_URL（必须是公网可访问的 https 地址）
        """
        if not (config.ALIPAY_APP_ID and config.ALIPAY_APP_PRIVATE_KEY and config.ALIPAY_PUBLIC_KEY):
            raise RuntimeError(
                "真实支付模式缺少支付宝参数，请配置 ALIPAY_APP_ID / ALIPAY_APP_PRIVATE_KEY / ALIPAY_PUBLIC_KEY"
            )

        try:
            from alipay import AliPay  # 延迟导入，mock 模式无需安装该 SDK
        except ImportError as exc:  # pragma: no cover - 仅在真实模式触发
            raise RuntimeError("请先执行 pip install alipay-sdk-python") from exc

        client = AliPay(
            appid=config.ALIPAY_APP_ID,
            app_notify_url=config.ALIPAY_NOTIFY_URL,
            app_private_key_string=config.ALIPAY_APP_PRIVATE_KEY,
            alipay_public_key_string=config.ALIPAY_PUBLIC_KEY,
            sign_type="RSA2",
            debug=False,
        )
        result = client.api_alipay_trade_precreate(
            out_trade_no=order_id,
            total_amount=f"{amount:.2f}",
            subject=subject,
        )
        if result.get("code") != "10000":
            raise RuntimeError(f"支付宝预下单失败：{result.get('sub_msg') or result.get('msg')}")
        return {
            "mode": "real",
            "trade_no": "",
            "qr_code": result["qr_code"],
            "subject": subject,
            "amount": amount,
            "tip": "请使用支付宝扫码支付，支付完成后自动跳转诊断。",
        }

    # ------------------------------------------------------------------
    # 异步通知验签
    # ------------------------------------------------------------------
    def verify_notify(self, payload: dict) -> bool:
        """校验支付宝异步通知签名。mock 模式直接放行（仅本地演示）。"""
        if self.mode == "mock":
            return True
        if not (config.ALIPAY_PUBLIC_KEY and config.ALIPAY_APP_ID):
            return False
        try:
            from alipay import AliPay
        except ImportError:
            return False
        client = AliPay(
            appid=config.ALIPAY_APP_ID,
            app_notify_url=config.ALIPAY_NOTIFY_URL,
            app_private_key_string=config.ALIPAY_APP_PRIVATE_KEY,
            alipay_public_key_string=config.ALIPAY_PUBLIC_KEY,
            sign_type="RSA2",
        )
        signature = payload.pop("sign", "")
        data = dict(payload)
        signature_type = data.pop("sign_type", "RSA2")
        return bool(client.verify(data, signature, signature_type=signature_type))


gateway = AlipayGateway()
