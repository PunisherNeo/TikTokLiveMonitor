import asyncio, sys, tempfile
from pathlib import Path
sys.path.insert(0, ".")
from types import SimpleNamespace
from PySide6.QtCore import QCoreApplication
from TikTokLive import TikTokLiveClient
from services.interactions import InteractionStore
from services.tiktok_client import LiveWorker
app = QCoreApplication([])
async def main():
    room = None
    for nome in ("cazetv", "cnnbrasil", "jovempannews", "recordnews", "bandjornalismo", "sbtnews", "skynews", "abcnews", "aljazeeraenglish", "nbcnews", "gb_news", "lofigirl"):
        c = TikTokLiveClient(unique_id=nome)
        try:
            rid = await c.web.fetch_room_id_from_html(nome)
            vivo = await c.web.fetch_is_live(room_id=int(rid))
            print(nome, "sala", bool(rid), "ao vivo", vivo)
            if rid and (room is None or vivo): room = str(rid)
            if vivo: break
        except Exception as ex: print(nome, type(ex).__name__)
        finally: await c.web.close()
    for sala in (None, room):
        out, logs = [], []
        w = LiveWorker("x", SimpleNamespace(room_id=sala), False)
        w.gift_catalog.connect(out.append); w.log.connect(lambda *a: logs.append(a))
        c = TikTokLiveClient(unique_id="tiktok")
        await w._fetch_catalog(c); await c.web.close()
        store = InteractionStore(Path(tempfile.mkdtemp()))
        if out: store.merge_catalog(out[0])
        print("com sala" if sala else "sem sala", len(out[0]) if out else 0, logs,
              [store.official_name(i) for i in (5655, 7934, 5780, 12843, 1296807, 1462838, 440713, 5794, 18484, 8086, 5269, 5658, 5487, 6064, 5827, 5585)])
asyncio.run(main())
