import io, sys, collections
sys.path.insert(0, ".")
from PIL import Image
from playwright.sync_api import sync_playwright
from services.overlay import OverlayServer, build_state
from services.overlay import *
from services.config_store import Config
from services import mascot as M
s = OverlayServer(); s.start(0); c = Config()
def st(): s.set_state(build_state(c, SessionStats(), GiftBoard(), LikeBoard()))
def cheio(im, caixa):
    p = im.crop(caixa).getchannel("A"); return round(100 * sum(p.histogram()[40:]) / (p.width * p.height))
with sync_playwright() as p:
    for nome, args in (("d3d11 (WARP)", ["--use-gl=angle", "--use-angle=d3d11-warp"]), ("d3d9", ["--use-gl=angle", "--use-angle=d3d9"]), ("opengl/sem placa", ["--enable-unsafe-swiftshader"]), ("sem WebGL", ["--disable-3d-apis"])):
        br = p.chromium.launch(channel="msedge", args=args); g = br.new_page(viewport={"width": 250, "height": 350}); erros = []
        g.on("pageerror", lambda e: erros.append(str(e)[:200])); g.on("console", lambda m: erros.append(m.text[:200]) if m.type in ("error", "warning") and "404" not in m.text and "GPU stall" not in m.text else None)
        c.mascot_look = {}; st(); g.goto(f"http://localhost:{s.port}/mascote"); g.wait_for_timeout(2500)
        r = {"modo": g.evaluate("document.querySelector('#mascote').dataset.modo"), "motor": g.evaluate("(()=>{const x=document.createElement('canvas').getContext('webgl');if(!x)return 'nenhum';const e=x.getExtension('WEBGL_debug_renderer_info');return x.getParameter(e?e.UNMASKED_RENDERER_WEBGL:x.RENDERER)})()"), "edge": br.version}
        print("\n==", nome, r)
        for face, look in (("normal", "Natural"), ("bravo", "Natural"), ("festa", "Natal"), ("triste", "Realeza"), ("surpreso", "Natural")):
            c.mascot_look = M.READY[look]; st(); g.evaluate("f => cara(f)", face); g.wait_for_timeout(1100)
            im = Image.open(io.BytesIO(g.screenshot(omit_background=True))).convert("RGBA")
            print("  ", face, look, "testa esq", cheio(im, (60, 175, 100, 200)), "testa dir", cheio(im, (115, 175, 155, 200)), "rosto", cheio(im, (60, 200, 155, 235)), "corpo", cheio(im, (75, 270, 145, 340)), "rabo", cheio(im, (165, 240, 210, 325)), "modo", g.evaluate("document.querySelector('#mascote').dataset.modo"))
        print("  erros:", erros[:4]); br.close()
s.stop()
