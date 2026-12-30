"""Interações: um som para cada presente.

Guarda em <dados>/interacoes:
  interacoes.json            regras (presente -> som) e preferências
  presentes_catalogo.json    presentes conhecidos (catálogo do TikTok + os que já chegaram)
  figurinhas.json            figurinhas que já apareceram na live
  biblioteca/                tudo que aparece em "Da biblioteca":
    Meus áudios/             cópias dos áudios que você enviou
    Padrão/                  sons padrão baixados do repositório do GitHub
    (qualquer outro arquivo que você colocar aqui também vale)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from models.events import GiftReceived, StickersSent

AUDIO_TYPES = (".mp3", ".wav", ".ogg", ".flac", ".opus")
MY_AUDIOS = "Meus áudios"
DEFAULT_AUDIOS = "Padrão"
MAX_AUDIO_BYTES = 20_000_000
# Eventos que não são presentes, mas também podem tocar som (ficam no topo da lista).
FOLLOW_ID = -1
SHARE_ID = -2
STICKER_ID = -3
SPECIAL = {FOLLOW_ID: ("Novo seguidor", "mdi6.account-plus", "Toca quando alguém começa a seguir você."),
           SHARE_ID: ("Compartilhamento", "mdi6.share-variant", "Toca quando alguém compartilha a sua live."),
           STICKER_ID: ("Qualquer figurinha", "mdi6.sticker-emoji",
                        "Para as que não têm som próprio. Cada figurinha entra na lista quando alguém a envia na sua live.")}


def sticker_key(sticker_id: str) -> int:
    """Número (negativo, para não bater com os presentes) que identifica a figurinha na lista de sons."""
    return -1000 - int(hashlib.sha1(sticker_id.encode()).hexdigest()[:12], 16)


def is_sticker(gift_id: int) -> bool:
    return gift_id <= -1000


@dataclass
class KnownGift:
    gift_id: int
    name: str = ""
    coins: int | None = None
    image_url: str | None = None
    seen_at: str = ""          # última vez que chegou numa live sua ("" = só do catálogo)
    official: bool = False     # nome da lista do TikTok, pedida em português (o da live pode vir em inglês)


@dataclass
class SoundRule:
    file: str                  # relativo à pasta de interações (audios/… ou biblioteca/…)
    volume: int = 100          # 0 a 100, multiplicado pelo volume geral
    enabled: bool = True


@dataclass
class InteractionSettings:
    enabled: bool = True
    volume: int = 80
    overlap: bool = False       # False: fila, um som depois do outro
    rules: dict[str, SoundRule] = field(default_factory=dict)   # id do presente -> som
    repeat: bool = False        # True: o som toca uma vez para cada unidade enviada (5 rosas = 5 vezes)
    sticker_wait: int = 3       # figurinhas são de graça: um som a cada tantos segundos por pessoa (0 = sem limite)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


class InteractionStore:
    def __init__(self, folder: Path):
        self.folder = folder
        self.library_folder = folder / "biblioteca"
        self.audio_folder = self.library_folder / MY_AUDIOS
        self.warning: str | None = None
        self.settings = InteractionSettings()
        self.catalog: dict[int, KnownGift] = {}
        self._load()
        self._move_old_uploads()
        for gift_id, (name, _icon, _help) in SPECIAL.items():
            self.catalog[gift_id] = KnownGift(gift_id, name)

    # ------------------------------------------------------------ arquivos
    def _load(self) -> None:
        try:
            raw = _read_json(self.folder / "interacoes.json")
            if isinstance(raw, dict):
                rules = {}
                for key, item in (raw.get("rules") or {}).items():
                    if isinstance(item, dict) and isinstance(item.get("file"), str):
                        rules[str(key)] = SoundRule(item["file"], int(item.get("volume", 100)),
                                                    bool(item.get("enabled", True)))
                self.settings = InteractionSettings(bool(raw.get("enabled", True)), int(raw.get("volume", 80)),
                                                    bool(raw.get("overlap", False)), rules,
                                                    bool(raw.get("repeat", False)),
                                                    max(0, min(60, int(raw.get("sticker_wait", 3)))))
            for item in _read_json(self.folder / "figurinhas.json") or []:
                key = int(item["gift_id"])
                if is_sticker(key):
                    self.catalog[key] = KnownGift(key, str(item.get("name") or "Figurinha"), None,
                                                  item.get("image_url"), str(item.get("seen_at") or ""))
            raw = _read_json(self.folder / "presentes_catalogo.json")
            for item in raw or []:
                gift = KnownGift(int(item["gift_id"]), str(item.get("name") or ""), item.get("coins"),
                                 item.get("image_url"), str(item.get("seen_at") or ""),
                                 item.get("official") is True)
                if gift.gift_id > 0:
                    self.catalog[gift.gift_id] = gift
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as ex:
            self.warning = f"Configuração das interações ilegível ({ex}); começando do zero."

    def _move_old_uploads(self) -> None:
        """Versão 1.7: os enviados ficavam em interacoes/audios. Leva para a biblioteca."""
        old = self.folder / "audios"
        if not old.is_dir():
            return
        moved = False
        for source in old.iterdir():
            if not source.is_file():
                continue
            try:
                self.audio_folder.mkdir(parents=True, exist_ok=True)
                target = self._free_name(self.audio_folder, source.stem, source.suffix)
                os.replace(source, target)
            except OSError:
                continue
            old_name, new_name = f"audios/{source.name}", target.relative_to(self.folder).as_posix()
            for rule in self.settings.rules.values():
                if rule.file == old_name:
                    rule.file = new_name
                    moved = True
        try:
            old.rmdir()
        except OSError:
            pass
        if moved:
            try:
                self.save()
            except OSError:
                pass

    @staticmethod
    def _free_name(folder: Path, stem: str, suffix: str) -> Path:
        target = folder / f"{stem}{suffix}"
        number = 2
        while target.exists():
            target = folder / f"{stem}_{number}{suffix}"
            number += 1
        return target

    def save(self) -> None:
        data = asdict(self.settings)
        _write_json(self.folder / "interacoes.json", data)

    def save_catalog(self) -> None:
        _write_json(self.folder / "presentes_catalogo.json",
                    [asdict(g) for g in self.catalog.values() if g.gift_id > 0])
        stickers = [asdict(g) for g in self.catalog.values() if is_sticker(g.gift_id)]
        if stickers:
            _write_json(self.folder / "figurinhas.json", stickers)

    def gift_count(self) -> int:
        """Presentes de verdade no catálogo (sem os eventos especiais)."""
        return sum(1 for g in self.catalog.values() if g.gift_id > 0)

    # ------------------------------------------------------------ catálogo
    def learn(self, gift: GiftReceived) -> bool:
        """Registra um presente que chegou. True se mudou algo no catálogo."""
        if not gift.gift_id:
            return False
        known = self.catalog.get(gift.gift_id)
        now = gift.timestamp.isoformat(timespec="seconds")
        if known is None:
            self.catalog[gift.gift_id] = KnownGift(gift.gift_id, gift.gift_name, gift.diamond_unit_price,
                                                   gift.image_url, now)
            return True
        name = known.name if known.official else gift.gift_name or known.name
        changed = not known.seen_at or name != known.name or (gift.image_url and not known.image_url)
        known.name = name
        known.coins = gift.diamond_unit_price or known.coins
        known.image_url = gift.image_url or known.image_url
        known.seen_at = now
        return bool(changed)

    def learn_stickers(self, sent: StickersSent) -> bool:
        """Registra as figurinhas que chegaram. True se alguma é nova (ou ganhou imagem)."""
        changed = False
        for sticker_id, image_url in sent.stickers:
            key = sticker_key(sticker_id)
            known = self.catalog.get(key)
            if known is None:
                number = 1 + sum(1 for g in self.catalog if is_sticker(g))
                known = self.catalog[key] = KnownGift(key, f"Figurinha {number}", None, image_url)
                changed = True
            elif image_url and not known.image_url:
                known.image_url = image_url
                changed = True
            known.seen_at = sent.timestamp.isoformat(timespec="seconds")
        return changed

    def official_name(self, gift_id: int | None) -> str:
        """O nome em português, da lista do TikTok ("" se o presente ainda não veio nela)."""
        known = self.catalog.get(gift_id) if gift_id else None
        return known.name if known is not None and known.official else ""

    def price(self, gift_id: int | None) -> int:
        """Quantas moedas o presente custa (0: não se sabe)."""
        known = self.catalog.get(gift_id) if gift_id else None
        return known.coins or 0 if known is not None else 0

    def merge_catalog(self, items: list[dict]) -> tuple[int, int]:
        """Junta a lista do TikTok ao catálogo. Devolve quantos eram novos e quantos mudaram de nome."""
        new = renamed = 0
        for item in items:
            gift_id = item.get("gift_id")
            if not isinstance(gift_id, int) or gift_id <= 0:
                continue
            known, name = self.catalog.get(gift_id), item.get("name") or ""
            if known is None:
                self.catalog[gift_id] = KnownGift(gift_id, name, item.get("coins"), item.get("image_url"),
                                                  official=bool(name))
                new += 1
            else:
                if name:
                    renamed += bool(known.name) and known.name != name
                    known.name, known.official = name, True
                known.coins = known.coins or item.get("coins")
                known.image_url = known.image_url or item.get("image_url")
        return new, renamed

    def gifts(self) -> list[KnownGift]:
        """Eventos especiais no topo; depois as figurinhas; depois os presentes, do mais barato ao mais
        caro. Em cada grupo, primeiro os que têm som."""
        def order(g: KnownGift):
            silent = str(g.gift_id) not in self.settings.rules
            if g.gift_id in SPECIAL:
                return 0, False, -g.gift_id, ""
            if is_sticker(g.gift_id):
                return 1, silent, len(g.name), g.name         # Figurinha 2 antes da Figurinha 10
            return 2, silent, g.coins or 10**9, g.name.casefold()
        return sorted(self.catalog.values(), key=order)

    # ---------------------------------------------------------------- sons
    def rule(self, gift_id: int | None) -> SoundRule | None:
        return self.settings.rules.get(str(gift_id)) if gift_id else None

    def path(self, rule: SoundRule) -> Path:
        return self.folder / rule.file

    def library(self) -> list[Path]:
        if not self.library_folder.is_dir():
            return []
        return sorted((p for p in self.library_folder.rglob("*") if p.suffix.lower() in AUDIO_TYPES),
                      key=lambda p: str(p).casefold())

    def import_audio(self, source: Path) -> str:
        """Copia o áudio escolhido para a pasta do programa e devolve o caminho relativo."""
        if source.suffix.lower() not in AUDIO_TYPES:
            raise ValueError("formato não aceito; use MP3, WAV, OGG, FLAC ou OPUS")
        if source.stat().st_size > MAX_AUDIO_BYTES:
            raise ValueError("arquivo grande demais (máximo de 20 MB)")
        try:
            relative = source.resolve().relative_to(self.folder.resolve())
            return relative.as_posix()                  # já está na pasta (biblioteca): usa direto
        except ValueError:
            pass
        self.audio_folder.mkdir(parents=True, exist_ok=True)
        stem = re.sub(r"[^\w.-]+", "_", source.stem)[:60] or "audio"
        target = self._free_name(self.audio_folder, stem, source.suffix.lower())
        shutil.copyfile(source, target)
        return target.relative_to(self.folder).as_posix()

    def set_sound(self, gift_id: int, file: str, volume: int = 100) -> None:
        self.settings.rules[str(gift_id)] = SoundRule(file, volume, True)

    def remove_sound(self, gift_id: int) -> None:
        self.settings.rules.pop(str(gift_id), None)


def _find_gift_list(data: Any, depth: int = 0) -> list | None:
    """Procura, em qualquer nível da resposta, a maior lista de itens com id e nome."""
    if depth > 6:
        return None
    best = None
    if isinstance(data, list):
        if data and sum(isinstance(i, dict) and "id" in i and "name" in i for i in data) >= max(1, len(data) // 2):
            best = data
        children = data
    elif isinstance(data, dict):
        children = data.values()
    else:
        return None
    for child in children:
        found = _find_gift_list(child, depth + 1)
        if found and (best is None or len(found) > len(best)):
            best = found
    return best


def parse_gift_list(data: Any) -> list[dict]:
    """Converte a resposta do catálogo do TikTok (o formato pode variar) em itens simples."""
    gifts = _find_gift_list(data)
    result = []
    for item in gifts if isinstance(gifts, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            gift_id = int(item.get("id") or 0)
        except (TypeError, ValueError):
            continue
        image = item.get("image") or item.get("icon")
        urls = (image.get("url_list") or image.get("urlList") or []) if isinstance(image, dict) else []
        url = next((u for u in urls if isinstance(u, str) and u.startswith("https://")), None)
        try:
            coins = int(item.get("diamond_count") or item.get("diamondCount") or 0) or None
        except (TypeError, ValueError):
            coins = None
        if gift_id > 0:
            result.append({"gift_id": gift_id, "name": str(item.get("name") or ""), "coins": coins,
                           "image_url": url})
    return result


def now_text() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
