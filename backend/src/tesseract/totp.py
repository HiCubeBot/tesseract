"""TOTP (RFC 6238) für die Host-Anmeldung: Authenticator-Apps wie Aegis, 2FAS, Google.

- Geheimnis: 20 Zufallsbytes, Base32, SHA-1, 6 Stellen, 30 Sekunden (Standard aller Apps).
- Erlaubt ist ein Zeitschritt Abweichung (±30 s). Jeder Zeitschritt gilt nur einmal: Der
  zuletzt benutzte steht an der Person, ältere oder gleiche werden abgelehnt.
- 10 Wiederherstellungscodes, gespeichert nur als SHA-256, jeder genau einmal.
"""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

STEP = 30
DIGITS = 6
WINDOW = 1
RECOVERY_COUNT = 10
SECRET_CONTEXT = "totp-secret"
ISSUER = "Tesseract"


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _key(secret: str) -> bytes:
    pad = "=" * (-len(secret) % 8)
    return base64.b32decode(secret.upper() + pad)


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**DIGITS).zfill(DIGITS)


def current_step(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // STEP)


def verify(secret: str, code: str, last_step: int | None, now: float | None = None) -> int | None:
    """Gibt den passenden Zeitschritt zurück (zum Merken) oder None."""
    code = "".join(c for c in code if c.isdigit())
    if len(code) != DIGITS:
        return None
    step = current_step(now)
    for s in range(step - WINDOW, step + WINDOW + 1):
        if last_step is not None and s <= last_step:
            continue  # schon benutzt – kein zweites Mal
        if hmac.compare_digest(code_at(secret, s), code):
            return s
    return None


def uri(secret: str, account: str) -> str:
    """otpauth://-Adresse für den QR-Code."""
    label = quote(f"{ISSUER}:{account}", safe="")
    query = urlencode(
        {"secret": secret, "issuer": ISSUER, "algorithm": "SHA1", "digits": DIGITS, "period": STEP}
    )
    return f"otpauth://totp/{label}?{query}"


def _norm_recovery(code: str) -> str:
    return "".join(c for c in code.lower() if c.isalnum())


def recovery_hash(code: str) -> str:
    return hashlib.sha256(_norm_recovery(code).encode()).hexdigest()


def new_recovery_codes() -> list[str]:
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    codes = []
    for _ in range(RECOVERY_COUNT):
        raw = "".join(secrets.choice(alphabet) for _ in range(10))
        codes.append(f"{raw[:5]}-{raw[5:]}")
    return codes


def use_recovery(hashes: list[str], code: str) -> list[str] | None:
    """Prüft einen Wiederherstellungscode; gibt die verbleibenden zurück oder None."""
    if len(_norm_recovery(code)) != 10:
        return None
    h = recovery_hash(code)
    for stored in hashes:
        if hmac.compare_digest(stored, h):
            return [x for x in hashes if x != stored]
    return None
