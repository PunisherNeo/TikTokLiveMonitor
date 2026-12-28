"""A página que o OBS / TikTok LIVE Studio mostra. Um arquivo só, sem nada baixado de fora
(menos a imagem do presente e as fotos de perfil, que vêm do TikTok). O fundo é transparente."""

from services import battle_page, jar_page, mascot_page, neon_page

PAGE = r"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>Overlay TikTok LIVE Monitor</title>
<style>
:root { --cor: #22D3EE; --ouro: #F6C453; --prata: #C9D3E3; --bronze: #D08A4E; }
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: 100%; height: 100%; overflow: hidden; background: transparent; }
body { font-family: "Segoe UI", "Noto Sans", sans-serif; color: #fff; }
html[data-v=alerta], html[data-v=meta] { font-size: 2.5vw; }     /* feitas para 800 px de largura */
html:is([data-v=top], [data-v=curtidas]) { font-size: 4vw; }                              /* 500 px */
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

:is(#top, #curtidas) { position: absolute; inset: 0; padding: .4rem; }
:is(#top, #curtidas) .caixa { padding: 1rem 1.2rem 1.1rem; }
:is(#top, #curtidas) h2 { font-size: 1.15rem; font-weight: 700; color: var(--cor); margin-bottom: .5rem; }
:is(#top, #curtidas) li { display: flex; align-items: center; gap: .7rem; list-style: none; padding: .32rem 0; font-size: 1.25rem; }
:is(#top, #curtidas) .pos { flex: none; width: 1.9rem; height: 1.9rem; border-radius: 50%; display: grid; place-items: center;
  font-size: 1.05rem; font-weight: 800; color: #0a1020; background: #6b7a94; }
:is(#top, #curtidas) li:nth-child(1) .pos { background: var(--ouro); } :is(#top, #curtidas) li:nth-child(2) .pos { background: var(--prata); }
:is(#top, #curtidas) li:nth-child(3) .pos { background: var(--bronze); }
:is(#top, #curtidas) .nome { flex: 1; font-weight: 600; }
/* foto de perfil; enquanto não carrega (ou se não houver), a inicial do nome */
:is(#top, #curtidas) .foto { flex: none; position: relative; width: 2.3rem; height: 2.3rem; margin: -.2rem 0; border-radius: 50%; overflow: hidden;
  display: grid; place-items: center; font-size: 1.1rem; font-weight: 700; color: #fff; background: #44506b;
  border: .13rem solid #6b7a94; }
:is(#top, #curtidas) .foto img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
:is(#top, #curtidas) li:nth-child(1) .foto { border-color: var(--ouro); } :is(#top, #curtidas) li:nth-child(2) .foto { border-color: var(--prata); }
:is(#top, #curtidas) li:nth-child(3) .foto { border-color: var(--bronze); }
:is(#top, #curtidas) .valor { flex: none; color: var(--ouro); font-weight: 700; font-variant-numeric: tabular-nums; }

#meta { position: absolute; inset: 0; padding: .4rem; }
#meta .caixa { padding: .9rem 1.2rem 1.1rem; }
#meta .linha { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; margin-bottom: .55rem; }
#meta .nome { font-size: 1.4rem; font-weight: 700; }
#meta .valor { flex: none; font-size: 1.3rem; font-weight: 700; font-variant-numeric: tabular-nums; }
#meta .trilho { height: 1.5rem; border-radius: .75rem; background: rgba(255, 255, 255, .16); overflow: hidden; }
#meta .barra { height: 100%; width: 0; border-radius: .75rem; background: var(--cor); transition: width .8s ease-out; }
#meta.batida .caixa { border-color: var(--ouro); } #meta.batida .barra { background: var(--ouro); }
#meta.batida .valor { color: var(--ouro); }

/* ---------------------------------------------------------------- layout "Gatinhos neon" */
@font-face { font-family: Fredoka; src: url(/arte/fredoka.woff2) format("woff2"); font-weight: 600; }
.enfeite { display: none; }
html[data-t=gatinhos] { --verde: #4DFF7C; --rosa: #FF8FD2; --ouro: #FFCB57; --prata: #DCE3F2; --bronze: #E59A5C; }
html[data-t=gatinhos] .t-gatinhos, html[data-t=fofo] .t-fofo { display: block; }
html[data-t=gatinhos] body { font-family: Fredoka, "Segoe UI", "Noto Sans", sans-serif; font-weight: 600; }
html[data-t=gatinhos] :is(.nome, .acao, .moedas, .vezes, .valor, h2, .pos) { font-weight: 600 !important; }
/* tubo de neon: miolo quase branco, brilho da cor por fora e por dentro */
html[data-t=gatinhos] .caixa { position: relative; border: .16rem solid var(--miolo); border-radius: 1.5rem;
  background: radial-gradient(120% 160% at 85% 0, #3b1463e6, transparent 60%), linear-gradient(#1b0a30f0, #0c0517f5);
  box-shadow: 0 0 .25rem var(--cor), 0 0 1rem var(--cor), inset 0 0 .25rem var(--cor), inset 0 0 1.1rem var(--sombra); }
.bicho { position: absolute; transform-origin: 50% 100%; filter: drop-shadow(0 0 .09rem var(--miolo)) drop-shadow(0 0 .45rem var(--cor)); }
.bicho img { display: block; width: auto; height: 100%; animation: none; }
.neon { fill: none; stroke: #eafff0; stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round;
  filter: drop-shadow(0 0 .1rem var(--verde)) drop-shadow(0 0 .4rem var(--verde)); overflow: visible; }
.neon.cor { stroke: var(--miolo); filter: drop-shadow(0 0 .1rem var(--cor)) drop-shadow(0 0 .4rem var(--cor)); }

html[data-t=gatinhos][data-v=alerta] { font-size: min(2.5vw, 6.667vh); }
html[data-t=gatinhos] #alerta { align-items: flex-end; padding-bottom: 1.4rem; }
html[data-t=gatinhos] .aviso { min-width: 27rem; max-width: 35rem; min-height: 8.4rem; margin-left: 3rem;
  padding: 1rem 1.6rem 1rem 7.2rem; gap: .9rem; transform: none; transition: opacity .3s; }
html[data-t=gatinhos] .aviso.on { animation: acende .7s; }
html[data-t=gatinhos] .aviso .bicho { left: -2.9rem; bottom: -.5rem; height: 12.6rem;
  animation: pula .6s .15s cubic-bezier(.2, 1.6, .4, 1) backwards, balanca 2.6s .8s ease-in-out infinite; }
html[data-t=gatinhos] .aviso .txt { flex: 1; }
html[data-t=gatinhos] .aviso .nome { font-size: 2.15rem; }
html[data-t=gatinhos] .aviso .acao { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
html[data-t=gatinhos] .aviso .vezes.longo { font-size: 2.3rem; }
html[data-t=gatinhos] .aviso .acao b { color: var(--rosa); }
html[data-t=gatinhos] .aviso .img { order: 1; width: 5rem; height: 5rem; }
html[data-t=gatinhos] .aviso .img svg { width: 4.2rem; height: 4.2rem; stroke: var(--rosa); }
html[data-t=gatinhos] .aviso:not(.gift) .img { display: none; }
html[data-t=gatinhos] .aviso .vezes { order: 2; margin: 0; color: #eafff0;
  text-shadow: 0 0 .2rem var(--verde), 0 0 .8rem var(--verde); }
html[data-t=gatinhos] .aviso .letreiro { stroke: #eafff0; stroke-width: 2.4; position: absolute; right: 1.8rem; top: -4.1rem; width: 3.5rem; height: 3.5rem;
  animation: pisca 4s infinite; }
html[data-t=gatinhos] .aviso .letreiro.cor { stroke: var(--miolo); }
@keyframes acende { 0%, 12%, 30% { opacity: .15; } 8%, 22% { opacity: 1; } 45% { opacity: .5; } 60%, 100% { opacity: 1; } }
@keyframes pula { from { transform: translateY(35%) scale(.2); opacity: 0; } }
@keyframes balanca { 25% { transform: rotate(-2.5deg); } 75% { transform: rotate(2.5deg); } }
@keyframes pisca { 0%, 88%, 92%, 96%, 100% { opacity: 1; } 90%, 94% { opacity: .35; } }

html[data-t=gatinhos]:is([data-v=top], [data-v=curtidas]) { font-size: min(4vw, 100vh / var(--altura)); }
html[data-t=gatinhos] :is(#top, #curtidas) { padding: 1rem; }
html[data-t=gatinhos]:is([data-v=top], [data-v=curtidas]) :is(#top, #curtidas) { padding-top: 7.2rem; }
html[data-t=gatinhos] :is(#top, #curtidas) .caixa { padding: .9rem 1.3rem 1rem; }
html[data-t=gatinhos] :is(#top, #curtidas) h2 { display: flex; align-items: center; gap: .6rem; font-size: 1.35rem; color: #fff;
  text-shadow: 0 0 .2rem var(--cor), 0 0 .8rem var(--cor); margin-bottom: .35rem; }
:is(#top, #curtidas) .placa { width: 2.3rem; height: 2.3rem; margin: .1rem; }
html[data-t=gatinhos] :is(#top, #curtidas) li { font-size: 1.35rem; padding: .14rem 0; }
html[data-t=gatinhos] :is(#top, #curtidas) .foto { background: #4a2a78; }
html[data-t=gatinhos] :is(#top, #curtidas) .pos { width: 2.3rem; height: 2.3rem; border-radius: 0; background: none !important;
  position: relative; padding-top: .72rem; font-size: 1rem; color: #1b0a30; }
:is(#top, #curtidas) .pata { position: absolute; inset: 0; z-index: -1; fill: #8f7bb0; }
:is(#top, #curtidas) .pos { z-index: 0; }
:is(#top, #curtidas) li:nth-child(1) .pata { fill: var(--ouro); } :is(#top, #curtidas) li:nth-child(2) .pata { fill: var(--prata); }
:is(#top, #curtidas) li:nth-child(3) .pata { fill: var(--bronze); }
/* a gatinha espia por trás do painel: a janela corta o que passa da borda */
:is(#top, #curtidas) .espia { position: absolute; right: 1.6rem; top: 0; width: 9rem; height: 7.25rem; overflow: hidden; }
:is(#top, #curtidas) .espia .bicho { left: .7rem; top: .6rem; height: 10.755rem; animation: espia 7s ease-in-out infinite; }
@keyframes espia { 0%, 70%, 100% { transform: none; } 78%, 84% { transform: translateY(3.1rem); } 92% { transform: translateY(-.2rem); } }
html[data-t=gatinhos][data-v=tudo] :is(#top, #curtidas) .espia { display: none; }

html[data-t=gatinhos][data-v=meta] { font-size: min(2.5vw, 10vh); }
html[data-t=gatinhos] #meta { padding: 0 1rem; display: flex; align-items: flex-end; padding-bottom: 1.1rem; }
html[data-t=gatinhos] #meta .caixa { flex: 1; padding: .8rem 1.6rem 1.3rem 7.7rem; }
html[data-t=gatinhos] #meta .bicho.gata { left: .2rem; bottom: -.4rem; height: 9rem; animation: balanca 3.4s ease-in-out infinite; }
html[data-t=gatinhos] #meta .linha { padding-right: 1rem; margin-bottom: 1.05rem; }
html[data-t=gatinhos] #meta .valor { color: var(--ouro); }
html[data-t=gatinhos] #meta .trilho { position: relative; height: 1.1rem; overflow: visible; margin-right: 1rem;
  background: #ffffff1f; box-shadow: inset 0 0 .4rem #000a; }
/* a barra é o fio de lã que o novelo vai soltando */
html[data-t=gatinhos] #meta .barra { min-width: 1.6rem; position: relative;
  background: repeating-linear-gradient(115deg, #0000 0 .28rem, #0005 .34rem .42rem, #fff3 .5rem .56rem), var(--cor); }
#meta .novelo { position: absolute; right: -1.7rem; top: -1.2rem; width: 3.5rem; height: 3.5rem; transition: transform .8s ease-out;
  filter: drop-shadow(0 .15rem .2rem #000a); }
html[data-t=gatinhos] #meta.batida .caixa { border-color: #eafff0;
  box-shadow: 0 0 .25rem var(--verde), 0 0 1rem var(--verde), inset 0 0 1rem #4dff7c55; }
html[data-t=gatinhos] #meta.batida .barra { background-color: var(--verde); }
html[data-t=gatinhos] #meta.batida .valor { color: #eafff0; text-shadow: 0 0 .7rem var(--verde); }
html[data-t=gatinhos][data-v=tudo] #meta { inset: 1rem .6rem auto; height: 10.6rem; }
html[data-t=gatinhos][data-v=tudo] :is(#top, #curtidas) { inset: 12rem auto auto .6rem; width: 24rem; }
html[data-t=gatinhos][data-v=tudo] #alerta { height: 15rem; }

/* "Gatinho fofo neon": o mesmo painel, com o gatinho parado, só piscando (a cauda dele fica à direita) */
html[data-g=fofo] .bicho { animation: none !important; }
html[data-g=fofo] .aviso .bicho { left: -2.8rem; bottom: -.6rem; height: 12.9rem; }
html[data-g=fofo] .aviso { padding-left: 8.2rem; }
html[data-g=fofo] :is(#top, #curtidas) .espia { width: 9.4rem; }
html[data-g=fofo] :is(#top, #curtidas) .espia .bicho { left: .8rem; top: .5rem; height: 11.6rem; }
html[data-g=fofo] #meta .bicho.gata { left: .1rem; height: 9.2rem; }
html[data-g=fofo] #meta .caixa { padding-left: 8.4rem; }

/* ----------------------------------------------------------------- layout "Gatinho fofo" */
@font-face { font-family: Grandstander; src: url(/arte/grandstander.woff2) format("woff2"); font-weight: 700; }
html[data-t=fofo] { --tinta: #2A211E; --folha: #58702B; }
html[data-t=fofo] body { font-family: Grandstander, "Segoe UI", "Noto Sans", sans-serif; font-weight: 700; color: var(--tinta); }
html[data-t=fofo] :is(.nome, .acao, .moedas, .vezes, .valor, h2, .pos) { font-weight: 700 !important; }
/* folha de papel com contorno de nanquim, um pouco torto como feito à mão */
html[data-t=fofo] .caixa { position: relative; border: .15rem solid var(--tinta);
  border-radius: 1.7rem 1.2rem 1.9rem 1.3rem / 1.3rem 1.8rem 1.2rem 1.7rem;
  background: #f5ece2 url(/arte/fofo-papel.webp) 0 0 / 20rem; box-shadow: 0 .3rem 0 #0003, 0 .5rem 1.2rem #0004; }
/* o gatinho fica parado: só pisca */
.gato { position: absolute; }
.gato img { display: block; height: 100%; animation: none; }
.gato .olhos, .bicho .olhos { position: absolute; left: 0; top: 0; animation: piscada 5.2s linear infinite; }
@keyframes piscada {
  0%, 60%, 64.500%, 92%, 96.500%, 100% { clip-path: inset(0 0 73% 0); }
  61.500%, 63% { clip-path: inset(0 0 52% 0); } 93.500%, 95% { clip-path: inset(0 0 52% 0); } }

html[data-t=fofo][data-v=alerta] { font-size: min(2.5vw, 6.667vh); }
html[data-t=fofo] #alerta { align-items: flex-end; padding-bottom: 1.6rem; }
html[data-t=fofo] .aviso { min-width: 21rem; max-width: 28.5rem; min-height: 8.2rem; margin: 0 9.7rem 1.2rem 0;
  padding: 1rem 1.6rem .9rem 1.7rem; gap: 1rem; transform: none; transition: opacity .35s; }
html[data-t=fofo] .aviso::before, html[data-t=fofo] .aviso::after { content: ""; position: absolute; left: 100%; bottom: 2.6rem;
  border: solid transparent; border-width: .75rem 0 .75rem 1.4rem; border-left-color: var(--tinta); }
html[data-t=fofo] .aviso::after { left: calc(100% - .25rem); border-left-color: #f5ece2; }
html[data-t=fofo] .aviso .gato { right: -10.4rem; bottom: -2.1rem; height: 12.8rem; }
html[data-t=fofo] .aviso .txt { flex: 1; }
html[data-t=fofo] .aviso .nome { font-size: 2.1rem; }
html[data-t=fofo] .aviso .acao { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
html[data-t=fofo] .aviso .moedas { color: var(--folha); }
html[data-t=fofo] .aviso .img { order: 1; width: 4.8rem; height: 4.8rem; }
html[data-t=fofo] .aviso .img img { animation: none; }
html[data-t=fofo] .aviso .img svg { width: 4rem; height: 4rem; }
html[data-t=fofo] .aviso .vezes { order: 2; margin: 0; }
html[data-t=fofo] .aviso .vezes.longo { font-size: 2.1rem; }

html[data-t=fofo]:is([data-v=top], [data-v=curtidas]) { font-size: min(4vw, 100vh / var(--altura)); }
html[data-t=fofo] :is(#top, #curtidas) { padding: 1rem; }
html[data-t=fofo]:is([data-v=top], [data-v=curtidas]) :is(#top, #curtidas) { padding-top: 7.6rem; }
html[data-t=fofo] :is(#top, #curtidas) .caixa { padding: 1rem 1.4rem .9rem; }
html[data-t=fofo] :is(#top, #curtidas) h2 { font-size: 1.4rem; }
html[data-t=fofo] :is(#top, #curtidas) li { font-size: 1.35rem; padding: .2rem 0; }
html[data-t=fofo] :is(#top, #curtidas) .valor { color: var(--folha); }
html[data-t=fofo] :is(#top, #curtidas) .foto { background: #b98a63; border-color: var(--tinta); }
/* as posições são os olhos do gatinho */
html[data-t=fofo] :is(#top, #curtidas) .pos { --iris: #6f9a4a; --luz: #d9c04a; width: 2.2rem; height: 2.2rem; color: #fff; font-size: 1rem; padding-top: .1rem;
  background: radial-gradient(circle, #14100e 0 50%, var(--luz) 54%, var(--iris) 66%, #14100e 71%); }
html[data-t=fofo] :is(#top, #curtidas) li:nth-child(1) .pos { --iris: #e0940f; --luz: #ffd75e; }
html[data-t=fofo] :is(#top, #curtidas) li:nth-child(2) .pos { --iris: #8d9aa8; --luz: #eef3f7; }
html[data-t=fofo] :is(#top, #curtidas) li:nth-child(3) .pos { --iris: #b0602f; --luz: #f0ae7a; }
html[data-t=fofo] :is(#top, #curtidas) .gato { right: 1.6rem; bottom: calc(100% - .75rem); height: 7.8rem; z-index: 1; }
html[data-t=fofo][data-v=tudo] :is(#top, #curtidas) .gato { display: none; }

html[data-t=fofo][data-v=meta] { font-size: min(2.5vw, 10vh); }
html[data-t=fofo] #meta { padding: 0 1rem 1rem; display: flex; align-items: flex-end; }
html[data-t=fofo] #meta .caixa { flex: 1; padding: .9rem 1.6rem 1.2rem 7.9rem; }
html[data-t=fofo] #meta .gato { left: .3rem; bottom: -.5rem; height: 9rem; z-index: 1; }
html[data-t=fofo] #meta .linha { margin-bottom: .5rem; }
html[data-t=fofo] #meta .valor { color: var(--folha); }
html[data-t=fofo] #meta .trilho { height: 1.5rem; border: .13rem solid var(--tinta); background: #fffaf3; border-radius: .75rem; }
html[data-t=fofo] #meta .barra { background: var(--cor); border-radius: .75rem 0 0 .75rem; border-right: .12rem solid var(--tinta); }
html[data-t=fofo] #meta.batida .caixa { border-color: var(--folha); }
html[data-t=fofo] #meta.batida .barra { background: var(--folha); border-right: 0; }
html[data-t=fofo] #meta.batida .valor { color: var(--folha); }
html[data-t=fofo][data-v=tudo] #meta { inset: 1rem .6rem auto; height: 10rem; }
html[data-t=fofo][data-v=tudo] :is(#top, #curtidas) { inset: 11.6rem auto auto .6rem; width: 24rem; }
html[data-t=fofo][data-v=tudo] #alerta { height: 15rem; }

/* Só na prévia dentro do programa: um fundo para enxergar as peças. */
html[data-f=live] { --luz: radial-gradient(circle at 15% 20%, #ff5fa255, transparent 45%),
  radial-gradient(circle at 88% 30%, #3fd0ff44, transparent 45%), linear-gradient(#3a2a5c, #1a1430); }
html[data-f=live] body { background: var(--luz); }
html[data-f=live][data-v=tudo] body { background: radial-gradient(circle at 50% 82vmin, #e9b59a 14vmin, transparent 14.500vmin),
  radial-gradient(40vmin 78vmin at 50% 100%, #54407a 99%, transparent), var(--luz); }
html[data-f=escuro] body { background: #14171f; }
html[data-f=claro] body { background: #e8ebf1; }

html[data-v=tudo] #meta { inset: 1.5rem 1.5rem auto; padding: 0; }
html[data-v=tudo] :is(#top, #curtidas) { inset: 8.5rem auto auto 1.5rem; width: 21rem; padding: 0; }
html[data-v=tudo] #alerta { inset: auto 0 22% 0; height: 12rem; }
/* o ranking de curtidas: igual ao de presenteadores, à direita no "Tudo junto" */
html[data-v=tudo] #curtidas { left: auto !important; right: 1.5rem !important; }
html[data-t=gatinhos][data-v=tudo] #curtidas, html[data-t=fofo][data-v=tudo] #curtidas { right: .6rem !important; }
#curtidas .valor { color: #ff7ab8 !important; display: flex; align-items: center; gap: .35rem; }
html[data-t=fofo] #curtidas .valor { color: #c23d5a !important; }
#curtidas .valor svg { width: .95em; height: .95em; fill: currentColor; }

/* ------------------------------------------------- layout "Clean": sem painel, tudo direto sobre a live */
html[data-t=clean] { --ouro: #FFD15C; --sombra-texto: 0 0 .12em #000, 0 0 .12em #000, .05em .07em .1em #000c, 0 .1em .4em #0009; }
html[data-t=clean] body { font-family: Fredoka, "Segoe UI", "Noto Sans", sans-serif; font-weight: 600; text-shadow: var(--sombra-texto); }
html[data-t=clean] :is(.nome, .acao, .moedas, .vezes, .valor, h2) { font-weight: 600 !important; }
html[data-t=clean] .caixa { background: none !important; border: 0; border-radius: 0; box-shadow: none; }
html[data-t=clean] svg { filter: drop-shadow(0 0 .08rem #000) drop-shadow(0 .08rem .2rem #0009); }
html[data-t=clean]:is([data-v=top], [data-v=curtidas]) { font-size: min(4vw, 100vh / var(--altura)); }
html[data-t=clean] :is(#top, #curtidas) { padding: .6rem 1rem; }
html[data-t=clean] :is(#top, #curtidas) .caixa { position: relative; padding: 6.5rem 0 0; }
html[data-t=clean] :is(#top, #curtidas) .gato { display: block; left: .5rem; top: 0; height: 6.9rem;
  filter: drop-shadow(0 0 .06rem #fffc) drop-shadow(0 0 .3rem #fff6); }
html[data-t=clean] :is(#top, #curtidas) h2 { position: relative; font-size: 1.75rem; line-height: 1.2; margin: 0 0 .3rem; }
html[data-t=clean] :is(#top, #curtidas) li { display: grid; grid-template-columns: auto 1fr; gap: 0 .8rem; align-items: center; padding: 0;
  height: 3.3rem; }
html[data-t=clean] :is(#top, #curtidas) .foto { grid-row: 1 / 3; width: 2.9rem; height: 2.9rem; margin: 0; font-size: 1.4rem;
  background: #4a3a63; border-width: .16rem; box-shadow: 0 .1rem .4rem #0009; }
html[data-t=clean] :is(#top, #curtidas) .nome { align-self: end; font-size: 1.35rem; line-height: 1.15; padding-left: .1em; }
html[data-t=clean] :is(#top, #curtidas) .valor { align-self: start; display: flex; align-items: center; gap: .35rem; font-size: 1.15rem;
  line-height: 1.2; padding-left: .1em; }
html[data-t=clean] :is(#top, #curtidas) li:not(.com-foto) .nome, html[data-t=clean] :is(#top, #curtidas) li:not(.com-foto) .valor { grid-column: 1 / 3; }
html[data-t=clean] :is(#top, #curtidas) .valor svg { width: 1em; height: 1em; fill: currentColor; fill-rule: evenodd; }
html[data-t=clean] #meta .caixa { padding: .9rem .8rem; }
html[data-t=clean] #meta .trilho { background: #0007; box-shadow: 0 .1rem .4rem #0007; border: .12rem solid #fffc; height: 1.6rem; }
html[data-t=clean] .aviso svg { stroke-width: 2; }
html[data-t=clean][data-v=tudo] #meta { inset: 1rem 1rem auto; }
html[data-t=clean][data-v=tudo] #top { inset: 7rem auto auto 1.8rem; width: 21rem; }
html[data-t=clean][data-v=tudo] #curtidas { inset: 7rem 1.8rem auto auto; width: 21rem; }

/* ------------------------------------------- "Ano Novo": o Clean com o gatinho de festa, fogos e confete */
.festa { display: none; position: absolute; inset: 0; z-index: -1; pointer-events: none; }
html[data-g=anonovo] .festa { display: block; }
html[data-g=anonovo] :is(#top, #curtidas, #meta, .aviso) { z-index: 0; }
.festa svg { position: absolute; overflow: visible; animation: fogo 5s ease-out infinite backwards; filter: none !important; }
@keyframes fogo { 0% { transform: scale(.12); opacity: 0; } 8% { opacity: 1; } 34% { transform: scale(1); opacity: 1; }
  60%, 100% { transform: scale(1.1) translateY(.35rem); opacity: 0; } }
.festa i { position: absolute; top: 0; width: .3rem; height: .55rem; border-radius: .08rem; animation: confete 8s linear infinite backwards; }
.festa i:nth-of-type(3n) { width: .34rem; height: .34rem; border-radius: 50%; }
@keyframes confete { 0% { transform: translate(0, -1rem) rotate(0); opacity: 0; } 8% { opacity: 1; } 80% { opacity: 1; }
  100% { transform: translate(var(--vento), var(--queda)) rotate(var(--giro)); opacity: 0; } }
html[data-g=anonovo] :is(h2, .acao b, #alerta .vezes) { color: transparent !important; text-shadow: none;
  background: linear-gradient(var(--miolo) 12%, var(--cor) 52%, var(--sombra) 135%); -webkit-background-clip: text; background-clip: text;
  filter: drop-shadow(0 0 .08rem #000) drop-shadow(0 .1rem .15rem #000b); }
html[data-g=anonovo] .gato { display: block; filter: drop-shadow(0 0 .06rem #fffb) drop-shadow(0 0 .35rem #ffd35c99) !important; }
html[data-g=anonovo] .gato img:not(.olhos) { position: absolute; left: 0; bottom: 0; height: 119.737%; }
html[data-g=anonovo] :is(#top, #curtidas) .caixa { padding-top: 9.5rem; }
html[data-g=anonovo] :is(#top, #curtidas) .gato { top: 1.9rem; height: 7.7rem; }
html[data-g=anonovo][data-v=meta] { font-size: min(2.5vw, 100vh / 11.5); }
html[data-g=anonovo] #meta { padding: .3rem 1rem .8rem; display: flex; align-items: flex-end; }
html[data-g=anonovo] #meta .caixa { position: relative; flex: 1; padding: 0 .5rem .6rem 7.4rem; }
html[data-g=anonovo] #meta .gato { left: .3rem; bottom: 0; height: 7rem; }
html[data-g=anonovo] #meta .trilho { overflow: visible; }
html[data-g=anonovo] #meta .barra { position: relative; background: linear-gradient(var(--miolo), var(--cor) 45%, var(--sombra) 150%); }
.faisca { display: none; }
html[data-g=anonovo] #meta .faisca { display: block; position: absolute; right: -2.2rem; top: 50%; width: 4.4rem; height: 4.4rem; margin-top: -2.2rem;
  overflow: visible; filter: none; animation: faisca .9s steps(6) infinite; }
@keyframes faisca { 0% { transform: rotate(0) scale(.85); } 50% { transform: rotate(40deg) scale(1.05); } 100% { transform: rotate(75deg) scale(.85); } }
html[data-g=anonovo][data-v=alerta] { font-size: min(2.5vw, 100vh / 16); }
html[data-g=anonovo] .aviso { min-width: 26rem; min-height: 12rem; padding: 2.4rem 1rem 0 10.4rem; }
html[data-g=anonovo] .aviso { position: relative; }
html[data-g=anonovo] .aviso .gato img { width: auto; max-width: none; }
html[data-g=anonovo] .aviso .gato { left: .8rem; bottom: 0; height: 9.6rem; }
html[data-g=anonovo] .aviso .img { width: 4.6rem; height: 4.6rem; }
html[data-g=anonovo][data-v=tudo] #meta { inset: 1rem 1rem auto; height: 10rem; }
html[data-g=anonovo][data-v=tudo] #top { top: 11rem; }
html[data-g=anonovo][data-v=tudo] #curtidas { top: 11rem; }
html[data-g=anonovo][data-v=tudo] #alerta { height: 16rem; }

/* ------- "Mostrar os gatinhos" desligado: o painel fica no mesmo lugar da cena, e o texto ocupa o espaço que era deles */
html[data-gatos=nao] :is(#top, #curtidas, #meta, .aviso) :is(.bicho, .gato, .espia) { display: none !important; }
html[data-gatos=nao]:is([data-t=gatinhos], [data-t=fofo]) .aviso { margin-left: 0; margin-right: 0; padding-left: 1.8rem; }
html[data-gatos=nao][data-t=fofo] .aviso::before, html[data-gatos=nao][data-t=fofo] .aviso::after { display: none; }
html[data-gatos=nao]:is([data-t=gatinhos], [data-t=fofo]) #meta .caixa { padding-left: 1.6rem; }
html[data-gatos=nao][data-g=anonovo] #meta .caixa { padding-left: .5rem; }
html[data-gatos=nao][data-g=anonovo] .aviso { padding-left: 1rem; justify-content: center; }
html[data-gatos=nao][data-t=clean][data-v=tudo] :is(#top, #curtidas) .caixa { padding-top: 0; }
html[data-gatos=nao][data-g=anonovo][data-v=tudo] :is(#top, #curtidas) .caixa { padding-top: 5rem; }
/*MASCOTE*/</style></head><body>
<div id="meta" hidden><div class="caixa"><div class="bicho gata enfeite t-gatinhos"></div>
<div class="gato enfeite t-fofo"><img data-arte="fofo"><img class="olhos" data-arte="fofo-olhos"></div><div class="linha"><span class="nome"></span><span class="valor"></span></div>
<div class="trilho"><div class="barra"><img class="novelo enfeite t-gatinhos" data-arte="novelo"></div></div></div></div>
<div id="top" hidden><div class="espia enfeite t-gatinhos"><div class="bicho"></div></div><div class="caixa">
<div class="gato enfeite t-fofo"><img data-arte="fofo"><img class="olhos" data-arte="fofo-olhos"></div><h2></h2><ol></ol></div></div>
<div id="curtidas" hidden><div class="espia enfeite t-gatinhos"><div class="bicho"></div></div><div class="caixa">
<div class="gato enfeite t-fofo"><img data-arte="fofo"><img class="olhos" data-arte="fofo-olhos"></div><h2></h2><ol></ol></div></div>
<div id="mascote" hidden></div>
<div id="pote" hidden></div>
<div id="batalha" hidden></div>
<div id="neon" hidden></div>
<div id="alerta" hidden></div>
<script>
"use strict";
const vista = location.pathname.slice(1) || "tudo", $ = s => document.querySelector(s);
document.documentElement.dataset.v = vista;
const tem = nome => vista === "tudo" || vista === nome;
const n = v => Number(v).toLocaleString("pt-BR");
let segundos = 5, tema = "", layout = "";
$("#alerta").hidden = !tem("alerta");
$("#batalha").hidden = vista !== "batalha";

function el(tag, classe, texto) {           // nomes e textos entram sempre como texto, nunca como HTML
  const e = document.createElement(tag);
  if (classe) e.className = classe;
  if (texto !== undefined) e.textContent = texto;
  return e;
}
function mistura(cor, alvo, quanto) {        // o CSS color-mix() não existe nos OBS mais antigos
  const c = [1, 3, 5].map(i => parseInt(cor.slice(i, i + 2), 16));
  return `rgb(${c.map(v => Math.round(v + (alvo - v) * quanto)).join()})`;
}
function figura(nome, classe) {
  const i = el("img", classe);
  i.src = `/arte/${nome}.webp`;
  return i;
}
const sentado = () => layout === "anonovo" ? "fofo-anonovo" : "fofo-neon";
const FESTA = ["#FFD35C", "#FF8FC4", "#7FD7FF", "#C7A6FF", "#FFF3C4"];
function rojao(cor, raios) {                  // um fogo de artifício aberto
  const NS = "http://www.w3.org/2000/svg", svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "-60 -60 120 120");
  const traco = (d, largura, tinta) => {
    const p = document.createElementNS(NS, "path");
    p.setAttribute("d", d);
    p.setAttribute("style", `fill:none;stroke:${tinta};stroke-width:${largura};stroke-linecap:round`);
    svg.append(p);
  };
  let riscos = "", pontas = "";
  for (let i = 0; i < raios; i++) {
    const a = 2 * Math.PI * i / raios + .1, r = i % 2 ? 48 : 35, c = Math.cos(a), s = Math.sin(a), f = v => v.toFixed(1);
    riscos += `M${f(c * 14)} ${f(s * 14)}Q${f(c * r * .7)} ${f(s * r * .7)} ${f(c * r)} ${f(s * r + 3)}`;
    pontas += `M${f(c * (r + 7))} ${f(s * (r + 7) + 4)}h.01`;
  }
  traco(riscos, 7, cor + "44"); traco(riscos, 2.6, cor); traco(pontas, 5, "#fff6da");
  return svg;
}
function festa(fogos, confetes, queda) {      // cada fogo: [esquerda %, topo rem, tamanho rem]
  const f = el("div", "festa"), sorte = (a, b) => a + Math.random() * (b - a);
  fogos.forEach(([x, y, t], i) => {
    const r = rojao(FESTA[i % 3], 16 - 2 * i);
    r.style.cssText = `left:${x}%;top:${y}rem;width:${t}rem;height:${t}rem;animation-delay:${i * 1.3}s`;
    f.append(r);
  });
  for (let i = 0; i < confetes; i++) {
    const c = el("i"), dura = sorte(6, 10);
    c.style.cssText = `left:${sorte(0, 96)}%;background:${FESTA[i % 5]};animation-duration:${dura}s;animation-delay:${-sorte(0, dura)}s;` +
      `--queda:${queda};--vento:${sorte(-1.5, 1.5)}rem;--giro:${sorte(-540, 540)}deg`;
    f.append(c);
  }
  return f;
}
function faisca() {
  const s = rojao("#FFE9A0", 18), c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  c.setAttribute("r", "10");
  c.setAttribute("style", "fill:#fff");
  s.append(c);
  s.setAttribute("class", "faisca");
  return s;
}
const retrato = () => layout === "fofoneon" ? [figura("fofo-neon"), figura("fofo-olhos", "olhos")] : [figura("gatinha")];
let fotos = new Map();                       // a mesma imagem é reaproveitada: a lista muda sem piscar
function foto(p, usadas, lista) {
  const bola = el("span", "foto", (Array.from(p.name.replace(/^@/, ""))[0] || "?").toUpperCase());
  if (!p.photo) return bola;
  const chave = lista + p.name + "|" + p.photo.split("?")[0];
  let i = usadas.has(chave) ? null : fotos.get(chave);
  if (!i || (i.falhou && Date.now() - i.falhou > 30000)) {
    i = el("img");
    i.referrerPolicy = "no-referrer";
    i.alt = "";
    i.onerror = () => { i.falhou = Date.now(); i.hidden = true; };
    i.src = p.photo;
  }
  usadas.set(chave, i);
  bola.append(i);
  return bola;
}
function ranking(lista, titulo, letreiro, pessoas, fotografias, usadas) {
  $(lista + " h2").replaceChildren(...(tema === "gatinhos" ? [placa(letreiro, "placa cor")] : []), titulo);
  $(lista + " ol").replaceChildren(...pessoas.map((p, i) => {
    const li = el("li"), pos = el("span", "pos", i + 1), valor = el("span", "valor", n(p.coins));
    if (tema === "gatinhos") pos.append(placa("pata", "pata"));
    if (lista === "#curtidas") valor.append(placa("coracao", "curtiu"));
    else if (tema === "clean") valor.append(placa("moeda", "curtiu"));
    li.classList.toggle("com-foto", !!fotografias);
    li.append(...(tema === "clean" ? [] : [pos]), ...(fotografias ? [foto(p, usadas, lista)] : []), el("span", "nome", p.name), valor);
    return li;
  }));
}
function estado(s) {
  const raiz = document.documentElement;
  raiz.style.setProperty("--cor", s.color);
  raiz.style.setProperty("--miolo", mistura(s.color, 255, .72));
  raiz.style.setProperty("--sombra", mistura(s.color, 0, .45));
  raiz.style.setProperty("--altura", (vista === "curtidas" ? s.likes_height : s.top_height) || 14);
  raiz.dataset.gatos = s.cats === false ? "nao" : "";
  if (layout !== s.theme) {
    layout = s.theme;
    raiz.dataset.t = tema = {fofoneon: "gatinhos", anonovo: "clean"}[layout] || layout;      // mesmo painel, outro gatinho
    raiz.dataset.g = {fofoneon: "fofo", anonovo: "anonovo"}[layout] || "";
    for (const f of document.querySelectorAll(".festa")) f.replaceWith(...(layout === "anonovo" ? [] : [f]));
    if (layout === "anonovo") {
      for (const alvo of ["#top", "#curtidas"]) $(alvo).prepend(festa([[48, 1.9, 4.6], [68, .6, 3], [62, 6, 2]], 12, "9rem"));
      $("#meta").prepend(festa([[82, .3, 3], [52, .2, 2.2]], 12, "7rem"));
      $("#meta .barra").append(faisca());
    } else for (const f of document.querySelectorAll(".faisca")) f.remove();
    for (const b of document.querySelectorAll(".t-gatinhos.bicho, .t-gatinhos .bicho"))
      b.replaceChildren(...(tema === "gatinhos" ? retrato() : []));
    const arte = tema === "clean" ? "fofo" : tema;                             // o mesmo gatinho sentado
    for (const i of document.querySelectorAll(`img.t-${arte}, .t-${arte} img[data-arte]`))
      i.src = `/arte/${tema === "clean" && i.dataset.arte === "fofo" ? sentado() : i.dataset.arte}.webp`;
  }
  segundos = s.seconds;
  mascote(s.mascot);
  estadoDoPote(s.jar, s.mascot);
  batalha(s.battle);
  neon(s.neon);
  document.documentElement.dataset.f = s.fundo || "";
  $("#top").hidden = !tem("top") || !s.top.length;
  const usadas = new Map();
  ranking("#top", s.top_title, s.cats === false ? "estrela" : "gato", s.top, s.photos, usadas);
  $("#curtidas").hidden = !(vista === "curtidas" || (vista === "tudo" && s.likes_in_all)) || !s.likes.length;
  ranking("#curtidas", s.likes_title, "coracao", s.likes, s.likes_photos, usadas);
  fotos = usadas;
  const g = s.goal, pronto = g.value >= g.target;
  $("#meta").hidden = !tem("meta");
  $("#meta").classList.toggle("batida", pronto);
  $("#meta .nome").textContent = g.title + (g.laps ? ` (${g.laps}ª batida)` : "");
  $("#meta .valor").textContent = pronto ? `${tema === "padrao" ? "Meta batida!" : "Batida!"} ${n(g.value)}` : `${n(g.value)} / ${n(g.target)}`;
  $("#meta .barra").style.width = Math.min(100, 100 * g.value / g.target) + "%";
  $("#meta .novelo").style.transform = `rotate(${Math.min(1, g.value / g.target) * 1080}deg)`;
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
const PLACA = {                             // os letreiros de neon do layout "Gatinhos neon"
  gato: "M10 22 9 6l10 7q5-1 10 0L39 6l-1 16q3 8-2 14-6 6-12 6t-12-6q-5-6-2-14ZM15 25q5 0 6 5-6 1-6-5ZM33 25q-5 0-6 5 6 1 6-5ZM2 28l5 1M2 35l6-1M46 28l-5 1M46 35l-6-1",
  pata: "M24 22c7 0 14 9 14 15 0 5-5 6-8 5-4-1-8-1-12 0-3 1-8 0-8-5 0-6 7-15 14-15ZM7 16a4 5.500 0 1 0 .01 0ZM18 5a4 5.500 0 1 0 .01 0ZM30 5a4 5.500 0 1 0 .01 0ZM41 16a4 5.500 0 1 0 .01 0Z",
  coracao: "M24 42C10 32 5 25 5 17 5 5 19 4 24 13 29 4 43 5 43 17 43 25 38 32 24 42Z",
  moeda: "M24 4a20 20 0 1 0 .01 0ZM24 10a14 14 0 1 1-.01 0ZM24 15a9 9 0 1 0 .01 0Z",
  amor: "M8 6h32q4 0 4 4v20q0 4-4 4H22l-9 8v-8H8q-4 0-4-4V10q0-4 4-4ZM24 28c-6-4-9-7-9-11 0-5 7-6 9-1 2-5 9-4 9 1 0 4-3 7-9 11Z",
  estrela: "M24 5l5.500 12.500L43 19 33 28l3 14-12-7-12 7 3-14L5 19l13.500-1.500Z"};
function placa(nome, classe) {
  const svg = desenho("gift");
  svg.setAttribute("viewBox", "0 0 48 48");
  svg.firstChild.setAttribute("d", PLACA[nome]);
  svg.setAttribute("class", classe === "pata" || classe === "curtiu" ? classe : "neon " + classe);
  return svg;
}
const LETREIRO = {gift: "pata", follow: "amor", share: "estrela"};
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
  v.classList.toggle("longo", atual.count > 999);
  m.hidden = !atual.coins;
  m.textContent = n(atual.coins || 0) + (atual.coins === 1 ? " moeda" : " moedas");
  if (pulo) { v.classList.remove("bate"); void v.offsetWidth; v.classList.add("bate"); }
}
function proximo() {
  atual = fila.shift() || null;
  if (!atual) return;
  caixa = el("div", "aviso caixa " + (atual.kind in LETREIRO ? atual.kind : "gift"));
  if (tema === "gatinhos") {
    const bicho = el("div", "bicho");
    bicho.append(...retrato());
    caixa.append(bicho, placa(LETREIRO[atual.kind] || "pata", "letreiro" + (atual.kind === "follow" ? " cor" : "")));
  }
  if (tema === "fofo") {
    const gato = el("div", "gato");
    gato.append(figura("fofo"), figura("fofo-olhos", "olhos"));
    caixa.append(gato);
  }
  if (layout === "anonovo") {
    const gato = el("div", "gato");
    gato.append(figura("fofo-anonovo"), figura("fofo-olhos", "olhos"));
    caixa.append(gato, festa([[62, .1, 4.4], [84, 2, 2.8], [48, .2, 2.2]], 16, "13rem"));
  }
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
  if (atual.id) fetch("/mostrou/" + atual.id).catch(() => {});     // o programa toca o som neste instante
  agenda();
}
function agenda() {
  clearTimeout(relogio);
  relogio = setTimeout(() => {
    caixa.classList.remove("on");
    relogio = setTimeout(() => { caixa.remove(); proximo(); }, 350);
  }, 1000 * (fila.length > 3 ? Math.min(segundos, 2.5) : segundos));
}

//MASCOTE
const canal = new EventSource(tem("alerta") ? "/eventos?alertas=1" : "/eventos");    // se o programa fechar, reconecta sozinho quando ele voltar
canal.addEventListener("estado", e => estado(JSON.parse(e.data)));
canal.addEventListener("alerta", e => alerta(JSON.parse(e.data)));
canal.addEventListener("pote", e => poteInteiro(JSON.parse(e.data)));
canal.addEventListener("avisopote", () => { if (vista === "pote" && pote.tela) avisa(); });
canal.addEventListener("cai", e => presentesNoPote(JSON.parse(e.data)));
canal.addEventListener("reacao", e => reagir(JSON.parse(e.data)));
</script></body></html>
"""
PAGE = PAGE.replace("/*MASCOTE*/", mascot_page.CSS + jar_page.CSS + battle_page.CSS + neon_page.CSS).replace("//MASCOTE\n", mascot_page.JS + jar_page.JS + battle_page.JS + neon_page.JS)
