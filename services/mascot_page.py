"""O pedaço da página do overlay com o mascote: balão, efeitos, fila de reações e o V1 (imagens animadas por CSS).
O V2, articulado, vem de services/mascot_rig.py. Tudo em porcentagem do desenho (860 x 1010)."""
from services import mascot_rig

CSS = r"""
/* ------------------------------------------------------------------------------ mascote */
html[data-v=mascote] { font-size: min(4vw, 100vh / 35); }                     /* 500 x 700 */
#mascote { position: absolute; inset: 0; font-family: Fredoka, "Segoe UI", "Noto Sans", sans-serif; font-weight: 600; }
#mascote .pulo { position: absolute; left: 50%; bottom: 0; width: 25rem; height: 29.36rem; margin-left: -12.5rem; transform-origin: 43% 99%; }
#mascote .ser { position: absolute; inset: 0; filter: drop-shadow(0 0 .09rem #fffa) drop-shadow(0 .1rem .3rem #0006); }
#mascote .grupo { position: absolute; inset: 0; will-change: transform; }
#mascote img { position: absolute; left: 0; top: 0; width: 100%; height: 100%; animation: none; }
#mascote .chao { position: absolute; left: 16%; bottom: -.1rem; width: 52%; height: 1.5rem; border-radius: 50%;
  background: radial-gradient(closest-side, #0007, transparent); }
#mascote .tronco { transform-origin: 43% 98%; animation: m-respira 3.6s ease-in-out infinite; }
#mascote .cabeca { transform-origin: 43% 66%; animation: m-balanca 5.4s ease-in-out infinite; }
#mascote .rabo { transform-origin: 65% 93%; animation: m-rabo 3s ease-in-out infinite; }
#mascote .cara { opacity: 0; transition: opacity .01s .14s; }
#mascote .cara.on { opacity: 1; z-index: 1; transition: opacity .14s; }
#mascote .pisca { z-index: 2; opacity: 0; }
#mascote[data-cara=normal] .pisca { animation: m-pisca 5.2s linear infinite; }
#mascote :is(.rosto, .chapeu) { z-index: 3; }
.tampa .cara { clip-path: polygon(0 100%, 0 47.3%, 14.2% 47.3%, 16.5% 40%, 22% 34%, 32% 31%, 43% 29%, 55% 31%, 66% 36%, 73.3% 42%, 74.5% 47%, 74.5% 50.9%, 100% 50.9%, 100% 100%); }      /* as orelhas ficam dentro do capacete */
@keyframes m-pisca { 0%, 60%, 62.9%, 93%, 95.9%, 100% { opacity: 0; } 60.1%, 62.8%, 93.1%, 95.8% { opacity: 1; } }
@keyframes m-respira { 50% { transform: scale(1.006, 1.014); } }
@keyframes m-balanca { 0%, 100% { transform: rotate(-.8deg); } 30% { transform: translateY(-.22rem) rotate(.2deg); } 60% { transform: rotate(1deg); } }
@keyframes m-rabo { 0%, 100% { transform: rotate(-3deg); } 50% { transform: rotate(5deg); } }
/* o V2 desenha tudo numa tela só; sobra espaço em cima para o pulo */
#mascote:not([data-modo=v1]) .pulo { display: none; }
#mascote canvas.vivo { position: absolute; left: 50%; bottom: 0; width: 25rem; height: 35rem; margin-left: -12.5rem;
  filter: drop-shadow(0 0 .09rem #fffa) drop-shadow(0 .1rem .3rem #0006); }
/* V1: cada expressão tem o seu jeito de se mexer */
#mascote[data-cara=feliz] .pulo { animation: m-pulinho .62s ease-in-out 4; }
#mascote[data-cara=feliz] .rabo { animation-duration: .9s; }
#mascote[data-cara=festa] .pulo { animation: m-pulo .78s cubic-bezier(.3, 0, .5, 1) infinite; }
#mascote[data-cara=festa] .cabeca { animation: m-ginga 1.56s ease-in-out infinite; }
#mascote[data-cara=festa] .rabo { animation-duration: .7s; }
#mascote[data-cara=apaixonado] .pulo { animation: m-derrete 2.2s ease-in-out infinite; }
#mascote[data-cara=apaixonado] .rabo { animation-duration: 1.5s; }
#mascote[data-cara=piscadinha] .cabeca { animation: m-inclina 3s ease-in-out both infinite; }
#mascote[data-cara=pedinte] .cabeca { animation: m-pede 3.4s ease-in-out infinite; }
#mascote[data-cara=surpreso] .pulo { animation: m-susto .6s cubic-bezier(.2, 1.6, .5, 1) 1; }
#mascote[data-cara=surpreso] .cabeca { animation: m-olha 2.4s ease-in-out infinite; }
#mascote[data-cara=triste] .cabeca { animation: m-suspira 3.4s ease-in-out infinite; }
#mascote[data-cara=triste] .rabo { animation: m-caido 4s ease-in-out infinite; }
#mascote[data-cara=bravo] .pulo { animation: m-treme .16s linear infinite; }
#mascote[data-cara=bravo] .cabeca { animation: m-encara 1.3s ease-in-out infinite; }
#mascote[data-cara=bravo] .rabo { animation-duration: .5s; }
#mascote[data-cara=dormindo] .tronco { animation: m-ronca 4.6s ease-in-out infinite; }
#mascote[data-cara=dormindo] .cabeca { animation: m-cochila 4.6s ease-in-out infinite; }
#mascote[data-cara=dormindo] .rabo { animation-duration: 6s; }
@keyframes m-pulinho { 0%, 100% { transform: none; } 15% { transform: scale(1.03, .97); } 50% { transform: translateY(-.9rem) scale(.99, 1.02); } }
@keyframes m-pulo { 0%, 100% { transform: scale(1.05, .94); } 45% { transform: translateY(-2.6rem) scale(.97, 1.04); } 85% { transform: none; } }
@keyframes m-ginga { 0%, 100% { transform: rotate(-4deg); } 50% { transform: rotate(4deg); } }
@keyframes m-derrete { 0%, 100% { transform: rotate(-2deg); } 50% { transform: rotate(2deg) translateY(-.2rem); } }
@keyframes m-inclina { 0%, 100% { transform: none; } 18%, 80% { transform: rotate(6deg); } }
@keyframes m-susto { 0% { transform: scale(1.06, .92); } 45% { transform: translateY(-2.4rem) scale(.96, 1.06); } 100% { transform: none; } }
@keyframes m-olha { 0%, 100% { transform: translateY(-.25rem); } 50% { transform: translateY(-.35rem) rotate(1.4deg); } }
@keyframes m-pede { 0%, 100% { transform: translateY(.35rem) rotate(4deg); } 42% { transform: translateY(.1rem) rotate(4.6deg); } 58% { transform: translateY(.35rem) rotate(-3.4deg); } 90% { transform: translateY(.15rem) rotate(-3deg); } }
@keyframes m-suspira { 0%, 100% { transform: translateY(.3rem) rotate(-3deg); } 45% { transform: translateY(.05rem) rotate(-2.2deg); } }
@keyframes m-caido { 0%, 100% { transform: rotate(9deg); } 50% { transform: rotate(12deg); } }
@keyframes m-treme { 0%, 100% { transform: translateX(-.07rem); } 50% { transform: translateX(.07rem); } }
@keyframes m-encara { 0%, 100% { transform: translateY(.15rem); } 50% { transform: translateY(.3rem) scale(1.015); } }
@keyframes m-ronca { 50% { transform: scale(1.012, 1.026); } }
@keyframes m-cochila { 0%, 100% { transform: translateY(.45rem) rotate(4deg); } 50% { transform: translateY(0) rotate(3deg); } }
/* o que voa em volta */
#mascote .efeito { position: absolute; inset: 0; z-index: 4; pointer-events: none; }
#mascote .efeito svg { position: absolute; overflow: visible; filter: drop-shadow(0 0 .06rem #0008); animation: var(--mov) var(--dura) var(--espera) ease-out infinite backwards; }
#mascote .efeito i { position: absolute; top: -4%; width: .42rem; height: .75rem; border-radius: .1rem; animation: m-confete var(--dura) var(--espera) linear infinite backwards; }
@keyframes m-confete { 0% { transform: none; opacity: 0; } 8%, 82% { opacity: 1; } 100% { transform: translate(var(--vento), 27rem) rotate(var(--giro)); opacity: 0; } }
@keyframes m-sobe { 0% { transform: scale(.3); opacity: 0; } 15% { opacity: 1; transform: scale(1); } 100% { transform: translate(var(--vento), -8rem) rotate(var(--giro)); opacity: 0; } }
@keyframes m-brilha { 0%, 100% { transform: scale(0); opacity: 0; } 40%, 60% { transform: scale(1) rotate(20deg); opacity: 1; } }
@keyframes m-lagrima { 0% { transform: scale(.2); opacity: 0; } 25% { transform: scale(1); opacity: 1; } 45% { transform: translateY(.3rem); opacity: 1; } 90%, 100% { transform: translateY(6.2rem); opacity: 0; } }
@keyframes m-pulsa { 0%, 100% { transform: scale(.9); opacity: 1; } 50% { transform: scale(1.12) rotate(4deg); opacity: 1; } }
@keyframes m-fumaca { 0% { transform: scale(.2); opacity: 0; } 25% { opacity: .85; } 100% { transform: translate(var(--vento), -2.4rem) scale(1.3); opacity: 0; } }
@keyframes m-estala { 0% { transform: scale(0); opacity: 0; } 12%, 70% { transform: scale(1); opacity: 1; } 85%, 100% { transform: scale(1.1); opacity: 0; } }
/* balão de fala */
#mascote .balao { position: absolute; left: 50%; bottom: 29.7rem; z-index: 5; width: max-content; max-width: 24rem; padding: .5rem 1.3rem .6rem;
  border-radius: 1.5rem; background: #fff; color: #33253c; font-size: 1.5rem; line-height: 1.2; text-align: center; text-shadow: none; text-wrap: balance; box-shadow: 0 0 0 .16rem var(--cor), 0 .25rem .8rem #0006;
  opacity: 0; transform: translate(-50%, .8rem) scale(.8); transform-origin: 50% 110%; transition: opacity .18s, transform .3s cubic-bezier(.2, 1.7, .4, 1); }
#mascote .balao.longo { font-size: 1.2rem; padding: .4rem 1.2rem .45rem; } #mascote .balao.longo small { font-size: 1rem; }
#mascote .balao.on { opacity: 1; transform: translate(-50%, 0); }
#mascote .balao::after { content: ""; position: absolute; left: 50%; bottom: -.72rem; width: 1.2rem; height: 1.2rem; margin-left: -.6rem; background: #fff;
  transform: rotate(45deg); border-radius: 0 0 .3rem 0; box-shadow: .16rem .16rem 0 0 var(--cor); }
#mascote .balao div { overflow: hidden; text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow-wrap: anywhere; }
#mascote .balao small { display: block; font-size: 1.1rem; color: #8a5a9c; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
"""

JS = mascot_rig.JS + r"""
// ------------------------------------------------------------------------------ mascote
const FIGURA = {
  coracao: ["0 0 48 48", "M24 42C10 32 5 25 5 17 5 5 19 4 24 13 29 4 43 5 43 17 43 25 38 32 24 42Z"],
  brilho: ["0 0 24 24", "M12 0c1.2 7.5 4.5 10.8 12 12-7.5 1.2-10.8 4.5-12 12-1.2-7.5-4.5-10.8-12-12C7.5 10.8 10.8 7.5 12 0Z"],
  gota: ["0 0 24 32", "M12 0c5 8 10 13 10 20a10 10 0 0 1-20 0C2 13 7 8 12 0Z"],
  raiva: ["0 0 48 48", "M18 4q1 13-14 14M30 4q-1 13 14 14M4 30q14 0 14 14M44 30q-14 0-14 14"],
  nuvem: ["0 0 48 32", "M12 30a10 10 0 0 1-1-20 13 13 0 0 1 24-2 11 11 0 0 1 1 22Z"],
  zzz: ["0 0 24 24", "M4 4h16L5 20h16"],
  exclama: ["0 0 24 48", "M9 2h6l-1.5 28h-3ZM12 37a4.5 4.5 0 1 1-.01 0Z"]};
function solto(nome, x, y, tam, cor, mov, dura, espera, extra) {      // uma figurinha que voa em volta dele
  const svg = desenho("gift"), risco = nome === "raiva" || nome === "zzz";
  svg.setAttribute("viewBox", FIGURA[nome][0]);
  svg.firstChild.setAttribute("d", FIGURA[nome][1]);
  svg.firstChild.setAttribute("style", risco ? `fill:none;stroke:${cor};stroke-width:${nome === "zzz" ? 4 : 6};stroke-linecap:round;stroke-linejoin:round`
    : `fill:${cor};stroke:none`);
  svg.style.cssText = `left:${x}%;top:${y}%;width:${tam}rem;height:${tam}rem;--mov:m-${mov};--dura:${dura}s;--espera:${espera}s;${extra || ""}`;
  return svg;
}
const EFEITO = {
  feliz: () => [[4, 30, 2.2, 0], [78, 26, 2.8, .5], [86, 52, 1.8, 1], [0, 58, 1.7, 1.4]].map(([x, y, t, e]) => solto("brilho", x, y, t, "#FFD95C", "brilha", 1.8, e)),
  festa: () => Array.from({length: 26}, (_, i) => {
    const c = el("i"), dura = 2.4 + Math.random() * 1.8;
    c.style.cssText = `left:${Math.random() * 96}%;background:${FESTA[i % 5]};--dura:${dura}s;--espera:${-Math.random() * dura}s;` +
      `--vento:${Math.random() * 6 - 3}rem;--giro:${Math.random() * 1200 - 600}deg`;
    return c;
  }).concat([[2, 22, 2.6, 0], [80, 18, 3, .6]].map(([x, y, t, e]) => solto("brilho", x, y, t, "#FFF0A8", "brilha", 1.4, e))),
  apaixonado: () => [[6, 40, 2.4], [74, 34, 3], [88, 48, 2], [14, 24, 2], [64, 20, 2.3], [-2, 56, 1.8]].map(([x, y, t], i) =>
    solto("coracao", x, y, t, i % 2 ? "#FF7FAF" : "#FF3D74", "sobe", 2.6, i * .43, `--vento:${(i % 3 - 1) * 1.4}rem;--giro:${(i % 2 ? 1 : -1) * 16}deg`)),
  piscadinha: () => [solto("brilho", 66, 40, 2.6, "#FFD95C", "brilha", 1.5, .1), solto("coracao", 78, 34, 2, "#FF7FAF", "sobe", 2.4, .5, "--vento:1.4rem;--giro:14deg")],
  pedinte: () => [solto("brilho", 6, 44, 2, "#FFF0A8", "brilha", 1.9, .2), solto("brilho", 80, 40, 2.4, "#FFF0A8", "brilha", 1.9, .9)],
  surpreso: () => [solto("exclama", 70, 12, 4.2, "#FFD34D", "estala", 2.4, 0, "rotate:12deg"), solto("exclama", 78, 17, 3, "#FFD34D", "estala", 2.4, .12, "rotate:24deg")],
  triste: () => [solto("gota", 28.6, 56, 1.5, "#7CC8FF", "lagrima", 2.6, .3), solto("gota", 57, 57.5, 1.5, "#7CC8FF", "lagrima", 2.6, 1.5)],
  bravo: () => [solto("raiva", 67, 23, 3.6, "#FF3B3B", "pulsa", .7, 0), solto("nuvem", 4, 22, 2.6, "#E9E6F2", "fumaca", 1.2, 0, "--vento:-1.6rem"),
    solto("nuvem", 70, 14, 2.6, "#E9E6F2", "fumaca", 1.2, .6, "--vento:1.6rem")],
  dormindo: () => [[62, 24, 1.8], [68, 20, 2.4], [75, 15, 3]].map(([x, y, t], i) => solto("zzz", x, y, t, "#CFE3FF", "sobe", 4.2, i * 1.4, "--vento:2.4rem;--giro:12deg"))};
const EFEITO_V2 = {                            // [figurinhas, espera em ms]: o V2 atua com o corpo, precisa de menos coisa voando
  feliz: [EFEITO.feliz, 420], festa: [() => EFEITO.festa().filter((_, i) => i % 2 === 0), 420], apaixonado: [EFEITO.apaixonado, 420],
  surpreso: [EFEITO.surpreso, 60], dormindo: [EFEITO.dormindo, 5200]};
const SLOTS = ["costas", "roupa", "pescoco", "rosto", "cabeca"];
let boneco = null, sono = 0, relogioReacao = 0, relogioSono = 0, relogioEfeito = 0, reagindo = null;
const reacoes = [];
function camada(grupo, classe, arte) {
  const i = el("img", classe);
  if (arte) i.src = `/arte/m-${arte}.webp`; else i.hidden = true;
  grupo.append(i);
  return i;
}
function criaMascote() {
  const palco = $("#mascote"), pulo = el("div", "pulo"), ser = el("div", "ser"), tronco = el("div", "grupo tronco"), cabeca = el("div", "grupo cabeca");
  boneco = {caras: {}, itens: {}, balao: el("div", "balao"), efeito: el("div", "efeito")};
  boneco.itens.costas = camada(tronco, "costas");
  camada(tronco, "rabo", "rabo");
  camada(tronco, "", "corpo");
  boneco.itens.roupa = camada(tronco, "");
  boneco.capa = camada(tronco, "");
  boneco.itens.pescoco = camada(tronco, "");
  for (const nome of ["normal", "feliz", "festa", "apaixonado", "piscadinha", "pedinte", "surpreso", "triste", "bravo", "dormindo"])
    boneco.caras[nome] = camada(cabeca, "cara", "cara-" + nome);
  camada(cabeca, "pisca", "olhos-fechados");
  boneco.itens.rosto = camada(cabeca, "rosto");
  boneco.itens.cabeca = camada(cabeca, "chapeu");
  boneco.orelhas = camada(cabeca, "chapeu");
  ser.append(tronco, cabeca);
  pulo.append(ser);
  const chao = el("div", "chao");
  palco.append(chao, pulo, boneco.efeito, boneco.balao);
  boneco.vivo = gatoVivo(tela => palco.insertBefore(tela, boneco.efeito), (vivo, motivo) => {
    trocouGato(palco, vivo, motivo);
    if (!vivo) chao.style.cssText = "";
    efeitos(palco.dataset.cara);
  }, altura => { const k = 1 - Math.min(.55, altura / 260); chao.style.cssText = `transform:scale(${k});opacity:${k}`; });
  boneco.efeito.style.cssText = "inset:auto auto 0 50%;width:25rem;height:29.36rem;margin-left:-12.5rem";
  cara("normal");
}
function veste(img, arte, u) {
  const novo = arte ? `/arte/m-${arte}.webp` : "", cor = novo && u.color || "", chave = novo + cor;
  if ((img.dataset.arte || "") !== chave) {
    img.dataset.arte = chave;
    img.hidden = !novo;
    if (cor) fotoCor("m-" + arte, u.base, cor).then(c => c.toBlob(b => {
      if (!b || img.dataset.arte !== chave) return;
      const link = URL.createObjectURL(b);
      img.onload = img.onerror = () => URL.revokeObjectURL(link);
      img.src = link;
    }, "image/webp", .92), () => {});
    else if (novo) img.src = novo;
    else img.removeAttribute("src");
  }
  img.style.filter = novo && !cor && u.hue ? `hue-rotate(${u.hue}deg)` : "";
}
function vesteTudo(gato, look) {
  for (const s of SLOTS) veste(gato.itens[s], look[s] ? `${s}-${look[s].item}` : "", look[s]);
  gato.itens.cabeca.parentNode.classList.toggle("tampa", ehCapacete(look.cabeca));
  veste(gato.orelhas, look.cabeca && look.cabeca.item === "capacete-orelhas" ? "capacete-so-orelhas" : "", {});
  veste(gato.capa, look.costas && look.costas.item === "capa" ? "costas-capa-frente" : "", look.costas);
}
function cara(nome) {
  const palco = $("#mascote");
  for (const [n, i] of Object.entries(boneco.caras)) i.classList.toggle("on", n === nome);
  palco.dataset.cara = "";
  void palco.offsetWidth;                    // recomeça a animação mesmo se a expressão for igual
  palco.dataset.cara = nome;
  boneco.vivo.cara(nome);
  efeitos(nome);
}
function efeitos(nome) {
  const v2 = $("#mascote").dataset.modo !== "v1", [cria, espera] = v2 ? EFEITO_V2[nome] || [] : [EFEITO[nome], 0];
  clearTimeout(relogioEfeito);
  boneco.efeito.replaceChildren(...(cria && !espera ? cria() : []));
  if (cria && espera) relogioEfeito = setTimeout(() => boneco.efeito.replaceChildren(...cria()), espera);
}
function mascote(m) {
  $("#mascote").hidden = vista !== "mascote";
  if (vista !== "mascote") return;
  if (!boneco) criaMascote();
  poeVersao(boneco, $("#mascote"), m.version);
  vesteTudo(boneco, m.look);
  boneco.vivo.veste(m.look);
  sono = m.sleep;
  acordado();
}
function acordado() {                        // sem nada acontecendo na live por um tempo, ele dorme
  clearTimeout(relogioSono);
  if (!reagindo && $("#mascote").dataset.cara === "dormindo") cara("normal");
  if (sono) relogioSono = setTimeout(() => { if (!reagindo) cara("dormindo"); }, sono * 60000);
}
function fala(r) {
  const b = boneco.balao;
  b.classList.toggle("on", !!r.text);
  b.classList.toggle("longo", r.text.length > 28);
  if (r.text) b.replaceChildren(el("div", "", r.text), ...(r.detail ? [el("small", "", r.detail)] : []));
}
function reagir(r) {
  if (vista !== "mascote" || !boneco) return;
  acordado();
  if (reagindo && r.key && r.key === reagindo.key) {                 // o combo cresceu: troca o texto sem recomeçar
    const outra = r.face !== reagindo.face;
    Object.assign(reagindo, r);
    if (outra) cara(r.face);
    fala(r);
    espera();
    return;
  }
  const igual = reacoes.find(x => x.key && x.key === r.key);
  if (igual) { Object.assign(igual, r); return; }
  if (reacoes.length >= 4) reacoes.shift();                          // chuva de presentes: fica com os mais novos
  reacoes.push(r);
  if (!reagindo) proxima();
}
function espera() {
  clearTimeout(relogioReacao);
  relogioReacao = setTimeout(proxima, 1000 * (reacoes.length > 1 ? Math.min(3, reagindo.seconds) : reagindo.seconds));
}
function proxima() {
  reagindo = reacoes.shift() || null;
  if (!reagindo) { boneco.balao.classList.remove("on"); cara("normal"); acordado(); return; }
  cara(reagindo.face);
  fala(reagindo);
  espera();
}
"""
