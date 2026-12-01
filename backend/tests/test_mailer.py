import smtplib

import pytest

from app.services import mailer as mailer_module
from app.services.mailer import SmtpMailer


class FakeSMTP:
    instances: list["FakeSMTP"] = []

    def __init__(self, host, port, timeout):
        self.sent = []
        self.closed = False
        self.fail_send = False
        self.fail_quit = False
        FakeSMTP.instances.append(self)

    def send_message(self, msg):
        if self.fail_send:
            raise smtplib.SMTPRecipientsRefused({})
        self.sent.append(msg)

    def quit(self):
        if self.fail_quit:
            raise TimeoutError("timed out")
        self.closed = True

    def close(self):
        self.closed = True


@pytest.fixture
def fake_smtp(monkeypatch):
    FakeSMTP.instances = []
    monkeypatch.setattr(mailer_module.smtplib, "SMTP", FakeSMTP)
    return FakeSMTP


def test_envia_el_correo_y_cierra_la_conexion(fake_smtp):
    SmtpMailer("mailpit", 1025, "minibank@minibank.local").send("ana@x.com", "hola")
    (smtp,) = fake_smtp.instances
    (msg,) = smtp.sent
    assert msg["To"] == "ana@x.com" and msg.get_content().strip() == "hola"
    assert smtp.closed


def test_fallo_al_cerrar_despues_de_enviar_no_es_un_fallo_de_envio(fake_smtp, monkeypatch):
    original_init = FakeSMTP.__init__

    def init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        self.fail_quit = True

    monkeypatch.setattr(FakeSMTP, "__init__", init)
    SmtpMailer("mailpit", 1025, "minibank@minibank.local").send("ana@x.com", "hola")
    (smtp,) = fake_smtp.instances
    assert smtp.sent and smtp.closed


def test_fallo_al_enviar_se_propaga_y_cierra(fake_smtp, monkeypatch):
    original_init = FakeSMTP.__init__

    def init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        self.fail_send = True

    monkeypatch.setattr(FakeSMTP, "__init__", init)
    with pytest.raises(smtplib.SMTPRecipientsRefused):
        SmtpMailer("mailpit", 1025, "minibank@minibank.local").send("ana@x.com", "hola")
    (smtp,) = fake_smtp.instances
    assert smtp.closed and not smtp.sent
