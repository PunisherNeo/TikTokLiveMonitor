"""Desenha o pote de vidro do overlay de presentes (assets/overlay/pote). Coordenadas da peça: 500 x 700.

A linha de dentro do vidro (PAREDE) é a mesma que a página usa para os presentes não atravessarem."""
from motor import *
from chapeus import laco_em

L, A = 500, 700
FORA = [(116, 172), (117, 190), (108, 207), (84, 226), (66, 250), (60, 280), (60, 520), (66, 556), (84, 584), (112, 598), (150, 603), (250, 605)]
def contorno(p): return p + [(L - x, y) for x, y in p[::-1]][1:]
def pinta():
    t = Tela(0, 0, L, A); X, Y = t.X, t.Y
    q = np.asarray(contorno(FORA), float); e = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; k = np.linspace(0, e[-1], 700)
    q = np.stack([np.interp(k, e, q[:, i]) for i in (0, 1)], 1); g = np.exp(-(np.arange(-24, 25) / 11) ** 2); g /= g.sum()     # cantos macios
    q = np.stack([np.convolve(np.pad(q[:, i], 24, 'edge'), g, 'valid') for i in (0, 1)], 1); corpo = t.forma(np.concatenate([q, [(384, 158), (116, 158)]]), False)
    corpo = ss(.35, .65, cv2.GaussianBlur(corpo, (0, 0), 1.2)); d = cv2.distanceTransform((corpo > .5).astype(np.uint8), cv2.DIST_L2, 5) / S
    boca = lambda ry, rx=142, cy=152: np.hypot((X - 250) / rx, (Y - cy) / ry)
    # ---- fundo: o vidro de trás
    aberta = np.clip(boca(17), 0, 9); dentro = np.maximum(corpo, ss(1.01, .99, aberta))
    t.over(mix(C('#cfe6ff'), C('#8fb4e6'), ss(160, 610, Y)), dentro * (.13 + .16 * np.exp(-(d / 26) ** 2)))
    t.over(C('#0d1838'), corpo * (.10 + .20 * np.exp(-(d / 12) ** 2) + .12 * ss(520, 605, Y)))
    aro = ss(1.03, 1.0, aberta) * ss(.90, .94, aberta) * (Y < 153); t.over(C('#ffffff'), cv2.GaussianBlur(aro, (0, 0), .8 * S) * .55)
    fundo = np.hypot((X - 250) / 168, (Y - 578) / 17); t.over(C('#ffffff'), cv2.GaussianBlur(ss(1.05, 1, fundo) * ss(.93, .98, fundo), (0, 0), 1.2 * S) * (Y < 580) * .28)
    tras = t.o.copy()
    # ---- frente: brilhos, bordas, base grossa e boca
    t.o[:] = 0
    t.over(C('#eaf5ff'), corpo * np.exp(-((d - 2.2) / 2.0) ** 2) * .92)
    t.over(C('#5d86c4'), corpo * np.exp(-((d - 7) / 3.4) ** 2) * .34)
    t.over(C('#ffffff'), corpo * np.exp(-((d - 12) / 2.2) ** 2) * .20 * ss(250, 330, Y))
    base = corpo * ss(578, 600, Y); t.over(mix(C('#bcd9ff'), C('#ffffff'), ss(604, 588, Y)), base * .42)
    cp = np.hypot((X - 250) / 150, (Y - 590) / 9); t.over(C('#ffffff'), cv2.GaussianBlur(ss(1.05, .9, cp), (0, 0), 3 * S) * .42)
    def risco(p, w, op, bl): t.over(np.ones(3, np.float32), cv2.GaussianBlur(t.traco(p, w, (.25, .25)), (0, 0), bl * S) * corpo * op)
    risco([(92, 262), (84, 300), (84, 400), (86, 500)], 17, .62, 2.6); risco([(114, 270), (108, 310), (108, 420)], 6, .5, 1.4)
    risco([(88, 530), (92, 552), (104, 570)], 11, .5, 2); risco([(416, 300), (418, 420), (412, 520)], 7, .42, 2)
    risco([(402, 280), (404, 330)], 5, .3, 1.6); risco([(112, 226), (150, 214), (205, 209)], 7, .5, 1.8); risco([(330, 211), (372, 219)], 5, .3, 1.8)
    # boca: anel grosso de vidro, com a parte da frente cobrindo os presentes que passam
    anel = t.forma([(107, 154), (108, 166), (118, 177), (180, 187), (250, 190), (320, 187), (382, 177), (392, 166), (393, 154), (386, 160), (320, 168), (250, 170), (180, 168), (114, 160)])
    dv, sp, _ = volume(anel, 10); t.over(rampa(dv, C('#6f93c8'), C('#c4defb'), C('#f6fbff')), anel * .72); t.over(np.ones(3, np.float32), np.clip(sp ** 26, 0, 1) * anel * .8)
    t.over(np.ones(3, np.float32), t.traco([(108, 151), (118, 161), (180, 169), (250, 171), (320, 169), (382, 161), (392, 151)], 2.4, (.05, .05)) * .85)
    frente = t.o.copy()
    # ---- fita com laço no gargalo (separada, para trocar de cor)
    f = Tela(0, 0, L, A); R = lambda l: rampa(l, C('#7a1140'), C('#f2559a'), C('#ffc2dc'))
    fita = f.forma([(112, 186), (180, 200), (250, 204), (320, 200), (388, 186), (392, 202), (386, 208), (320, 221), (250, 225), (180, 221), (114, 208), (108, 202)]); f.sombra(fita, 0, 5, 5, .35)
    dv, _, _ = volume(fita, 9); u = np.clip((X - 250) / 140, -1, 1); f.over(R(dv * .55 + .10 + .42 * np.clip(np.cos(np.arcsin(u) + .55), 0, 1) + f.ruido(5, 3) * .015), fita)
    laco_em(f, 186, 216, .78, -5, R)
    return tras, frente, f.o
if __name__ == '__main__':
    P = RAIZ / 'assets/overlay/pote'; P.mkdir(parents=True, exist_ok=True); ims = []
    for nome, o in zip(('tras', 'frente', 'fita'), pinta()):
        p = cv2.resize(o, (L * 3 // 2, A * 3 // 2), interpolation=cv2.INTER_AREA); a = p[..., 3:]; p[..., :3] /= np.maximum(a, .004)
        im = Image.fromarray((p.clip(0, 1) * 255).round().astype(np.uint8)); im.save(P / f'{nome}.webp', quality=90, method=6); ims.append(im)
