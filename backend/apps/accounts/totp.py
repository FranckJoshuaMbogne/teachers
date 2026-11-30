"""TOTP (RFC 6238) compatible Google Authenticator, Microsoft Authenticator, Authy."""
import base64
import hmac
import secrets
import struct
import time
from hashlib import sha1
from urllib.parse import quote

STEP = 30
DIGITS = 6


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _code(secret: str, counter: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", counter), sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 10 ** DIGITS:0{DIGITS}d}"


def now_step(at: float | None = None) -> int:
    return int((at if at is not None else time.time()) // STEP)


def verify(secret: str, code: str, *, last_step: int = -1, at: float | None = None) -> int | None:
    """Renvoie le pas de temps accepté, ou None. Tolère ±1 pas ; refuse un code déjà utilisé."""
    code = (code or "").strip().replace(" ", "")
    if len(code) != DIGITS or not code.isdigit():
        return None
    current = now_step(at)
    for step in (current - 1, current, current + 1):
        if step > last_step and hmac.compare_digest(_code(secret, step), code):
            return step
    return None


def provisioning_uri(secret: str, account: str, issuer: str = "Teachers") -> str:
    return f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}&digits={DIGITS}&period={STEP}"
