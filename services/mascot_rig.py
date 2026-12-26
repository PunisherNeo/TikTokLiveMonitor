"""O mascote: um gatinho articulado, desenhado com WebGL, que respira, olha em volta e atua em cada reação.

`Gatinho(tela, arte)` é o motor: malhas que dobram, molas e o rosto redesenhado a cada quadro. A atuação de cada
expressão está em CENA (funções do tempo em segundos). `gatoVivo` põe o motor numa caixa da página. Se o computador for
lento, ele desenha com menos pontos; se não der mesmo (sem WebGL, placa reiniciada), deixa uma foto parada, com as roupas.
As peças ficam em assets/overlay/mascote/v2, geradas por tools/mascote/gatinho.py e tools/mascote/pata.py."""

PIECES = ("tronco", "corpo", "rabo", "cabeca", "pernas", "bracos", "palma") + tuple(
    f"{name}{eye}" for name in ("iris", "pupila", "branco", "moldurac", "moldurab") for eye in (0, 1))

# Medidas dos olhos no desenho (saída de tools/mascote/gatinho.py): contorno, íris, pupila e moldura.
EYES = """[{"x":150.97,"y":277.4,"rx":46.5,"ry":45.16,"topo":[0.122,0.069,0.012,-0.04,-0.089,-0.138,-0.187,-0.235,-0.282,-0.33,-0.379,-0.427,-0.475,-0.521,-0.566,-0.609,-0.651,-0.691,-0.727,-0.76,-0.791,-0.818,-0.844,-0.868,-0.891,-0.91,-0.929,-0.945,-0.96,-0.972,-0.982,-0.99,-0.995,-0.999,-1.0,-0.999,-0.995,-0.987,-0.976,-0.963,-0.947,-0.93,-0.909,-0.885,-0.858,-0.829,-0.798,-0.766,-0.731,-0.692,-0.648,-0.602,-0.555,-0.507,-0.454,-0.395,-0.331,-0.265,-0.201,-0.134,-0.056,0.032,0.116,0.193,0.257],"base":[0.142,0.196,0.252,0.303,0.351,0.397,0.443,0.488,0.533,0.577,0.621,0.664,0.705,0.745,0.781,0.815,0.845,0.872,0.896,0.918,0.938,0.956,0.97,0.982,0.99,0.996,0.998,1.0,1.0,1.0,1.0,1.0,1.0,0.999,0.999,0.998,0.996,0.994,0.99,0.986,0.983,0.979,0.975,0.971,0.967,0.963,0.959,0.953,0.945,0.935,0.922,0.907,0.888,0.867,0.843,0.817,0.787,0.752,0.713,0.667,0.615,0.553,0.476,0.375,0.293],"bx":86,"by":213,"ix":164.0,"iy":277.2,"r":43.4,"px":164.6,"py":279.0,"prx":30.4,"pry":32.6,"mx":66,"my":197,"mw":168,"mh":160},{"x":333.03,"y":290.66,"rx":47.54,"ry":45.8,"topo":[0.297,0.222,0.116,0.023,-0.048,-0.112,-0.177,-0.242,-0.303,-0.358,-0.409,-0.459,-0.51,-0.559,-0.605,-0.647,-0.687,-0.727,-0.764,-0.799,-0.831,-0.859,-0.884,-0.908,-0.929,-0.948,-0.965,-0.978,-0.989,-0.997,-1.0,-0.998,-0.993,-0.984,-0.975,-0.964,-0.954,-0.942,-0.93,-0.916,-0.901,-0.883,-0.863,-0.839,-0.813,-0.784,-0.753,-0.72,-0.686,-0.65,-0.612,-0.573,-0.533,-0.491,-0.447,-0.402,-0.359,-0.316,-0.274,-0.232,-0.189,-0.143,-0.09,-0.024,0.059],"base":[0.328,0.386,0.441,0.487,0.526,0.56,0.59,0.618,0.643,0.667,0.69,0.712,0.733,0.751,0.768,0.783,0.796,0.808,0.819,0.83,0.84,0.851,0.862,0.873,0.885,0.897,0.908,0.92,0.932,0.944,0.955,0.966,0.976,0.985,0.992,0.997,1.0,1.0,0.998,0.993,0.985,0.975,0.962,0.945,0.926,0.904,0.879,0.852,0.824,0.793,0.76,0.726,0.689,0.65,0.609,0.566,0.523,0.478,0.434,0.389,0.345,0.299,0.248,0.184,0.106],"bx":269,"by":226,"ix":320.6,"iy":288.6,"r":42.8,"px":320.4,"py":288.6,"prx":29.8,"pry":32.0,"mx":249,"my":210,"mw":168,"mh":160}]"""

ENGINE = r"""
// Gatinho articulado: malhas que dobram (WebGL), física de molas e um rosto desenhado a cada quadro.
// Coordenadas: o desenho em repouso tem 860 x 1010; o chão fica em y = 985.
const CASCO = [[0, 100], [0, 47.3], [14.2, 47.3], [16.5, 40], [22, 34], [32, 31], [43, 29], [55, 31], [66, 36], [73.3, 42], [74.5, 47], [74.5, 50.9], [100, 50.9], [100, 100]];        // o que aparece da cabeça com o capacete (%)
function Gatinho(tela, arte, opcoes) {
"use strict";
const LW = 860, LH = 1010, ALTO = 1204, CHAO = 985, EIXO = 370, PI = Math.PI;
const {sin, cos, abs, min, max, exp, sqrt, floor, hypot} = Math;
const lim = (x, a, b) => x < a ? a : x > b ? b : x, mix = (a, b, t) => a + (b - a) * t;
const sv = (a, b, x) => { const t = lim((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const janela = (t, a, b, e = .1) => sv(a, a + e, t) * (1 - sv(b - e, b, t));       // 0 -> 1 -> 0 entre a e b
let semente = (opcoes && opcoes.semente) || (Math.random() * 1e9 | 0);
const acaso = () => { semente = semente * 1664525 + 1013904223 | 0; return (semente >>> 0) / 4294967296; };
const onda = (t, s) => (sin(t * 1.0 + s) + sin(t * 1.73 + s * 2.1) * .6 + sin(t * 2.61 + s * .7) * .35) / 1.95;   // balanço sem repetição visível

// ---------------------------------------------------------------- placa de vídeo
const gl = tela.getContext("webgl2", {alpha: true, premultipliedAlpha: true, antialias: true, preserveDrawingBuffer: !!(opcoes && opcoes.fotos)})
  || tela.getContext("webgl", {alpha: true, premultipliedAlpha: true, antialias: true});
if (!gl) return null;
const VS = `
attribute vec2 p, t; uniform float grupo, orelhas; uniform vec4 tronco, tronco2, cab, cab2, ore, ore2; uniform vec3 mundo; varying vec2 uv;
vec2 gira(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(v.x*c - v.y*s, v.x*s + v.y*c); }
vec2 orelha(vec2 p, vec2 b, vec2 tip, float ang, float dobra, float sg) {
  vec2 v = tip - b; float L = length(v), k = dot(p - b, v)/(L*L); vec2 n = vec2(-v.y, v.x)/L; float lado = dot(p - b, n);
  float w = smoothstep(-.28, .66, k)*(1. - smoothstep(60., 112., abs(lado)));
  if ((p.x - 370.)*sg < 0.) return p;
  vec2 q = b + v*k*(1. - dobra*.40*w) + n*lado*(1. - dobra*.12*w);
  return b + gira(q - b, ang*w*sg);
}
vec2 corpo(vec2 p) {                          // tronco: x inclina, y torce, z respira, w arrepia
  float h = clamp((985. - p.y)/430., 0., 1.25), k = h*h*(3. - 2.*min(h, 1.));
  vec2 d = (p - vec2(370., 745.))/vec2(190., 150.); float peito = exp(-dot(d, d));
  p.x += (p.x - 370.)*tronco.z*peito*.95; p.y -= tronco.z*95.*k;
  p.x += tronco.x*k; p.y += tronco.y*(p.x - 370.)*k;
  float borda = smoothstep(40., 170., abs(p.x - 370.))*(1. - smoothstep(900., 985., p.y));
  p.x += (p.x - 370.)*tronco.w*(.075 + .012*sin(p.y*.55))*borda; 
  return vec2(370. + (p.x - 370.)*tronco2.x, 985. + (p.y - 985.)*tronco2.y);
}
vec2 cabeca(vec2 p) {                         // cab: guinada, inclinação, giro, escala; cab2: x, y, queixo, bochecha
  if (orelhas > .5) { p.y += ore2.z; p = orelha(p, vec2(252., 408.), vec2(202., 254.), ore.x, ore.z, -1.); p = orelha(p, vec2(522., 426.), vec2(604., 284.), ore.y, ore.w, 1.); p.y -= ore2.z; }
  float d = (p.x - 367.)/95.;                // (pow com base negativa dá resultados diferentes em cada placa)
  float q = exp(-d*d)*smoothstep(598., 655., p.y); p.y += cab2.z*q;
  vec2 e = vec2(abs(p.x - 367.) - 95., p.y - 590.)/vec2(62., 42.); float b = exp(-dot(e, e)); p += vec2(sign(p.x - 367.)*.45, -1.)*cab2.w*b;
  float sx = sign(p.x - 367.), ax = abs(p.x - 367.);
  vec2 t = (vec2(ax, p.y) - vec2(58., 470.))/vec2(50., 36.); p += vec2(-sx*.5, 1.)*ore2.x*exp(-dot(t, t));
  vec2 a = (vec2(ax, p.y) - vec2(36., 588.))/vec2(32., 22.); p += vec2(sx*.35, -1.)*ore2.y*exp(-dot(a, a));
  vec2 c = vec2(368., 535.), v = p - c, r = v/vec2(255., 215.); float m = max(0., 1. - dot(r, r));
  vec2 f = (p - vec2(367., 588.))/vec2(70., 48.);
  float z = 165.*pow(m, .7) + 34.*exp(-dot(f, f)) - 55.*(1. - smoothstep(-300., -110., v.y));
  if (ore2.w > .5) { vec2 h = (p - vec2(381., 440.))/vec2(300., 270.); z = 178.*pow(max(0., 1. - dot(h, h)), .62); }        // capacete: casco liso, que não entorta
  float cy = cos(cab.x), sy = sin(cab.x), cp = cos(cab.y), sp = sin(cab.y);
  float z2 = z*cy - v.x*sy; v = vec2(v.x*cy + z*sy, v.y*cp + z2*sp); v *= cab.w*(1. + z2*.00022);
  vec2 o = vec2(368., 668.); return o + gira(c + v - o, cab.z) + cab2.xy;
}
void main() {
  vec2 q = grupo > .5 ? cabeca(p) : corpo(p); q.y += mundo.x; q = vec2(q.x + mundo.y, q.y);
  uv = t/vec2(860., 1010.);
  gl_Position = vec4(q.x/430. - 1., 1. - (q.y + 194.)/602., 0., 1.);
}`;
const FS = `precision highp float; varying vec2 uv; uniform sampler2D img, masc; uniform vec4 usa; uniform mat3 cor; uniform vec4 caixa;
void main() { vec2 u = (uv - caixa.xy)/caixa.zw; if (u.x < 0. || u.y < 0. || u.x > 1. || u.y > 1.) discard; vec4 c = texture2D(img, u); 
  if (usa.w > .5) c.rgb = clamp(cor*c.rgb, 0., c.a);
  if (usa.z > .5) c *= dot(texture2D(masc, uv).rgb, vec3(usa.xy, usa.z - 1.)); gl_FragColor = c; }`;
function monta(tipo, fonte) { const s = gl.createShader(tipo); gl.shaderSource(s, fonte); gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; }
const prog = gl.createProgram();
gl.attachShader(prog, monta(gl.VERTEX_SHADER, VS)); gl.attachShader(prog, monta(gl.FRAGMENT_SHADER, FS));
gl.bindAttribLocation(prog, 0, "p"); gl.bindAttribLocation(prog, 1, "t"); gl.linkProgram(prog); gl.useProgram(prog);
const U = {}; for (const n of ["grupo", "orelhas", "tronco", "tronco2", "cab", "cab2", "ore", "ore2", "mundo", "img", "masc", "usa", "cor", "caixa"]) U[n] = gl.getUniformLocation(prog, n);
gl.uniform1i(U.img, 0); gl.uniform1i(U.masc, 1);
gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.enableVertexAttribArray(0); gl.enableVertexAttribArray(1);
const maior = typeof WebGL2RenderingContext !== "undefined" && gl instanceof WebGL2RenderingContext;
function textura(fonte, antiga, mip = true) {
  const x = antiga || gl.createTexture(); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, x);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, fonte);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  if (mip && maior) gl.generateMipmap(gl.TEXTURE_2D);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, mip && maior ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR); return x;
}
function malha(nx, ny, ponto) {               // ponto(u, v) -> [x, y]; devolve triângulos com posição e textura
  const n = (nx + 1) * (ny + 1), t = new Float32Array(n * 2), ind = new Uint16Array(nx * ny * 6); let k = 0;
  for (let j = 0; j <= ny; j++) for (let i = 0; i <= nx; i++) { const q = ponto(i / nx, j / ny); t[k++] = q[0]; t[k++] = q[1]; }
  k = 0; for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { const a = j * (nx + 1) + i, b = a + nx + 1; ind.set([a, b, a + 1, a + 1, b, b + 1], k); k += 6; }
  const m = {n: ind.length, p: gl.createBuffer(), t: gl.createBuffer(), i: gl.createBuffer(), rest: t};
  gl.bindBuffer(gl.ARRAY_BUFFER, m.p); gl.bufferData(gl.ARRAY_BUFFER, t, gl.DYNAMIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER, m.t); gl.bufferData(gl.ARRAY_BUFFER, t, gl.STATIC_DRAW);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, m.i); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, ind, gl.STATIC_DRAW); return m;
}
const SOBE = 60;        // quanto as orelhas sobem para passar pelo capacete
const GRADE = malha(56, 66, (u, v) => [u * LW, v * LH]);
const ID = new Float32Array([1, 0, 0, 0, 1, 0, 0, 0, 1]);
function matiz(g) {                            // a mesma conta do hue-rotate do CSS
  const a = g * PI / 180, c = cos(a), s = sin(a);
  return new Float32Array([.213 + c * .787 - s * .213, .213 - c * .213 + s * .143, .213 - c * .213 - s * .787, .715 - c * .715 - s * .715, .715 + c * .285 + s * .14, .715 - c * .715 + s * .715,
    .072 - c * .072 + s * .928, .072 - c * .072 - s * .283, .072 + c * .928 + s * .072]);
}
function pinta(tex, m, grupo, o = {}) {
  if (!tex) return;
  gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.uniform1f(U.grupo, grupo); gl.uniform1f(U.orelhas, o.orelhas ? 1 : 0);
  if (o.peso) gl.uniform4f(U.usa, o.peso[0], o.peso[1], 1 + o.peso[2], o.cor ? 1 : 0); else gl.uniform4f(U.usa, o.masc === 0 ? 1 : 0, o.masc === 1 ? 1 : 0, o.masc === undefined ? 0 : 1, o.cor ? 1 : 0);
  gl.uniformMatrix3fv(U.cor, false, o.cor || ID); gl.uniform4fv(U.caixa, o.caixa || [0, 0, 1, 1]);
  gl.bindBuffer(gl.ARRAY_BUFFER, m.p); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  gl.bindBuffer(gl.ARRAY_BUFFER, m.t); gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 0, 0);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, m.i); gl.drawElements(gl.TRIANGLES, m.n, gl.UNSIGNED_SHORT, 0);
}

// ---------------------------------------------------------------- tiras que dobram: rabo e patas da frente
function suave(p, n) {                         // Catmull-Rom com pontos igualmente espaçados
  const q = [], at = i => p[lim(i, 0, p.length - 1)];
  for (let i = 0; i < p.length - 1; i++) for (let k = 0; k < 16; k++) {
    const t = k / 16, [a, b, c, d] = [at(i - 1), at(i), at(i + 1), at(i + 2)];
    q.push([0, 1].map(e => .5 * (2 * b[e] + (c[e] - a[e]) * t + (2 * a[e] - 5 * b[e] + 4 * c[e] - d[e]) * t * t + (3 * b[e] - a[e] - 3 * c[e] + d[e]) * t ** 3)));
  }
  q.push(p[p.length - 1]);
  const L = [0]; for (let i = 1; i < q.length; i++) L.push(L[i - 1] + hypot(q[i][0] - q[i - 1][0], q[i][1] - q[i - 1][1]));
  const r = []; let j = 0;
  for (let i = 0; i <= n; i++) { const s = L[L.length - 1] * i / n; while (j < L.length - 2 && L[j + 1] < s) j++;
    const f = (s - L[j]) / max(1e-6, L[j + 1] - L[j]); r.push([mix(q[j][0], q[j + 1][0], f), mix(q[j][1], q[j + 1][1], f)]); }
  return r;
}
function tira(pontos, meia, n, m) {
  const c = suave(pontos.map(([x, y]) => [x + 130, y + 240]), n), seg = [], ang = [];
  for (let i = 0; i < n; i++) { const dx = c[i + 1][0] - c[i][0], dy = c[i + 1][1] - c[i][1]; seg.push(hypot(dx, dy)); ang.push(Math.atan2(dy, dx)); }
  const normal = i => { const a = i === 0 ? ang[0] : i === n ? ang[n - 1] : (ang[i - 1] + ang[i]) / 2; return [-sin(a), cos(a)]; };
  const larg = i => typeof meia === "function" ? meia(i / n) : [meia, meia];
  const g = malha(m, n, (u, v) => { const i = Math.round(v * n), N = normal(i), w = larg(i), d = mix(-w[0], w[1], u); return [c[i][0] + N[0] * d, c[i][1] + N[1] * d]; });
  const pos = new Float32Array(g.rest.length);
  g.dobra = (giro, estica, dx = 0, dy = 0, fina = 0) => {    // giro(s): quanto a direção mudou naquele ponto; estica(s): comprimento
    let x = c[0][0] + dx, y = c[0][1] + dy, k = 0; const A = ang.map((a, i) => a + giro((i + .5) / n));
    for (let i = 0; i <= n; i++) {
      const a = i === 0 ? A[0] : i === n ? A[n - 1] : (A[i - 1] + A[i]) / 2, w = larg(i), f = 1 - fina * sv(.05, .45, i / n) * (1 - sv(.62, .85, i / n) * .6);
      for (let j = 0; j <= m; j++) { const d = mix(-w[0], w[1], j / m) * f; pos[k++] = x - sin(a) * d; pos[k++] = y + cos(a) * d; }
      if (i < n) { const L = seg[i] * estica((i + .5) / n); x += cos(A[i]) * L; y += sin(A[i]) * L; }
    }
    gl.bindBuffer(gl.ARRAY_BUFFER, g.p); gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos); return [x, y];
  };
  return g;
}
const RABO = tira([[405, 704], [440, 697], [474, 684], [503, 660], [519, 625], [518, 588], [513, 552], [519, 517], [538, 493], [566, 484], [594, 496], [604, 508]], s => [44, mix(44, 40, s)], 34, 6);
const PATA = [tira([[172, 528], [178, 575], [189, 630], [196, 690], [195, 725], [194, 756]], 66, 22, 6),
  tira([[316, 528], [308, 575], [292, 630], [282, 690], [281, 725], [281, 756]], 68, 22, 6)];

// ---------------------------------------------------------------- pata erguida: ombro, cotovelo e punho em três dimensões, vistos de frente
const OSSO = [{s: -1, S: [302, 768], E: [317, 848], W: [327, 932], P: [322, 961], x: [276, 362.5]}, {s: 1, S: [446, 768], E: [427, 848], W: [416, 932], P: [410, 963], x: [361, 466]}];
const BRACO = OSSO.map(o => ({cima: malha(6, 8, (u, v) => [o.E[0] + mix(-62, 62, u), mix(766, 866, v)]), pata: malha(8, 12, (u, v) => [mix(o.x[0], o.x[1], u), mix(910, 994, v)]), palma: malha(8, 8, (u, v) => [u * 112, v * 116]),
  baixo: malha(6, 16, (u, v) => { const y = mix(796, 950, v), q = (y - o.E[1]) / 84; return [mix(o.E[0], o.W[0], q) + mix(-1, 1, u) * mix(56, 45, lim(q, 0, 1)), y]; })}));
function molda(m, f) { const n = m.rest.length, p = m.pos || (m.pos = new Float32Array(n)); for (let k = 0; k < n; k += 2) { const q = f(m.rest[k], m.rest[k + 1]); p[k] = q[0]; p[k + 1] = q[1]; } gl.bindBuffer(gl.ARRAY_BUFFER, m.p); gl.bufferSubData(gl.ARRAY_BUFFER, 0, p); }
function braco(i) {                            // devolve quanto aparece da pata de frente e da palma
  const o = OSSO[i], l = "ED"[i], B = BRACO[i], s = o.s, L = lim(M["le" + l].x, 0, 1.1), a1 = .42 * L, a2 = max(0, M["an" + l].x), a3 = PI / 2 + M["pi" + l].x, lam = M["gi" + l].x, solto = 1 - sv(0, .9, a2), up = sv(1.27, 2.17, a3);
  const S = [o.S[0] + s * 4 * L, o.S[1] - 7 * L], E = [o.E[0] + s * 13 * L, S[1] + 80 * cos(a1)], zE = 80 * sin(a1), dx = (o.W[0] - o.E[0]) * solto + s * 90 * sin(lam) * sv(.5, 1.7, a2), dy = 84 * cos(a2) * mix(1, cos(lam), 1 - solto), zW = zE + 84 * sin(a2), W = [E[0] + dx, E[1] + dy], pz = z => 1 + z * .0014;
  molda(B.cima, (x, y) => { const q = (y - o.S[1]) / 80; return [x + mix(S[0] - o.S[0], E[0] - o.E[0], q), y + mix(S[1] - o.S[1], E[1] - o.E[1], q)]; });
  const f = Math.atan2(dx - (o.W[0] - o.E[0]) * solto, abs(dy) + 42 * abs(sin(a2)) + 1), c0 = cos(f), c1 = -sin(f) * lim(dy / 25, -1, 1), kc = lim(dy / 84 / .35, -1, 1) * mix(1, .92, min(1, L));
  molda(B.baixo, (x, y) => { const r = y - o.E[1], q = r / 84, u = (x - mix(o.E[0], o.W[0], q)) * mix(pz(zE), pz(zW) * mix(1, .88, min(1, L)), lim(q, 0, 1)); return [E[0] + (q < 0 ? mix(dx * q * lim(dy / 60, -1, 1) * lim(dy / 60, -1, 1), dx * q, solto) : dx * q) + c0 * u, E[1] + (q < 0 ? r * kc : dy * q) + c1 * u]; });
  const rot = s * lam * up * 1.05 + s * M["gp" + l].x, cr = cos(rot), sr = sin(rot), ox = (o.P[0] - o.W[0]) * solto, oy = 26 * cos(a3) + (o.P[1] - o.W[1]) * sin(a3), p = pz(zW + 24 * sin(a3) - 24 * solto * (1 - L)), C = [W[0] + ox * cr - oy * sr, W[1] + ox * sr + oy * cr];
  const hy = a3 < PI / 2 ? mix(1.24, 1, sin(a3)) : 1 - .12 * sv(PI / 2, PI, a3), junta = (1 - sv(1.62, 2.1, a3)) * (1 - .85 * sv(.55, 1.15, a2)), P1 = mix(1, p, min(1, L * 1.5));
  molda(B.pata, (x, y) => { const X = (x - o.P[0]) * P1, Y = ((y < 937 ? 937 + (y - 937) * junta : y) - o.P[1]) * P1 * hy; return [C[0] + X * cr - Y * sr, C[1] + X * sr + Y * cr]; });
  const h = mix(.52, 1, sv(1.75, 2.85, a3)) * .93 * p, w = .95 * p; molda(B.palma, (x, y) => { const X = (x - 56) * w * -s, Y = (y - 58) * h; return [C[0] + X * cr - Y * sr, C[1] + X * sr + Y * cr]; });
  return {frente: 1 - sv(2.08, 2.28, a3), palma: sv(1.86, 2.08, a3), sombra: sv(.08, .7, L), dobra: sv(1.1, 1.8, a2)};
}

// ---------------------------------------------------------------- rosto
const RX = 20, RY = 150, RW = 440, RH = 290, rosto = document.createElement("canvas"); rosto.width = RW; rosto.height = RH;
const g2 = rosto.getContext("2d"); let texRosto = null;
const CAIXA = [(RX + 130) / LW, (RY + 240) / LH, RW / LW, RH / LH];
const OLHO = arte.olhos.map((o, i) => ({...o, s: i ? -1 : 1, brx: i ? 334 : 173, bry: i ? 265 : 254}));
const contorno = (v, u) => { const x = Math.acos(lim(-u, -1, 1)) / PI * 64, i = min(63, floor(x)); return mix(v[i], v[i + 1], x - i); };      // o contorno do olho do desenho
const N = 32, juntaMax = (a, b, k) => { if (k < .01) return max(a, b); const h = lim(.5 + .5 * (a - b) / k, 0, 1); return mix(b, a, h) + k * h * (1 - h); };
function coracaoEm(x, y, r) { g2.beginPath(); for (let i = 0; i <= 40; i++) { const a = i / 40 * 2 * PI; g2.lineTo(x + 16 * sin(a) ** 3 * r / 17, y - (13 * cos(a) - 5 * cos(2 * a) - 2 * cos(3 * a) - cos(4 * a)) * r / 17); } g2.closePath(); }
function risco(p, w, cor, a = 1) { g2.globalAlpha = a; g2.strokeStyle = cor; g2.lineWidth = w; g2.beginPath(); p.forEach(([x, y], i) => i ? g2.lineTo(x, y) : g2.moveTo(x, y)); g2.stroke(); g2.globalAlpha = 1; }
function pincel(p, w, cor, a = 1, ponta = .3) {   // linha que afina nas pontas
  const n = p.length, e = [], d = [];
  for (let i = 0; i < n; i++) { const A = p[max(0, i - 1)], B = p[min(n - 1, i + 1)], L = hypot(B[0] - A[0], B[1] - A[1]) || 1, t = i / (n - 1), k = w / 2 * min(1, min(t, 1 - t) / ponta + .1) ** .7;
    const nx = -(B[1] - A[1]) / L * k, ny = (B[0] - A[0]) / L * k; e.push([p[i][0] + nx, p[i][1] + ny]); d.unshift([p[i][0] - nx, p[i][1] - ny]); }
  g2.globalAlpha = a; g2.fillStyle = cor; g2.beginPath(); e.concat(d).forEach(([x, y], i) => i ? g2.lineTo(x, y) : g2.moveTo(x, y)); g2.closePath(); g2.fill(); g2.globalAlpha = 1;
}
function curva(p, n = 7) { const q = [], at = i => p[lim(i, 0, p.length - 1)];
  for (let i = 0; i < p.length - 1; i++) for (let k = 0; k < n; k++) { const t = k / n, a = at(i - 1), b = at(i), c = at(i + 1), d = at(i + 2);
    q.push([0, 1].map(e => .5 * (2 * b[e] + (c[e] - a[e]) * t + (2 * a[e] - 5 * b[e] + 4 * c[e] - d[e]) * t * t + (3 * b[e] - a[e] - 3 * c[e] + d[e]) * t ** 3))); }
  q.push(p[p.length - 1]); return q; }
const FIOS = Array.from({length: 46}, (_, k) => [(k * .618034) % 1, (k * .754878) % 1, (k * .56984) % 1]);
function palpebra(o, cima, baixo, f, larga) {  // o que aparece entre a dobra (o alto do olho aberto) e a borda da pálpebra
  const q = sv(.04, .35, f), alto = [], n = 32;
  for (let k = 0; k <= n; k++) { const u = -cos(PI * k / n); alto.push([o.x + u * o.rx * larga, o.y + contorno(o.topo, u) * o.ry * larga]); }
  g2.save(); g2.beginPath(); alto.forEach(([x, y], k) => k ? g2.lineTo(x, y) : g2.moveTo(x, y)); for (let k = n; k >= 0; k--) g2.lineTo(...cima[k]); g2.closePath(); g2.clip();
  let c = g2.createLinearGradient(0, o.y - o.ry, 0, o.y + o.ry * .6); c.addColorStop(0, "#060606"); c.addColorStop(.30, "#0c0c0caa"); c.addColorStop(.62, "#10101066"); c.addColorStop(1, "#050505cc"); g2.globalAlpha = .42 * q; g2.fillStyle = c; g2.fillRect(o.x - 70, o.y - 70, 140, 140);
  c = g2.createRadialGradient(o.x - o.s * 4, o.y - o.ry * .12, 2, o.x, o.y - o.ry * .1, o.rx * .8); c.addColorStop(0, "#716f74"); c.addColorStop(1, "#716f7400"); g2.globalAlpha = .15 * q; g2.fillStyle = c; g2.fillRect(o.x - 70, o.y - 70, 140, 140); g2.globalAlpha = 1;
  for (const [a, b, d] of FIOS) {              // fios curtos, da dobra para a borda
    const k = 1 + a * (n - 2), i = floor(k), t = k - i, de = [mix(alto[i][0], alto[i + 1][0], t), mix(alto[i][1], alto[i + 1][1], t)], ate = [mix(cima[i][0], cima[i + 1][0], t), mix(cima[i][1], cima[i + 1][1], t)], p = .12 + .66 * b, L = .16 + .14 * d, v = (a - .5) * 9;
    const em = s => [mix(de[0], ate[0], s) + v * s, mix(de[1], ate[1], s)]; pincel([em(p), em(p + L / 2), em(p + L)], 1.7, d > .45 ? "#85838a" : "#050505", (d > .45 ? .17 : .30) * q, .6);
  }
  g2.restore();
  const m = sv(.95, .45, f) * .45 + .55, dobra = alto.slice(6, n - 5).map(([x, y], k) => [x, y + 5 + 5 * sin(PI * k / (n - 11))]); for (const [w, a] of [[15, .07], [10, .09], [6, .10], [3, .16]]) pincel(dobra, w, "#000", a * q * m, .6);
  const e = baixo.map(([x, y], k) => { const u = -cos(PI * k / n); return [x, max(y, mix(y, o.y + contorno(o.base, u) * o.ry * larga, .82))]; });      // e a bochecha, embaixo
  g2.save(); g2.beginPath(); baixo.forEach(([x, y], k) => k ? g2.lineTo(x, y) : g2.moveTo(x, y)); for (let k = n; k >= 0; k--) g2.lineTo(o.x - cos(PI * k / n) * o.rx * larga, o.y + contorno(o.base, -cos(PI * k / n)) * o.ry * larga); g2.closePath(); g2.clip();
  g2.globalAlpha = .40 * q; g2.fillStyle = "#131217"; g2.fillRect(o.x - 70, o.y - 70, 140, 140); g2.restore(); g2.globalAlpha = 1; pincel(e.slice(3, n - 2), 5, "#000", .16 * q, .45);
}
function olho(i, E) {
  const o = OLHO[i], ab = i ? E.abreD : E.abreE, f = lim(1 - ab, 0, 1), larga = 1 + max(0, ab - 1) * .55;
  const fu = E.cima, fl = E.baixo, arco = E.arco, linha = u => mix(.24, .40, arco) + mix(.24, -.62, arco) * (1 - u * u);
  const fora = (o.topo[0] + o.base[0]) / 2, dentro = (o.topo[64] + o.base[64]) / 2, desceu = f, sobe = .30 * sv(0, .45, f) + .70 * sv(.35, 1, f);       // a de cima faz quase todo o caminho
  const doce = .32 * (1 - lim(arco, 0, 1)) * sin(PI * min(1, f)) * (E.bravo < -.3 ? .4 : 1);            // no meio do caminho a borda cai para fora: olhar meigo
  const fecho = u => mix(fora, dentro, (u + 1) / 2) + mix(mix(-.30, .42, sv(.42, .98, f)), -.42, arco) * (1 - u * u) + mix(.12, .16, arco);
  const cima = [], baixo = [], per = min(1, max(0, fu + fl - .2)), largo = mix(1, .86, sv(.72, 1, per)), une = sv(.15, .6, per); let vao = 0;
  for (let k = 0; k <= N; k++) {
    const u = -cos(PI * k / N) * largo, T = contorno(o.topo, u), B = contorno(o.base, u), F = linha(u);
    const z = o.s * u, raiva = max(0, E.bravo); let a = juntaMax(T, mix(-1.3, F, fu) + (E.bravo * z * .55 + raiva * (.13 * (1 - z * z) - .10 * z * z * z)) * sv(0, .25, fu), .34 * raiva), b = min(B, mix(1.3, F, fl) + (fl > 0 ? (u * u - .5) * .22 * min(1, fl * 12) : 0));
    if (a > b) { const m = lim(fl > fu ? a : b, T, B); a = b = m; }
    { const m = lim(F, a, b), w = mix(1, sqrt(max(0, 1 - Math.pow(abs(u) / largo, 2.4))), une); a = m - (m - a) * w; b = m + (b - m) * w; }
    if (f > 0) { const c = lim(fecho(u), T, B); a = mix(a, c, desceu) - doce * o.s * u * (1 - u * u); b = mix(b, c, sobe) - doce * .35 * o.s * u * (1 - u * u); if (a > b) a = b = (a + b) / 2; }
    vao = max(vao, b - a); cima.push([o.x + u * o.rx * larga, o.y + a * o.ry * larga]); baixo.push([o.x + u * o.rx * larga, o.y + b * o.ry * larga]);
  }
  const aberto = sv(.02, .5, vao), quadro = sv(.55, 1.5, vao), quadroC = quadro * (1 - sv(.06, .24, max(fu, f))), resto = sv(.05, .3, f), molduraB = max(quadro, .30 * resto), molduraC = max(quadroC, .50 * resto * (1 - sv(.06, .24, fu))), volta = () => { g2.beginPath(); cima.forEach(([x, y], k) => k ? g2.lineTo(x, y) : g2.moveTo(x, y)); for (let k = N; k >= 0; k--) g2.lineTo(...baixo[k]); g2.closePath(); };
  // em volta: o contorno e as sombras do próprio desenho; ao fechar, dão lugar a uma sombra macia que acompanha a pálpebra
  if (molduraB > .01) {                          // (o miolo do olho fica de fora: ali o pelo da pálpebra precisa aparecer)
    g2.save(); g2.beginPath(); g2.rect(o.mx - 20, o.my - 20, o.mw + 40, o.mh + 40);
    for (let k = 0; k <= 128; k++) { const q = k <= 64 ? k : 128 - k, y = (k <= 64 ? o.topo : o.base)[q]; g2[k ? "lineTo" : "moveTo"](o.x - cos(PI * q / 64) * o.rx * larga, o.y + y * o.ry * larga); }
    g2.closePath(); g2.clip("evenodd"); for (const [n, a] of [["c", molduraC], ["b", molduraB]]) { g2.globalAlpha = a; g2.drawImage(arte["moldura" + n + i], o.x + (o.mx - o.x) * larga, o.y + (o.my - o.y) * larga, o.mw * larga, o.mh * larga); } g2.restore();
  }
  g2.strokeStyle = "#000"; volta(); for (const [w, a] of [[34, .06], [26, .08], [19, .12], [13, .2]]) { g2.globalAlpha = a * mix(.35, 1, aberto) * (1 - quadroC); g2.lineWidth = w; g2.stroke(); } g2.globalAlpha = 1;
  if (vao > .03) {
    g2.save(); volta(); g2.clip(); g2.drawImage(arte["branco" + i], o.bx, o.by, 128, 128);
    const gx = E.olharX * 15 * (E.olharX * o.s > 0 ? .4 : 1.1), gy = E.olharY * 12 - 4 * sv(.38, .86, f), r = o.r * 1.05 * (1 + .27 * E.pede); let q;
    g2.drawImage(arte["iris" + i], o.ix + gx - r, o.iy + gy - r, 2 * r, 2 * r);
    const aperta = 1 - .32 * sv(.40, .82, f), px = o.prx * E.pupila * E.fenda * 1.06 * aperta, py = o.pry * mix(E.pupila, max(E.pupila, .92), 1 - E.fenda) * 1.06 * aperta, cx = o.px + gx, cy = o.py + gy;
    g2.drawImage(arte["pupila" + i], cx - px, cy - py, 2 * px, 2 * py);
    const amor = E.amor * (1 - sv(.34, .72, f)); if (amor > .04) { const R = 23 * amor * (1 + .06 * sin(E.relogio * 5)); coracaoEm(cx + 1, cy + 3, R); q = g2.createLinearGradient(0, cy - 15, 0, cy + 20); q.addColorStop(0, "#ff9cc0"); q.addColorStop(1, "#ff3d78"); g2.fillStyle = q; g2.globalAlpha = min(1, amor * 2.2); g2.fill(); g2.globalAlpha = 1; }
    // sombra da pálpebra quando ela desce, reflexos e umidade
    const desce = max(sv(.03, .3, fu), .62 * sv(.03, .3, f)); if (desce > .01) { let topo = 1e9; for (const [, y] of cima) topo = min(topo, y); q = g2.createLinearGradient(0, topo, 0, topo + min(26, 4 + vao * o.ry * .55)); q.addColorStop(0, "#000a"); q.addColorStop(1, "#0000"); g2.globalAlpha = desce; g2.fillStyle = q; g2.fillRect(o.x - 70, topo, 140, 26); g2.globalAlpha = 1; }
    if (E.pede > .02) {                          // pidão: fundo dourado embaixo da pupila, como vidro molhado
      const k = E.pede; q = g2.createRadialGradient(cx, cy + py * .98, 1, cx, cy + py * .92, px * .98); q.addColorStop(0, "#f2c64a"); q.addColorStop(.45, "#8f7a2a88"); q.addColorStop(1, "#3a340e00");
      g2.save(); g2.beginPath(); g2.ellipse(cx, cy, px * .93, py * .93, 0, 0, 2 * PI); g2.clip(); g2.globalAlpha = .62 * k; g2.fillStyle = q; g2.fillRect(cx - 70, cy - 10, 140, 80); g2.restore(); g2.globalAlpha = 1;
    }
    const bx = o.brx + E.olharX * 6, by = o.bry + 17 * sv(.05, .6, f) + E.olharY * 5 + E.tremeluz * sin(E.relogio * 31) * .8; g2.fillStyle = "#fff"; g2.beginPath(); g2.arc(bx - max(0, E.bravo) * (i ? -1 : 9), by + max(0, E.bravo) * (i ? 10 : 15), (5.4 + E.agua * 3) * (1 - .30 * max(0, E.bravo)) * max(0, 1 - E.pede), 0, 2 * PI); g2.fill();
    if (E.pede > .02) {                          // três reflexos que tremem de leve, cada um no seu tempo
      const k = E.pede, w = E.relogio, tr = (a, b) => sin(w * a) * b * k, alto = 17 * sv(.05, .6, f);
      for (const [dx, dy, a, b, g, v] of [[10, -18, 12.5, 14.5, .30, 0], [-14, 16, 6.8, 5.6, -.5, 1], [14, 14, 3, 3, 0, 2]]) {
        g2.globalAlpha = [1, .92, .80][v] * min(1, k * 4); g2.beginPath(); g2.ellipse(cx + dx + tr(5.3 + v * 1.7, .7), cy + dy + alto + tr(6.7 + v * 2.1, .9), a * k * (1 + tr(4.1 + v, .035)), b * k * (1 + tr(4.9 + v, .035)), g, 0, 2 * PI); g2.fill(); }
      g2.globalAlpha = 1; }
    if (E.agua > .03) { g2.globalAlpha = E.agua * .85 * max(0, 1 - E.pede); g2.beginPath(); g2.ellipse(cx - 13, cy + 17 + E.tremeluz * sin(E.relogio * 27), 4 + E.agua * 4, 3 + E.agua * 2.5, -.5, 0, 2 * PI); g2.fill();
      const y = o.y + o.ry; q = g2.createLinearGradient(0, y - 18, 0, y); q.addColorStop(0, "#dff2ff00"); q.addColorStop(1, "#e8f6ffcc"); g2.globalAlpha = E.agua; g2.fillStyle = q; g2.fillRect(o.x - 70, y - 18, 140, 20); g2.globalAlpha = 1; }
    g2.restore();
  }
  if (E.bravo > .05) for (let k = 0; k < 30; k++) { const v = (k * .618034) % 1, w = (k * .754878) % 1, q = cima[Math.round(lim(o.s > 0 ? .20 + .78 * v : .80 - .78 * v, 0, 1) * N)], a = -PI / 2 - o.s * mix(.95, .30, v) + (w - .5) * .5, L = 9 + 8 * w, x = q[0], y = q[1] - 9 - 13 * w * mix(.5, 1, v);
    pincel([[x, y], [x + cos(a) * L * .5 - o.s * .8, y + sin(a) * L * .5], [x + cos(a) * L, y + sin(a) * L]], 2.6, k % 3 ? "#8a8694" : "#0b090d", (k % 3 ? .30 : .5) * E.bravo, .6); }
  if (f > .04) palpebra(o, cima, baixo, f, larga);
  // bordas: fechado, uma linha funda com o pelo claro dos dois lados
  const some = 1 - sv(.0, .30, vao), risca = sv(.35, .95, f);
  if (some > .01 && f < .04) { pincel(cima.slice(1, N).map(([x, y]) => [x, y - 5.2]), 5, "#8c8896", .55 * some, .35); pincel(baixo.slice(1, N).map(([x, y]) => [x, y + 5.4]), 6, "#a09cab", .75 * some, .35); }
  if (risca > .01) {                           // fechado: a linha vai de um canto ao outro e termina num traço para fora
    const s = o.s, l = cima.slice(), k = s > 0 ? 0 : N, [cx, cy] = cima[k], sobra = [[cx - s * 5, cy - 2.4], [cx - s * 9.5, cy - 6]]; if (s > 0) l.unshift(sobra[1], sobra[0]); else l.push(sobra[0], sobra[1]);
    for (const [w, a] of [[17, .10], [12, .14]]) pincel(l.map(([x, y]) => [x, y + 2]), w, "#000", a * risca, .4);
    pincel(baixo.slice(2, N - 1).map(([x, y]) => [x, y + 6.6]), 3.6, "#9a96a4", .62 * risca * some, .45); pincel(cima.slice(3, N - 2).map(([x, y]) => [x, y - 6.4]), 3, "#7f7b89", .38 * risca * some, .45);
    pincel(l, 7.6, "#040305", risca, .30);
  }
  pincel(baixo, mix(4.6, 2.2, quadro), "#060407", 1, .12); pincel(cima, mix(7.8, 3, quadroC), "#040305", 1, .16);
  if (fu > .2 && vao > .1) pincel(cima.slice(2, N - 1).map(([x, y]) => [x, y - 6]), 3, "#7d7987", .5 * sv(.2, .45, fu), .35);       // dobra da pálpebra
}
//               alturas do lábio de cima, do centro para o canto   meia largura, fundo, y do centro
const BOCA = {neutra: [0, 3, 7, 10.5, 13, 25, 0, 361], contente: [0, 4.6, 8.6, 5, -5, 33, 0, 357], sorriso: [0, 5, 8.5, 3.5, -9, 40, 34, 353], sorrisinho: [0, 4.8, 8.6, 4.2, -7, 36, 19, 355], gargalhada: [0, 5, 8.5, 3, -12, 47, 56, 351],
  triste: [0, 1.2, 5, 13, 25, 33, 0, 359], susto: [-1, -1, 1, 6, 15, 18, 27, 361], rosnado: [0, 3, 8.5, 13, 16, 32, 0, 358], chiado: [3, -.5, -4, 3, 23, 49, 46, 358], bocejo: [0, 0, -1, 5, 16, 35, 74, 350],
  sono: [0, 3.6, 7, 6, 2, 25, 0, 358], bico: [0, 3, 6, 6, 3, 22, 0, 358], pidona: [0, 2.6, 5, 6.5, 8.5, 21, 0, 359], miau: [0, 2.2, 4.4, 6, 9, 21, 23, 357]};
function boca(E) {
  const B = E.boca, cx = 237, y0 = B[7] + E.focinho, w = B[5], fx = [0, .18, .46, .78, 1], up = [];
  for (let i = 4; i > 0; i--) up.push([cx - w * fx[i], y0 + B[i]]); for (let i = 0; i < 5; i++) up.push([cx + w * fx[i], y0 + B[i]]);
  const cima = curva(up, 7), D = B[6], K = lim(E.chia, 0, 1);
  if (D > 1.5) {
    const lo = curva([[cx + w * .86, y0 + mix(B[3], B[4], .4)], [cx + w * mix(.76, .74, K), y0 + 6 + D * mix(.55, .60, K)], [cx + w * mix(.36, .42, K), y0 + 5 + D * .95], [cx, y0 + 6 + D], [cx - w * mix(.36, .42, K), y0 + 5 + D * .95], [cx - w * mix(.76, .74, K), y0 + 6 + D * mix(.55, .60, K)], [cx - w * .86, y0 + mix(B[3], B[4], .4)]], 7);
    const dentro = cima.filter(([x]) => abs(x - cx) <= w * .87), forma = () => { g2.beginPath(); dentro.concat(lo).forEach(([x, y], i) => i ? g2.lineTo(x, y) : g2.moveTo(x, y)); g2.closePath(); };
    forma(); g2.lineJoin = "round"; g2.strokeStyle = "#77727f"; g2.globalAlpha = .4; g2.lineWidth = 8.5; g2.stroke(); g2.globalAlpha = 1; g2.strokeStyle = "#070307"; g2.lineWidth = 5; g2.stroke();
    let q = g2.createLinearGradient(0, y0, 0, y0 + D + 8); q.addColorStop(0, "#2a0610"); q.addColorStop(.6, "#6d1626"); q.addColorStop(1, "#8b2336"); g2.fillStyle = q; g2.fill();
    g2.save(); g2.clip();
    if (K > .02) { const e = g2.createRadialGradient(cx, y0 + D * .30, 2, cx, y0 + D * .34, w * .62); e.addColorStop(0, "#120206"); e.addColorStop(1, "#12020600"); g2.globalAlpha = K; g2.fillStyle = e; g2.fillRect(cx - w, y0 - 14, 2 * w, D + 30); g2.globalAlpha = 1; }
    const ly = y0 + 8 + D * mix(1.02, .92, E.lingua);
    if (K < .98) { g2.globalAlpha = 1 - K; q = g2.createRadialGradient(cx - 4, ly - D * .2, 2, cx, ly, w * .8); q.addColorStop(0, "#ffb3c0"); q.addColorStop(.5, "#ef7b92"); q.addColorStop(1, "#b5435d"); g2.fillStyle = q;
      g2.beginPath(); g2.ellipse(cx, ly, w * .56, D * .46 + 2, 0, 0, 2 * PI); g2.fill(); risco([[cx, ly - D * .36], [cx, ly + D * .2]], 1.8, "#a93b55", .55 * (1 - K)); g2.globalAlpha = 1; }
    if (K > .02) {                             // bufando: a língua se enrola no meio e as gengivas aparecem
      const f = y0 + 8 + D, h = D * .60, l = w * .47; g2.globalAlpha = K; g2.beginPath(); g2.moveTo(cx - l, f); g2.bezierCurveTo(cx - l * 1.12, f - h * .75, cx - l * .62, f - h * 1.12, cx - l * .24, f - h * .92); g2.quadraticCurveTo(cx, f - h * .74, cx + l * .24, f - h * .92); g2.bezierCurveTo(cx + l * .62, f - h * 1.12, cx + l * 1.12, f - h * .75, cx + l, f); g2.closePath();
      q = g2.createLinearGradient(0, f - h, 0, f); q.addColorStop(0, "#8e2c43"); q.addColorStop(.45, "#d9607b"); q.addColorStop(1, "#f7a3b3"); g2.fillStyle = q; g2.fill();
      pincel([[cx, f - h * .78], [cx - .6, f - h * .4], [cx, f - 2]], 5, "#8a2740", .75 * K, .4); for (const s of [-1, 1]) pincel(curva([[cx + s * l * .86, f - h * .22], [cx + s * l * .84, f - h * .62], [cx + s * l * .46, f - h * .92]], 5), 2.6, "#ffc6d0", .55 * K, .5);
      g2.globalAlpha = K; g2.strokeStyle = "#9a3a4c"; g2.lineWidth = 11; g2.beginPath(); cima.forEach(([x, y], i) => i ? g2.lineTo(x, y + 1) : g2.moveTo(x, y + 1)); g2.stroke(); g2.fillStyle = "#f6efe2";
      for (const x of [-7.5, -2.6, 2.6, 7.5]) { g2.beginPath(); g2.ellipse(cx + x, y0 + 7.5 - abs(x) * .35, 2, 3.4, 0, 0, 2 * PI); g2.fill(); } g2.globalAlpha = 1; }
    const T = (6 + min(15, D * .32)) * E.presas + 5 * K, bw = mix(4.6, 5.8, K);
    for (const s of [-1, 1]) { const x = cx + s * w * mix(.44, .40, K), y = y0 + mix(B[2], B[3], .1) + 1 + 3 * K, t = g2.createLinearGradient(0, y, 0, y + T); t.addColorStop(0, "#efe2c8"); t.addColorStop(.35, "#fffaf0"); t.addColorStop(1, "#ffffff"); g2.fillStyle = K > .3 ? t : "#fffaf0";
      g2.beginPath(); g2.moveTo(x - bw, y - 2); g2.quadraticCurveTo(x - mix(1.5, 2.6, K), y + T * .7, x + s * mix(.8, -1.6, K), y + T); g2.quadraticCurveTo(x + mix(2.8, 3.6, K), y + T * .6, x + bw, y - 2); g2.fill();
      if (D > 30) { const a = cx + s * w * mix(.36, .37, K), b = y0 + 6 + D * .97, c = mix(3.2, 4.2, K), h = T * mix(.55, .62, K); g2.fillStyle = "#fffaf0"; g2.globalAlpha = .9; g2.beginPath(); const d = 2 + K; g2.moveTo(a - c, b + d); g2.quadraticCurveTo(a - mix(c / 2, c * .3, K), b - h * .5 + mix(1, 0, K), a + s * .8 * K, b - h); g2.quadraticCurveTo(a + c * .5, b - h * mix(.5, .4, K) + mix(1, 0, K), a + c, b + d); g2.fill(); g2.globalAlpha = 1; } }
    g2.restore();
  }
  pincel([[cx, 347 + E.focinho], [cx + .3, (347 + y0) / 2], [cx, y0 + B[0] + 2]], 4, "#050306", 1, .2);
  pincel(cima.map(([x, y]) => [x, y + 4]), 4, "#8d8895", .42 * (1 - sv(2, 12, D)), .35); pincel(cima, 5.2, "#050306", 1, .22);
  if (K > .03) for (const s of [-1, 1]) { pincel(curva([[cx + s * 5, y0 - 8], [cx + s * w * .46, y0 - 14], [cx + s * w * .88, y0 - 3]], 7), 5, "#8d8997", .34 * K, .5); pincel(curva([[cx + s * w * .98, y0 + 13], [cx + s * w * .96, y0 + D * .45], [cx + s * w * .70, y0 + D * .82]], 7), 4.5, "#77737f", .34 * K, .5); }
  if (E.canino > .03 && D < 16) for (const s of [-1, 1]) { const x = cx + s * w * .47, y = y0 + mix(B[2], B[3], .15), h = 13 * E.canino; g2.beginPath(); g2.moveTo(x - 4.6, y - .5); g2.quadraticCurveTo(x - 1.6, y + h * .7, x - s * .8, y + h); g2.quadraticCurveTo(x + 2.2, y + h * .6, x + 4.6, y - .5); g2.closePath(); g2.lineJoin = "round"; g2.lineWidth = 2.6; g2.strokeStyle = "#08050a"; g2.stroke(); g2.fillStyle = "#fffaf0"; g2.fill(); pincel(cima, 5, "#050306", 1, .22); }
  if (E.lingua > .03 && D < 14) { const L = 25 * E.lingua, y = y0 + 6; g2.beginPath(); g2.moveTo(cx - 11, y - 3); g2.bezierCurveTo(cx - 13, y + L * 1.25, cx + 13, y + L * 1.25, cx + 11, y - 3); g2.closePath();
    const q = g2.createLinearGradient(0, y, 0, y + L); q.addColorStop(0, "#c4536b"); q.addColorStop(.5, "#f48aa0"); q.addColorStop(1, "#ffb9c6"); g2.fillStyle = q; g2.fill(); g2.lineWidth = 2; g2.strokeStyle = "#2a0a12"; g2.stroke(); risco([[cx, y], [cx, y + L * .62]], 1.8, "#b84a62", .7);
    pincel(cima, 5.2, "#050306", 1, .22); }
}
function desenhaRosto(E) {
  g2.setTransform(1, 0, 0, 1, 0, 0); g2.clearRect(0, 0, RW, RH); g2.translate(-RX, -RY); g2.lineJoin = g2.lineCap = "round";
  if (E.corado > .02) for (const [x, y] of [[92, 338], [390, 352]]) { const q = g2.createRadialGradient(x, y, 2, x, y, 34); q.addColorStop(0, "#ff6f92"); q.addColorStop(1, "#ff6f9200"); g2.globalAlpha = .34 * E.corado; g2.fillStyle = q; g2.save(); g2.translate(0, y * .4); g2.scale(1, .6); g2.fillRect(x - 40, y - 60, 80, 120); g2.restore(); g2.globalAlpha = 1; }
  if (E.rugas > .03 && E.bravo <= .02) for (const s of [-1, 1]) for (const [a, b, c, d] of [[13, 322, 25, 309], [11, 308, 21, 294]]) { pincel(curva([[237 + s * a, b], [237 + s * (a + c) / 2 + s * 2, (b + d) / 2 + 1], [237 + s * c, d]], 5), 5, "#050306", .55 * E.rugas, .5); pincel(curva([[237 + s * a, b + 4], [237 + s * (a + c) / 2 + s * 2, (b + d) / 2 + 5], [237 + s * c, d + 4]], 5), 3.4, "#7d7987", .3 * E.rugas, .5); }
  if (E.rugas > .03 && E.bravo > .02) for (const s of [-1, 1]) {
    for (const [p, w, f] of [[[[12, 266], [15, 251], [11, 234]], 6, .40], [[[13, 326], [22, 320], [30, 309]], 3.6, .62], [[[12, 316], [20, 309], [26, 298]], 3.2, .5], [[[11, 305], [17, 298], [21, 288]], 2.8, .36]]) {
      const q = curva(p.map(([x, y]) => [237 + s * x, y + E.focinho]), 6); pincel(q, w, "#030204", f * E.rugas, .5); pincel(q.map(([x, y]) => [x + s * 2.6, y + 2.2]), w * .7, "#8d8997", f * .5 * E.rugas, .5); } }
  olho(0, E); olho(1, E); boca(E);
  for (const [t, x, y, dx] of E.gotas) {        // lágrima: cresce no canto, escorre pelo pelo e some no queixo
    const k = sv(0, .3, t), c = max(0, t - .34) / .66, X = x + dx * c, Y = y + c * c * 74, r = 10 * k * (1 - .35 * c), a = 1 - sv(.85, 1, t); if (a <= 0) continue;
    if (c > .02) { const q = g2.createLinearGradient(0, y, 0, Y); q.addColorStop(0, "#cfeaff00"); q.addColorStop(1, "#cfeaff"); risco([[x, y], [x + dx * c * .5, mix(y, Y, .5)], [X, Y]], 3.4, q, .35 * a); }
    g2.globalAlpha = a; g2.beginPath(); g2.moveTo(X, Y - r * 1.9); g2.bezierCurveTo(X + r * .5, Y - r * .9, X + r, Y - r * .3, X + r, Y + r * .25); g2.arc(X, Y + r * .25, r, 0, PI); g2.bezierCurveTo(X - r, Y - r * .3, X - r * .5, Y - r * .9, X, Y - r * 1.9);
    const q = g2.createLinearGradient(0, Y - r, 0, Y + r * 1.3); q.addColorStop(0, "#9fd0f2aa"); q.addColorStop(1, "#e6f6ff"); g2.fillStyle = q; g2.fill(); g2.fillStyle = "#fff"; g2.beginPath(); g2.arc(X - r * .32, Y + r * .1, r * .28, 0, 2 * PI); g2.fill(); g2.globalAlpha = 1;
  }
  texRosto = textura(rosto, texRosto, false);
}

// ---------------------------------------------------------------- física: tudo chega ao lugar por molas
class Mola { constructor(x, k, c) { this.x = this.alvo = x; this.v = 0; this.k = k; this.c = c; } anda(h) { this.v += (this.k * (this.alvo - this.x) - this.c * this.v) * h; this.x += this.v * h; } }
const M = {};
for (const [n, x, k, c] of [["guinada", 0, 90, 15], ["inclina", 0, 110, 15], ["giro", 0, 85, 13], ["cx", 0, 120, 17], ["cy", 0, 150, 17], ["perto", 1, 110, 17], ["lado", 0, 70, 13], ["torce", 0, 70, 13], ["arrepio", 0, 160, 18], ["fundo", 0, 260, 20],
  ["orelE", 0, 210, 14], ["orelD", 0, 210, 14], ["dobE", 0, 160, 20], ["dobD", 0, 160, 20], ["amassa", 1, 330, 17], ["olharX", 0, 900, 58], ["olharY", 0, 900, 58], ["pupila", 1, 70, 16], ["fenda", 1, 70, 17],
  ["cima", 0, 260, 30], ["baixo", 0, 260, 30], ["arco", 0, 300, 34], ["bravo", 0, 220, 28], ["amor", 0, 120, 15], ["pede", 0, 90, 14], ["agua", 0, 40, 13], ["corado", 0, 40, 13], ["rugas", 0, 200, 26], ["lingua", 0, 260, 24], ["presas", .8, 200, 28], ["focinho", 0, 400, 26],
  ["bochecha", 0, 170, 22], ["cenho", 0, 170, 20], ["almofada", 0, 260, 24], ["chia", 0, 240, 27], ["canino", 0, 200, 27], ["raboBase", 0, 45, 9], ["raboCurva", 0, 40, 8], ["raboAmp", .22, 40, 12], ["raboLag", 0, 60, 7],
  ["leE", 0, 90, 15], ["anE", 0, 62, 11.5], ["piE", 0, 95, 13], ["giE", 0, 130, 16], ["gpE", 0, 105, 12], ["leD", 0, 90, 15], ["anD", 0, 62, 11.5], ["piD", 0, 95, 13], ["giD", 0, 130, 16], ["gpD", 0, 105, 12], ["omE", 0, 120, 16], ["coE", 0, 130, 16], ["puE", 0, 150, 15], ["enE", 1, 260, 24], ["omD", 0, 120, 16], ["coD", 0, 130, 16], ["puD", 0, 150, 15], ["enD", 1, 260, 24]]) M[n] = new Mola(x, k, c);
const bocaM = BOCA.neutra.map(x => new Mola(x, 300, 30));
const cabecaY = new Mola(0, 420, 26), cabecaX = new Mola(0, 300, 24);
let relogio = 0, cena = "normal", t0 = 0, altura = 0, vel = 0, pulos = [], fase = acaso() * 6, faseRabo = 0, respiro = 0, ritmo = 1.7, folego = 1, tremor = 0, gotas = [], pousou = 0;
let proxPisca = 1.4, piscaEm = -9, piscaDupla = false, proxOlhar = .8, mira = [0, 0], proxOrelha = 2, contracao = [-9, -9], proxManha = 7, manha = null, manhaT = 0;
const nec = {x: 0, y: 0, vx: 0, vy: 0};
const alvo = {};                                // o que a atuação pede neste instante
function limpaAlvo() { Object.assign(alvo, {guinada: 0, inclina: 0, giro: 0, cx: 0, cy: 0, perto: 1, lado: 0, torce: 0, arrepio: 0, fundo: 0, orelE: 0, orelD: 0, dobE: 0, dobD: 0, amassa: 1, olharX: 0, olharY: 0, pupila: 1, fenda: 1, cima: 0, baixo: 0, arco: 0, bravo: 0,
  amor: 0, pede: 0, agua: 0, corado: 0, rugas: 0, lingua: 0, presas: .8, focinho: 0, bochecha: 0, cenho: 0, almofada: 0, chia: 0, canino: 0, raboBase: 0, raboCurva: 0, raboAmp: .22, leE: 0, anE: 0, piE: 0, giE: 0, gpE: 0, leD: 0, anD: 0, piD: 0, giD: 0, gpD: 0, omE: 0, coE: 0, puE: 0, enE: 1, omD: 0, coD: 0, puD: 0, enD: 1,
  boca: "neutra", fechaE: 0, fechaD: 0, raboVel: 1.6, respira: 1, ritmo: 1.75, pisca: true, vaga: 1, tremor: 0}); }
const pulo = (quando, alto) => pulos.push({t: t0 + quando, alto, feito: false});
function massagem(t, vel, quanto, de = 0) {      // amassar pãozinho: as patas da frente alternam
  const a = max(0, sin(t * vel)), b = max(0, -sin(t * vel)); alvo.enE = 1 - quanto * a; alvo.enD = 1 - quanto * b; alvo.puE = -.25 * a * quanto * 5; alvo.puD = .25 * b * quanto * 5; alvo.lado += (b - a) * 9 * quanto * 5; alvo.giro += (b - a) * .02;
}
// ergue uma pata da frente: o peso passa para a outra, o punho sai do chão primeiro com a patinha mole, o cotovelo dobra e só lá em cima ela abre
function ergue(l, q, alto, abre, tomba = .25, gira = 0) {
  const s = l === "E" ? -1 : 1, a = M["an" + l].x, mole = -1.0 * sv(.30, 1.15, a);
  alvo["le" + l] = sv(.0, .5, q); alvo["an" + l] = alto * sv(.12, 1, q); alvo["pi" + l] = mix(mole, abre, sv(1.35, 1.95, a) * sv(.35, .8, q)); alvo["gi" + l] = tomba * sv(.8, 1.8, a); alvo["gp" + l] = gira * sv(1.0, 1.8, a);
  const p = sv(0, .35, q); alvo.lado -= s * 11 * p; alvo.torce -= s * .016 * p; alvo.giro -= s * .02 * p;
}
const aceno = (t, q, l = "E") => ergue(l, q, 2.75, 1.36, .42 + .17 * sin(t * 9.4), .30 * sin(t * 9.4 - .95) + .04);      // tchauzinho: o antebraço vai e a patinha chega um pouco depois
const CENA = {
  normal(t) {
    alvo.guinada = onda(relogio * .5, fase) * .05 + mira[0] * .10; alvo.inclina = onda(relogio * .43, fase + 2) * .025 + mira[1] * .06; alvo.giro = onda(relogio * .37, fase + 4) * .022;
    if (manha) { const m = relogio - manhaT;
      if (manha === "inclina") { const q = janela(m, 0, 2.6, .5); alvo.giro += .15 * q; alvo.orelE = -.08 * q; alvo.orelD = -.05 * q; alvo.pupila = 1 + .08 * q; }
      if (manha === "lambe") { const q = janela(m, .1, .5, .15) + janela(m, .62, 1.0, .15); alvo.lingua = q; alvo.boca = "contente"; }
      if (manha === "espia") { const s = m < 1.5 ? -1 : 1, q = janela(m, 0, 3, .3); alvo.guinada = .22 * s * q; mira = [.8 * s * q, 0]; alvo.orelE = -.06 * q; alvo.orelD = -.06 * q; }
      if (m > 3) manha = null; }
  },
  feliz(t) {                                    // contido: percebe, abre um sorriso, inclina a cabeça e fica contente
    const nota = janela(t, 0, .30, .12), q = sv(.20, .60, t), ri = janela(t, 1.25, 2.35, .20), lado = 1 - 2 * sv(2.7, 3.5, t), g = sv(.35, 1.0, t) * lado;
    alvo.cy = -5 * nota - 2 * q; alvo.inclina = -.05 * nota - .03 * q; alvo.orelE = alvo.orelD = -.09 * nota - .04 * q; alvo.pupila = 1 + .08 * nota + .05 * q; alvo.fechaE = alvo.fechaD = max(-.06 * nota, ri);
    alvo.boca = t < .35 || t > 4.3 ? "contente" : "sorrisinho"; alvo.presas = .55; alvo.bochecha = 4.5 * q; alvo.corado = .45 * q; alvo.baixo = .20 * q; alvo.arco = .9 * q;
    alvo.giro = .055 * g; alvo.guinada = .035 * g; alvo.lado = 4 * g; massagem(t, 5.4, .05 * q * (1 - sv(2.4, 3.2, t)));
    alvo.raboAmp = .20; alvo.raboVel = 2.6; alvo.raboBase = -.24 * q; alvo.raboCurva = .15 * q; alvo.pisca = t > 2.8; alvo.vaga = 0; alvo.respira = 1.1; alvo.ritmo = 2.1;
  },
  festa(t) {                                    // dois pulinhos, uma pata para o alto e um balanço leve
    const c = t % 5.2, vez = floor(t / 5.2) % 2, ar = altura > 6 ? 1 : 0, q = sv(.05, .3, t), pata = janela(c, 1.12, 3.25, .42), ri = janela(c, .30, 1.30, .14) + janela(c, 2.2, 3.2, .18), g = sin(c * 3.0) * sv(1.2, 1.7, c) * (1 - sv(4.4, 5.0, c));
    alvo.boca = c > 4.1 ? "sorrisinho" : "sorriso"; alvo.presas = .65; alvo.bochecha = 6 * q; alvo.corado = .6 * q; alvo.arco = 1; alvo.baixo = .22 * q; alvo.fechaE = alvo.fechaD = ri; alvo.pupila = 1.08;
    alvo.inclina = -.05 * q - .02 * ar; alvo.cy = -2 * q; alvo.giro = .055 * g; alvo.guinada = .04 * g; alvo.lado = 6 * g; alvo.torce = .008 * g;
    aceno(t, pata, vez ? "D" : "E"); if (c > 3.7) massagem(t, 6.5, .06 * sv(3.7, 4.1, c));
    alvo.orelE = alvo.orelD = -.07 * q; alvo.raboAmp = .24; alvo.raboVel = 3.4; alvo.raboBase = -.28 * q; alvo.pisca = c > 3.4; alvo.vaga = 0; alvo.ritmo = 2.6; alvo.respira = 1.15;
  },
  apaixonado(t) {
    const q = sv(0, .5, t), p = t % 4.3, lento = .46 * sv(.85, 1.35, p) + .54 * sv(1.15, 1.80, p) - .48 * sv(2.30, 2.85, p) - .52 * sv(2.60, 3.40, p), o = sin(t * 1.6);
    alvo.giro = .13 * q + .03 * o; alvo.guinada = -.06 * q + .03 * o; alvo.inclina = -.05 * q + .075 * lento; alvo.cy = 5 * lento; alvo.lado = 12 * o * q; alvo.perto = 1 + .02 * q; alvo.pupila = 1 + .24 * q; alvo.amor = sv(.15, .5, t); alvo.agua = .55 * q; alvo.corado = q; alvo.boca = lento > .4 || p > 2.3 ? "contente" : "contente";
    alvo.bochecha = 5 * q; alvo.fechaE = alvo.fechaD = lento; alvo.arco = 0; alvo.baixo = .16 * q * (1 - lento); alvo.orelE = .05 * q + .06 * lento; alvo.orelD = -.05 * q + .06 * lento; massagem(t, 5.2, .15 * q); alvo.raboAmp = .4; alvo.raboVel = 2.4; alvo.raboCurva = -.5 * q; alvo.pisca = false; alvo.vaga = 0; alvo.tremor = .55 * q; alvo.respira = 1.4; alvo.ritmo = 2.0;
  },
  piscadinha(t) {
    const q = sv(.1, .38, t) * (1 - sv(4.6, 5.2, t)), p = janela(t, .42, 1.02, .11) + janela(t, 2.45, 2.95, .11), l = janela(t, .55, 1.75, .13) + janela(t, 2.6, 3.4, .13);
    alvo.giro = -.13 * q; alvo.guinada = .10 * q; alvo.inclina = -.04 * q; alvo.cy = -5 * q; alvo.lado = -8 * q; alvo.fechaD = p; alvo.arco = .9; alvo.lingua = l; alvo.boca = q > .3 ? "contente" : "neutra"; alvo.bochecha = 4 * q + 4 * p; alvo.corado = .6 * q; alvo.orelE = -.12 * q; alvo.orelD = .04 * q + .06 * p;
    alvo.pupila = 1.08; alvo.baixo = .12 * q; aceno(t, janela(t, .36, 2.5, .42), "E"); alvo.raboAmp = .35; alvo.raboVel = 3.6; alvo.pisca = false; alvo.vaga = 0; alvo.ritmo = 2.2;
  },
  surpreso(t) {
    const q = sv(0, .08, t), olha = t < 1.05 ? 0 : t < 1.6 ? -1 : t < 3.05 ? .8 : 0, calma = sv(3, 3.8, t);
    alvo.cy = -6 * q * (1 - calma * .6); alvo.inclina = -.08 * q * (1 - calma); alvo.perto = 1 - .02 * q; alvo.orelE = -.17 * q - .10 * (olha < 0) ; alvo.orelD = -.17 * q - .10 * (olha > 0); alvo.fechaE = alvo.fechaD = -.24 * q * (1 - calma * .5); alvo.pupila = t < .22 ? .6 : 1.17; alvo.boca = t < 1 ? "susto" : "bico";
    alvo.guinada = .24 * olha; alvo.olharX = .85 * olha; alvo.giro = .03 * olha; alvo.lado = -6 * q; alvo.presas = 0; alvo.arrepio = .8 * (1 - sv(.7, 1.8, t)); alvo.raboAmp = .06 + .1 * calma; alvo.raboVel = 9; alvo.raboBase = -.35 * (1 - calma); alvo.raboCurva = -.7 * (1 - calma); alvo.respira = t < .8 ? .2 : 1.5; alvo.ritmo = 4.6; alvo.pisca = t > 3; alvo.vaga = 0; alvo.tremor = .5 * (1 - sv(.5, 1.4, t));
  },
  pedinte(t) {                                  // percebe, a pupila fecha um instante e abre inteira; pede com a cabeça baixa, solta um miadinho e troca de lado
    const nota = janela(t, 0, .42, .14), q = sv(.34, .95, t), c = max(0, t - 1) % 6.2, mia = janela(c, 1.35, 2.15, .18), lado = 1 - 2 * sv(2.7, 3.5, c) + 2 * sv(5.5, 6.2, c), late = .5 + .5 * sin(t * 2.1);
    alvo.pede = q; alvo.fenda = mix(1, .45, nota); alvo.pupila = mix(1, 1.53 + .035 * late, q); alvo.fechaE = alvo.fechaD = -.06 * nota - (.29 + .05 * mia) * q; alvo.agua = .42 * q; alvo.olharY = -.34 * q; alvo.corado = .45 * q;
    alvo.cy = -6 * nota + (15 - 9 * mia) * q; alvo.inclina = -.05 * nota + (.13 - .13 * mia) * q; alvo.giro = .10 * lado * q; alvo.guinada = -.03 * lado * q; alvo.perto = 1 + .045 * q; alvo.lado = 5 * lado * q; alvo.fundo = 5 * q;
    alvo.orelE = -.12 * nota + (.36 - .12 * mia + .05 * lado) * q; alvo.orelD = -.12 * nota + (.36 - .12 * mia - .05 * lado) * q; alvo.dobE = alvo.dobD = .08 * q; alvo.focinho = .9 * sin(t * 21) * janela(c, .25, 1.25, .2); alvo.cenho = -8 * q - 3 * mia; alvo.boca = mia > .3 ? "miau" : q > .3 ? "pidona" : "neutra"; alvo.presas = .28;
    alvo.raboAmp = .16; alvo.raboVel = 1.8; alvo.raboCurva = -.35 * q; alvo.respira = 1.2; alvo.ritmo = 2.3; alvo.tremor = .16 * q; alvo.pisca = t > 3; alvo.vaga = 0;
    const toc = janela(c, 2.25, 4.75, .42), bate = sin((c - 2.75) * 6.6); massagem(t, 3.6, .07 * q * (1 - sv(1.7, 2.1, c) * (1 - sv(5.3, 5.8, c))));                 // patas no chão; depois uma sobe e chama: "me dá"
    ergue("E", toc, 2.12 + .26 * bate, .52 + .82 * sin((c - 2.75) * 6.6 - .8), .16, 0);
  },
  triste(t) {
    const q = sv(0, .45, t), c = t % 6.4, sobe = janela(c, 2.5, 4.9, .55), f = janela(c, 1.55, 1.78, .1) + janela(c, 1.9, 2.15, .1), s = janela(c, 5.1, 6.2, .4);
    alvo.orelE = .50 * q - .10 * sobe; alvo.orelD = .54 * q - .10 * sobe; alvo.dobE = alvo.dobD = .12 * q; alvo.cy = (24 - 15 * sobe - 5 * f + 6 * s) * q; alvo.inclina = (.20 - .22 * sobe - .05 * f + .04 * s) * q; alvo.giro = (-.06 + .10 * sobe) * q; alvo.lado = -7 * q; alvo.fundo = 9 * q;
    alvo.olharY = .85 * q * (1 - sobe * 1.25); alvo.olharX = -.25 * q * (1 - sobe); alvo.cima = mix(.40, .27, sobe) * q; alvo.bravo = -.9 * q; alvo.pupila = 1 + .2 * sobe; alvo.agua = .9 * sv(.5, 1.8, t); alvo.boca = "triste"; alvo.focinho = -2.5 * f; alvo.raboAmp = .05; alvo.raboVel = 1.1; alvo.raboBase = .28 * q; alvo.raboCurva = .75 * q;
    alvo.respira = 1.1 + 1.5 * s; alvo.ritmo = 1.5; alvo.vaga = 0; alvo.tremor = .22 * sobe;
  },
  bravo(t) {                                    // encara por baixo da testa, bufa, volta a encarar com os caninos à mostra
    const q = sv(0, .22, t), c = t % 7.4, h = janela(c, .42, 1.55, .14) + .75 * janela(c, 3.75, 4.35, .12), pre = janela(c, .14, .46, .15) + 1.1 * janela(c, 3.35, 3.78, .16), aperta = janela(c, 2.1, 3.3, .3) + janela(c, 5.2, 6.6, .3);
    alvo.orelE = .62 * q; alvo.orelD = .67 * q; alvo.dobE = alvo.dobD = .6 * q; alvo.cy = (18 - 7 * pre + 5 * h) * q; alvo.inclina = (.13 - .10 * pre - .14 * h) * q; alvo.perto = 1 + .02 * q - .025 * pre + .055 * h; alvo.guinada = (.05 * sin(t * 1.3) - .05 * aperta) * (1 - h); alvo.giro = .03 * sin(t * .9) + .03 * aperta;
    alvo.cima = (.36 + .07 * aperta - .03 * h) * q; alvo.bravo = q; alvo.baixo = (.24 + .08 * aperta + .06 * h) * q; alvo.fenda = mix(1, mix(.36, .30, aperta), q); alvo.pupila = .92; alvo.olharY = -.10 * q; alvo.cenho = (11 + 3 * aperta + 2 * h) * q; alvo.rugas = min(1, (.55 + .5 * h) * q);
    alvo.boca = h > .25 ? "chiado" : "rosnado"; alvo.chia = min(1, h * 1.2); alvo.canino = q * (1 - min(1, h * 2)); alvo.presas = 1.05; alvo.almofada = (2 + 7 * h) * q; alvo.focinho = -3 * h; alvo.bochecha = 5 * h; alvo.arrepio = (.55 + .6 * h) * q; alvo.fundo = 7 * q;
    alvo.raboAmp = .62; alvo.raboVel = 7.4; alvo.raboBase = .1; alvo.respira = .7 + h; alvo.ritmo = 5; alvo.tremor = .3 + 1.1 * h; alvo.vaga = 0; alvo.pisca = false; alvo.lado = 5 * sin(t * 1.3);
  },
  dormindo(t) {
    const b = janela(t, .35, 2.15, .45), d = sv(2.1, 2.9, t), cab = janela(t, 3.0, 3.75, .3), s = sv(4.0, 5.2, t), r = sin(respiro);
    alvo.boca = b > .2 ? "bocejo" : "sono"; alvo.inclina = -.20 * b + .10 * d - .07 * cab * (1 - s) + .22 * s + .02 * r * s; alvo.cy = -8 * b + 13 * d - 8 * cab + 30 * s - 5 * r * s; alvo.giro = .05 * b + .14 * s; alvo.orelE = .22 * b + .30 * s; alvo.orelD = .22 * b + .40 * s; alvo.lingua = b * .6;
    alvo.fechaE = alvo.fechaD = max(sv(.3, .8, b), janela(t, 1, 2.45, .25), sv(2.2, 2.45, t) * mix(.5, 1, sv(2.7, 3.1, t)) * (1 - .55 * cab), s); alvo.arco = b * .5; alvo.cima = .4 * sv(0, .5, t); alvo.presas = 1; alvo.rugas = .3 * b; alvo.raboAmp = .07; alvo.raboVel = .8; alvo.raboCurva = .5 * s; alvo.raboBase = .12 * s; alvo.respira = 1 + 2.4 * s + b; alvo.ritmo = mix(1.7, 1.25, s); alvo.fundo = 8 * s; alvo.lado = 6 * s; alvo.pisca = false; alvo.vaga = 0;
  }};
function entra(nome) {
  cena = CENA[nome] ? nome : "normal"; t0 = relogio; pulos = []; manha = null; gotas = []; proxManha = max(proxManha, t0 + 4); proxPisca = max(proxPisca, t0 + 1.6);
  if (cena === "feliz") pulo(.34, 11);
  if (cena === "festa") for (let k = 0; k < 30; k++) { pulo(k * 5.2 + .16, 52); pulo(k * 5.2 + .72, 34); }
  if (cena === "surpreso") pulo(.02, 74);
  if (cena === "triste") for (let k = 0; k < 40; k++) gotas.push({t: relogio + 1.9 + k * 6.4, x: 116, y: 316, dx: -8}, {t: relogio + 4.4 + k * 6.4, x: 362, y: 328, dx: 9});
}
function corpoEm(x, y) {                         // a mesma conta do desenho, para saber onde está o pescoço
  const T = estado.tronco, h = lim((CHAO - y) / 430, 0, 1.25), k = h * h * (3 - 2 * min(h, 1)), d = exp(-(((x - 370) / 190) ** 2 + ((y - 745) / 150) ** 2));
  x += (x - EIXO) * T[2] * d * .95; y -= T[2] * 95 * k; x += T[0] * k; y += T[1] * (x - EIXO) * k; return [EIXO + (x - EIXO) * estado.sx, CHAO + (y - CHAO) * estado.sy];
}
const estado = {tronco: [0, 0, 0, 0], sx: 1, sy: 1};
function passo(h) {
  relogio += h; const t = relogio - t0; limpaAlvo(); CENA[cena](t);
  // vida própria: piscar, olhar em volta, mexer as orelhas
  if (alvo.pisca && relogio > proxPisca) { piscaEm = relogio; piscaDupla = acaso() < .22; proxPisca = relogio + 2.2 + acaso() * 3.6; }
  const p = relogio - piscaEm, pisca = p < .5 ? max(sv(0, .075, p) * (1 - sv(.10, .24, p)), piscaDupla ? sv(.27, .33, p) * (1 - sv(.36, .5, p)) : 0) : 0;
  if (alvo.vaga && relogio > proxOlhar) { mira = acaso() < .5 ? [0, 0] : [(acaso() * 2 - 1) * .75, (acaso() * 2 - 1) * .4]; proxOlhar = relogio + .7 + acaso() * 2.6; if (abs(mira[0] - M.olharX.x) > .7 && alvo.pisca) proxPisca = min(proxPisca, relogio + .05); }
  if (alvo.vaga) { alvo.olharX += mira[0]; alvo.olharY += mira[1]; }
  if (cena === "normal" && !manha && relogio > proxManha) { manha = ["inclina", "lambe", "espia"][floor(acaso() * 3)]; manhaT = relogio; proxManha = relogio + 7 + acaso() * 8; }
  if (relogio > proxOrelha) { contracao[acaso() < .5 ? 0 : 1] = relogio; proxOrelha = relogio + 1.6 + acaso() * 4.5; }
  const treme = i => { const c = relogio - contracao[i]; return c < .42 ? sin(c * 46) * exp(-c * 9) * .20 : 0; };
  // pulo: agacha, sai do chão, cai e amassa
  let agacha = 0;
  for (const q of pulos) if (!q.feito) { const d = q.t - relogio; if (d < .13 && d > 0 && altura <= 0) agacha = 1; if (d <= 0) { q.feito = true; if (altura <= 1) { vel = sqrt(2 * 4300 * q.alto); altura = .01; M.amassa.v += 1.6; } } }
  if (altura > 0) { vel -= 4300 * h; altura += vel * h; if (altura <= 0) { altura = 0; M.amassa.v -= lim(-vel * .0034, 0, 3.4); M.raboLag.v -= vel * .006; M.orelE.v -= vel * .0034; M.orelD.v -= vel * .0034; pousou = relogio; vel = 0; } }
  if (altura <= 0) vel = 0;
  alvo.amassa = agacha ? .87 : 1 + lim(vel * .00007, -.02, .07) * (altura > 0 ? 1 : 0);
  if (altura > 4) { alvo.enE *= 1.05; alvo.enD *= 1.05; }
  // orelhas e rabo ficam para trás do movimento
  const arrasta = lim(-nec.vy * .00022, -.22, .22); alvo.orelE += treme(0) - arrasta; alvo.orelD += treme(1) - arrasta; M.raboLag.alvo = lim(nec.vy * .00035 + nec.vx * .0006, -.4, .4);
  for (const n in M) if (n !== "raboLag" && n in alvo) M[n].alvo = alvo[n];
  if (cena === "feliz" || cena === "festa" || cena === "surpreso") M.cy.k = M.inclina.k = 260; else M.cy.k = M.inclina.k = cena === "bravo" ? 210 : 95;
  for (const l of ["E", "D"]) { const m = M["an" + l], antes = m.x; if (m.alvo < .05 && antes > .22 && antes + m.v * h <= .22) M.amassa.v -= .32; }
  for (const n in M) M[n].anda(h); for (const l of ["E", "D"]) { const m = M["an" + l]; if (m.x < 0) { m.x = 0; m.v = max(0, m.v); } }
  const B = BOCA[alvo.boca]; bocaM.forEach((m, i) => { m.alvo = B[i]; m.anda(h); });
  ritmo += (alvo.ritmo - ritmo) * h * 1.6; folego += (alvo.respira - folego) * h * 2; respiro += ritmo * h; faseRabo += (M.raboAmp.x < 0 ? 1 : 1) * (faseVel += (alvo.raboVel - faseVel) * h * 3) * h; tremor += (alvo.tremor - tremor) * h * 7;
  // mesma respiração nas costelas e nos ombros; a cabeça chega um pouco depois
  estado.sy = M.amassa.x; estado.sx = 1 + (1 - M.amassa.x) * .72; const tr = tremor * (sin(relogio * 88) + sin(relogio * 131)) * .5; const inspira = (.5 - .5 * cos(respiro)) ** 1.4;
  estado.tronco = [M.lado.x + tr * 1.1, M.torce.x, .030 * folego * inspira - M.fundo.x * .0006, M.arrepio.x];
  const [nx, ny] = corpoEm(368, 668), wy = ny - altura - 668 + M.fundo.x * .5, wx = nx - 368; nec.vy = (wy - nec.y) / h; nec.vx = (wx - nec.x) / h; nec.y = wy; nec.x = wx;
  cabecaY.alvo = wy; cabecaX.alvo = wx; cabecaY.anda(h); cabecaX.anda(h); if (abs(cabecaY.x - wy) > 12) cabecaY.x = wy + 12 * Math.sign(cabecaY.x - wy);
  estado.fechaE = max(alvo.fechaE, pisca); estado.fechaD = max(alvo.fechaD, pisca); if (alvo.fechaE < 0 && !pisca) estado.fechaE = alvo.fechaE; if (alvo.fechaD < 0 && !pisca) estado.fechaD = alvo.fechaD;
  abre[0] += (1 - estado.fechaE - abre[0]) * min(1, h * (pisca ? 60 : 24)); abre[1] += (1 - estado.fechaD - abre[1]) * min(1, h * (pisca ? 60 : 24));
}
let faseVel = 1.6, sobra = 0; const abre = [1, 1];
function confere() {                            // um número inválido faria uma parte do gatinho sumir: volta ao repouso
  const bom = Number.isFinite; for (const n in M) if (!bom(M[n].x) || !bom(M[n].v)) { M[n].x = bom(alvo[n]) ? alvo[n] : 0; M[n].v = 0; }
  for (const m of [cabecaX, cabecaY]) if (!bom(m.x) || !bom(m.v)) m.x = m.v = m.alvo = 0; for (const c of ["x", "y", "vx", "vy"]) if (!bom(nec[c])) nec[c] = 0;
  bocaM.forEach((m, i) => { if (!bom(m.x) || !bom(m.v)) { m.x = BOCA.neutra[i]; m.v = 0; } }); if (!bom(altura) || !bom(vel)) altura = vel = 0; for (const i of [0, 1]) if (!bom(abre[i])) abre[i] = 1;
  if (!bom(respiro)) respiro = 0; if (!bom(faseRabo)) faseRabo = 0; if (!bom(ritmo)) ritmo = 1.7; if (!bom(folego)) folego = 1; if (!bom(tremor)) tremor = 0; if (!bom(faseVel)) faseVel = 1.6;
}

// ---------------------------------------------------------------- desenho
let roupas = {}; const T = {};
for (const n of ["tronco", "corpo", "rabo", "cabeca", "pernas", "bracos", "palma"]) T[n] = textura(arte[n]);
function desenha() {
  const W = tela.width, H = tela.height; gl.viewport(0, 0, W, H); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
  const E = {abreE: abre[0], abreD: abre[1], relogio, tremeluz: M.agua.x, boca: bocaM.map(m => m.x), gotas: gotas.map(g => [(relogio - g.t) / 2.3, g.x, g.y, g.dx]).filter(g => g[0] > 0 && g[0] < 1)};
  for (const n of ["cima", "baixo", "arco", "bravo", "olharX", "olharY", "pupila", "fenda", "amor", "pede", "agua", "corado", "rugas", "lingua", "presas", "focinho", "chia", "canino"]) E[n] = M[n].x;
  E.amor = max(0, E.amor); E.pede = lim(E.pede, 0, 1.12); E.lingua = lim(E.lingua, 0, 1.1); desenhaRosto(E);
  // rabo: onda que anda da base para a ponta
  const A = M.raboAmp.x, base = M.raboBase.x + M.raboLag.x * .4, cv = M.raboCurva.x;
  RABO.dobra(s => base * sv(0, .3, s) + cv * s * s + M.raboLag.x * s + A * sin(faseRabo - s * 2.6) * s ** 1.15 + A * .35 * sin(faseRabo * .53 - s * 1.7) * s, () => 1, 0, 0, -.62 * max(0, M.arrepio.x));
  for (const [i, l] of [[0, "E"], [1, "D"]]) { const o = M["om" + l].x, c = M["co" + l].x, p = M["pu" + l].x, e = M["en" + l].x;
    PATA[i].dobra(s => o * sv(.02, .28, s) + c * sv(.30, .62, s) + p * sv(.66, .84, s), s => mix(1, e, janela(s, .02, .86, .14)) * (1 - .30 * lim(abs(c) / 2.15, 0, 1) * (1 - sv(.30, .5, s))), 0, -45 * lim(abs(c) / 2.15, 0, 1.1), lim(abs(c) * .11, 0, .24)); }
  gl.uniform4fv(U.tronco, estado.tronco); gl.uniform4f(U.tronco2, estado.sx, estado.sy, 0, 0); gl.uniform3f(U.mundo, -altura, 0, 0);
  gl.uniform4f(U.cab, M.guinada.x, M.inclina.x, M.giro.x + tremor * sin(relogio * 97) * .002, M.perto.x);
  gl.uniform4f(U.cab2, cabecaX.x + M.cx.x + tremor * sin(relogio * 109) * .9, cabecaY.x + altura + M.cy.x, max(0, bocaM[6].x) * .20, M.bochecha.x);
  gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, T.pernas);
  const v = s => roupas[s] || {}, r = v("roupa"), topo = v("cabeca");
  const orelhas = (k, sobe, duro) => { gl.uniform4f(U.ore, M.orelE.x * k, M.orelD.x * k, M.dobE.x * k, M.dobD.x * k); gl.uniform4f(U.ore2, duro ? 0 : M.cenho.x, M.almofada.x, sobe, duro); };
  orelhas(topo.cabeca ? 0 : 1, 0, 0);
  pinta(v("costas").tex, GRADE, 0, {cor: v("costas").cor});
  pinta(T.rabo, RABO, 0); pinta(T.tronco, GRADE, 0); const alta = ["E", "D"].map((l, i) => M["le" + l].x > .012 || M["an" + l].x > .02 ? braco(i) : null); pinta(r.semManga && (alta[0] ? r.semManga[0] : alta[1] && r.semManga[1]) || r.tex, GRADE, 0, {cor: r.cor});
  for (const i of [0, 1]) if (alta[i]) pinta(r.pata || T.corpo, BRACO[i].cima, 0, {masc: i}); for (const i of [0, 1]) if (!alta[i]) pinta(r.pata || T.corpo, PATA[i], 0, {masc: i});
  pinta(v("capa").tex, GRADE, 0, {cor: v("costas").cor}); pinta(v("pescoco").tex, GRADE, 0, {cor: v("pescoco").cor});
  for (const i of [0, 1]) if (alta[i]) {        // a pata erguida fica na frente do corpo e faz sombra nele (só onde há gatinho)
    const a = alta[i], pele = r.pata || T.corpo, B = BRACO[i], de = k => i ? [0, 0, k] : [0, k, 0], palma = [0, 0, 112 / LW, 116 / LH]; gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, T.bracos);
    gl.blendFuncSeparate(gl.ZERO, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE);
    for (const [x, y, k] of [[2, 4, .20], [4, 9, .17], [6, 15, .12], [8, 22, .08]]) { gl.uniform3f(U.mundo, y - altura, x, 0); const q = k * a.sombra; if (a.dobra > 0) pinta(pele, B.baixo, 0, {peso: [q * a.dobra, 0, 0]}); if (a.frente > 0) pinta(pele, B.pata, 0, {peso: de(q * a.frente)}); if (a.palma > 0) pinta(T.palma, B.palma, 0, {peso: [q * a.palma, 0, 0], caixa: palma}); }
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.uniform3f(U.mundo, -altura, 0, 0);
    pinta(pele, B.baixo, 0, {peso: [1, 0, 0]}); if (a.frente > 0) pinta(pele, B.pata, 0, {peso: de(a.frente)}); if (a.palma > 0) pinta(T.palma, B.palma, 0, {peso: [a.palma, 0, 0], caixa: palma});
  }
  if (topo.forro) { orelhas(0, 0, 1); pinta(topo.forro, GRADE, 1); orelhas(0, 0, 0); } pinta(topo.cabeca || T.cabeca, GRADE, 1, {orelhas: true}); pinta(texRosto, GRADE, 1, {caixa: CAIXA});
  pinta(v("rosto").tex, GRADE, 1, {cor: v("rosto").cor}); if (topo.cabeca) orelhas(0, 0, 1); pinta(topo.tex, GRADE, 1, {cor: topo.cor});
  if (topo.orelhas) { orelhas(.45, SOBE, 1); pinta(topo.orelhas, GRADE, 1, {orelhas: true}); }        // passando pelas aberturas do capacete
}
return {
  cara: entra, get cena() { return cena; }, get altura() { return altura; },
  veste(itens) { for (const s in roupas) for (const x of [roupas[s].tex, roupas[s].pata, roupas[s].cabeca, roupas[s].orelhas, roupas[s].forro, ...(roupas[s].semManga || [])]) if (x) gl.deleteTexture(x); roupas = {}; for (const s in itens) if (itens[s] && itens[s].img) roupas[s] = {tex: textura(itens[s].img), cor: itens[s].hue ? matiz(itens[s].hue) : null};
    if (roupas.cabeca && itens.cabeca.cobre) {  // capacete: a cabeça vai sem as orelhas (e elas voltam por cima, no que tem aberturas)
      const c = document.createElement("canvas"), x = c.getContext("2d"); c.width = LW; c.height = LH; x.beginPath(); for (const [a, b] of CASCO) x.lineTo(a * LW / 100, b * LH / 100); x.clip(); x.drawImage(arte.cabeca, 0, 0, LW, LH); x.globalCompositeOperation = "source-atop";
      for (const [a, b, r] of [[163, 392, 96], [582, 414, 98]]) { const q = x.createRadialGradient(a, b, r * .62, a, b, r); q.addColorStop(0, "#0a0a0c"); q.addColorStop(1, "#0a0a0c00"); x.fillStyle = q; x.fillRect(a - r, b - r, 2 * r, 2 * r); }        // sombra no lugar das orelhas
      const f = document.createElement("canvas"), y = f.getContext("2d"); f.width = LW; f.height = LH; y.fillStyle = "#0a0a0c"; y.beginPath(); y.ellipse(381, 460, 234, 164, 0, 0, 7); y.fill(); roupas.cabeca.forro = textura(f);
      roupas.cabeca.cabeca = textura(c); if (itens.cabeca.orelhas) roupas.cabeca.orelhas = textura(itens.cabeca.orelhas); }
    if (roupas.roupa) { const c = document.createElement("canvas"); c.width = LW; c.height = LH; const x = c.getContext("2d"); x.drawImage(arte.corpo, 0, 0, LW, LH); if (itens.roupa.hue) x.filter = `hue-rotate(${itens.roupa.hue}deg)`; x.drawImage(itens.roupa.img, 0, 0, LW, LH); roupas.roupa.pata = textura(c);
      const x2 = document.createElement("canvas").getContext("2d", {willReadFrequently: true}); x2.canvas.width = LW; x2.canvas.height = LH; x2.drawImage(itens.roupa.img, 0, 0, LW, LH);
      if (x2.getImageData(327, 912, 1, 1).data[3] > 128) roupas.roupa.semManga = [[240, 369], [369, 500]].map(([a, b]) => { const c = document.createElement("canvas"); c.width = LW; c.height = LH; const x = c.getContext("2d"), q = x.createLinearGradient(0, 838, 0, 862); q.addColorStop(0, "#0000"); q.addColorStop(1, "#000");
        x.drawImage(itens.roupa.img, 0, 0, LW, LH); x.globalCompositeOperation = "destination-out"; x.fillStyle = q; x.fillRect(a, 838, b - a, 172); return textura(c); }); } },
  avanca(dt) {                                  // dois quadros podem chegar no mesmo instante (ou fora de ordem): sem tempo passado, nada anda
    sobra = min(sobra + (dt > 0 ? dt : 0), .1); if (!(sobra > 1 / 1000)) return;
    const n = Math.ceil(sobra * 240), h = sobra / n; sobra = 0; for (let i = 0; i < n; i++) passo(h); confere();
  },
  desenha, M, estado
};
}
"""

HOST = r"""
// ---------------------------------------------------------------- o gatinho numa caixa da página
const OLHOS_V2 = /*EYES*/, PECAS_V2 = "/*PIECES*/".split(" "), fotosV2 = {};
function fotoArte(nome) {
  if (!fotosV2[nome]) fotosV2[nome] = new Promise((ok, erro) => {
    const i = new Image();
    i.onload = () => ok(i);
    i.onerror = () => { delete fotosV2[nome]; erro(new Error("imagem")); };
    i.src = `/arte/${nome}.webp`;
  });
  return fotosV2[nome];
}
const coresV2 = new Map();
function fotoCor(nome, base, cor) {            // o item já pintado da cor escolhida; sem cor, a imagem como ela é
  if (!cor) return fotoArte(nome);
  const chave = nome + cor;
  if (!coresV2.has(chave)) {
    const p = fotoArte(nome).then(img => pintaItem(img, base, cor));
    p.catch(() => coresV2.delete(chave));
    coresV2.set(chave, p);
    if (coresV2.size > 12) coresV2.delete(coresV2.keys().next().value);
  }
  return coresV2.get(chave);
}
function pintaItem(img, base, cor) {           // só muda o que é da cor principal: pelo branco, sombras e fivelas ficam
  const c = el("canvas"), l = c.width = img.naturalWidth, a = c.height = img.naturalHeight, x = c.getContext("2d", {willReadFrequently: true});
  x.drawImage(img, 0, 0);
  const luz = (r, g, b) => .30 * r + .59 * g + .11 * b, rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const dados = x.getImageData(0, 0, l, a), p = dados.data, B = base ? rgb(base) : [158, 158, 158], Lb = luz(...B), bc = B.map(v => v - Lb), bb = Math.hypot(...bc), falta = Math.max(0, 40 - luz(...rgb(cor))), alto = .8 * Math.min(1, Lb / 150);
  const t = rgb(cor).map(v => v + falta);      // preto puro apagaria as dobras do tecido
  for (let k = 0; k < p.length; k += 4) {
    if (!p[k + 3]) continue;
    const L = luz(p[k], p[k + 1], p[k + 2]);
    if (bb < 26) {                             // branco (asas) ou de várias cores (flores): tinge tudo
      const v = L / Lb, m = base ? 1 : .88, tom = Lb < 100 ? 1 - Math.exp(-1.9 * v) : Math.min(1, v);       // item preto: a cor clara não estoura
      for (let i = 0; i < 3; i++) p[k + i] = p[k + i] * (1 - m) + m * (t[i] * tom + (255 - t[i]) * Math.min(1, Math.max(0, v - 1) * alto));
      continue;
    }
    const d = [p[k] - L, p[k + 1] - L, p[k + 2] - L], n = Math.hypot(...d);
    if (n < 1) continue;
    const e = d[0] * bc[0] + d[1] * bc[1] + d[2] * bc[2], q = Math.min(1, Math.max(0, (e / n / bb - .45) / .4)), w = q * q * (3 - 2 * q), f = e / bb / bb;
    if (w) for (let i = 0; i < 3; i++) p[k + i] = p[k + i] * (1 - w) + w * (L + f * (t[i] - Lb) + (d[i] - f * bc[i]) * .3);
  }
  x.putImageData(dados, 0, 0);
  return c;
}
const ehCapacete = u => !!u && u.item.startsWith("capacete");       // cobre a cabeça: as orelhas de baixo somem
function camadasDaFoto(look) {                 // [arquivo, item, vai dentro do capacete?]
  const l = [], vai = s => { if (look[s]) l.push([`${s}-${look[s].item}`, look[s]]); };
  vai("costas"); l.push(["parado-corpo"]); vai("roupa");
  if (look.costas && look.costas.item === "capa") l.push(["costas-capa-frente", look.costas]);
  vai("pescoco"); l.push(["parado-cabeca", null, ehCapacete(look.cabeca)]); vai("rosto"); vai("cabeca");
  if (look.cabeca && look.cabeca.item === "capacete-orelhas") l.push(["capacete-so-orelhas"]);
  return l;
}
function gatoVivo(poe, quadro) {               // quadro(altura): a que altura ele está do chão, a cada desenho
  let tela = null, gato = null, foto = null, medidor = null, quer = false, look = {}, nome = "normal", vez = 0, perdas = 0, nitidez = 1;
  function mede() {
    if (!tela || !tela.clientWidth) return;
    const k = Math.min(2, window.devicePixelRatio || 1), l = Math.min(1400, Math.round(tela.clientWidth * k * nitidez)), a = Math.round(l * 1.4);
    if (tela.width !== l || tela.height !== a) { tela.width = l; tela.height = a; if (gato) gato.desenha(); }
  }
  function arruma() {                          // as roupas chegam depois: vale a última pedida
    const minha = ++vez, itens = {}, pedidos = [];
    let orelhas = null;
    const pede = (parte, arquivo, u) => pedidos.push(fotoCor("m-" + arquivo, u.base, u.color).then(img => { itens[parte] = {img, hue: u.color ? 0 : u.hue, cobre: ehCapacete(u)}; }));
    for (const s in look) pede(s, `${s}-${look[s].item}`, look[s]);
    if (look.costas && look.costas.item === "capa") pede("capa", "costas-capa-frente", look.costas);
    if (look.cabeca && look.cabeca.item === "capacete-orelhas") pedidos.push(fotoArte("m-capacete-so-orelhas").then(img => { orelhas = img; }));
    Promise.all(pedidos).then(() => { if (itens.cabeca) itens.cabeca.orelhas = orelhas; if (gato && minha === vez) gato.veste(itens); }, () => {});
  }
  function tira() {
    if (medidor) medidor.disconnect();
    if (tela) { const g = tela.getContext("webgl2") || tela.getContext("webgl"), x = g && g.getExtension("WEBGL_lose_context"); tela.remove(); tela = gato = medidor = null; if (x) x.loseContext(); }
  }
  function fotografa() {                       // onde o desenho vivo não roda, fica uma foto dele com as roupas
    if (!foto) { foto = el("canvas", "vivo"); foto.width = 860; foto.height = 1204; poe(foto); }
    const minha = ++vez, l = camadasDaFoto(look);
    Promise.all(l.map(([arquivo, u]) => u ? fotoCor("m-" + arquivo, u.base, u.color) : fotoArte("m-" + arquivo))).then(imagens => {
      if (!foto || minha !== vez) return;
      const x = foto.getContext("2d");
      x.clearRect(0, 0, 860, 1204);
      imagens.forEach((img, i) => {
        const [, u, tampa] = l[i];
        x.save();
        if (tampa) { x.beginPath(); for (const [a, b] of CASCO) x.lineTo(a * 8.6, 194 + b * 10.1); x.clip(); }
        if (u && u.hue && !u.color) x.filter = `hue-rotate(${u.hue}deg)`;
        x.drawImage(img, 0, 194, 860, 1010);
        x.restore();
      });
    }, () => {});
  }
  function guardaFoto() { if (foto) foto.remove(); foto = null; }
  function para(motivo, volta) {
    tira();
    fotografa();
    if (quadro) quadro(0);
    fetch("/mascote-parado/" + motivo).catch(() => {});                                     // fica anotado no log do programa
    if (volta) setTimeout(() => { if (quer && !tela) comeca(); }, 4000);
  }
  function comeca() {
    const minha = tela = el("canvas", "vivo");
    let antes = 0, falta = 0, pintado = 0, vistos = 0, lentos = 0;
    const anda = agora => {
      if (tela !== minha) return;
      requestAnimationFrame(anda);
      const d = agora - antes;
      if (d > 0) { antes = agora; falta = Math.min(.1, falta + d / 1000); }
      if (d > 0 && d < 500) {                  // acima disso a página estava escondida, não lenta
        if (d > 110) lentos++;
        if (++vistos >= 60) { if (lentos > 45) { if (nitidez < .4) { para("lento"); return; } nitidez *= .6; mede(); } vistos = lentos = 0; }        // pesado: menos pontos
      }
      if ((nome === "normal" || nome === "dormindo") && agora - pintado < 28) return;       // parado, 30 quadros bastam
      pintado = agora;
      gato.avanca(falta);
      falta = 0;
      gato.desenha();
      if (quadro) quadro(gato.altura);
    };
    poe(minha);
    minha.addEventListener("webglcontextlost", e => { e.preventDefault(); if (tela === minha) para("placa", ++perdas < 4); });
    medidor = new ResizeObserver(mede);
    medidor.observe(minha);
    mede();
    Promise.all(PECAS_V2.map(p => fotoArte("m2-" + p))).then(fotos => {
      if (tela !== minha) return;
      const arte = {olhos: OLHOS_V2};
      PECAS_V2.forEach((p, i) => { arte[p] = fotos[i]; });
      try { gato = Gatinho(minha, arte); } catch (e) { console.warn("Mascote:", e); }
      if (!gato) { para("webgl"); return; }
      gato.cara(nome);
      arruma();
      gato.desenha();
      guardaFoto();
      antes = performance.now();
      requestAnimationFrame(anda);
    }, () => { if (tela === minha) para("imagem", ++perdas < 4); });
  }
  return {
    abre() { if (!quer) { quer = true; comeca(); } },
    fecha() { quer = false; tira(); guardaFoto(); },
    cara(n) { nome = n; if (gato) gato.cara(n); },
    veste(l) { const novo = JSON.stringify(l) !== JSON.stringify(look); look = l; if (novo) { if (gato) arruma(); else if (foto) fotografa(); } }
  };
}
""".replace("/*EYES*/", EYES.replace("\n", " ")).replace("/*PIECES*/", " ".join(PIECES))

JS = ENGINE + HOST
