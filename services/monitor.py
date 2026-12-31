"""Coordena sessão, conexão, contadores e gravação. Não conhece a interface."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, Signal

import re

from models.events import Activity, BattleRecord, BattleUpdate, ChatMessage, GiftReceived, SessionStats
from services.app_log import logger
from services.battle_bonus import BonusLog, BonusUpdate
from services.event_processor import EventProcessor, LimitedMemory
from services.history_storage import HistoryStorage
from services.live_session import SavedLive
from services.tiktok_client import CONNECTING, DISCONNECTED, LiveWorker
from services.usernames import clean_username

STOPPING = "stopping"
SEEN_SAVED = 3000             # últimas mensagens lembradas ao continuar uma live
IDENTITY_SAMPLE = 25          # comentários usados para conferir se o TikTok manda "segue você"


class Monitor(QObject):
    session_started = Signal(str)          # username
    state_changed = Signal(str, str, str)  # estado, username, sala
    retry_scheduled = Signal(int)
    chat_received = Signal(object)
    gift_received = Signal(object)
    battle_changed = Signal(object)        # BattleUpdate
    bonus_changed = Signal(object)         # BonusUpdate (dobro, triplo), nas duas lives
    power_used = Signal(object)            # PowerUse: poder da batalha usado a favor desta live
    like_received = Signal(object)         # LikeBatch
    gift_sent = Signal(object)             # GiftReceived, no começo da sequência (para os sons)
    gift_units = Signal(object, int)       # GiftReceived e quantas unidades novas chegaram agora
    gift_catalog = Signal(object)          # presentes disponíveis na sala
    foreign_gift = Signal(object)          # presente que chegou aqui, mas é para outro criador (batalha)
    battle_saved = Signal(object)          # BattleRecord
    activity_received = Signal(object)     # Activity (seguiu, compartilhou, entrou)
    stats_changed = Signal()
    log = Signal(str, str)
    # Emitidos na thread de conexão e entregues na thread da interface.
    _chat = Signal(object)
    _gift = Signal(object)
    _battle = Signal(object)
    _bonus = Signal(object)
    _power = Signal(object)
    _like = Signal(object)
    _sent = Signal(object)
    _units = Signal(object, int)
    _activity = Signal(object)
    _viewers = Signal(int)
    stickers_received = Signal(object)     # StickersSent

    def __init__(self, history_root: Path, parent=None, opponent: bool = False):
        super().__init__(parent)
        self.save_chat = self.save_gifts = self.save_battles = self.save_activity = True
        self.auto_reconnect = False
        self.sign_api_key = ""
        self.stats = SessionStats()
        self.username = ""
        self.state = DISCONNECTED
        self.room_id = ""
        self.session_id = ""
        self.rooms: list[str] = []         # salas do TikTok por onde esta live passou
        self.opponent = opponent           # monitora a live do adversário (histórico em pasta própria)
        self.gift_name = lambda gift_id: ""      # nome do presente em português (a janela liga à lista de presentes)
        self.gift_coins = lambda gift_id: 0      # preço do presente, pela mesma lista
        self._history_root = history_root
        self._worker: LiveWorker | None = None
        self._seen_ids = LimitedMemory(50_000)
        self.storage = HistoryStorage(history_root, on_message=self.log.emit)
        self.log.connect(lambda level, text: logger.log(
            {"error": 40, "warning": 30}.get(level, 20), "%s", text))
        self._chat.connect(self._handle_chat)
        self._gift.connect(self._handle_gift)
        self._battle.connect(self._handle_battle)
        self._bonus.connect(self.bonus_changed)
        self._power.connect(self.power_used)
        self._bonus_log = BonusLog(history_root)
        self._like.connect(self._handle_like)
        self._sent.connect(self._handle_sent)
        self._units.connect(self._handle_units)
        self._activity.connect(self._handle_activity)
        self._viewers.connect(self._handle_viewers)
        self._followers: set[str] = set()        # quem já foi contado como novo seguidor nesta sessão
        self._identity_checked = self._identity_seen = 0
        # Outros criadores da batalha: presentes para eles não contam aqui (vão para o painel deles).
        self.other_hosts: set[str] = set()       # @ em minúsculas
        self.other_host_ids: set[int] = set()
        self._counted = LimitedMemory(20_000)    # presentes já contados (o mesmo pode vir pelas duas lives)

    def set_saving(self, chat: bool, gifts: bool, battles: bool, activity: bool | None = None) -> None:
        self.save_chat, self.save_gifts, self.save_battles = chat, gifts, battles
        if activity is not None:
            self.save_activity = activity

    @property
    def active(self) -> bool:
        return self._worker is not None

    def _restore(self, saved: SavedLive) -> None:
        """Continua uma live de antes: mesmos números, sem contar de novo o que já foi contado."""
        self.stats = replace(saved.stats, viewers=0)
        self._followers.update(saved.followers)
        self.rooms = list(saved.rooms)
        self.session_id = saved.session_id
        for kind, event_id in saved.seen:
            self._seen_ids.remember((kind, event_id))
        for event_id in saved.counted:
            self._counted.remember(event_id)

    def snapshot(self) -> dict:
        """A parte da live em andamento que só o monitor conhece."""
        try:
            seen = [list(key) for key in list(self._seen_ids)[-SEEN_SAVED:]]
        except RuntimeError:                   # a conexão estava incluindo uma mensagem neste instante
            seen = []
        return {"session_id": self.session_id, "rooms": list(self.rooms), "stats": replace(self.stats),
                "followers": sorted(self._followers), "seen": seen, "counted": list(self._counted)[-SEEN_SAVED:]}

    def start(self, raw_username: str, room_id: str | None = None, resume: SavedLive | None = None) -> bool:
        if self.active:
            return False
        username = clean_username(raw_username) or (f"sala_{room_id}" if room_id else "")
        if not username:
            self.log.emit("warning", "Informe o usuário da live antes de conectar.")
            return False
        self.username = username
        self.stats = SessionStats()
        self._followers.clear()
        self._identity_checked = 0             # comentários olhados para saber se o TikTok informa quem segue
        self._identity_seen = 0
        self.rooms = []
        self.session_id = f"{datetime.now():%Y%m%d-%H%M%S}-{username}"
        if resume is not None:
            self._restore(resume)
        session_id = self.session_id
        if self.opponent:
            self.storage.subfolder = "adversarios/" + re.sub(r"[^\w.-]", "_", username)
        processor = EventProcessor(session_id, username, self._sink_chat, self._sink_gift, self._seen_ids,
                                   on_battle=None if self.opponent else self._battle.emit,
                                   on_like=None if self.opponent else self._like.emit,
                                   on_gift_sent=None if self.opponent else self._sent.emit,
                                   on_gift_units=None if self.opponent else self._units.emit,
                                   on_activity=None if self.opponent else self._activity.emit,
                                   on_viewers=None if self.opponent else self._viewers.emit,
                                   on_stickers=None if self.opponent else self.stickers_received.emit,
                                   on_bonus=self._bonus.emit, on_bonus_raw=self._note_bonus,
                                   on_power=None if self.opponent else self._power.emit,
                                   gift_name=self.gift_name, gift_coins=self.gift_coins)
        worker = LiveWorker(username, processor, self.auto_reconnect, self.sign_api_key, room_id)
        worker.state_changed.connect(self._handle_state)
        worker.retry_scheduled.connect(self.retry_scheduled)
        worker.fetch_catalog = not self.opponent
        worker.gift_catalog.connect(self.gift_catalog)
        worker.log.connect(self.log)
        worker.finished.connect(self._handle_finished)
        self._worker = worker
        self.session_started.emit(username)
        self.stats_changed.emit()
        self._set_state(CONNECTING, "")
        worker.start()
        return True

    def stop(self) -> None:
        if self._worker is not None:
            self._set_state(STOPPING, "")
            self._worker.request_stop()

    def request_catalog(self) -> bool:
        return self._worker is not None and self._worker.request_catalog()

    def set_auto_reconnect(self, enabled: bool) -> None:
        self.auto_reconnect = enabled
        if self._worker is not None:
            self._worker.auto_reconnect = enabled

    def shutdown(self) -> None:
        worker = self._worker
        if worker is not None:
            worker.request_stop()
            if not worker.wait(10_000):
                logger.error("A thread de conexão não encerrou a tempo")
        self.storage.close()

    # --- thread de conexão: gravar não depende da interface estar livre ---
    def _sink_chat(self, message: ChatMessage) -> None:
        if self.save_chat:
            self.storage.save(message)
        self._chat.emit(message)

    def _note_bonus(self, kind: str, data) -> None:
        if self.save_battles or self.opponent and self.save_chat:
            self._bonus_log.write(self.username, kind, data)

    def _sink_gift(self, gift: GiftReceived) -> None:
        self._gift.emit(gift)

    def is_for_host(self, gift: GiftReceived) -> bool:
        """O presente é para o dono desta live? Na dúvida, sim (como antes)."""
        if gift.to_username:
            return gift.to_username.casefold() not in self.other_hosts
        return gift.to_user_id is None or gift.to_user_id not in self.other_host_ids

    # --- thread da interface ---
    def _handle_chat(self, message: ChatMessage) -> None:
        self.stats.add_message()
        if not self.opponent and self._identity_checked < IDENTITY_SAMPLE:
            self._identity_checked += 1
            self._identity_seen += message.identity is not None and message.identity.follow_known
            if self._identity_checked == IDENTITY_SAMPLE:
                if self._identity_seen == 0:
                    self.log.emit("warning", "O TikTok não está informando quem segue você nesta live: os selos e o "
                                             "filtro \"quem segue\" do chat ficam sem efeito.")
                else:
                    logger.info("Informação de seguidor em %d de %d comentários", self._identity_seen,
                                IDENTITY_SAMPLE)
        self.chat_received.emit(message)
        self.stats_changed.emit()

    def _handle_sent(self, gift: GiftReceived) -> None:
        if self.is_for_host(gift):
            self.gift_sent.emit(gift)

    def _handle_units(self, gift: GiftReceived, added: int) -> None:
        if self.is_for_host(gift):
            self.gift_units.emit(gift, added)

    def _handle_gift(self, gift: GiftReceived) -> None:
        if not self.is_for_host(gift):
            self.foreign_gift.emit(gift)          # ex.: alguém da sua live mandou para o adversário
            return
        self.accept_gift(gift)

    def accept_gift(self, gift: GiftReceived, from_other_live: bool = False) -> bool:
        """Conta o presente uma única vez, mesmo que chegue pelas duas conexões."""
        if gift.event_id:
            if gift.event_id in self._counted:
                return False
            self._counted.remember(gift.event_id)
        if from_other_live:
            gift = replace(gift, session_id=self.session_id, live_username=self.username)
        if self.save_gifts:
            self.storage.save(gift)
        self.stats.add_gift(gift)
        self.gift_received.emit(gift)
        self.stats_changed.emit()
        return True

    def _handle_activity(self, activity: Activity) -> None:
        if activity.kind == "follow":
            key = (activity.username or activity.nickname).casefold()
            if key in self._followers:
                return                     # deixou de seguir e seguiu de novo: conta uma vez só
            self._followers.add(key)
            self.stats.follows += 1
        elif activity.kind == "share":
            self.stats.shares += 1
        else:
            self.stats.joins += 1
        if self.save_activity:
            self.storage.save(activity)
        self.activity_received.emit(activity)
        self.stats_changed.emit()

    def _handle_viewers(self, count: int) -> None:
        self.stats.set_viewers(count)
        self.stats_changed.emit()

    def _handle_like(self, batch) -> None:
        self.stats.add_like(batch)
        self.like_received.emit(batch)
        self.stats_changed.emit()

    def _handle_battle(self, update: BattleUpdate) -> None:
        self.battle_changed.emit(update)
        if update.phase != "end":
            return
        rival = update.opponent
        record = BattleRecord(
            timestamp=datetime.now().astimezone(), started_at=update.started_at, session_id=self.session_id,
            live_username=self.username, battle_id=update.battle_id,
            opponent_nickname=rival.nickname if rival else "", opponent_username=rival.username if rival else "",
            opponent_user_id=rival.user_id if rival else None, opponent_room_id=rival.room_id if rival else None,
            my_score=update.my_score, opponent_score=update.opponent_score, result=update.result,
            other_opponents=tuple(p.username or p.nickname for p in update.opponents[1:]))
        if self.save_battles:
            self.storage.save(record)
        self.battle_saved.emit(record)
        self.log.emit("info", record.display_text().split("] ", 1)[1] + ".")

    def _handle_state(self, state: str, room_id: str) -> None:
        # "Desconectado" só vale quando a thread termina de fato (_handle_finished).
        if room_id and (not self.rooms or self.rooms[-1] != room_id):
            if self.rooms:                     # sala nova: o total de curtidas do TikTok recomeça do zero
                self.stats.likes_base = self.stats.likes
            self.rooms.append(room_id)
        if state != DISCONNECTED and self.state != STOPPING:
            self._set_state(state, room_id)

    def _handle_finished(self) -> None:
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.wait()
            worker.deleteLater()
        self._set_state(DISCONNECTED, "")
        self.log.emit("info", "Desconectado.")

    def _set_state(self, state: str, room_id: str) -> None:
        self.state = state
        self.room_id = room_id
        self.state_changed.emit(state, self.username, room_id)
