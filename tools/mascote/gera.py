"""Redesenha todas as peças do mascote em assets/overlay/mascote (não faz parte do programa).

Precisa de numpy, opencv-python, Pillow, fonttools, brotli e do gcc (capacete.c). Para criar um item novo: escreva a função
dele em chapeus.py ou roupas.py, ponha no dicionário do fim do arquivo, rode `python tools/mascote/gera.py`
e registre o nome em services/mascot.py."""
from PIL import Image, ImageFilter

from motor import SAIDA, salva
import capacete
import chapeus
import roupas
from corpo import partes

rabo, corpo, cabeca = partes()
salva("parado-corpo", corpo + rabo * (1 - corpo[..., 3:]))          # a foto dele, para onde o desenho vivo não roda
salva("parado-cabeca", cabeca)
for parte, itens in (("cabeca", chapeus.CHAPEUS), ("rosto", roupas.ROSTO), ("pescoco", roupas.PESCOCO),
                     ("roupa", roupas.ROUPA), ("costas", roupas.COSTAS)):
    for nome, pinta in itens.items():
        salva(f"{parte}-{nome}", pinta().final())
salva("costas-capa-frente", roupas.capa_frente().final())
for nome, desenho in capacete.desenha().items():
    salva(nome, desenho, 95)

ESCUROS = ("cabeca-capacete", "cabeca-capacete-orelhas", "rosto-balaclava", "rosto-tapaolho")      # no botão, ganham luz e contorno claro
(SAIDA / "mini").mkdir(exist_ok=True)
for arquivo in sorted(SAIDA.glob("*-*.webp")):                    # miniaturas dos botões
    if arquivo.stem in ("parado-corpo", "parado-cabeca", "costas-capa-frente", "capacete-so-orelhas"):
        continue
    im = Image.open(arquivo).convert("RGBA")
    if arquivo.stem == "cabeca-capacete-orelhas":
        im.alpha_composite(Image.open(SAIDA / "capacete-so-orelhas.webp").convert("RGBA"))
    im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 60 else 0).getbbox())
    k = 116 / max(im.size)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    fundo = Image.new("RGBA", (128, 128))
    if arquivo.stem in ESCUROS:
        *cores, alfa = im.split()
        im = Image.merge("RGBA", [c.point(lambda v: min(255, round(v * 1.7 + 6))) for c in cores] + [alfa])
        forma = Image.new("L", (128, 128))
        forma.paste(alfa.point(lambda v: 255 if v > 120 else 0), ((128 - im.width) // 2, (128 - im.height) // 2))
        fundo.paste("#b9b4cf", (0, 0), forma.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(.8)))
    fundo.alpha_composite(im, ((128 - im.width) // 2, (128 - im.height) // 2))
    fundo.save(SAIDA / "mini" / arquivo.name, quality=88, method=6)
