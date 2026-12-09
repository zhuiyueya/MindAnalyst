import smtplib
import ssl
from email.message import EmailMessage

from pydantic import BaseModel
from src.core.config import settings


class LoginMail(BaseModel):
    email: str
    code: str


def deliver(mail: LoginMail) -> None:
    if not settings.SMTP_HOST:
        raise RuntimeError("登录邮箱尚未配置")
    if not settings.SMTP_STARTTLS and settings.SMTP_HOST not in (
        "127.0.0.1",
        "localhost",
        "::1",
    ):
        raise RuntimeError("远程邮件服务需要 TLS")
    message = EmailMessage()
    message["From"] = settings.SMTP_FROM
    message["To"] = mail.email
    message["Subject"] = "Mind Analyst 登录验证码"
    message.set_content(
        f"你的登录验证码为 {mail.code}。请在 {settings.LOGIN_CODE_TTL_S // 60} 分钟内使用。"
    )
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as client:
        if settings.SMTP_STARTTLS:
            client.starttls(context=ssl.create_default_context())
        if settings.SMTP_USERNAME:
            client.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD or "")
        client.send_message(message)
