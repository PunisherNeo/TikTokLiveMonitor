"""Voz do Google Tradutor (com respostas de mentira: os testes não dependem da internet)."""
import array
import base64
import json
import math
import wave

import httpx
import pytest

from services import google_voice as gv
from services import tts
from test_tts import fake_downloads, window  # noqa: F401

MP3 = b"\xff\xf3\x84\xc4audio"


def answer(audio=MP3):
    inner = json.dumps([base64.b64encode(audio).decode()])
    return ")]}'\n\n123\n" + json.dumps([["wrb.fr", gv.RPC, inner, None, None, None, "generic"]]) + "\n25\n[[\"e\",4]]\n"


@pytest.fixture
def google(monkeypatch):
    """O que o Google recebeu, e como ele deve responder."""
    class Fake:
        texts, reply = [], staticmethod(lambda: httpx.Response(200, text=answer()))
    real = httpx.Client

    def handle(request):
        form = httpx.QueryParams(request.content.decode())
        Fake.texts.append(json.loads(json.loads(form["f.req"])[0][0][1])[:2])
        return Fake.reply()
    Fake.texts = []
    monkeypatch.setattr(httpx, "Client", lambda **k: real(transport=httpx.MockTransport(handle), **k))
    return Fake


def test_split_text():
    assert gv.split_text("  oi   gente ") == ["oi gente"] and gv.split_text("?!") == []
    text = "Ana disse: " + "uma frase comprida, com vírgulas. " * 8
    parts = gv.split_text(text)
    assert all(len(p) <= gv.MAX_CHARS for p in parts) and " ".join(parts) == text.strip()
    assert "".join(gv.split_text("a" * 250)) == "a" * 250


def test_request_and_errors(google):
    voice = gv.GoogleVoice()
    assert voice.mp3("João disse: \"olá\" & até amanhã") == MP3
    assert google.texts == [["João disse: \"olá\" & até amanhã", "pt"]]
    google.reply = staticmethod(lambda: httpx.Response(200, text="nada"))
    with pytest.raises(gv.GoogleVoiceError, match="não mandou o áudio"):
        voice.mp3("oi")

    def offline():
        raise httpx.ConnectError("sem rede")
    google.reply = staticmethod(offline)
    with pytest.raises(gv.GoogleVoiceError, match="internet"):
        voice.mp3("oi")
    google.reply = staticmethod(lambda: httpx.Response(429))
    count = len(google.texts)
    for _ in range(3):                                   # depois da recusa, para de insistir por um tempo
        with pytest.raises(gv.GoogleVoiceError, match="limitou"):
            voice.mp3("oi")
    assert len(google.texts) == count + 1


@pytest.mark.parametrize("speed", [.5, 1.3, 2])
def test_speed_keeps_the_pitch(speed):
    rate = 22050
    tone = array.array("h", (int(9000 * math.sin(2 * math.pi * 220 * i / rate)) for i in range(rate * 2)))
    out = gv.stretch(tone, rate, speed)
    pitch = sum(1 for a, b in zip(out, out[1:]) if a < 0 <= b) / (len(out) / rate)
    assert len(out) / len(tone) == pytest.approx(1 / speed, abs=.05) and pitch == pytest.approx(220, abs=4)


def test_choose_on_page_and_read(window, google, wait):  # noqa: F811
    page = window.tts_page
    window.interactions_button.click()
    window.interactions_page.tts_button.click()
    page.select(tts.GOOGLE.key)
    assert page.preview.isEnabled() and page.download.isHidden() and page.remove.isHidden()
    assert "enviada ao Google" in page.voice_info.text()
    page.preview.click()
    assert wait(lambda: window.played)
    assert window.played[0][0] == ".mp3"
    page.use.click()
    assert window.config.tts_voice == window.tts.current_key(tts.GOOGLE.key) == tts.GOOGLE.key
    google.reply = staticmethod(lambda: httpx.Response(429))
    page.test()
    assert wait(lambda: "limitou" in page.status.text())
