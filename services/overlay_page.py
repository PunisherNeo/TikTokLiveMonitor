"""A página que o OBS / TikTok LIVE Studio mostra. Um arquivo só, sem nada baixado de fora
(menos a imagem do presente, que vem do TikTok). O fundo é transparente."""

PAGE = r"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>Overlay TikTok LIVE Monitor</title>
<style>
:root { --cor: #22D3EE; --ouro: #F6C453; --prata: #C9D3E3; --bronze: #D08A4E; }
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: 100%; height: 100%; overflow: hidden; background: transparent; }
body { font-family: "Segoe UI", "Noto Sans", sans-serif; color: #fff; }
html[data-v=alerta], html[data-v=meta] { font-size: 2.5vw; }     /* feitas para 800 px de largura */
html[data-v=top] { font-size: 4vw; }                              /* 500 px */
html[data-v=tudo] { font-size: min(2vw, 2vh); }
.caixa { background: rgba(8, 13, 26, .84); border: .1rem solid rgba(255, 255, 255, .14); border-radius: 1rem; }
[hidden] { display: none !important; }
.nome { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

#alerta { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; }
.aviso { display: flex; align-items: center; gap: 1.2rem; max-width: 94%; padding: 1rem 1.8rem 1rem 1.2rem;
  border-color: var(--cor); opacity: 0; transform: translateY(2.5rem) scale(.9);
  transition: opacity .3s, transform .45s cubic-bezier(.2, 1.5, .4, 1); }
.aviso.on { opacity: 1; transform: none; }
.aviso .img { flex: none; width: 7rem; height: 7rem; display: grid; place-items: center; }
.aviso img { width: 100%; height: 100%; object-fit: contain; animation: flutua 1.8s ease-in-out infinite; }
.aviso svg { width: 5rem; height: 5rem; fill: none; stroke: var(--cor); stroke-width: 1.6;
  stroke-linecap: round; stroke-linejoin: round; }
.aviso .txt { min-width: 0; }
.aviso .nome { font-size: 2rem; font-weight: 700; line-height: 1.25; }
.aviso .acao { font-size: 1.45rem; line-height: 1.35; }
.aviso .acao b { color: var(--cor); }
.aviso .moedas { font-size: 1.15rem; color: var(--ouro); font-weight: 600; margin-top: .15rem; }
.aviso .vezes { flex: none; font-size: 3.2rem; font-weight: 800; color: var(--cor); margin-left: .4rem;
  font-variant-numeric: tabular-nums; }
.bate { animation: bate .3s; }
@keyframes bate { 40% { transform: scale(1.35); } }
@keyframes flutua { 50% { transform: translateY(-.45rem); } }

#top { position: absolute; inset: 0; padding: .4rem; }
#top .caixa { padding: 1rem 1.2rem 1.1rem; }
#top h2 { font-size: 1.15rem; font-weight: 700; color: var(--cor); margin-bottom: .5rem; }
#top li { display: flex; align-items: center; gap: .7rem; list-style: none; padding: .32rem 0; font-size: 1.25rem; }
#top .pos { flex: none; width: 1.9rem; height: 1.9rem; border-radius: 50%; display: grid; place-items: center;
  font-size: 1.05rem; font-weight: 800; color: #0a1020; background: #6b7a94; }
#top li:nth-child(1) .pos { background: var(--ouro); } #top li:nth-child(2) .pos { background: var(--prata); }
#top li:nth-child(3) .pos { background: var(--bronze); }
#top .nome { flex: 1; font-weight: 600; }
#top .valor { flex: none; color: var(--ouro); font-weight: 700; font-variant-numeric: tabular-nums; }

#meta { position: absolute; inset: 0; padding: .4rem; }
#meta .caixa { padding: .9rem 1.2rem 1.1rem; }
#meta .linha { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; margin-bottom: .55rem; }
#meta .nome { font-size: 1.4rem; font-weight: 700; }
#meta .valor { flex: none; font-size: 1.3rem; font-weight: 700; font-variant-numeric: tabular-nums; }
#meta .trilho { height: 1.5rem; border-radius: .75rem; background: rgba(255, 255, 255, .16); overflow: hidden; }
#meta .barra { height: 100%; width: 0; border-radius: .75rem; background: var(--cor); transition: width .8s ease-out; }
#meta.batida .caixa { border-color: var(--ouro); } #meta.batida .barra { background: var(--ouro); }
#meta.batida .valor { color: var(--ouro); }

/* Só na prévia dentro do programa: um fundo para enxergar as peças. */
html[data-f=live] { --luz: radial-gradient(circle at 15% 20%, #ff5fa255, transparent 45%),
  radial-gradient(circle at 88% 30%, #3fd0ff44, transparent 45%), linear-gradient(#3a2a5c, #1a1430); }
html[data-f=live] body { background: var(--luz); }
html[data-f=live][data-v=tudo] body { background: radial-gradient(circle at 50% 82vmin, #e9b59a 14vmin, transparent 14.500vmin),
  radial-gradient(40vmin 78vmin at 50% 100%, #54407a 99%, transparent), var(--luz); }
html[data-f=escuro] body { background: #14171f; }
html[data-f=claro] body { background: #e8ebf1; }

html[data-v=tudo] #meta { inset: 1.5rem 1.5rem auto; padding: 0; }
html[data-v=tudo] #top { inset: 8.5rem auto auto 1.5rem; width: 21rem; padding: 0; }
html[data-v=tudo] #alerta { inset: auto 0 22% 0; height: 12rem; }
</style></head><body>
<div id="meta" hidden><div class="caixa"><div class="linha"><span class="nome"></span><span class="valor"></span></div>
<div class="trilho"><div class="barra"></div></div></div></div>
<div id="top" hidden><div class="caixa"><h2></h2><ol></ol></div></div>
<div id="alerta" hidden></div>
<script>
"use strict";
const vista = location.pathname.slice(1) || "tudo", $ = s => document.querySelector(s);
document.documentElement.dataset.v = vista;
const tem = nome => vista === "tudo" || vista === nome;
const n = v => Number(v).toLocaleString("pt-BR");
let segundos = 5;
$("#alerta").hidden = !tem("alerta");

function el(tag, classe, texto) {           // nomes e textos entram sempre como texto, nunca como HTML
  const e = document.createElement(tag);
  if (classe) e.className = classe;
  if (texto !== undefined) e.textContent = texto;
  return e;
}
function estado(s) {
  document.documentElement.style.setProperty("--cor", s.color);
  segundos = s.seconds;
  document.documentElement.dataset.f = s.fundo || "";
  $("#top").hidden = !tem("top") || !s.top.length;
  $("#top h2").textContent = s.top_title;
  $("#top ol").replaceChildren(...s.top.map((p, i) => {
    const li = el("li");
    li.append(el("span", "pos", i + 1), el("span", "nome", p.name), el("span", "valor", n(p.coins)));
    return li;
  }));
  const g = s.goal, pronto = g.value >= g.target;
  $("#meta").hidden = !tem("meta");
  $("#meta").classList.toggle("batida", pronto);
  $("#meta .nome").textContent = g.title + (g.laps ? ` (${g.laps}ª batida)` : "");
  $("#meta .valor").textContent = pronto ? `Meta batida! ${n(g.value)}` : `${n(g.value)} / ${n(g.target)}`;
  $("#meta .barra").style.width = Math.min(100, 100 * g.value / g.target) + "%";
}

const DESENHO = {
  gift: "M3 9h18v4H3zM5 13v8h14v-8M12 9v12M12 9C9 9 6.500 8 6.500 5.800 6.500 3 10.500 2.500 12 9M12 9c3 0 5.500-1 5.500-3.200C17.500 3 13.500 2.500 12 9",
  follow: "M10 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M2.500 21c0-4 3-7 7.500-7s7.500 3 7.500 7M19 7v6M16 10h6",
  share: "M18 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6M6 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6M18 22a3 3 0 1 0 0-6 3 3 0 0 0 0 6M8.600 13.500l6.800 4M15.400 6.500l-6.800 4"};
function desenho(tipo) {
  const NS = "http://www.w3.org/2000/svg", svg = document.createElementNS(NS, "svg"),
    p = document.createElementNS(NS, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  p.setAttribute("d", DESENHO[tipo] || DESENHO.gift);
  svg.append(p);
  return svg;
}
const fila = [];
let atual = null, caixa = null, relogio = 0;
const mesmo = (a, b) => a && a.combo && b.combo && a.user === b.user && a.gift === b.gift && b.count > a.count;                     // o combo cresceu: atualiza em vez de repetir
function alerta(a) {
  if (!tem("alerta")) return;
  if (mesmo(atual, a)) { Object.assign(atual, a); numeros(true); agenda(); return; }
  const espera = fila.find(x => mesmo(x, a));
  if (espera) { Object.assign(espera, a); return; }
  if (fila.length >= 12) {                   // chuva de presentes: sai o de menor valor
    const menor = fila.reduce((m, x, i) => (x.coins || 0) < (fila[m].coins || 0) ? i : m, 0);
    if ((fila[menor].coins || 0) > (a.coins || 0)) return;
    fila.splice(menor, 1);
  }
  fila.push(a);
  if (!atual) proximo();
}
function numeros(pulo) {
  const v = caixa.querySelector(".vezes"), m = caixa.querySelector(".moedas");
  v.hidden = !(atual.count > 1);
  v.textContent = "×" + n(atual.count || 1);
  m.hidden = !atual.coins;
  m.textContent = n(atual.coins || 0) + (atual.coins === 1 ? " moeda" : " moedas");
  if (pulo) { v.classList.remove("bate"); void v.offsetWidth; v.classList.add("bate"); }
}
function proximo() {
  atual = fila.shift() || null;
  if (!atual) return;
  caixa = el("div", "aviso caixa");
  const img = el("div", "img"), txt = el("div", "txt"), acao = el("div", "acao");
  if (atual.image) {
    const foto = el("img");
    foto.onerror = () => foto.replaceWith(desenho("gift"));
    foto.src = atual.image;
    img.append(foto);
  } else img.append(desenho(atual.kind));
  if (atual.kind === "gift") acao.append("enviou ", el("b", "", atual.gift));
  else acao.textContent = atual.text;
  txt.append(el("div", "nome", atual.user), acao, el("div", "moedas"));
  caixa.append(img, txt, el("div", "vezes"));
  $("#alerta").replaceChildren(caixa);
  numeros(false);
  void caixa.offsetWidth;
  caixa.classList.add("on");
  agenda();
}
function agenda() {
  clearTimeout(relogio);
  relogio = setTimeout(() => {
    caixa.classList.remove("on");
    relogio = setTimeout(() => { caixa.remove(); proximo(); }, 350);
  }, 1000 * (fila.length > 3 ? Math.min(segundos, 2.5) : segundos));
}

const canal = new EventSource("/eventos");    // se o programa fechar, reconecta sozinho quando ele voltar
canal.addEventListener("estado", e => estado(JSON.parse(e.data)));
canal.addEventListener("alerta", e => alerta(JSON.parse(e.data)));
</script></body></html>
"""
