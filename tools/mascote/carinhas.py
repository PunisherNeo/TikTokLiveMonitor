"""Miniaturas das expressões do mascote V2 (mini/v2-*.webp), fotografadas do próprio motor, e o rosto pedinte do V1.

Precisa de numpy, Pillow, playwright e um Chrome. Rode da pasta do projeto: python tools/mascote/carinhas.py"""
import base64
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from services.mascot_rig import ENGINE, EYES, PIECES  # noqa: E402

PASTA = RAIZ / "assets/overlay/mascote"
MOMENTO = {"normal": .4, "feliz": 1.05, "festa": 2.45, "apaixonado": .8, "piscadinha": .78, "pedinte": 1.6, "surpreso": .6, "triste": 3.4,
           "bravo": 1.0, "dormindo": 7}
artes = {n: "data:image/webp;base64," + base64.b64encode((PASTA / "v2" / f"{n}.webp").read_bytes()).decode() for n in PIECES}
PAGINA = """<canvas width=860 height=1204></canvas><script>%s
async function foto(artes, olhos, cara, t) {
  const arte = {olhos}, tela = document.querySelector("canvas");
  for (const n in artes) arte[n] = await new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = artes[n]; });
  const g = Gatinho(tela, arte, {semente: 7, fotos: true});
  for (let i = 0; i < 9; i++) g.avanca(.1);
  g.cara(cara);
  for (let i = 0; i < t * 60; i++) g.avanca(1 / 60);
  g.desenha();
  return [tela.toDataURL("image/png"), g.rosto.toDataURL("image/png")];
}</script>""" % ENGINE.replace("  desenha, M, estado\n", "  desenha, M, estado, rosto\n")



def abre(url):
    return Image.open(io.BytesIO(base64.b64decode(url.split(",")[1]))).convert("RGBA")


def miniatura(im, arquivo):
    im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 60 else 0).getbbox())
    k = 104 / max(im.size)
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    fundo = Image.new("RGBA", (512, 512))
    ImageDraw.Draw(fundo).ellipse((4, 4, 508, 508), fill="#a596d6")
    fundo = fundo.resize((128, 128), Image.LANCZOS)
    fundo.alpha_composite(im, ((128 - im.width) // 2, (128 - im.height) // 2))
    fundo.save(PASTA / "mini" / f"{arquivo}.webp", quality=88, method=6)


with sync_playwright() as p:
    navegador = p.chromium.launch(channel="chrome", args=["--no-sandbox", "--enable-unsafe-swiftshader"])
    for cara, t in MOMENTO.items():
        pagina = navegador.new_page()
        pagina.set_content(PAGINA)
        corpo, rosto = map(abre, pagina.evaluate("([a, o, c, t]) => foto(a, o, c, t)", [artes, json.loads(EYES), cara, t]))
        pagina.close()
        q = np.array(corpo)
        topo = int(np.argmax((q[..., 3] > 60).sum(1) > 25))
        y, x = np.mgrid[0:q.shape[0], 0:q.shape[1]]
        q[((x - 370) / 270) ** 8 + ((y - topo - 195) / 262) ** 8 > 1] = 0          # só a cabeça
        miniatura(Image.fromarray(q), f"v2-{cara}")
        if cara == "pedinte":                                                     # o V1 usa a cabeça parada com esse rosto
            cabeca = Image.open(PASTA / "v2/cabeca.webp").convert("RGBA")
            cabeca.alpha_composite(rosto, (150, 390))
            cabeca.save(PASTA / "cara-pedinte.webp", quality=92, method=6)
            miniatura(cabeca, "cara-pedinte")
    navegador.close()
