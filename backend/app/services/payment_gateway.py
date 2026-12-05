from abc import ABC, abstractmethod
from decimal import Decimal
import httpx
from app.core.config import get_settings

settings = get_settings()


class PaymentGatewayInterface(ABC):
    @abstractmethod
    async def initiate_payment(
        self,
        *,
        transaction_id: str,
        amount: Decimal,
        currency: str,
        customer_name: str,
        customer_email: str,
        customer_phone: str,
        product_name: str,
    ) -> dict:
        ...

    @abstractmethod
    async def verify_payment(self, *, transaction_id: str, val_id: str, expected_amount: Decimal) -> dict:
        ...

    @abstractmethod
    async def initiate_refund(self, *, bank_tran_id: str, refund_amount: Decimal, refund_remarks: str) -> dict:
        ...


class SSLCommerzAdapter(PaymentGatewayInterface):
    def __init__(self) -> None:
        self.store_id = settings.SSLCOMMERZ_STORE_ID
        self.store_passwd = settings.SSLCOMMERZ_STORE_PASSWD
        self.base_url = (
            "https://sandbox.sslcommerz.com" if settings.SSLCOMMERZ_SANDBOX else "https://securepay.sslcommerz.com"
        )
        self.mock_mode = settings.SSLCOMMERZ_MOCK_MODE or not (self.store_id and self.store_passwd)

    async def initiate_payment(
        self,
        *,
        transaction_id: str,
        amount: Decimal,
        currency: str,
        customer_name: str,
        customer_email: str,
        customer_phone: str,
        product_name: str,
    ) -> dict:
        if self.mock_mode:
            return {
                "status": "SUCCESS",
                "GatewayPageURL": f"{settings.FRONTEND_BASE_URL}/payments/sandbox-checkout?tran_id={transaction_id}&amount={amount}",
                "sessionkey": f"MOCK-SESS-{transaction_id}",
                "mock_mode": True,
            }

        payload = {
            "store_id": self.store_id,
            "store_passwd": self.store_passwd,
            "total_amount": str(amount),
            "currency": currency,
            "tran_id": transaction_id,
            "success_url": f"{settings.FRONTEND_BASE_URL}/payments/callback?status=success&tran_id={transaction_id}",
            "fail_url": f"{settings.FRONTEND_BASE_URL}/payments/callback?status=fail&tran_id={transaction_id}",
            "cancel_url": f"{settings.FRONTEND_BASE_URL}/payments/callback?status=cancel&tran_id={transaction_id}",
            "ipn_url": f"{settings.PAYMENT_CALLBACK_BASE_URL}/ipn",
            "cus_name": customer_name,
            "cus_email": customer_email,
            "cus_phone": customer_phone or "01700000000",
            "cus_add1": "Dhaka",
            "cus_city": "Dhaka",
            "cus_country": "Bangladesh",
            "shipping_method": "NO",
            "product_name": product_name,
            "product_category": "Parking",
            "product_profile": "general",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(f"{self.base_url}/gwprocess/v4/api.php", data=payload)
            resp.raise_for_status()
            data = resp.json()
            data["mock_mode"] = False
            return data

    async def verify_payment(self, *, transaction_id: str, val_id: str, expected_amount: Decimal) -> dict:
        if self.mock_mode:
            return {
                "verified": True,
                "status": "VALID",
                "tran_id": transaction_id,
                "val_id": val_id,
                "amount": str(expected_amount),
                "mock_mode": True,
            }

        params = {
            "val_id": val_id,
            "store_id": self.store_id,
            "store_passwd": self.store_passwd,
            "format": "json",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(f"{self.base_url}/validator/api/validationserverAPI.php", params=params)
            resp.raise_for_status()
            data = resp.json()
            is_valid = (
                data.get("status") in ("VALID", "VALIDATED")
                and data.get("tran_id") == transaction_id
                and Decimal(str(data.get("amount", "0"))) >= expected_amount
            )
            return {**data, "verified": is_valid, "mock_mode": False}

    async def initiate_refund(self, *, bank_tran_id: str, refund_amount: Decimal, refund_remarks: str) -> dict:
        if self.mock_mode:
            return {
                "status": "success",
                "refund_ref_id": f"MOCK-REF-{bank_tran_id[:10]}",
                "mock_mode": True,
            }
        params = {
            "bank_tran_id": bank_tran_id,
            "refund_amount": str(refund_amount),
            "refund_remarks": refund_remarks,
            "store_id": self.store_id,
            "store_passwd": self.store_passwd,
            "format": "json",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(f"{self.base_url}/validator/api/merchantTransIDvalidationAPI.php", params=params)
            resp.raise_for_status()
            return resp.json()
