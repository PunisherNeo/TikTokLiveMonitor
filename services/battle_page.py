"""O pedaço da página do overlay com o placar da batalha: a sua foto, um X, a foto do oponente e os pontos ao vivo.

`batalha(b)` recebe o estado de agora (ou null) e anima só o que mudou: os números correm até o valor novo, o ganho
sobe do lado de quem marcou e, no fim, a coroa cai em quem venceu e enche mais uma bolinha de vitórias. Tamanhos em rem: 1rem = 20 px da peça."""

CSS = r"""
/* ------------------------------------------------------------------------------ placar da batalha */
html[data-v=batalha] { font-size: min(100vw / var(--larg, 35), 100vh / var(--alt, 17)); }
#batalha { position: absolute; inset: 0; display: grid; place-items: end center; padding-bottom: .5rem; overflow: hidden; color: #fff; font-family: Fredoka, "Segoe UI", "Noto Sans", sans-serif;
  font-weight: 600; text-shadow: 0 0 .1em #000, 0 0 .1em #000, .04em .06em .09em #000c, 0 .1em .4em #0008; }
.luta { position: relative; display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; width: calc(var(--larg) * 1rem); padding: 0 1rem; }
.luta .lado { display: flex; flex-direction: column; align-items: center; justify-self: center; min-width: 0; opacity: 0; transition: opacity .45s, transform .55s cubic-bezier(.2, 1.35, .4, 1); }
.luta .eu { --lado: var(--minha, #FF4F7B); transform: translateX(-5rem); } .luta .rival { --lado: var(--dele, #38B6FF); transform: translateX(5rem); }
.luta .xis { width: 3.4rem; height: 3.4rem; margin: 2.5rem 1.1rem 0; align-self: start; opacity: 0; transform: scale(0) rotate(-120deg); transition: opacity .25s, transform .5s .12s cubic-bezier(.2, 1.7, .4, 1);
  filter: drop-shadow(0 0 .1rem #000) drop-shadow(0 .12rem .3rem #000a); }
.luta.on .lado, .luta.on .xis { opacity: 1; transform: none; }
.xis svg { display: block; width: 100%; height: 100%; overflow: visible; }
.xis path { fill: none; stroke: #fff; stroke-width: 7; stroke-linecap: round; transform-origin: 20px 20px; transition: transform .5s cubic-bezier(.2, 1.4, .4, 1); }
.luta.empate .xis path:nth-child(1) { transform: translateY(-7px) rotate(-45deg); } .luta.empate .xis path:nth-child(2) { transform: translateY(7px) rotate(45deg); }   /* o X vira = */
.xis.bate svg { animation: b-pulso .32s; }
@keyframes b-pulso { 40% { transform: scale(1.22); } }
.luta .foto2 { position: relative; width: 8.4rem; height: 8.4rem; flex: none; }
.luta .aro { position: absolute; inset: 0; border-radius: 50%; overflow: hidden; border: .34rem solid var(--lado); background: #2a3044; display: grid; place-items: center;
  font-size: 3.8rem; box-shadow: 0 0 0 .1rem #0007, 0 .25rem .9rem #0008; transition: filter .6s, box-shadow .4s; }
.luta .aro img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; animation: none; }
.luta .frente .aro { box-shadow: 0 0 0 .1rem #0007, 0 0 1.3rem .1rem var(--lado); }
.luta .mais { position: absolute; right: -.5rem; bottom: 0; min-width: 2.3rem; height: 2.3rem; padding: 0 .5rem; border-radius: 2rem; display: grid; place-items: center; font-size: 1.2rem;
  background: var(--lado); text-shadow: none; box-shadow: 0 .1rem .4rem #0009; }
.luta .pontos { position: relative; display: grid; place-items: center; height: 3.55rem; margin-top: .35rem; font-size: 3.1rem; line-height: 1; font-variant-numeric: tabular-nums; white-space: nowrap; transition: transform .35s cubic-bezier(.2, 1.5, .4, 1); }
.luta .frente .pontos { transform: scale(1.14); }
.luta .pontos.longo { font-size: 2.5rem; }
.luta .ganho { position: absolute; left: 50%; bottom: 84%; font-size: .5em; color: var(--lado); filter: brightness(1.25); pointer-events: none; animation: b-sobe 1.15s ease-out forwards; }
@keyframes b-sobe { 0% { opacity: 0; transform: translate(-50%, .5em) scale(.6); } 18% { opacity: 1; transform: translate(-50%, 0) scale(1.12); } 65% { opacity: 1; } 100% { opacity: 0; transform: translate(-50%, -1.3em); } }
.luta .apelido { max-width: 13rem; margin-top: .1rem; font-size: 1.3rem; line-height: 1.25; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* vitórias da série: bolinhas que enchem (melhor de N) ou uma taça com o número */
.luta .vitorias { display: flex; align-items: center; justify-content: center; gap: .5rem; height: 1.5rem; margin-top: .1rem; }
.luta .vitorias i { width: 1.05rem; height: 1.05rem; border-radius: 50%; border: .16rem solid #ffffffd9; background: #0006; box-shadow: 0 0 0 .07rem #0008, 0 .08rem .25rem #0008; }
.luta .vitorias i.tem { border-color: #fff; background: var(--lado); box-shadow: 0 0 0 .07rem #0008, 0 0 .7rem var(--lado); }
.luta .vitorias .nova { animation: b-nova .7s .75s cubic-bezier(.2, 1.7, .4, 1) backwards; }
@keyframes b-nova { 0% { opacity: 0; transform: scale(3); } 45% { opacity: 1; } }
.luta .fechou .vitorias i.tem { animation: b-fechou .8s 1.5s ease-in-out 5; }
@keyframes b-fechou { 50% { transform: scale(1.25); box-shadow: 0 0 0 .07rem #0008, 0 0 1.4rem .2rem var(--lado); } }
.luta .vitorias svg { width: 1.35rem; height: 1.35rem; margin-right: -.15rem; filter: drop-shadow(0 0 .08rem #000) drop-shadow(0 .08rem .2rem #000a); }
.luta .vitorias b { font-size: 1.45rem; font-weight: 600; line-height: 1; }
.luta .coroa { position: absolute; left: 50%; top: -2.35rem; width: 4.4rem; height: 3.1rem; margin-left: -2.2rem; opacity: 0; transform: translateY(-3rem) rotate(-14deg); overflow: visible;
  filter: drop-shadow(0 0 .08rem #000) drop-shadow(0 .12rem .25rem #000a); }
.luta .venceu .coroa { opacity: 1; transform: none; transition: opacity .2s, transform .65s cubic-bezier(.3, 1.7, .5, 1); }
.luta .venceu .foto2 { animation: b-vence 1.5s .2s ease-in-out infinite; }
@keyframes b-vence { 50% { transform: translateY(-.28rem); } }
.luta .perdeu .aro { filter: grayscale(.85) brightness(.72); } .luta .perdeu .pontos { opacity: .82; }
/* em linha: tudo numa faixa só, com os pontos do lado do X */
.luta.linha { padding-bottom: .8rem; }
.luta.linha .lado { flex-direction: row; justify-self: end; } .luta.linha .rival { flex-direction: row-reverse; justify-self: start; }
.luta.linha .foto2 { width: 5.8rem; height: 5.8rem; } .luta.linha .aro { border-width: .28rem; font-size: 2.7rem; }
.luta.linha .texto2 { display: flex; flex-direction: column; align-items: center; min-width: 12rem; padding: 0 .3rem; }
.luta.linha .pontos { margin-top: 0; height: 3.4rem; font-size: 3rem; } .luta.linha .pontos.longo { font-size: 2.35rem; } .luta.linha .apelido { max-width: 10.5rem; font-size: 1.15rem; }
.luta.linha .xis { width: 2.7rem; height: 2.7rem; margin: 0 .2rem; align-self: center; }
.luta.linha .coroa { top: -1.75rem; width: 3.3rem; height: 2.3rem; margin-left: -1.65rem; }
.texto2 { display: flex; flex-direction: column; align-items: center; min-width: 0; }
"""

JS = r"""
// ------------------------------------------------------------------ placar da batalha
const luta = {id: "", caixa: null, lados: {}, some: 0};
function svgDaBatalha(classe, vista, tracos) {
  const NS = "http://www.w3.org/2000/svg", svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", vista);
  if (classe) svg.setAttribute("class", classe);
  for (const [d, estilo] of tracos) {
    const p = document.createElementNS(NS, "path");
    p.setAttribute("d", d);
    if (estilo) p.setAttribute("style", estilo);
    svg.append(p);
  }
  return svg;
}
function ladoDaBatalha(classe) {
  const lado = el("div", "lado " + classe), foto = el("div", "foto2"), aro = el("div", "aro"), texto = el("div", "texto2");
  const l = {lado, aro, foto, pontos: el("div", "pontos"), numero: el("span", "", "0"), apelido: el("div", "apelido"), mais: el("div", "mais"), vitorias: el("div", "vitorias"), tem: -1, endereco: null, valor: 0, visto: 0, quadro: 0, junta: 0, relogio: 0};
  l.pontos.append(l.numero);
  foto.append(aro, l.mais, svgDaBatalha("coroa", "0 0 44 31", [
    ["M4 27 1.500 7.500 12.500 16 22 2.500 31.500 16 42.500 7.500 40 27Z", "fill:#FFD35C;stroke:#7a4a08;stroke-width:1.6;stroke-linejoin:round"],
    ["M4.300 25.500h35.400", "fill:none;stroke:#fff3c4;stroke-width:2;stroke-linecap:round"], ["M22 17.500a2.300 2.300 0 1 0 .01 0Z", "fill:#ff5d8a"]]));
  texto.append(l.pontos, l.vitorias, l.apelido);
  lado.append(foto, texto);
  return l;
}
function fotoDaBatalha(l, pessoa) {            // o TikTok troca o fim do endereço a cada aviso; a foto é a mesma
  const limpo = (pessoa.photo || "").split("?")[0], letra = [...(pessoa.name || "?").replace(/^@/, "")][0] || "?";
  if (l.endereco === limpo && l.letra === letra) return;
  l.endereco = limpo; l.letra = letra;
  l.aro.replaceChildren(letra.toUpperCase());
  if (!pessoa.photo) return;
  const i = el("img");
  i.referrerPolicy = "no-referrer";
  i.alt = "";
  i.onerror = () => i.remove();
  i.src = pessoa.photo;
  l.aro.append(i);
}
function escreve(l, valor) {
  l.visto = valor;
  l.numero.textContent = n(Math.round(valor));
  l.pontos.classList.toggle("longo", valor >= 1e6);
}
function pontosDaBatalha(l, valor, direto) {
  const ganho = valor - l.valor;
  if (!ganho && !direto) return false;
  l.valor = valor;
  cancelAnimationFrame(l.quadro);
  if (direto) { escreve(l, valor); return false; }
  const de = l.visto, comeco = performance.now(), dura = Math.min(900, 350 + Math.abs(ganho) * 2);
  const anda = agora => {
    const t = Math.min(1, Math.max(0, (agora - comeco) / dura));
    escreve(l, de + (valor - de) * (1 - (1 - t) ** 3));
    if (t < 1) l.quadro = requestAnimationFrame(anda);
  };
  l.quadro = requestAnimationFrame(anda);
  if (ganho > 0) {                            // presentes seguidos viram um "+" só, para não encher a tela
    l.junta += ganho;
    if (!l.relogio) {
      const solta = () => {
        l.relogio = 0;
        if (!l.junta) return;
        const g = el("div", "ganho", "+" + n(l.junta));
        l.junta = 0;
        g.onanimationend = () => g.remove();
        l.pontos.append(g);
        l.relogio = setTimeout(solta, 500);
      };
      l.relogio = setTimeout(solta, 60);
    }
  }
  return true;
}
function vitoriasDaBatalha(l, tem, melhorDe) {      // melhorDe 0 = só a contagem
  const chave = tem + "/" + melhorDe, subiu = l.tem >= 0 && l.melhorDe === melhorDe && tem === l.tem + 1;
  if (l.chave === chave) return;
  l.chave = chave; l.tem = tem; l.melhorDe = melhorDe;
  const precisa = melhorDe ? (melhorDe + 1) / 2 : 0;
  if (!precisa) {
    const taca = svgDaBatalha("", "0 0 24 24", [["M7 3h10v7a5 5 0 0 1-10 0ZM7 5H3.500c0 4 1.500 6 4 6M17 5h3.500c0 4-1.500 6-4 6M12 15v4M8 21h8", "fill:#FFD35C;stroke:#FFD35C;stroke-width:2;stroke-linecap:round;stroke-linejoin:round"]]);
    l.vitorias.replaceChildren(taca, el("b", subiu ? "nova" : "", n(tem)));
  } else l.vitorias.replaceChildren(...Array.from({length: precisa}, (_, i) => el("i", (i < tem ? "tem" : "") + (subiu && i === tem - 1 ? " nova" : ""))));
  l.lado.classList.toggle("fechou", precisa > 0 && tem >= precisa);
}
function batalha(b) {
  if (vista !== "batalha") return;
  const palco = $("#batalha");
  if (!b) {
    if (luta.caixa) luta.caixa.classList.remove("on");
    clearTimeout(luta.some);
    luta.some = setTimeout(() => { palco.replaceChildren(); luta.caixa = null; luta.id = ""; }, 600);
    return;
  }
  clearTimeout(luta.some);
  document.documentElement.style.setProperty("--larg", b.width / 20);
  document.documentElement.style.setProperty("--alt", b.height / 20);
  palco.style.setProperty("--minha", b.colors[0]);
  palco.style.setProperty("--dele", b.colors[1]);
  const nova = luta.id !== b.id || !luta.caixa;
  if (nova) {
    luta.id = b.id;
    luta.caixa = el("div", "luta");
    const x = luta.x = el("div", "xis");
    x.append(svgDaBatalha("", "0 0 40 40", [["M8 8 32 32"], ["M32 8 8 32"]]));
    x.onanimationend = () => x.classList.remove("bate");
    luta.lados = {eu: ladoDaBatalha("eu"), rival: ladoDaBatalha("rival")};
    luta.caixa.append(luta.lados.eu.lado, x, luta.lados.rival.lado);
    palco.replaceChildren(luta.caixa);
  }
  const c = luta.caixa, {eu, rival} = luta.lados;
  c.classList.toggle("linha", b.layout === "linha");
  let mudou = false;
  for (const [l, pessoa, pontos] of [[eu, b.me, b.mine], [rival, b.rival, b.theirs]]) {
    fotoDaBatalha(l, pessoa);
    l.apelido.textContent = pessoa.name;
    l.apelido.hidden = !b.names;
    l.vitorias.hidden = !b.wins;
    if (b.wins) vitoriasDaBatalha(l, l === eu ? b.wins.mine : b.wins.theirs, b.wins.best);
    l.mais.textContent = "+" + (pessoa.more || 0);
    l.mais.hidden = !pessoa.more;
    mudou = pontosDaBatalha(l, pontos, nova) || mudou;
  }
  if (mudou) { luta.x.classList.remove("bate"); void luta.x.offsetWidth; luta.x.classList.add("bate"); }
  const fim = b.ended && b.mine + b.theirs > 0;
  eu.lado.classList.toggle("frente", b.mine > b.theirs); rival.lado.classList.toggle("frente", b.theirs > b.mine);
  for (const [l, meu, outro] of [[eu, b.mine, b.theirs], [rival, b.theirs, b.mine]]) {
    l.lado.classList.toggle("venceu", fim && meu > outro);
    l.lado.classList.toggle("perdeu", fim && meu < outro);
  }
  c.classList.toggle("empate", fim && b.mine === b.theirs);
  if (nova) void c.offsetWidth;
  c.classList.add("on");
}
"""
