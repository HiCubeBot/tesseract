"""Verständliche Fehlermeldungen beim Mailversand (statt „timed out“)."""

import json
import re
import smtplib
import socket
import ssl
import threading
from pathlib import Path

import pytest

from tesseract.notify import Message, NotifyError, Sender, smtp_error
from tesseract.secretbox import SecretBox

CFG = {
    "host": "mail.example.org",
    "port": 587,
    "security": "starttls",
    "user": "",
    "sender": "t@example.org",
    "to": ["ich@example.org"],
}


def _errors() -> list[tuple[Exception, dict, str]]:
    ssl_cfg = {**CFG, "port": 465, "security": "ssl"}
    silent = smtplib.SMTPServerDisconnected("Connection unexpectedly closed: timed out")
    cert = ssl.SSLCertVerificationError(1, "x")
    cert.verify_message = "Hostname mismatch"
    return [
        (TimeoutError("timed out"), CFG, "erreicht den Mailserver nicht"),
        (socket.gaierror(-2, "Name or service not known"), CFG, "nicht gefunden"),
        (ConnectionRefusedError(111, "refused"), CFG, "lehnt die Verbindung ab"),
        (cert, CFG, "Hostname mismatch"),
        (ssl.SSLError(1, "WRONG_VERSION_NUMBER"), ssl_cfg, "auf STARTTLS stellen"),
        (ssl.SSLError(1, "kaputt"), CFG, "Verschlüsselung mit"),
        (silent, CFG, "erwartet vermutlich SSL/TLS"),
        (silent, ssl_cfg, "nicht als Mailserver"),
        (smtplib.SMTPAuthenticationError(535, b"5.7.8 bad\r\nlogin"), CFG, "535 5.7.8 bad login"),
        (
            smtplib.SMTPNotSupportedError("STARTTLS extension not supported by server."),
            CFG,
            "kein STARTTLS",
        ),
        (
            smtplib.SMTPNotSupportedError("SMTP AUTH extension not supported by server."),
            CFG,
            "keine Anmeldung",
        ),
        (smtplib.SMTPSenderRefused(553, b"not owned", "t@x"), CFG, "lehnt den Absender ab"),
        (smtplib.SMTPRecipientsRefused({"a@b": (550, b"unknown")}), CFG, "a@b: 550 unknown"),
        (OSError(101, "Network is unreachable"), CFG, "Network is unreachable"),
    ]


@pytest.mark.parametrize(("error", "cfg", "expected"), _errors())
def test_messages_are_clear_and_translated(error, cfg, expected) -> None:
    text = smtp_error(error, cfg)
    assert expected in text and text != str(error)
    path = Path(__file__).parents[2] / "frontend/src/lib/i18n/en.api.json"
    keys = json.loads(path.read_text(encoding="utf-8"))
    patterns = (re.sub(r"\\\{\d+\\\}", "(.+?)", re.escape(k)) for k in keys if "{0}" in k)
    assert any(re.fullmatch(p, text) for p in patterns if len(p) > 20)


def test_silent_server(monkeypatch) -> None:
    """Echte Verbindung: Der Port nimmt an, sagt aber nichts (wie ein SSL/TLS-Port)."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    held = []
    accepting = threading.Thread(target=lambda: held.append(srv.accept()), daemon=True)
    accepting.start()
    sender = Sender(SecretBox(b"0" * 32))
    sender.smtp_factory = lambda host, port, timeout: smtplib.SMTP(host, port, timeout=0.5)
    cfg = {"email": {**CFG, "host": "127.0.0.1", "port": srv.getsockname()[1]}}
    with pytest.raises(NotifyError, match="erwartet vermutlich SSL/TLS"):
        sender.send("email", cfg, Message("test", "info", "T", ["x"]))
    accepting.join(5)
    for conn, _ in held:
        conn.close()
    srv.close()
