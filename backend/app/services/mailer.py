"""Envío de correo por SMTP (Mailpit en desarrollo)."""
from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Protocol


class Mailer(Protocol):
    def send(self, to: str, message: str) -> None:
        """Lanza una excepción si el envío falla."""


class SmtpMailer:
    def __init__(self, host: str, port: int, sender: str, timeout: float = 10.0):
        self.host = host
        self.port = port
        self.sender = sender
        self.timeout = timeout

    def send(self, to: str, message: str) -> None:
        msg = EmailMessage()
        msg["From"] = self.sender
        msg["To"] = to
        msg["Subject"] = "MiniBank: notificación de su cuenta"
        msg.set_content(message)
        smtp = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
        try:
            smtp.send_message(msg)
        except BaseException:
            smtp.close()
            raise
        # El servidor ya aceptó el mensaje: un fallo al cerrar no significa que no se entregó.
        try:
            smtp.quit()
        except (smtplib.SMTPException, OSError):
            smtp.close()


class FakeMailer:
    """Mailer para pruebas: guarda los correos y puede simular fallos."""

    def __init__(self, fail: bool = False):
        self.fail = fail
        self.sent: list[tuple[str, str]] = []

    def send(self, to: str, message: str) -> None:
        if self.fail:
            raise ConnectionError("SMTP no disponible (simulado)")
        self.sent.append((to, message))
