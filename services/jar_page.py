"""O pedaço da página do overlay com o pote: física simples (círculos) desenhada num canvas entre as duas
metades do vidro. Coordenadas da peça: 500 x 700. No modo "transbordar" o pote encolhe um pouco e quem não cabe
rola por cima da borda e cai no chão, dos lados."""

CSS = r"""
/* ------------------------------------------------------------------------------ pote de presentes */
html[data-v=pote] { font-size: min(4vw, 100vh / 35); }                         /* 500 x 700 */
#pote { position: absolute; inset: 0; font-family: Fredoka, "Segoe UI", "Noto Sans", sans-serif; font-weight: 600; }
#pote .mesa { position: absolute; left: 50%; bottom: 0; width: 25rem; height: 35rem; margin-left: -12.5rem; }
#pote .vidro { position: absolute; inset: 0; transform-origin: 50% 86%; }
#pote[data-gato="1"] .vidro { transform: translateX(-1.7rem); }
#pote .vidro > * { position: absolute; left: 0; top: 0; width: 100%; height: 100%; }
#pote img { animation: none; }
#pote .sombra { left: 9%; top: 84.2%; width: 82%; height: 4.6%; border-radius: 50%; background: radial-gradient(closest-side, #0008, transparent); }
#pote.cheio .balanca { animation: p-balanca .34s ease-in-out 4; transform-origin: 50% 86%; }
@keyframes p-balanca { 25% { transform: rotate(-2.4deg); } 75% { transform: rotate(2.4deg); } }
#pote .balanca { position: absolute; inset: 0; }
#pote .balanca > * { position: absolute; left: 0; top: 0; width: 100%; height: 100%; }
#pote .balanca canvas { left: -20%; width: 140%; top: -22.857%; height: 122.857%; }     /* sobra dos lados e em cima para quem sai do pote */
#pote[data-transborda="1"] .sombra { left: -9%; width: 118%; }
#pote .placa2 { position: absolute; left: 0; right: 0; bottom: .3rem; text-align: center; line-height: 1.15; color: #fff;
  text-shadow: 0 0 .12em #000, 0 0 .12em #000, .05em .07em .1em #000c, 0 .1em .4em #0009; }
#pote .placa2 b { display: block; font-weight: 600; font-size: 1.65rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding: 0 .5rem; }
#pote .placa2 span { font-size: 1.3rem; color: #FFD15C; font-variant-numeric: tabular-nums; }
/* o aviso fica em cima do pote; o contorno é feito de sombras, que todo navegador desenha igual */
#pote .aviso2 { position: absolute; left: 0; right: 0; top: .9rem; height: 5rem; z-index: 6; display: flex; align-items: center; justify-content: center;
  font-size: 3.5rem; line-height: 1; white-space: nowrap; opacity: 0; color: var(--aviso, #FFD35C); --c: var(--contorno, #2b1a05);
  text-shadow: .045em 0 var(--c), -.045em 0 var(--c), 0 .045em var(--c), 0 -.045em var(--c), .034em .034em var(--c), -.034em .034em var(--c),
    .034em -.034em var(--c), -.034em -.034em var(--c), 0 .08em .12em #000a; }
#pote[data-transborda="1"] .aviso2 { top: 2.6rem; }
#pote.avisa .aviso2 { animation: p-aviso 3s cubic-bezier(.2, 1.4, .4, 1) both; }
@keyframes p-aviso { 0% { opacity: 0; transform: scale(.3); } 12%, 82% { opacity: 1; transform: none; } 100% { opacity: 0; transform: translateY(-1rem); } }
#pote .chuva { position: absolute; inset: 0; z-index: 5; overflow: hidden; }
#pote .chuva i { position: absolute; top: -4%; width: .42rem; height: .75rem; border-radius: .1rem; animation: p-chuva var(--dura) var(--espera) linear both; }
@keyframes p-chuva { 0% { transform: none; opacity: 1; } 80% { opacity: 1; } 100% { transform: translate(var(--vento), 34rem) rotate(var(--giro)); opacity: 0; } }
#pote .vigia { position: absolute; right: -1.5rem; bottom: 4.6rem; width: 11.9rem; height: 13.98rem; z-index: 4;
  filter: drop-shadow(0 0 .08rem #fffa) drop-shadow(0 .1rem .3rem #0007); }
#pote .vigia .corpinho, #pote .vigia .cabecinha { position: absolute; inset: 0; }
#pote .vigia img { position: absolute; left: 0; top: 0; width: 100%; height: 100%; }
#pote .vigia .cabecinha { transform-origin: 43% 66%; animation: m-balanca 5.4s ease-in-out infinite; }
#pote .vigia .corpinho { transform-origin: 43% 98%; animation: m-respira 3.6s ease-in-out infinite; }
#pote .vigia .rabo { transform-origin: 65% 93%; animation: m-rabo 3s ease-in-out infinite; }
#pote .vigia .cara { opacity: 0; transition: opacity .01s .14s; }
#pote .vigia .cara.on { opacity: 1; z-index: 1; transition: opacity .14s; }
#pote .vigia .pisca { z-index: 2; opacity: 0; }
#pote .vigia[data-cara=normal] .pisca { animation: m-pisca 5.2s linear infinite; }
#pote .vigia :is(.rosto, .chapeu) { z-index: 3; }
#pote .vigia:not([data-modo=v1]) > div { display: none; }
#pote .vigia canvas.vivo { position: absolute; left: 0; bottom: 0; width: 100%; height: 119.2%; }
#pote .vigia[data-modo=v1][data-cara=festa] { animation: m-pulo .78s cubic-bezier(.3, 0, .5, 1) infinite; transform-origin: 43% 99%; }
"""

JS = r"""
// ------------------------------------------------------------------------------ pote de presentes
function contorno(e) {                        // o lado esquerdo do vidro, do gargalo ao fundo, espelhado para a direita
  const p = e.concat(e.slice(0, -1).reverse().map(([x, y]) => [500 - x, y])), s = [];
  for (let i = 0; i + 1 < p.length; i++) {
    const [ax, ay] = p[i], [bx, by] = p[i + 1], dx = bx - ax, dy = by - ay;
    s.push({ax, ay, dx, dy, l2: dx * dx + dy * dy, topo: Math.min(ay, by), base: Math.max(ay, by)});
  }
  return s;
}
const PAREDE = contorno([[125, 140], [125, 188], [116, 210], [93, 230], [76, 252], [69, 282], [69, 516], [75, 550], [91, 576], [116, 589], [152, 594], [250, 595]]);
const LADO = [[125, 140], [118, 142], [108, 150], [106, 158], [109, 172], [112, 192], [94, 218], [73, 242], [63, 266], [60, 290], [60, 510], [66, 550],
  [81, 578], [108, 595], [144, 602], [250, 604]], CASCA = contorno(LADO);      // o vidro visto de fora, para quem transbordou
const CHAO = 608, MENOR = .8;                 // no modo transbordar o pote encolhe para sobrar chão dos lados
function noVidro(x, y) {
  if (y <= 141 || y >= 603) return false;
  let i = 1;
  while (LADO[i][1] < y) i++;
  const [ax, ay] = LADO[i - 1], [bx, by] = LADO[i];
  return Math.abs(x - 250) < 250 - ax - (bx - ax) * (y - ay) / (by - ay);
}
const GRAVIDADE = 1900, PASSOS = 6, DT = 1 / 60, FOLGA = .04, VOLTAS = 2;
const pote = {corpos: [], fila: [], parede: true, quieto: 0, rodando: false, festa: false, antes: 0, sobra: 0, proximo: 0, imagens: new Map(),
  transborda: false, area: 0, topo: 0, esq: 0, dir: 500, cabe: 0, saidas: 0};
function imagemDoPresente(url) {
  let i = pote.imagens.get(url);
  if (!i) {
    i = {pronta: false};
    if (/^https:/.test(url)) {
      const img = el("img");
      img.referrerPolicy = "no-referrer";
      img.onload = () => { i.pronta = true; i.img = img; acorda(); };
      img.onerror = () => { i.img = doce(url); i.pronta = true; acorda(); };
      img.src = url;
    } else { i.img = doce(url); i.pronta = true; }
    pote.imagens.set(url, i);
  }
  return i;
}
function doce(chave) {                        // presente sem imagem: um docinho colorido
  let h = 7;
  for (const c of chave) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  const cor = ["#FF5C93", "#FFC93D", "#7C8CFF", "#3FCB8D", "#FF8A4C", "#B77BFF"][h % 6], t = document.createElement("canvas"), g = t.getContext("2d");
  t.width = t.height = 96;
  const d = g.createRadialGradient(36, 30, 4, 48, 48, 46);
  d.addColorStop(0, "#fff"); d.addColorStop(.25, cor); d.addColorStop(1, mistura(cor, 0, .35));
  g.fillStyle = d;
  if (h % 3 === 1) { g.scale(2, 2); g.fill(new Path2D(FIGURA.coracao[1])); }
  else if (h % 3 === 2) { g.scale(2, 2); g.lineJoin = "round"; g.lineWidth = 4; g.strokeStyle = d; const e = new Path2D(PLACA.estrela); g.stroke(e); g.fill(e); }
  else { g.beginPath(); g.arc(48, 48, 42, 0, 7); g.fill(); }
  return t;
}
function corpo(x, y, r, url) {
  return {x, y, r, px: x, py: y, vx: 0, vy: 0, a: Math.random() * 6.3, w: 0, m: 1 / (r * r), fig: imagemDoPresente(url), some: 0};
}
function maisPerto(p, linha) {                // o ponto do contorno mais perto: [distância, dx, dy, lado]
  let perto = 1e9, mx = 0, my = 0, lado = 1;
  for (const s of linha) {
    const t = Math.max(0, Math.min(1, ((p.x - s.ax) * s.dx + (p.y - s.ay) * s.dy) / s.l2));
    const dx = p.x - s.ax - s.dx * t, dy = p.y - s.ay - s.dy * t, d2 = dx * dx + dy * dy;
    if (d2 < perto) { perto = d2; mx = dx; my = dy; lado = dx * s.dy - dy * s.dx; }
  }
  return [Math.sqrt(perto) || 1e-3, mx, my, lado];
}
function empurra(p, nx, ny, f, toques) {      // uma parede tira o presente de dentro dela
  const antes = f + (p.x - p.px) * nx + (p.y - p.py) * ny;
  if (antes > FOLGA) { const g = Math.min(antes - FOLGA, f); p.px += nx * g; p.py += ny * g; }
  p.x += nx * f; p.y += ny * f;
  toques.push(null, p, nx, ny, Math.min(f, 2) / p.m);
}
function porFora(p, toques) {                 // acima da borda ou já do lado de fora: vidro, chão e os cantos da peça
  if (!p.fora && p.y > 142 && Math.abs(p.x - 250) >= 125) { p.fora = true; p.saiu = ++pote.saidas; }
  else if (p.fora && p.y < 130) p.fora = false;                 // quicou de volta para cima da borda
  if (p.y < 260 || noVidro(p.x, p.y) || p.x + p.r > 60 && p.x - p.r < 440) {
    const [d, mx, my] = maisPerto(p, CASCA), vazou = p.fora && noVidro(p.x, p.y);
    if (d < p.r || vazou) empurra(p, (vazou ? -mx : mx) / d, (vazou ? -my : my) / d, vazou ? p.r + d : p.r - d, toques);
  }
  if (!p.fora && pote.area < 95000) {           // ainda tem lugar: ninguém quica para fora do pote
    const s = Math.sign(p.x - 250) || 1, sobra = Math.abs(p.x - 250) - Math.max(4, 124 - p.r);
    if (sobra > 0) empurra(p, -s, 0, sobra, toques);
  }
  if (p.y + p.r > CHAO) empurra(p, 0, -1, p.y + p.r - CHAO, toques);
  if (!p.fora) return;
  const e = Math.min(pote.esq, 54 - 2 * p.r), d = Math.max(pote.dir, 446 + 2 * p.r);           // um presente grande passa um pouco do canto, não entala
  if (p.x - p.r < e) empurra(p, 1, 0, e - p.x + p.r, toques);
  else if (p.x + p.r > d) empurra(p, -1, 0, p.x + p.r - d, toques);
}
function passo() {                            // um quadro (1/60 s) de física
  const c = pote.corpos, h = DT / PASSOS, n = c.length, pares = [];
  c.sort((p, q) => p.x - p.r - q.x + q.r);    // vizinhos: varre da esquerda para a direita
  for (let i = 0; i < n; i++) {
    const p = c[i], fim = p.x + p.r + 5;
    for (let j = i + 1; j < n && c[j].x - c[j].r < fim; j++) {
      const q = c[j], s = p.r + q.r + 5, dx = q.x - p.x, dy = q.y - p.y;
      if (dx * dx + dy * dy < s * s) pares.push(p, q);
    }
  }
  let rapido = 0;
  if (pote.transborda) pote.area = c.reduce((s, p) => p.dentro ? s + Math.PI * p.r * p.r : s, 0);
  const ordem = [];                            // apoia de baixo para cima
  for (let i = 0; i < pares.length; i += 2) ordem.push([Math.max(pares[i].y, pares[i + 1].y), pares[i], pares[i + 1]]);
  ordem.sort((a, b) => b[0] - a[0]);
  pares.length = 0;
  for (const o of ordem) pares.push(o[1], o[2]);
  for (let k = 0; k < PASSOS; k++) {
    for (const p of c) {
      p.vy += GRAVIDADE * h;
      p.px = p.x; p.py = p.y;
      p.x += p.vx * h; p.y += p.vy * h;
      p.toque = null;
    }
    const toques = [];
    for (let volta = 0; volta < VOLTAS; volta++) for (let i = 0; i < pares.length; i += 2) {
      const p = pares[i], q = pares[i + 1], dx = q.x - p.x, dy = q.y - p.y, s = p.r + q.r, d2 = dx * dx + dy * dy;
      if (d2 >= s * s || d2 < 1e-6) continue;
      const d = Math.sqrt(d2), nx = dx / d, ny = dy / d;
      // quem está embaixo cede menos: a pilha não se espreme com o próprio peso
      const pm = ny < -.2 ? p.m * .3 : p.m, qm = ny > .2 ? q.m * .3 : q.m, f = (s - d) / (pm + qm);
      // o aperto que já existia se desfaz sem virar velocidade (senão a pilha explode)
      const antes = s - d + (q.x - q.px - p.x + p.px) * nx + (q.y - q.py - p.y + p.py) * ny;
      if (antes > FOLGA) {
        const g = Math.min(antes - FOLGA, s - d) / (pm + qm);
        p.px -= nx * g * pm; p.py -= ny * g * pm; q.px += nx * g * qm; q.py += ny * g * qm;
      }
      p.x -= nx * f * pm; p.y -= ny * f * pm; q.x += nx * f * qm; q.y += ny * f * qm;
      if (!volta) toques.push(p, q, nx, ny, f);
    }
    if (pote.parede) for (const p of c) {
      if (p.y > 290 && p.y < 505 - p.r && p.x > 71 + p.r && p.x < 429 - p.r) continue;      // no meio do pote
      if (!p.dentro && !p.fora && p.y > 150 && Math.abs(p.x - 250) < 125) p.dentro = true;
      else if (pote.transborda && p.dentro && p.y < 138) p.dentro = false;                     // subiu até a borda: pode sair
      if (pote.transborda && !p.dentro) { porFora(p, toques); continue; }
      const [d, mx, my, lado] = maisPerto(p, PAREDE), vazou = p.dentro && lado < 0;            // quem entrou não sai pelo vidro
      if (d < p.r || vazou) empurra(p, (vazou ? -mx : mx) / d, (vazou ? -my : my) / d, vazou ? p.r + d : p.r - d, toques);
    }
    for (const p of c) {
      p.ax = p.vx; p.ay = p.vy;               // velocidade antes do choque, para o quique
      p.vx = (p.x - p.px) / h; p.vy = (p.y - p.py) / h;
    }
    for (let i = 0; i < toques.length; i += 5) {
      const p = toques[i], q = toques[i + 1], nx = toques[i + 2], ny = toques[i + 3], forca = toques[i + 4] / h;
      const pm = p ? p.m : 0, soma = pm + q.m, tx = -ny, ty = nx;
      // atrito: segura o deslizar e faz rolar
      const rel = (q.vx - (p ? p.vx : 0)) * tx + (q.vy - (p ? p.vy : 0)) * ty - q.w * q.r - (p ? p.w * p.r : 0);
      const lim = (pote.transborda && q.y < 150 && !q.fora ? .12 : .5) * forca, imp = Math.max(-lim, Math.min(lim, rel / (soma * 3)));
      q.vx -= tx * imp * q.m; q.vy -= ty * imp * q.m; q.w += 2 * imp * q.m / q.r;
      if (p) { p.vx += tx * imp * pm; p.vy += ty * imp * pm; p.w += 2 * imp * pm / p.r; }
      const bate = (q.ax - (p ? p.ax : 0)) * nx + (q.ay - (p ? p.ay : 0)) * ny;
      if (bate < -160) {                      // quique
        const agora = (q.vx - (p ? p.vx : 0)) * nx + (q.vy - (p ? p.vy : 0)) * ny, j = Math.max(0, -bate * .26 - agora) / soma;
        q.vx += nx * j * q.m; q.vy += ny * j * q.m;
        if (p) { p.vx -= nx * j * pm; p.vy -= ny * j * pm; }
      }
    }
  }
  for (const p of c) {
    let v = Math.hypot(p.vx, p.vy);
    if (v > 1500) { p.vx *= 1500 / v; p.vy *= 1500 / v; v = 1500; }
    const freio = v < 26 && pote.parede ? .8 : .998;
    p.vx *= freio; p.vy *= freio; p.w *= v < 26 ? .8 : .99;
    p.a += p.w * DT;
    if (p.some) p.some -= DT;
    rapido = Math.max(rapido, v);
  }
  pote.corpos = c.filter(p => p.y < 780 && !(p.some < 0));
  if (pote.transborda) limpaChao();
  return rapido;
}
function limpaChao() {                        // no chão cabe um tanto: os primeiros que caíram vão sumindo
  const caidos = pote.corpos.filter(p => p.fora && !p.some);
  let area = caidos.reduce((s, p) => s + Math.PI * p.r * p.r, 0);
  if (area <= pote.cabe) return;
  caidos.sort((p, q) => p.saiu - q.saiu);
  for (const p of caidos.slice(0, -1)) { if (area <= pote.cabe) break; p.some = .35; area -= Math.PI * p.r * p.r; }
}
function cai(url, r) {
  const larg = Math.max(10, 108 - r), p = corpo(250 + (Math.random() * 2 - 1) * larg, pote.topo - r - 6, r, url);
  p.vy = pote.transborda ? 80 : 260; p.vx = (Math.random() * 2 - 1) * 60; p.w = (Math.random() * 2 - 1) * 7;
  pote.corpos.push(p);
}
function pinta() {
  const t = pote.tela, g = pote.pincel, k = t.width / 700;
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, t.width, t.height);
  for (const p of pote.corpos) {
    if (!p.fig.pronta) continue;
    const i = p.fig.img, w = i.naturalWidth || i.width || 1, h = i.naturalHeight || i.height || 1, e = 2.36 * p.r / Math.max(w, h);
    g.setTransform(k, 0, 0, k, (p.x + 100) * k, (p.y + 160) * k);
    g.rotate(p.a);
    if (p.some) { g.globalAlpha = Math.max(0, p.some / .35); g.scale(.4 + .6 * g.globalAlpha, .4 + .6 * g.globalAlpha); }
    g.drawImage(i, -w * e / 2, -h * e / 2, w * e, h * e);
    g.globalAlpha = 1;
  }
}
function quadro(agora) {
  const passou = Math.min(.1, (agora - pote.antes) / 1000);
  pote.antes = agora;
  if (!pote.festa && pote.fila.length && agora >= pote.proximo) solta(agora);
  pote.sobra += passou;
  let v = 0, fez = false;
  while (pote.sobra >= DT) { v = passo(); pote.sobra -= DT; fez = true; }
  if (fez) pinta();
  if (fez) pote.quieto = v < 14 && !pote.fila.length && !pote.festa ? pote.quieto + 1 : 0;
  if (pote.quieto > 45) { pote.rodando = false; return; }          // tudo parado: não gasta processador
  requestAnimationFrame(quadro);
}
function acorda() {
  pote.quieto = 0;
  if (pote.rodando || !pote.tela) return;
  pote.rodando = true;
  pote.antes = performance.now();
  pote.sobra = 0;
  requestAnimationFrame(quadro);
}
function solta(agora) {                       // o próximo da fila cai (ou o pote comemora)
  const f = pote.fila[0];
  if (f.cheio) {
    pote.fila.shift();
    setTimeout(encheu, 900, f);
    if (!f.transborda) { pote.proximo = agora + 900; pote.festa = true; }        // transbordando, a chuva não para
    return;
  }
  cai(f.url, f.r);
  if (f.fora) for (const p of pote.corpos.filter(p => !p.some).sort((p, q) => p.ordem - q.ordem).slice(0, f.fora)) p.some = .35;
  pote.corpos[pote.corpos.length - 1].ordem = pote.ordem = (pote.ordem || 0) + 1;
  pote.fila.shift();
  pote.proximo = agora + Math.max(22, Math.min(130, 2600 / (pote.fila.length + 1)));
  olha("feliz", 1700);
}
function encheu(f) {
  const p = $("#pote");
  placar(f);
  avisa();
  olha("festa", 3600);
  pote.chuva.replaceChildren(...Array.from({length: 40}, (_, i) => {
    const c = el("i"), dura = 1.6 + Math.random() * 1.6;
    c.style.cssText = `left:${Math.random() * 98}%;background:${FESTA[i % 5]};--dura:${dura}s;--espera:${Math.random()}s;--vento:${Math.random() * 6 - 3}rem;--giro:${Math.random() * 1200 - 600}deg`;
    return c;
  }));
  if (f.transborda) { setTimeout(() => pote.chuva.replaceChildren(), 3700); return; }
  p.classList.remove("cheio");
  void p.offsetWidth;
  p.classList.add("cheio");
  setTimeout(() => {                          // os presentes saltam para fora
    pote.parede = false;
    for (const c of pote.corpos) { c.vy = -780 - Math.random() * 620; c.vx = (c.x - 250) * 1.7 + (Math.random() * 2 - 1) * 170; c.w = (Math.random() * 2 - 1) * 14; }
    acorda();
  }, 1350);
  setTimeout(() => {
    pote.corpos = [];
    pote.parede = true;
    pote.festa = false;
    p.classList.remove("cheio");
    pote.chuva.replaceChildren();
    acorda();
  }, 3700);
  acorda();
}
function avisa() {                            // "Pote cheio!" em cima do pote
  const p = $("#pote"), a = pote.aviso;
  a.style.fontSize = "";
  const cabe = pote.mesa.clientWidth * .97, larg = a.firstChild.offsetWidth;
  if (larg > cabe) a.style.fontSize = `${3.5 * cabe / larg}rem`;
  p.classList.remove("avisa");
  void p.offsetWidth;
  p.classList.add("avisa");
  clearTimeout(pote.fimAviso);
  pote.fimAviso = setTimeout(() => p.classList.remove("avisa"), 3050);
}
function placar(d) {
  if (!pote.conta) return;
  const partes = [`${n(d.coins)} ${d.coins === 1 ? "moeda" : "moedas"}`];
  if (d.filled) partes.push(`${n(d.filled)} ${d.filled === 1 ? "pote cheio" : "potes cheios"}`);
  pote.conta.textContent = partes.join(" · ");
}
function presentesNoPote(d) {                 // chegaram presentes
  if (vista !== "pote") return;
  criaPote();
  for (let i = 0; i < d.n; i++) pote.fila.push({url: d.img, r: d.r, fora: 0});
  if (d.drop && d.n) pote.fila[pote.fila.length - 1].fora = d.drop;
  if (d.full) {
    pote.fila.push({cheio: true, transborda: d.over, coins: d.coins, filled: d.filled});
    const cheios = pote.fila.map((f, i) => f.cheio ? i : -1).filter(i => i >= 0);
    if (cheios.length > 1) pote.fila.splice(0, cheios[cheios.length - 2] + 1);     // chuva enorme: pula os potes do meio
  } else if (!pote.fila.some(f => f.cheio)) placar(d);
  acorda();
}
function poteInteiro(d) {                     // a página abriu (ou o pote foi trocado): monta a pilha de uma vez
  if (vista !== "pote") return;
  criaPote();
  pote.fila = [];
  pote.corpos = [];
  pote.parede = true;
  let x = 92, y = 570, alto = 0;
  for (const [i, r] of d.items) {
    if (x + r > 408) { x = 92; y -= alto * 1.9; alto = 0; }
    const c = corpo(x + r, y - r, r, d.images[i]);
    c.ordem = pote.ordem = (pote.ordem || 0) + 1;
    pote.corpos.push(c);
    x += 2 * r + .5;
    alto = Math.max(alto, r);
  }
  for (const c of pote.corpos) if (c.y < 250) c.x = 250 + (c.x - 250) * .62;
  const pes = [[pote.esq, 58, 590], [442, pote.dir, 590]];        // os que já estavam no chão: metade de cada lado
  for (const [k, [i, r]] of (pote.transborda ? d.outside || [] : []).entries()) {
    const s = pes[k % 2], larg = Math.max(0, s[1] - s[0] - 2 * r), c = corpo(s[0] + r + Math.random() * larg, s[2] - r, r, d.images[i]);
    c.fora = true;
    c.saiu = ++pote.saidas;
    s[2] -= 2 * r * Math.min(1, 2 * r / Math.max(1, s[1] - s[0]));
    pote.corpos.push(c);
  }
  for (let i = 0; i < (pote.transborda ? 180 : 100) && pote.corpos.length; i++) passo();
  placar(d);
  pinta();
  acorda();
}
function medidasDoPote(transborda, gato) {     // onde ficam o alto e os lados da peça, nas medidas do pote
  const mudou = pote.transborda !== transborda, anda = transborda ? (gato ? -36 : 0) : 0, k = transborda ? MENOR : 1;
  pote.transborda = transborda;
  pote.topo = 602 - 602 / k;
  pote.esq = 250 + (-250 - anda) / k + 2;
  pote.dir = 250 + (250 - anda) / k - 2;
  pote.cabe = .6 * 170 * (60 - pote.esq + pote.dir - 440);
  $("#pote").dataset.transborda = transborda ? 1 : 0;
  pote.vidro.style.transform = transborda ? `translateX(${anda / 20}rem) scale(${k})` : "";
  if (mudou && !transborda) pote.corpos = pote.corpos.filter(p => p.dentro);
  acorda();
}
let vigia = null;
function criaPote() {
  if (pote.tela) return;
  const p = $("#pote"), mesa = el("div", "mesa"), vidro = el("div", "vidro"), balanca = el("div", "balanca");
  pote.tela = el("canvas");
  pote.pincel = pote.tela.getContext("2d");
  pote.fita = figura("pote-fita");
  balanca.append(figura("pote-tras"), pote.tela, figura("pote-frente"), pote.fita);
  vidro.append(el("div", "sombra"), balanca);
  pote.titulo = el("b");
  pote.conta = el("span");
  const placa2 = el("div", "placa2");
  placa2.append(pote.titulo, pote.conta);
  pote.chuva = el("div", "chuva");
  pote.aviso = el("div", "aviso2");
  pote.aviso.append(el("span"));
  mesa.append(vidro, placa2, pote.aviso);
  p.append(mesa, pote.chuva);
  pote.mesa = mesa;
  pote.vidro = vidro;
  const mede = () => {
    const l = Math.max(100, Math.round(mesa.clientWidth * 1.4 * (window.devicePixelRatio || 1)));
    if (pote.tela.width !== l) { pote.tela.width = l; pote.tela.height = Math.round(l * 860 / 700); pinta(); }
  };
  mede();
  new ResizeObserver(mede).observe(mesa);
}
function olha(cara, tempo) {                  // o gatinho ao lado reage
  if (!vigia) return;
  if (vigia.cara === "festa" && cara === "feliz") return;
  caraDoVigia(cara);
  clearTimeout(vigia.relogio);
  vigia.relogio = setTimeout(caraDoVigia, tempo, "normal");
}
function caraDoVigia(cara) {
  if (vigia.cara === cara) return;
  vigia.cara = vigia.caixa.dataset.cara = cara;
  for (const [nome, i] of Object.entries(vigia.caras)) i.classList.toggle("on", nome === cara);
  vigia.vivo.cara(cara);
}
function criaVigia() {
  const caixa = el("div", "vigia"), corpinho = el("div", "corpinho"), cabecinha = el("div", "cabecinha");
  vigia = {caixa, itens: {}, caras: {}};
  vigia.itens.costas = camada(corpinho, "");
  camada(corpinho, "rabo", "rabo");
  camada(corpinho, "", "corpo");
  vigia.itens.roupa = camada(corpinho, "");
  vigia.capa = camada(corpinho, "");
  vigia.itens.pescoco = camada(corpinho, "");
  for (const nome of ["normal", "feliz", "festa"]) vigia.caras[nome] = camada(cabecinha, "cara", "cara-" + nome);
  camada(cabecinha, "pisca", "olhos-fechados");
  vigia.itens.rosto = camada(cabecinha, "rosto");
  vigia.itens.cabeca = camada(cabecinha, "chapeu");
  vigia.orelhas = camada(cabecinha, "chapeu");
  caixa.append(corpinho, cabecinha);
  vigia.vivo = gatoVivo(tela => caixa.append(tela), (vivo, motivo) => trocouGato(caixa, vivo, motivo));
  pote.mesa.append(caixa);
  caraDoVigia("normal");
}
function estadoDoPote(j, m) {
  $("#pote").hidden = vista !== "pote";
  if (vista !== "pote") return;
  criaPote();
  pote.titulo.textContent = j.title;
  pote.conta.hidden = !j.total;
  pote.fita.style.filter = j.hue ? `hue-rotate(${j.hue}deg)` : "";
  $("#pote").dataset.gato = j.cat ? 1 : 0;
  pote.aviso.firstChild.textContent = j.notice;
  pote.aviso.style.fontFamily = `${JSON.stringify(j.notice_font)}, Fredoka, "Segoe UI", sans-serif`;
  pote.aviso.style.setProperty("--aviso", j.notice_color);
  const [vr, vg, vb] = [1, 3, 5].map(i => parseInt(j.notice_color.slice(i, i + 2), 16));      // cor escura ganha contorno claro
  pote.aviso.style.setProperty("--contorno", .3 * vr + .59 * vg + .11 * vb < 90 ? "#fff" : mistura(j.notice_color, 0, .84));
  medidasDoPote(j.mode === "transbordar", j.cat);
  if (j.cat && !vigia) criaVigia();
  if (vigia) {
    vigia.caixa.hidden = !j.cat;
    vesteTudo(vigia, m.look);
    vigia.vivo.veste(m.look);
    if (j.cat) poeVersao(vigia, vigia.caixa, m.version);
    else { vigia.vivo.fecha(); vigia.versao = ""; }
  }
}
"""
