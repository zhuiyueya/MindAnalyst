import asyncio
import base64
import hashlib
import hmac
import logging
import secrets
import time

from src.adapters.login_mail import LoginMail, deliver
from src.core.config import settings
from src.domain.account import (
    DeviceSession,
    OpsTask,
    AccountUsage,
    LoginSession,
    Principal,
    Verification,
)
from src.repositories import account_repo as repo


class CapacityError(ValueError):
    pass


async def limit(key: str, maximum: int, period: int, units: int = 1):
    if not await repo.consume(key, maximum, period, units):
        raise CapacityError("本时段额度已用完，请稍后再试")


def signature(email: str, code: str) -> str:
    if not settings.LOGIN_SECRET or len(settings.LOGIN_SECRET) < 32:
        raise RuntimeError("登录服务尚未配置")
    return hmac.new(
        settings.LOGIN_SECRET.encode(), f"{email}/{code}".encode(), "sha256"
    ).hexdigest()


async def send_code(email: str, address: str):
    await limit("login-ip:" + address, settings.LOGIN_SENDS_PER_HOUR, 3600)
    await limit("login-email:" + email, 1, 60)
    code = f"{secrets.randbelow(1000000):06d}"
    await repo.issue_code(
        email, signature(email, code), int(time.time()) + settings.LOGIN_CODE_TTL_S
    )
    try:
        await asyncio.to_thread(deliver, LoginMail(email=email, code=code))
    except Exception as exc:
        logging.getLogger(__name__).warning(
            "Login mail delivery failed: %s", type(exc).__name__
        )
        raise RuntimeError("验证码暂时无法投递，请稍后再试") from exc


def verify_second_factor(code: str) -> int | None:
    secret = settings.ADMIN_TOTP_SECRET
    if not secret or not code:
        return None
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    step = int(time.time()) // 30
    for counter in (step, step - 1, step + 1):
        mac = hmac.digest(key, counter.to_bytes(8, "big"), "sha1")
        index = mac[-1] & 15
        value = (int.from_bytes(mac[index : index + 4], "big") & 0x7FFFFFFF) % 1000000
        if hmac.compare_digest(f"{value:06}", code):
            return counter
    return None


def token_id(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def verify(request: Verification, address: str) -> LoginSession:
    await limit(
        "verify-ip:" + address,
        settings.LOGIN_SENDS_PER_HOUR * settings.LOGIN_ATTEMPTS,
        3600,
    )
    elevated = bool(
        settings.ADMIN_EMAIL and request.email == settings.ADMIN_EMAIL.strip().lower()
    )
    if not await repo.redeem(
        request.email, signature(request.email, request.code), settings.LOGIN_ATTEMPTS
    ):
        raise ValueError("验证码无效或已过期")
    if elevated:
        counter = verify_second_factor(request.second_factor)
        if counter is None or not await repo.consume(f"admin-totp:{counter}", 1, 86400):
            raise ValueError("管理员需要有效的动态口令，请重新获取邮箱验证码")
    token = secrets.token_urlsafe(32)
    user = await repo.login(
        request.email,
        token_id(token),
        int(time.time()) + settings.SESSION_TTL_S,
        elevated,
    )
    return LoginSession(
        token=token, user=Principal(id=user.id, email=user.email, admin=elevated)
    )


async def current(token: str) -> Principal | None:
    found = await repo.resolve(token_id(token)) if token else None
    if not found:
        return None
    account, elevated = found
    return Principal(
        id=account.id,
        email=account.email,
        admin=bool(
            elevated
            and settings.ADMIN_EMAIL
            and account.email == settings.ADMIN_EMAIL.strip().lower()
        ),
    )


async def logout(token: str):
    await repo.logout(token_id(token))


async def usage(owner: str) -> AccountUsage:
    return AccountUsage(
        imported=await repo.consumed("import:" + owner, 86400),
        import_limit=settings.DAILY_IMPORT_LIMIT,
        questions=await repo.consumed("chat:" + owner, 86400),
        question_limit=settings.DAILY_CHAT_LIMIT,
    )


async def confirm_removal(data: Verification) -> bool:
    return await repo.redeem(
        data.email, signature(data.email, data.code), settings.LOGIN_ATTEMPTS
    )


async def owns(user: Principal, cid: str) -> bool:
    return await repo.owned(user.id, cid)


async def ops_tasks() -> list[OpsTask]:
    return await repo.tasks()


async def ops_retry(actor: Principal, job: str) -> bool:
    return await repo.requeue(actor.id, job)


async def devices(user: Principal, token: str) -> list[DeviceSession]:
    return await repo.devices(user.id, token_id(token))


async def revoke_others(user: Principal, token: str):
    await repo.revoke_others(user.id, token_id(token))
