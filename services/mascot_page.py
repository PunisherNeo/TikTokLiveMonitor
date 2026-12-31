"""O pedaço da página do overlay com o mascote: balão, efeitos e fila de reações. O gatinho vem de
services/mascot_rig.py. Tudo em porcentagem do desenho (860 x 1010)."""
from services import mascot_rig

CSS = r"""
/* ------------------------------------------------------------------------------ mascote */
html[data-v=mascote] { font-size: min(4vw, 100vh / 35); }                     /* 500 x 700 */
#mascote { position: absolute; inset: 0; font-family: Fredoka, "Segoe UI", "Noto Sans", sans-serif; font-weight: 600; }
#mascote .chao { position: absolute; left: 16%; bottom: -.1rem; width: 52%; height: 1.5rem; border-radius: 50%;
  background: radial-gradient(closest-side, #0007, transparent); }
/* ele é desenhado numa tela só; sobra espaço em cima para o pulo */
#mascote canvas.vivo { position: absolute; left: 50%; bottom: 0; width: 25rem; height: 35rem; margin-left: -12.5rem;
  filter: drop-shadow(0 0 .09rem #fffa) drop-shadow(0 .1rem .3rem #0006); }
/* o que voa em volta */
#mascote .efeito { position: absolute; inset: 0; z-index: 4; pointer-events: none; }
#mascote .efeito svg { position: absolute; overflow: visible; filter: drop-shadow(0 0 .06rem #0008); animation: var(--mov) var(--dura) var(--espera) ease-out infinite backwards; }
#mascote .efeito i { position: absolute; top: -4%; width: .42rem; height: .75rem; border-radius: .1rem; animation: m-confete var(--dura) var(--espera) linear infinite backwards; }
@keyframes m-confete { 0% { transform: none; opacity: 0; } 8%, 82% { opacity: 1; } 100% { transform: translate(var(--vento), 27rem) rotate(var(--giro)); opacity: 0; } }
@keyframes m-sobe { 0% { transform: scale(.3); opacity: 0; } 15% { opacity: 1; transform: scale(1); } 100% { transform: translate(var(--vento), -8rem) rotate(var(--giro)); opacity: 0; } }
@keyframes m-brilha { 0%, 100% { transform: scale(0); opacity: 0; } 40%, 60% { transform: scale(1) rotate(20deg); opacity: 1; } }
@keyframes m-estala { 0% { transform: scale(0); opacity: 0; } 12%, 70% { transform: scale(1); opacity: 1; } 85%, 100% { transform: scale(1.1); opacity: 0; } }
/* balão de fala */
#mascote .balao { position: absolute; left: 50%; bottom: 22.7rem; z-index: 5; width: max-content; min-width: 7rem; max-width: 24rem; padding: .5rem 1.3rem .6rem;
  border-radius: 1.5rem; background: #fff; color: #33253c; font-size: 1.5rem; line-height: 1.2; text-align: center; text-shadow: none; text-wrap: balance; box-shadow: 0 0 0 .16rem var(--cor), 0 .25rem .8rem #0006;
  opacity: 0; transform: translate(-50%, .8rem) scale(.8); transform-origin: 50% 110%; transition: opacity .18s, transform .3s cubic-bezier(.2, 1.7, .4, 1), bottom .25s; }
#mascote .balao.longo { font-size: 1.2rem; padding: .4rem 1.2rem .45rem; } #mascote .balao.longo small { font-size: 1rem; }
#mascote .balao.on { opacity: 1; transform: translate(-50%, 0); }
#mascote .balao::after { content: ""; position: absolute; left: calc(50% - 1.5rem); bottom: -.72rem; width: 1.2rem; height: 1.2rem; margin-left: -.6rem; background: #fff;
  transform: rotate(45deg); border-radius: 0 0 .3rem 0; box-shadow: .16rem .16rem 0 0 var(--cor); }
#mascote .balao div { overflow: hidden; text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow-wrap: anywhere; }
#mascote .balao small { display: block; font-size: 1.1rem; color: #8a5a9c; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
"""

JS = mascot_rig.JS + r"""
// ------------------------------------------------------------------------------ mascote
const FIGURA = {
  coracao: ["0 0 48 48", "M24 42C10 32 5 25 5 17 5 5 19 4 24 13 29 4 43 5 43 17 43 25 38 32 24 42Z"],
  brilho: ["0 0 24 24", "M12 0c1.2 7.5 4.5 10.8 12 12-7.5 1.2-10.8 4.5-12 12-1.2-7.5-4.5-10.8-12-12C7.5 10.8 10.8 7.5 12 0Z"],
  zzz: ["0 0 24 24", "M4 4h16L5 20h16"],
  exclama: ["0 0 24 48", "M9 2h6l-1.5 28h-3ZM12 37a4.5 4.5 0 1 1-.01 0Z"]};
function solto(nome, x, y, tam, cor, mov, dura, espera, extra) {      // uma figurinha que voa em volta dele
  const svg = desenho("gift"), risco = nome === "zzz";
  svg.setAttribute("viewBox", FIGURA[nome][0]);
  svg.firstChild.setAttribute("d", FIGURA[nome][1]);
  svg.firstChild.setAttribute("style", risco ? `fill:none;stroke:${cor};stroke-width:4;stroke-linecap:round;stroke-linejoin:round`
    : `fill:${cor};stroke:none`);
  svg.style.cssText = `left:${x}%;top:${y}%;width:${tam}rem;height:${tam}rem;--mov:m-${mov};--dura:${dura}s;--espera:${espera}s;${extra || ""}`;
  return svg;
}
const EFEITO = {                               // [figurinhas, espera em ms]: ele atua com o corpo, precisa de pouca coisa voando
  feliz: [() => [[4, 30, 2.2, 0], [78, 26, 2.8, .5], [86, 52, 1.8, 1], [0, 58, 1.7, 1.4]].map(([x, y, t, e]) => solto("brilho", x, y, t, "#FFD95C", "brilha", 1.8, e)), 420],
  festa: [() => Array.from({length: 13}, (_, i) => {
    const c = el("i"), dura = 2.4 + Math.random() * 1.8;
    c.style.cssText = `left:${Math.random() * 96}%;background:${FESTA[i * 2 % 5]};--dura:${dura}s;--espera:${-Math.random() * dura}s;` +
      `--vento:${Math.random() * 6 - 3}rem;--giro:${Math.random() * 1200 - 600}deg`;
    return c;
  }).concat(solto("brilho", 2, 22, 2.6, "#FFF0A8", "brilha", 1.4, 0)), 420],
  apaixonado: [() => [[6, 40, 2.4], [74, 34, 3], [88, 48, 2], [14, 24, 2], [64, 20, 2.3], [-2, 56, 1.8]].map(([x, y, t], i) =>
    solto("coracao", x, y, t, i % 2 ? "#FF7FAF" : "#FF3D74", "sobe", 2.6, i * .43, `--vento:${(i % 3 - 1) * 1.4}rem;--giro:${(i % 2 ? 1 : -1) * 16}deg`)), 420],
  surpreso: [() => [solto("exclama", 70, 12, 4.2, "#FFD34D", "estala", 2.4, 0, "rotate:12deg"), solto("exclama", 78, 17, 3, "#FFD34D", "estala", 2.4, .12, "rotate:24deg")], 60],
  dormindo: [() => [[62, 24, 1.8], [68, 20, 2.4], [75, 15, 3]].map(([x, y, t], i) => solto("zzz", x, y, t, "#CFE3FF", "sobe", 4.2, i * 1.4, "--vento:2.4rem;--giro:12deg")), 5200]};
const PULO = {festa: 1.3, surpreso: .8, feliz: .3, raio: 1.3, luva: .9, musica: .7, martelo: .5};                  // folga do balão, em rem, para ele não bater a cabeça
let boneco = null, sono = 0, relogioReacao = 0, relogioSono = 0, relogioEfeito = 0, reagindo = null;
const reacoes = [];
function criaMascote() {
  const palco = $("#mascote"), chao = el("div", "chao");
  boneco = {balao: el("div", "balao"), efeito: el("div", "efeito"), chapeu: "", topo: 0};
  palco.append(chao, boneco.efeito, boneco.balao);
  boneco.vivo = gatoVivo(tela => palco.insertBefore(tela, boneco.efeito),
    altura => { const k = 1 - Math.min(.55, altura / 260); chao.style.cssText = `transform:scale(${k});opacity:${k}`; });
  boneco.efeito.style.cssText = "inset:auto auto 0 50%;width:25rem;height:29.36rem;margin-left:-12.5rem";
  cara("normal");
}
function cara(nome) {
  $("#mascote").dataset.cara = nome;
  boneco.vivo.cara(nome);
  poeBalao();
  const [cria, espera] = EFEITO[nome] || [];
  clearTimeout(relogioEfeito);
  boneco.efeito.replaceChildren();
  if (cria) relogioEfeito = setTimeout(() => boneco.efeito.replaceChildren(...cria()), espera);
}
function poeBalao() {                         // logo acima das orelhas ou do chapéu, o que for mais alto
  boneco.balao.style.bottom = `${Math.max(22.7, boneco.topo + 1.2) + (PULO[$("#mascote").dataset.cara] || 0)}rem`;
}
function medeChapeu(item) {                    // a altura vem da própria imagem: serve para qualquer chapéu novo
  if (boneco.chapeu === item) return;
  boneco.chapeu = item;
  boneco.topo = 0;
  poeBalao();
  if (item) fotoArte("m-cabeca-" + item).then(img => {
    if (boneco.chapeu !== item) return;
    const c = el("canvas"), x = c.getContext("2d"), [l, a] = [c.width, c.height] = [86, 101];
    x.drawImage(img, 0, 0, l, a);
    const i = x.getImageData(0, 0, l, a).data.findIndex((v, k) => k % 4 === 3 && v > 90);
    if (i >= 0) boneco.topo = (a - Math.floor(i / 4 / l)) * 25 / l;
    poeBalao();
  }, () => {});
}
function mascote(m) {
  $("#mascote").hidden = vista !== "mascote";
  if (vista !== "mascote") return;
  if (!boneco) criaMascote();
  boneco.vivo.veste(m.look);
  boneco.vivo.manias(m.habits, m.every);
  medeChapeu(m.look.cabeca ? m.look.cabeca.item : "");
  boneco.vivo.abre();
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
  if (r.power) {                                                     // poder da batalha: passa na frente e aparece inteiro
    const outro = reacoes.find(x => x.power && x.face === r.face), i = reacoes.findIndex(x => !x.power);
    if (outro) Object.assign(outro, r); else reacoes.splice(i < 0 ? reacoes.length : i, 0, r);
    if (!reagindo || !reagindo.power && !reagindo.result) proxima(); // não corta outro poder nem a comemoração da vitória
    return;
  }
  if (r.result) {                                                    // a batalha acabou: o resultado vem logo depois da cena atual
    reacoes.splice(0, reacoes.length, r, ...reacoes.filter(x => !x.power));
    if (!reagindo || !reagindo.power) proxima();
    return;
  }
  const igual = reacoes.find(x => x.key && x.key === r.key);
  if (igual) { Object.assign(igual, r); return; }
  if (reacoes.length >= 4) reacoes.splice(Math.max(0, reacoes.findIndex(x => !x.power)), 1);      // chuva de presentes: fica com os mais novos
  reacoes.push(r);
  if (!reagindo || reagindo.habit) proxima();                        // uma mania não segura o agradecimento
}
function espera() {
  clearTimeout(relogioReacao);
  relogioReacao = setTimeout(proxima, 1000 * (reacoes.length > 1 && !reagindo.power ? Math.min(3, reagindo.seconds) : reagindo.seconds));
}
function proxima() {
  reagindo = reacoes.shift() || null;
  if (!reagindo) { boneco.balao.classList.remove("on"); cara("normal"); acordado(); return; }
  cara(reagindo.face);
  fala(reagindo);
  espera();
}
"""
