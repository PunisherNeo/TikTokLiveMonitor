"""Overlay para OBS / TikTok LIVE Studio: um servidor local que mostra alertas, top e meta.

Só escuta em 127.0.0.1 (este computador) e só entrega leitura: ninguém da rede acessa e
a página não consegue mudar nada no programa. As novidades vão por Server-Sent Events.
"""
from __future__ import annotations

import json
import queue
import re
import socket
import sys
import threading
from collections.abc import Callable
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from models.events import Activity, BattleUpdate, GiftReceived, Participant, SessionStats, single_line
from services.app_log import logger
from services.battle_series import BEST_OF
from services.gift_images import _safe_url
from services.gift_jar import ART as JAR_ART, jar_state
from services.likes import GiftBoard, LikeBoard, RankBoard
from services.mascot import art as mascot_art, mascot_state
from services.neon_page import FONTS as NEON_FONTS
from services.overlay_page import PAGE
from services.paths import resource_path

VIEWS = ("alerta", "top", "curtidas", "meta", "batalha", "mascote", "pote", "neon", "neon-gifters", "neon-curtidas", "tudo")
# O TikTok LIVE Studio não aceita "localhost" nem 127.0.0.1 como link: exige um nome com ponto.
# localtest.me é um domínio público que sempre aponta para o próprio computador (127.0.0.1).
STUDIO_HOST = "localtest.me"
HOSTS = ("localhost", "127.0.0.1", STUDIO_HOST)
MAX_CLIENTS = 24
KEEP_ALIVE = 15
# Por que a página deixou o mascote parado numa foto (services/mascot_rig.py).
STILL_REASONS = {"webgl": "o navegador não tem WebGL", "placa": "a placa de vídeo reiniciou",
              "lento": "o desenho ficou lento demais", "imagem": "uma imagem não carregou"}
GOAL_KINDS = {"diamonds": "Moedas", "follows": "Novos seguidores", "likes": "Curtidas", "messages": "Comentários"}
DEFAULT_COLOR = "#22D3EE"
# layout -> (nome, cor de destaque de fábrica)
THEMES = {"padrao": ("Padrão", DEFAULT_COLOR), "gatinhos": ("Gatinhos neon", "#A23BFF"),
          "fofo": ("Gatinho fofo", "#C2553D"), "fofoneon": ("Gatinho fofo neon", "#A23BFF"),
          "clean": ("Clean", "#FF9BDD"), "anonovo": ("Ano Novo", "#FFD35C")}
CLEAN = ("clean", "anonovo")             # sem painel, direto sobre a live
# O Painel Neon tem três links: os dois juntos (num destes formatos) e cada lista sozinha.
NEON_SHOW = {"duas": "Em duas faixas", "reveza": "Revezando numa faixa"}
BATTLE_LAYOUTS = {"fotos": "Pontos embaixo das fotos", "linha": "Tudo em linha"}
# As únicas imagens e fontes que o servidor entrega: nome no link -> arquivo.
ART = {f"{font}.woff2": f"assets/overlay/{font}.woff2" for font in ("fredoka", "grandstander")} | {
    f"{name}.webp": f"assets/overlay/gatinhos/{name}.webp" for name in ("gatinha", "novelo")} | {
    f"{name}.webp": f"assets/overlay/fofo/{name}.webp" for name in (
        "fofo", "fofo-neon", "fofo-olhos", "fofo-papel", "fofo-anonovo")} | mascot_art() | JAR_ART | {
    "batalha-eu.webp": "assets/overlay/mascote/mini/v2-feliz.webp", "batalha-rival.webp": "assets/overlay/mascote/mini/v2-bravo.webp"} | {
    f"{file}.woff2": f"assets/overlay/neon/{file}.woff2" for _name, file, _size, _caps in NEON_FONTS.values()}
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def overlay_url(view: str, port: int, studio: bool = False) -> str:
    host = STUDIO_HOST if studio else "localhost"
    return f"http://{host}{'' if port == 80 else f':{port}'}/{view}"


def valid_color(text: str) -> str:
    return text if _COLOR.match(text or "") else DEFAULT_COLOR


def valid_theme(name: str) -> str:
    return name if name in THEMES else "padrao"


def piece_size(piece: str, config) -> tuple[int, int]:
    """Largura e altura da fonte no OBS / LIVE Studio."""
    if piece in ("mascote", "pote"):
        return 500, 700
    if piece == "batalha":
        extra = 25 * config.overlay_battle_names + 32 * config.overlay_battle_wins
        return (900, 215) if config.overlay_battle_layout == "linha" else (700, 335 + extra)
    if piece.startswith("neon"):
        return 1000, 300 if piece == "neon" and config.overlay_neon_show != "reveza" else 150
    theme = valid_theme(config.overlay_theme)
    cats = theme in ("gatinhos", "fofo", "fofoneon")         # os bichos passam da borda do painel
    if piece in ("top", "curtidas"):
        people = config.overlay_top_count if piece == "top" else config.overlay_likes_count
        if theme in CLEAN:
            return 500, (200 if theme == "clean" else 260) + 66 * people
        return 500, (268 if cats else 100) + 52 * people
    party = theme == "anonovo"
    return {"tudo": (1080, 1920), "alerta": (800, 320 if party else 300),
            "meta": (800, 230 if party else 200 if cats else 130)}[piece]


# ------------------------------------------------------------------ o que mostrar
def _ranked(board: RankBoard | None, count: int, photos: bool) -> list[dict[str, Any]]:
    return [{"name": single_line(p.nickname or "@" + p.username), "coins": p.likes,
             **({"photo": p.avatar_url} if photos and _safe_url(p.avatar_url) else {})}
            for p in (board.ranking()[:count] if board is not None else ()) if p.likes > 0]


def battle_state(config, battle: BattleUpdate | None, username: str = "",
                 wins: tuple[int, int] = (0, 0)) -> dict[str, Any] | None:
    """O placar para a peça da batalha; None = nada na tela. `wins`: vitórias de cada lado na série."""
    if battle is None or battle.opponent is None:
        return None

    def person(who: Participant | None, name: str = "") -> dict[str, Any]:
        photo = who.avatar_url if who and (_safe_url(who.avatar_url) or str(who.avatar_url).startswith("/arte/")) else ""
        return {"name": single_line((who.nickname or who.username) if who else "") or name, "photo": photo or ""}

    width, height = piece_size("batalha", config)
    best = config.overlay_battle_best_of if config.overlay_battle_best_of in BEST_OF else 3
    return {"id": battle.battle_id, "layout": "linha" if config.overlay_battle_layout == "linha" else "fotos",
            "names": config.overlay_battle_names, "width": width, "height": height,
            "colors": [valid_color(config.overlay_battle_mine), valid_color(config.overlay_battle_rival)],
            "me": person(battle.me, username), "rival": {**person(battle.opponent, "Oponente"), "more": len(battle.opponents) - 1},
            "mine": battle.my_score or 0, "theirs": battle.opponent_score or 0, "ended": battle.phase == "end",
            "wins": {"mine": wins[0], "theirs": wins[1], "best": best} if config.overlay_battle_wins else None}


def neon_state(config, gifters: RankBoard | None, likes: RankBoard | None) -> dict[str, Any]:
    """O letreiro com os nomes passando."""
    width, height = piece_size("neon", config)
    _label, _file, size, caps = NEON_FONTS.get(config.overlay_neon_font, ("", "", 1, True))
    return {"show": config.overlay_neon_show if config.overlay_neon_show in NEON_SHOW else "duas", "width": width, "height": height,
            "font": config.overlay_neon_font, "size": size, "caps": caps, "speed": config.overlay_neon_speed,
            "back": config.overlay_neon_back, "values": config.overlay_neon_values, "frame": config.overlay_neon_frame,
            "colors": {"gifters": valid_color(config.overlay_neon_gifters), "likes": valid_color(config.overlay_neon_likes)},
            "names": valid_color(config.overlay_neon_names),
            "gifters": _ranked(gifters, config.overlay_neon_count, False), "likes": _ranked(likes, config.overlay_neon_count, False)}


def example_battle(mine: int = 1240, theirs: int = 980, ended: bool = False, number: int = 0) -> BattleUpdate:
    """Uma batalha de mentira, entre dois gatinhos."""
    face = lambda user, name, art: Participant(user, name, name.casefold(), None, f"/arte/{art}.webp")
    return BattleUpdate("end" if ended else "score", f"exemplo{number}", (face(2, "Oponente", "batalha-rival"),), mine, theirs,
                        None, face(1, "Você", "batalha-eu"))


def build_state(config, stats: SessionStats, gifters: RankBoard, likes: RankBoard | None = None,
                battle: BattleUpdate | None = None, username: str = "", wins: tuple[int, int] = (0, 0)) -> dict[str, Any]:
    value = int(getattr(stats, config.overlay_goal_kind, 0) if config.overlay_goal_kind in GOAL_KINDS
                else stats.diamonds)
    step = max(1, config.overlay_goal_target)
    laps = value // step if config.overlay_goal_repeat else 0
    title = config.overlay_goal_title.strip() or "Meta de " + GOAL_KINDS.get(config.overlay_goal_kind, "Moedas").lower()
    return {
        "theme": valid_theme(config.overlay_theme), "top_height": piece_size("top", config)[1] / 20,
        "cats": config.overlay_cats,
        "color": valid_color(config.overlay_color), "seconds": config.overlay_alert_seconds,
        "top_title": "Top gifters" if valid_theme(config.overlay_theme) in CLEAN else "Top presenteadores",
        "photos": config.overlay_top_photos,
        "top": _ranked(gifters, config.overlay_top_count, config.overlay_top_photos),
        "likes_title": "Top curtidas", "likes_height": piece_size("curtidas", config)[1] / 20,
        "likes_photos": config.overlay_likes_photos, "likes_in_all": config.overlay_likes_in_all,
        "likes": _ranked(likes, config.overlay_likes_count, config.overlay_likes_photos),
        "mascot": mascot_state(config), "jar": jar_state(config), "battle": battle_state(config, battle, username, wins),
        "neon": neon_state(config, gifters, likes),
        "goal": {"title": title, "value": value, "target": step * (laps + 1), "laps": laps},
    }


def gift_alert(gift: GiftReceived) -> dict[str, Any]:
    return {"kind": "gift", "user": single_line(gift.nickname or "@" + gift.username), "gift": gift.gift_label(),
            "count": gift.quantity, "combo": gift.gift_type == 1, "coins": gift.diamond_total or 0,
            "image": gift.image_url if _safe_url(gift.image_url) else ""}


def activity_alert(activity: Activity) -> dict[str, Any]:
    text = "começou a seguir!" if activity.kind == "follow" else "compartilhou a live!"
    return {"kind": activity.kind, "user": single_line(activity.nickname or "@" + activity.username), "text": text}


def example_state(config, battle: BattleUpdate | None = None, wins: tuple[int, int] = (1, 0)) -> dict[str, Any]:
    """Top e meta de mentira, com as opções escolhidas: para a prévia e para posicionar as peças."""
    stats, board, likes = SessionStats(), GiftBoard(), LikeBoard()
    stats.diamonds = stats.follows = stats.likes = stats.messages = max(1, config.overlay_goal_target * 65 // 100)
    now = datetime.now().astimezone()
    names = ("Ana", "Bruno", "Carla", "Diego", "Elisa", "Fábio", "Gabi", "Hugo", "Íris", "João")
    for index, name in enumerate(names):
        board.add_count(name, name, 5000 // (index + 1), now)
        likes.add_count(names[index - 3], names[index - 3], 1800 // (index + 1), now)
    return build_state(config, stats, board, likes, battle or example_battle(), wins=wins)


def example_alerts(config, image: str = "") -> list[dict[str, Any]]:
    """Um alerta de cada tipo que está ligado."""
    count = max(5, config.overlay_alert_min)
    alerts: list[dict[str, Any]] = [{"kind": "gift", "user": "Ana", "gift": "Rosa", "count": count, "combo": False,
                                     "coins": count, "image": image if _safe_url(image) else ""}]
    if config.overlay_alert_follow:
        alerts.append({"kind": "follow", "user": "Bruno", "text": "começou a seguir!"})
    if config.overlay_alert_share:
        alerts.append({"kind": "share", "user": "Carla", "text": "compartilhou a live!"})
    return alerts


def _event(name: str, data: dict[str, Any]) -> bytes:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")


# ---------------------------------------------------------------------- servidor
class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # No Windows, "reuse" deixaria dois programas na mesma porta sem erro.
    allow_reuse_address = sys.platform != "win32"

    def server_bind(self) -> None:
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address) -> None:
        logger.debug("Overlay: conexão encerrada", exc_info=True)      # o OBS fechou a fonte: normal


class OverlayServer:
    def __init__(self, on_shown: Callable[[int], None] | None = None):
        self._server: _Server | None = None
        self._on_shown = on_shown            # um alerta apareceu na tela (chamado de outra thread)
        self._alert_clients: set[queue.Queue] = set()
        self._clients: set[queue.Queue] = set()
        self._lock = threading.Lock()
        self._state = ""
        self._jar = ""                       # o pote de presentes inteiro, para quem abrir a página agora
        self.port = 0
        self.joined = 0                      # quantas páginas já se ligaram

    @property
    def running(self) -> bool:
        return self._server is not None

    def clients(self) -> int:
        with self._lock:
            return len(self._clients)

    def shows_alerts(self) -> bool:
        """Há alguma página com alertas aberta, que avisa quando cada um aparece?"""
        with self._lock:
            return bool(self._alert_clients)

    def start(self, port: int) -> None:
        """Abre a porta; OSError se ela já estiver em uso."""
        self.stop()
        server = _Server(("127.0.0.1", port), self._handler())
        self._server, self.port = server, server.server_address[1]
        threading.Thread(target=server.serve_forever, args=(0.2,), name="overlay", daemon=True).start()

    def stop(self) -> None:
        server, self._server = self._server, None
        if server is None:
            return
        with self._lock:
            for client in self._clients:
                client.put(None)
        server.shutdown()
        server.server_close()

    def set_state(self, state: dict[str, Any]) -> None:
        text = json.dumps(state, ensure_ascii=False)
        if text != self._state:
            self._state = text
            self._send("estado", text)

    def alert(self, data: dict[str, Any]) -> None:
        self._send("alerta", json.dumps(data, ensure_ascii=False))

    def react(self, data: dict[str, Any]) -> None:
        """Uma reação do mascote."""
        self._send("reacao", json.dumps(data, ensure_ascii=False))

    def set_jar(self, jar: dict[str, Any]) -> None:
        """Troca o pote inteiro (live nova, tamanho mudou, esvaziado à mão)."""
        self._put(_event("pote", jar), jar)

    def drop(self, messages: list[dict[str, Any]], jar: dict[str, Any]) -> None:
        """Presentes caindo no pote; `jar` é como ele fica depois."""
        self._put(b"".join(_event("cai", message) for message in messages), jar)

    def jar_notice(self) -> None:
        """Mostra o "Pote cheio!" sem mexer no pote (para ver a fonte e a cor na prévia)."""
        self._send("avisopote", "{}")

    def _send(self, event: str, data: str) -> None:
        self._put(f"event: {event}\ndata: {data}\n\n".encode("utf-8"))      # o JSON não tem quebras de linha

    def _put(self, message: bytes, jar: dict[str, Any] | None = None) -> None:
        with self._lock:
            if jar is not None:                  # junto do envio: quem entrar agora não vê o presente duas vezes
                self._jar = json.dumps(jar, ensure_ascii=False)
            for client in self._clients:
                if client.qsize() < 200:                 # fonte travada: não acumula sem fim
                    client.put(message)

    def _join(self, alerts: bool) -> queue.Queue | None:
        with self._lock:
            if len(self._clients) >= MAX_CLIENTS:
                return None
            client: queue.Queue = queue.Queue()
            if self._state:
                client.put(f"event: estado\ndata: {self._state}\n\n".encode("utf-8"))
            if self._jar:
                client.put(f"event: pote\ndata: {self._jar}\n\n".encode("utf-8"))
            self._clients.add(client)
            if alerts:
                self._alert_clients.add(client)
            self.joined += 1
            return client

    def _leave(self, client: queue.Queue) -> None:
        with self._lock:
            self._clients.discard(client)
            self._alert_clients.discard(client)

    def _handler(self):
        overlay = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 30

            def do_GET(self) -> None:
                host = (self.headers.get("Host") or "").split(":")[0].lower()
                if host not in HOSTS:          # site de fora tentando ler pelo navegador
                    self.send_error(403)
                    return
                path = self.path.split("?")[0].strip("/")
                if path == "eventos":
                    self._events()
                elif re.fullmatch(r"mostrou/\d{1,9}", path):
                    if overlay._on_shown is not None:
                        overlay._on_shown(int(path[8:]))
                    self.send_response(204)
                    self.end_headers()
                elif path.startswith("mascote-parado/"):
                    logger.warning("O mascote ficou parado numa foto: %s.",
                                   STILL_REASONS.get(path[15:], "motivo desconhecido"))
                    self.send_response(204)
                    self.end_headers()
                elif path.startswith("arte/") and path[5:] in ART:
                    self._art(path[5:])
                elif path in VIEWS or not path:
                    body = PAGE.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Security-Policy",
                                     "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                     "img-src https: 'self' blob:; font-src 'self'; connect-src 'self'")
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_error(404)

            def _art(self, name: str) -> None:
                try:
                    body = resource_path(ART[name]).read_bytes()
                except OSError:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "font/woff2" if name.endswith("woff2") else "image/webp")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "max-age=3600")
                self.end_headers()
                self.wfile.write(body)

            def _events(self) -> None:
                client = overlay._join("alertas=1" in self.path)
                if client is None:
                    self.send_error(503)
                    return
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(b"retry: 2000\n\n")
                    self.wfile.flush()
                    while True:
                        try:
                            message = client.get(timeout=KEEP_ALIVE)
                        except queue.Empty:
                            message = b": ok\n\n"
                        if message is None:
                            return
                        self.wfile.write(message)
                        self.wfile.flush()
                except OSError:
                    pass                                             # a fonte foi fechada
                finally:
                    overlay._leave(client)

            def log_message(self, *args) -> None:
                pass

        return Handler
