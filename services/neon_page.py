"""O pedaço da página do overlay com o Painel Neon: um letreiro em que os nomes do top passam da direita para a esquerda.

`neon(d)` recebe o estado de agora. Cada faixa é uma esteira: uma "volta" traz a lista inteira, a seguinte entra atrás
dela, e o que ainda não apareceu na tela já é trocado pelos números novos, sem pulo. Tamanhos em rem: 1rem = 20 px da peça."""

# nome da fonte -> (nome no programa, arquivo, tamanho relativo, título em maiúsculas?)
FONTS = {"Tilt Neon": ("Tubo de neon", "tilt-neon", 1, True), "Pacifico": ("Cursiva", "pacifico", .88, False),
         "Sacramento": ("Cursiva fina", "sacramento", 1.24, False), "Orbitron": ("Futurista", "orbitron", .82, True),
         "Doto": ("Painel de LED", "doto", .94, True)}

CSS = "".join(f'@font-face {{ font-family: "{name}"; src: url(/arte/{file}.woff2) format("woff2"); font-weight: 100 900; }}\n'
              for name, (_label, file, _size, _caps) in FONTS.items()) + r"""
/* ------------------------------------------------------------------------------------ Painel Neon */
html[data-v^=neon] { font-size: min(100vw / var(--larg, 50), 100vh / var(--alt, 7.5)); }
#neon { position: absolute; inset: 0; display: flex; flex-direction: column; overflow: hidden; }
.faixa { position: relative; flex: none; width: calc(var(--larg) * 1rem); height: 7.5rem; line-height: 1; white-space: nowrap; font-weight: 400;
  --brilho: 0 0 .04em var(--luz), 0 0 .12em var(--c), 0 0 .26em var(--c), 0 0 .55em var(--c7), 0 0 1em var(--c4); }
.faixa .fundo { position: absolute; inset: 1.05rem 1.1rem 1rem; border-radius: 1.5rem; background: linear-gradient(#17111f, #0a0710); opacity: var(--fundo); }
.faixa .clarao { position: absolute; inset: 1.05rem 1.1rem 1rem; border-radius: 1.5rem; opacity: calc(.25 + var(--fundo) * .75);
  background: radial-gradient(70% 90% at 50% 0, var(--c2), transparent), radial-gradient(70% 70% at 50% 100%, var(--c1), transparent); }
.faixa.solta :is(.fundo, .clarao) { top: .2rem; }
.faixa .tubo { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; fill: none; stroke-linecap: round; }
.tubo .halo { stroke: var(--c); stroke-width: 12; opacity: .55; filter: blur(7px); } .tubo .vidro { stroke: var(--c); stroke-width: 6.5; } .tubo .miolo { stroke: var(--luz); stroke-width: 2.6; }
.tubo .ponta { stroke: #1d1727; stroke-width: 8; }
.faixa .letreiro { position: absolute; left: 3.5rem; top: .42rem; height: 1.6rem; display: flex; align-items: center; font-size: calc(1.36rem * var(--tam)); letter-spacing: .06em; color: var(--luz); text-shadow: var(--brilho); }
.faixa.maiuscula .letreiro { text-transform: uppercase; letter-spacing: .1em; }
.faixa .janela { position: absolute; inset: 0 1.65rem; overflow: hidden; -webkit-mask-image: linear-gradient(90deg, transparent, #000 5%, #000 95%, transparent); mask-image: linear-gradient(90deg, transparent, #000 5%, #000 95%, transparent); }
.volta { position: absolute; left: 0; top: 1.8rem; bottom: 1.3rem; display: flex; align-items: center; will-change: transform; padding-right: 3.6rem; }
.pessoa { display: flex; align-items: center; font-size: calc(2.55rem * var(--tam)); padding: .3em 0; margin-left: 1.15em; }
.pessoa .lugar { font-size: .56em; margin-right: .5em; color: var(--luz); text-shadow: var(--brilho); }
.pessoa .quem { color: var(--nome); text-shadow: 0 0 .04em var(--nome), 0 0 .12em var(--n), 0 0 .26em var(--n), 0 0 .55em var(--n7), 0 0 1em var(--n4); }
.pessoa .emoji { font-size: .82em; vertical-align: .06em; text-shadow: 0 0 .3em var(--n4); }
.pessoa .quanto { display: flex; align-items: center; font-size: .6em; margin-left: .75em; color: var(--luz); text-shadow: var(--brilho); font-variant-numeric: tabular-nums; }
.pessoa svg { flex: none; width: 1.12em; height: 1.12em; margin-right: .34em; overflow: visible; fill: none; stroke: var(--luz); stroke-width: 2.1; stroke-linecap: round; stroke-linejoin: round;
  filter: drop-shadow(0 0 .07em var(--c)) drop-shadow(0 0 .22em var(--c)); }
.pessoa .rei { width: .92em; height: .92em; margin: 0 .3em .12em 0; }
.faixa .luz { position: absolute; inset: 0; opacity: 0; }
.faixa.acesa .luz { opacity: 1; animation: n-acende .95s linear; }
@keyframes n-acende { 0%, 9% { opacity: 0; } 10%, 16% { opacity: .85; } 17%, 30% { opacity: .08; } 31%, 36% { opacity: 1; } 37%, 45% { opacity: .22; } 46%, 60% { opacity: .95; } 61%, 65% { opacity: .5; } 66%, 100% { opacity: 1; } }
.faixa .falha { animation: n-falha .5s linear; }
@keyframes n-falha { 0%, 100% { opacity: 1; } 12% { opacity: .35; } 20% { opacity: 1; } 42% { opacity: .5; } 52% { opacity: 1; } 64% { opacity: .75; } }
"""

JS = r"""
// ------------------------------------------------------------------ Painel Neon
const NEON = {titulos: {gifters: "Top gifters", likes: "Top curtidas"},
  ordem: {duas: [["gifters"], ["likes"]], reveza: [["gifters", "likes"]], gifters: [["gifters"]], likes: [["likes"]]},
  coroa: "M3 18.500 1.800 7.500l5.700 4L12 4l4.500 7.500 5.700-4L21 18.500Z", gifters: "M12 2.500a9.500 9.500 0 1 0 .01 0ZM12 7l1.500 3.200 3.500.4-2.600 2.400.7 3.500L12 14.800 8.900 16.500l.7-3.500L7 10.600l3.500-.4Z",
  likes: "M12 20.500C5 15.500 2.500 12 2.500 8.300 2.500 3 9.500 2 12 6.800 14.500 2 21.500 3 21.500 8.300 21.500 12 19 15.500 12 20.500Z"};
const letreiro = {d: null, molde: "", faixas: [], antes: 0, rem: 20, vez: 0};
const EMOJI = /((?:\p{Extended_Pictographic}|\p{Regional_Indicator}|[\u{1F3FB}-\u{1F3FF}]|\uFE0F|\u200D)+)/u;
function luzes(e, nome, cor) {                 // a cor e as versões transparentes dela, para o brilho em volta
  const c = [1, 3, 5].map(i => parseInt(cor.slice(i, i + 2), 16)).join();
  for (const [fim, alfa] of [["", 1], ["7", .7], ["4", .42], ["2", .3], ["1", .16]]) e.style.setProperty(`--${nome}${fim}`, `rgba(${c},${alfa})`);
}
function pinta2(f) {                           // as cores da faixa; nome branco brilha na cor do painel
  const d = letreiro.d, cor = d.colors[f.lista], c = [1, 3, 5].map(i => parseInt(d.names.slice(i, i + 2), 16)), branco = Math.min(...c) > 215;
  luzes(f.caixa, "c", cor);
  luzes(f.caixa, "n", branco ? cor : d.names);
  f.caixa.style.setProperty("--luz", mistura(cor, 255, .74));
  f.caixa.style.setProperty("--nome", branco ? d.names : mistura(d.names, 255, .5));
  f.caixa.style.setProperty("--fundo", d.back / 100);
}
function risco(d, classe) {
  const s = desenho("gift");
  s.firstChild.setAttribute("d", d);
  if (classe) s.setAttribute("class", classe);
  return s;
}
function pessoaDoNeon(p, i, lista) {
  const e = el("span", "pessoa");
  const quem = el("span", "quem");
  quem.append(...p.name.split(EMOJI).map((parte, k) => k % 2 ? el("span", "emoji", parte) : parte));
  e.append(i ? el("span", "lugar", i + 1 + "º") : risco(NEON.coroa, "rei"), quem);
  if (letreiro.d.values) { const q = el("span", "quanto"); q.append(risco(NEON[lista]), n(p.coins)); e.append(q); }
  return e;
}
function tubo(f) {                             // o tubo de vidro em volta, aberto onde fica o título
  const L = letreiro.d.width, A = 150, [x0, y0, x1, y1, r] = [22, 21, L - 22, A - 20, 30], t = f.titulo, k = letreiro.rem / 20;
  const a = t.offsetLeft / k - 15, b = (t.offsetLeft + t.offsetWidth) / k + 13;
  const d = `M${b} ${y0}H${x1 - r}A${r} ${r} 0 0 1 ${x1} ${y0 + r}V${y1 - r}A${r} ${r} 0 0 1 ${x1 - r} ${y1}H${x0 + r}A${r} ${r} 0 0 1 ${x0} ${y1 - r}V${y0 + r}A${r} ${r} 0 0 1 ${x0 + r} ${y0}H${a}`;
  f.svg.setAttribute("viewBox", `0 0 ${L} ${A}`);
  f.svg.querySelectorAll("path").forEach((p, i) => p.setAttribute("d", i < 3 ? d : `M${b - 1} ${y0}h4M${a + 1} ${y0}h-4`));
}
function acende(f, lista) {
  f.lista = lista;
  f.titulo.textContent = NEON.titulos[lista];
  pinta2(f);
  if (letreiro.d.frame) tubo(f);
  f.caixa.classList.remove("acesa");
  void f.caixa.offsetWidth;
  f.caixa.classList.add("acesa");
}
function criaFaixa(listas) {
  const caixa = el("div", "faixa"), luz = el("div", "luz"), NS = "http://www.w3.org/2000/svg", svg = document.createElementNS(NS, "svg");
  const f = {listas, caixa, svg, titulo: el("div", "letreiro"), janela: el("div", "janela"), voltas: [], lista: "", escura: 0};
  svg.setAttribute("class", "tubo");
  for (const c of ["halo", "vidro", "miolo", "ponta"]) { const p = document.createElementNS(NS, "path"); p.setAttribute("class", c); svg.append(p); }
  luz.append(el("div", "clarao"), ...(letreiro.d.frame ? [svg] : []), f.titulo, f.janela);
  caixa.append(el("div", "fundo"), luz);
  caixa.classList.toggle("maiuscula", letreiro.d.caps);
  caixa.classList.toggle("solta", !letreiro.d.frame);
  caixa.style.fontFamily = `"${letreiro.d.font.replace(/["\\]/g, "")}", Fredoka, "Segoe UI", "Noto Sans", sans-serif`;
  return f;
}
function novaVolta(f, x) {
  const e = el("div", "volta"), pessoas = letreiro.d[f.lista];
  e.append(...pessoas.map((p, i) => pessoaDoNeon(p, i, f.lista)));
  f.janela.append(e);
  const v = {e, x, l: Math.max(e.offsetWidth, f.janela.clientWidth)};
  e.style.transform = `translate3d(${x}px,0,0)`;
  f.voltas.push(v);
}
function atualizaVolta(f) {                    // quem ainda está fora da tela, à direita, já entra com os números de agora
  const v = f.voltas[f.voltas.length - 1], pessoas = letreiro.d[f.lista];
  if (!v || !pessoas.length) return;
  const filhos = [...v.e.children], de = filhos.findIndex(q => v.x + q.offsetLeft > f.janela.clientWidth);
  if (de < 0) return;
  filhos.slice(de).forEach(q => q.remove());
  v.e.append(...pessoas.slice(de).map((p, i) => pessoaDoNeon(p, de + i, f.lista)));
  v.l = Math.max(v.e.offsetWidth, f.janela.clientWidth);
}
function esteira(agora) {
  letreiro.quadro = requestAnimationFrame(esteira);
  const dt = Math.min(.1, Math.max(0, (agora - letreiro.antes) / 1000)), d = letreiro.d;
  letreiro.antes = agora;
  for (const f of letreiro.faixas) {
    if (f.caixa.hidden) continue;
    if (f.escura) { if (agora < f.escura) continue; f.escura = 0; acende(f, f.proxima); novaVolta(f, f.janela.clientWidth); }
    const passo = 5.8 * letreiro.rem * d.speed / 100 * dt, largura = f.janela.clientWidth;
    for (const v of f.voltas) { v.x -= passo; v.e.style.transform = `translate3d(${v.x.toFixed(2)}px,0,0)`; }
    while (f.voltas.length && f.voltas[0].x + f.voltas[0].l < 0) f.voltas.shift().e.remove();
    const cheias = f.listas.filter(l => d[l].length), ultima = f.voltas[f.voltas.length - 1];
    if (cheias.length > 1 || f.lista !== cheias[0]) {           // revezando: apaga, troca de lista e acende de novo
      if (!ultima) { f.proxima = cheias[(cheias.indexOf(f.lista) + 1) % cheias.length]; f.caixa.classList.remove("acesa"); f.escura = agora + 420; }
    } else if (!ultima || ultima.x + ultima.l <= largura) novaVolta(f, ultima ? ultima.x + ultima.l : largura);
    if (agora > (f.falha || (f.falha = agora + 9000))) {        // de vez em quando o título falha, como neon de verdade
      f.falha = agora + 9000 + Math.random() * 14000;
      f.titulo.classList.remove("falha"); void f.titulo.offsetWidth; f.titulo.classList.add("falha");
    }
  }
}
function montaNeon() {
  const d = letreiro.d, palco = $("#neon"), antes = letreiro.faixas.map(f => f.voltas.length ? [f.lista, f.voltas[0].x / letreiro.rem] : null);
  letreiro.rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 20;
  letreiro.faixas = (NEON.ordem[d.show] || NEON.ordem.duas).map(criaFaixa);
  palco.style.setProperty("--tam", d.size);
  palco.replaceChildren(...letreiro.faixas.map(f => f.caixa));
  letreiro.faixas.forEach((f, i) => { f.caixa.hidden = true; f.volta0 = antes[i]; });
  mostraNeon();
}
function mostraNeon() {                        // liga a faixa quando aparece o primeiro nome; apaga quando não tem ninguém
  for (const f of letreiro.faixas) {
    const cheias = f.listas.filter(l => letreiro.d[l].length);
    if (!cheias.length) { f.caixa.hidden = true; f.voltas.forEach(v => v.e.remove()); f.voltas = []; continue; }
    if (f.caixa.hidden) {
      f.caixa.hidden = false;
      const [lista, x] = f.volta0 && cheias.includes(f.volta0[0]) ? f.volta0 : [cheias[0], null];
      f.volta0 = null;
      acende(f, lista);
      novaVolta(f, x === null ? f.janela.clientWidth * .3 : x * letreiro.rem);
    } else if (!f.escura) { pinta2(f); atualizaVolta(f); }
  }
}
function neon(d) {
  $("#neon").hidden = !vista.startsWith("neon");
  if ($("#neon").hidden || !d) return;
  const so = {"neon-gifters": "gifters", "neon-curtidas": "likes"}[vista];       // o link de uma lista só
  if (so) d = {...d, show: so, height: 150};
  letreiro.d = d;
  document.documentElement.style.setProperty("--larg", d.width / 20);
  document.documentElement.style.setProperty("--alt", d.height / 20);
  const molde = JSON.stringify([d.show, d.width, d.height, d.font, d.caps, d.frame, d.values, d.size]);
  if (molde === letreiro.molde) { mostraNeon(); return; }
  letreiro.molde = molde;
  const minha = ++letreiro.vez, pronto = () => { if (minha === letreiro.vez) { montaNeon(); if (!letreiro.quadro) letreiro.quadro = requestAnimationFrame(esteira); } };
  document.fonts.load(`40px "${d.font.replace(/["\\]/g, "")}"`, "Top 1º").then(pronto, pronto);      // a largura dos nomes depende da fonte
}
addEventListener("resize", () => { if (letreiro.faixas.length) montaNeon(); });
"""
