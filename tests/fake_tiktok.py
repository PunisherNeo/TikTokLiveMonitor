"""TikTok de mentira: página da live, servidor de assinatura e WebSocket locais.

Fala o mesmo protocolo (HTTP + Protobuf), então a biblioteca TikTokLive real é
exercitada do começo ao fim, sem internet.
"""
from __future__ import annotations

import asyncio
import gzip
import itertools
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from TikTokLive.events import (CommentEvent, ControlEvent, EmoteChatEvent, GiftEvent, JoinEvent, LikeEvent, LinkMicArmiesEvent,
                               LinkMicBattleEvent, LinkmicBattleTaskEvent, LinkMicBattleItemCardEvent, RoomUserSeqEvent, SocialEvent)
from TikTokLive.proto import ProtoMessageFetchResult, ProtoMessageFetchResultBaseProtoMessage, WebcastPushFrame
from TikTokLive.proto.custom_proto import ControlAction
from TikTokLiveProto.v3.webcast.model.message import UseTop3Card

ROOM = 7300000000000000001
ROOM2 = 7300000000000000002
ROOMS = {"outra_live": ROOM2}
_ids = itertools.count(7400000000000000000)


def new_id() -> int:
    return next(_ids)


def user(username="", nickname="", user_id=0):
    return {"id": user_id or abs(hash(username)) % 10**12 + 1, "nickname": nickname, "displayId": username}


def common(method, msg_id=None):
    return {"method": method, "msgId": str(msg_id or new_id()), "roomId": str(ROOM),
            "createTime": str(int(time.time() * 1000))}


def comment(username, nickname, text, msg_id=None, follows=None, mutual=False, moderator=False, status=None, **person):
    """follows: None = o TikTok não manda a identidade; True/False = segue ou não o dono da live.
    status: o "status de seguir" nos dados da pessoa (0 não segue, 1 segue, 2 amigos)."""
    data = {"common": common("WebcastChatMessage", msg_id), "user": user(username, nickname) | person, "content": text}
    if status is not None:
        data["user"]["followInfo"] = {"followStatus": str(status), "followerCount": "10"}
    if follows is not None:
        data["userIdentity"] = {"isFollowerOfAnchor": bool(follows), "isMutualFollowingWithAnchor": mutual,
                                "isModeratorOfAnchor": moderator}
    return CommentEvent.from_dict(data)


def _emote(sticker_id):
    return {"emoteId": sticker_id, "image": {"urlList": [f"https://127.0.0.1:9/{sticker_id}.webp"]}}


def stickers(username, nickname, *ids, msg_id=None):
    """Mensagem só de figurinhas."""
    return EmoteChatEvent.from_dict({"common": common("WebcastEmoteChatMessage", msg_id),
                                     "user": user(username, nickname), "emoteList": [_emote(i) for i in ids]})


def comment_with_stickers(username, nickname, text, *ids):
    return CommentEvent.from_dict({"common": common("WebcastChatMessage"), "user": user(username, nickname),
                                   "content": text, "emotes": [{"index": 0, "emote": _emote(i)} for i in ids]})


def _social(kind, username, nickname, msg_id=None):
    data = {"common": common("WebcastSocialMessage", msg_id), "user": user(username, nickname)}
    data["common"]["displayText"] = {"key": f"pm_main_{kind}_message_viewer_2"}
    return SocialEvent.from_dict(data)


def follow(username, nickname, msg_id=None):
    return _social("follow", username, nickname, msg_id)


def share(username, nickname, msg_id=None):
    return _social("share", username, nickname, msg_id)


def join(username, nickname, msg_id=None):
    return JoinEvent.from_dict({"common": common("WebcastMemberMessage", msg_id), "user": user(username, nickname)})


def viewers(total):
    return RoomUserSeqEvent.from_dict({"common": common("WebcastRoomUserSeqMessage"), "total": str(total)})


def gift(username, nickname, gift_id=5655, name="Rose", count=1, end=1, price=1, gift_type=1,
         group=0, msg_id=None, image=None, to=None, photo=None):
    data = {"common": common("WebcastGiftMessage", msg_id), "user": user(username, nickname),
            "giftId": str(gift_id), "repeatCount": count, "repeatEnd": end, "groupId": str(group)}
    if photo:
        data["user"]["avatarThumb"] = {"urlList": photo}
    if to:
        data["toUser"] = {"id": str(to[1]), "displayId": to[0], "nickname": to[0]}
    if gift_type is not None:
        data["gift"] = {"id": str(gift_id), "name": name, "type": gift_type, "diamondCount": price}
        if image:
            data["gift"]["image"] = {"urlList": ["http://sem-https.invalido/x.png", image]}
    return GiftEvent.from_dict(data)


def anchor(user_id, nickname, username, room, photo=None):
    person = {"userId": str(user_id), "nickName": nickname, "displayId": username, "roomId": str(room)}
    if photo:
        person["avatarThumb"] = {"urlList": photo}
    return {"key": str(user_id), "value": {"user": person}}


def battle(action, battle_id=900, scores=None, rival=("Rival", "outra_live", ROOM2), photo=None, began=None):
    """action: 4 = começou, 5 = terminou, 3 = cancelada. began: há quantos segundos começou, pelo relógio do TikTok."""
    data = {"common": common("WebcastLinkMicBattle"), "battleId": str(battle_id), "action": action,
            "anchorsInfo": [anchor(11, "Eu", "live_exemplo", ROOM, photo), anchor(22, *rival)]}
    if began is not None:
        data["battleSettings"] = {"battleId": str(battle_id), "startTimeMs": str(int((time.time() - began) * 1000)), "duration": "301"}
    if scores:
        data["battleResult"] = {"11": {"userId": "11", "score": str(scores[0])},
                                "22": {"userId": "22", "score": str(scores[1])}}
    return LinkMicBattleEvent.from_dict(data)


def armies(mine, theirs, battle_id=900, gift_id=0, coins=0, giver=0):
    """coins: o TikTok só manda para a live do outro lado; na de quem recebeu vem zero."""
    return LinkMicArmiesEvent.from_dict({"common": common("WebcastLinkMicArmies"), "battleId": str(battle_id),
                                         "giftId": str(gift_id), "totalDiamondCount": coins, "fromUserId": str(giver),
                                         "armies": {"11": {"hostscore": str(mine)}, "22": {"hostscore": str(theirs)}}})


def bonus_start(multiple=2, goal=100, mission_in=20, mission=30, reward_in=56, reward=30, battle_id=900, msg_id=None, unit=2):
    """Aviso da missão que libera o dobro/triplo, com os campos de uma batalha de verdade (os tempos são em segundos)."""
    now = time.time()
    says = lambda key, field, value: {"promptKey": key, "elems": [{"promptField": field, "value": str(value)}]}  # noqa: E731
    return LinkmicBattleTaskEvent.from_dict({
        "common": common("WebcastLinkmicBattleTaskMessage", msg_id), "battleId": str(battle_id), "taskMessageType": 0,
        "start": {"config": {
            "previewStartTime": "265", "previewStartTimestamp": str(round(now + mission_in - 15)),
            "previewConfig": [{"duration": "3", "prompt": says("pm_mt_match_speedchallenge", "dur", mission)},
                              {"duration": "7", "prompt": says("pm_mt_live_match_instructions_1", "multi", multiple)},
                              {"duration": "5", "prompt": says("pm_mt_live_match_instructions_2", "multi", goal)}],
            "targetConfig": {"targetStartTime": "250", "duration": str(mission), "progressTarget": str(goal), "promptType": 1,
                             "targetStartTimestamp": str(round(now + mission_in)), "targetType": unit},
            "rewardConfig": {"rewardStartTime": "214", "duration": str(reward), "rewardMultiple": multiple,
                             "rewardStartTimestamp": str(round(now + reward_in))}}}})


def bonus_progress(progress, battle_id=900):
    return LinkmicBattleTaskEvent.from_dict({"common": common("WebcastLinkmicBattleTaskMessage"), "battleId": str(battle_id),
                                             "taskMessageType": 1, "taskUpdate": {"progress": str(progress), "fromUserId": "5"}})


def bonus_result(result, reward_in=None, battle_id=900):
    """0 = cumpriu, 1 = não cumpriu, 2 = os dois lados."""
    stamp = str(round(time.time() + reward_in)) if reward_in is not None else "0"
    return LinkmicBattleTaskEvent.from_dict({"common": common("WebcastLinkmicBattleTaskMessage"), "battleId": str(battle_id),
                                             "taskMessageType": 2, "taskSettle": {"result": result, "rewardStartTimestamp": stamp}})


def bonus_over(battle_id=900):
    return LinkmicBattleTaskEvent.from_dict({"common": common("WebcastLinkmicBattleTaskMessage"), "battleId": str(battle_id),
                                             "taskMessageType": 3, "reward": {"status": 0}})


def card(kind, to=11, seconds=30, battle_id=900):
    """kind: 2 = luva, 10 = booster do 2º lugar, 11 = booster do 3º lugar."""
    data = {"common": common("WebcastLinkMicBattleItemCard"), "battleId": str(battle_id), "msgType": kind}
    if kind in (10, 11):
        data[f"useTop{kind - 8}Card"] = {"cardInfo": {"common": {"effectLastDuration": str(seconds), "toAnchorId": str(to),
                                                                       "sendUser": {"user": {"nickName": "Paulo"}}}},
                                         "anchorId": str(to)}
    return LinkMicBattleItemCardEvent.from_dict(data)


def power(kind, name="", to=11, who="Paulo", msg_id=None, **extra):
    """Um poder da batalha como o TikTok manda. kind: 2 luva, 3 névoa, 6 martelo, 8 onda, 12 luva do cofre."""
    field = {2: "useCriticalStrikeCard", 3: "useSmokeCard", 5: "useExtraTimeCard", 6: "useSpecialEffectCard", 7: "usePotionCard",
             8: "useWaveCard", 12: "useVaultGloveCard"}[kind]
    info = {"cardNameKey": name, "effectLastDuration": "30", "toAnchorId": str(to), "sendUser": {"user": {"nickName": who}}}
    return LinkMicBattleItemCardEvent.from_dict({
        "common": common("WebcastLinkMicBattleItemCard", msg_id), "battleId": "900", "msgType": kind,
        field: {"cardInfo": {"common": info} if kind == 12 else info, "anchorId": str(to), **extra}})


def new_power(name, to=11, who="Paulo", field=17, kind=13):
    """Um poder que o TikTok criou depois da biblioteca: chega num campo que ela não conhece."""
    body = bytes(UseTop3Card.from_dict({"cardInfo": {"common": {"cardNameKey": name, "toAnchorId": str(to),
                                                                "sendUser": {"user": {"nickName": who}}}}, "anchorId": str(to)}))
    head = bytes(LinkMicBattleItemCardEvent.from_dict({"common": common("WebcastLinkMicBattleItemCard"), "battleId": "900"}))
    tag = field << 3 | 2
    size = bytes([len(body)]) if len(body) < 128 else bytes([len(body) & 127 | 128, len(body) >> 7])
    return LinkMicBattleItemCardEvent.parse(head + bytes([0x18, kind, tag & 127 | 128, tag >> 7]) + size + body)


def like(username, nickname, count, total=0, msg_id=None, **person):
    return LikeEvent.from_dict({"common": common("WebcastLikeMessage", msg_id), "user": user(username, nickname) | person,
                                "count": count, "total": total})


def live_end():
    event = ControlEvent()
    event.action = ControlAction.STREAM_ENDED
    return event


METHODS = {CommentEvent: "WebcastChatMessage", GiftEvent: "WebcastGiftMessage", ControlEvent: "WebcastControlMessage",
           LinkMicBattleEvent: "WebcastLinkMicBattle", LinkMicArmiesEvent: "WebcastLinkMicArmies",
           LikeEvent: "WebcastLikeMessage", SocialEvent: "WebcastSocialMessage", EmoteChatEvent: "WebcastEmoteChatMessage",
           JoinEvent: "WebcastMemberMessage",
           RoomUserSeqEvent: "WebcastRoomUserSeqMessage",
           LinkmicBattleTaskEvent: "WebcastLinkmicBattleTaskMessage", LinkMicBattleItemCardEvent: "WebcastLinkMicBattleItemCard"}


def result(events, first=False, url=""):
    messages = []
    for event in events:
        method, payload = event if isinstance(event, tuple) else (METHODS[type(event)], bytes(event))
        messages.append(ProtoMessageFetchResultBaseProtoMessage(method=method, payload=payload))
    response = ProtoMessageFetchResult(messages=messages, cursor="c1", internal_ext="x")
    if first:
        response.is_first = True
        response.push_server = url
        response.route_params = {"wrss": "abc"}
    return bytes(response)


class FakeTikTok:
    def __init__(self, port=0, ws_port=0):
        self.users = {"live_exemplo": "live", "outra_live": "live", "offline": "offline"}
        self.sign_status = 200
        self.initial_events: list = []
        self.hang = False
        self.sign_calls = 0
        self.gift_list_calls = 0
        self.gift_list_rooms: list = []
        self.gift_list_languages: list = []
        self.gift_list = [{"id": 5655, "name": "Rose", "diamond_count": 1,
                           "image": {"url_list": ["https://127.0.0.1:9/rose.webp"]}},
                          {"id": 5658, "name": "Perfume", "diamond_count": 20}]
        self.api_keys: list = []
        self._ports = (port, ws_port)
        self._clients: dict = {}      # conexão -> sala

    def __enter__(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, status, body, headers=()):
                body = body if isinstance(body, bytes) else body.encode()
                self.send_response(status)
                for key, value in headers:
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if fake.hang:
                    time.sleep(3)
                parts = urlparse(self.path)
                query = parse_qs(parts.query)
                if parts.path.startswith("/@"):
                    status = fake.users.get(parts.path[2:].split("/")[0])
                    if status == "blocked":
                        return self.reply(200, "<html>captcha</html>")
                    room = ROOMS.get(parts.path[2:].split("/")[0], ROOM)
                    state = {} if status is None else {"LiveRoom": {"liveRoomUserInfo": {"user": {
                        "roomId": str(room), "uniqueId": "x", "status": 2 if status == "live" else 4}}}}
                    return self.reply(200, '<script id="SIGI_STATE" type="application/json">'
                                      + json.dumps(state) + "</script>")
                if parts.path == "/api-live/user/room/":
                    if fake.users.get(query["uniqueId"][0]) == "blocked":
                        return self.reply(200, "<html>captcha</html>")
                    return self.reply(200, json.dumps({"message": "user_not_found"}))
                if parts.path == "/webcast/gift/list/":
                    fake.gift_list_calls += 1
                    fake.gift_list_rooms.append(query.get("room_id", [None])[0])
                    fake.gift_list_languages.append((query["app_language"][0], query["webcast_language"][0]))
                    if fake.gift_list is None:
                        return self.reply(200, json.dumps({"status_code": 4003, "data": {}}))
                    return self.reply(200, json.dumps({"data": {"gifts_info": {"gifts": fake.gift_list}}}))
                if parts.path == "/webcast/room/check_alive/":
                    return self.reply(200, json.dumps({"data": [{"alive": True}]}))
                if "/webcast/fetch" in parts.path:
                    fake.sign_calls += 1
                    fake.api_keys.append(self.headers.get("X-Api-Key"))
                    if fake.sign_status != 200:
                        return self.reply(fake.sign_status, json.dumps({"message": "limite"}),
                                          [("RateLimit-Remaining", "0")])
                    body = result(fake.initial_events, first=True, url=f"ws://127.0.0.1:{fake.ws_port}/ws")
                    return self.reply(200, body, [("X-Set-TT-Cookie", "ttwid=abc; path=/")])
                self.reply(404, "{}")

        self._http = ThreadingHTTPServer(("127.0.0.1", self._ports[0]), Handler)
        self.url = f"http://127.0.0.1:{self._http.server_port}"
        threading.Thread(target=self._http.serve_forever, daemon=True).start()
        ready = threading.Event()
        threading.Thread(target=self._run_ws, args=(ready,), daemon=True).start()
        ready.wait(5)
        return self

    def __exit__(self, *exc):
        self._http.shutdown()
        self._http.server_close()
        self._loop.call_soon_threadsafe(self._ws_stop.set)
        self._ws_done.wait(5)

    def _run_ws(self, ready):
        self._ws_done = threading.Event()

        async def main():
            import websockets

            self._loop = asyncio.get_running_loop()
            self._ws_stop = asyncio.Event()

            async def handle(socket):
                query = parse_qs(urlparse(socket.request.path).query)
                self._clients[socket] = int(query.get("room_id", [ROOM])[0])
                try:
                    async for _ in socket:
                        pass
                except websockets.ConnectionClosed:
                    pass
                finally:
                    self._clients.pop(socket, None)

            async with websockets.serve(handle, "127.0.0.1", self._ports[1], subprotocols=["echo-protocol"]) as ws:
                self.ws_port = ws.sockets[0].getsockname()[1]
                ready.set()
                await self._ws_stop.wait()
        asyncio.run(main())
        self._ws_done.set()

    @property
    def connections(self):
        return len(self._clients)

    def send(self, *events, compress=True, room=ROOM):
        payload = result(events)
        frame = WebcastPushFrame(payload_type="msg", payload_encoding="pb", payload=payload)
        if compress:
            from TikTokLiveProto.v3.webcast.im import PushHeader
            frame.headers = [PushHeader(key="compress_type", value="gzip")]
            frame.payload = gzip.compress(payload)
        data = bytes(frame)

        async def broadcast():
            for socket, socket_room in list(self._clients.items()):
                if room is None or socket_room == room:
                    await socket.send(data)
        asyncio.run_coroutine_threadsafe(broadcast(), self._loop).result(5)

    def drop(self):
        """Derruba a conexão sem despedida, como numa queda de rede."""
        async def cut():
            for socket in list(self._clients):
                socket.transport.abort()
        asyncio.run_coroutine_threadsafe(cut(), self._loop).result(5)
