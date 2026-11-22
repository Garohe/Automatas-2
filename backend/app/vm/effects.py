"""Cola de efectos externos (NOTIFY / SEND_EMAIL).

Los efectos NO se ejecutan durante la ejecución del programa: se encolan y se
despachan solo después del COMMIT, en el orden en que aparecieron. Así nunca
sale un correo de un programa que terminó en ROLLBACK.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Effect:
    canal: str  # PANEL | EMAIL
    mensaje: str
    destinatario: str | None = None
    line: int | None = None
    notification_id: int | None = None
    estado_envio: str = "PENDIENTE"
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.notification_id,
            "canal": self.canal,
            "destinatario": self.destinatario,
            "mensaje": self.mensaje,
            "estado_envio": self.estado_envio,
            "error": self.error,
            "line": self.line,
        }


@dataclass
class EffectQueue:
    items: list[Effect] = field(default_factory=list)

    def notify(self, mensaje: str, line: int | None) -> Effect:
        eff = Effect("PANEL", mensaje, None, line)
        self.items.append(eff)
        return eff

    def email(self, to: str, mensaje: str, line: int | None) -> Effect:
        eff = Effect("EMAIL", mensaje, to, line)
        self.items.append(eff)
        return eff

    def __iter__(self):
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)
