import asyncio, json, sys
sys.path.insert(0, ".")
from TikTokLive import TikTokLiveClient
from TikTokLive.client.web.web_settings import WebDefaults, Location
from services.interactions import parse_gift_list
print("sorteado:", dict(Location))
async def main():
    c = TikTokLiveClient(unique_id="tiktok")
    base = {}
    for nome, extra in (
        ("como hoje", {}),
        ("en", dict(app_language="en", webcast_language="en", browser_language="en-US", region="US", priority_region="US")),
        ("pt-BR tudo", dict(app_language="pt-BR", webcast_language="pt-BR", browser_language="pt-BR", region="BR", priority_region="BR", tz_name="America/Sao_Paulo")),
        ("pt-BR so idioma", dict(app_language="pt-BR", webcast_language="pt-BR", browser_language="pt-BR")),
        ("pt", dict(app_language="pt", webcast_language="pt", browser_language="pt-BR", region="BR", priority_region="BR")),
    ):
        try:
            r = await c.web.get(url=WebDefaults.tiktok_webcast_url + "/gift/list/", extra_params=extra)
            try: data = r.json()
            except ValueError: data = None
            g = parse_gift_list(data)
            base[nome] = {x["gift_id"]: x["name"] for x in g}
            print(f"\n== {nome}: HTTP {r.status_code}, {len(g)} presentes", "" if g else r.text[:300])
            print("  ", [(x["gift_id"], x["name"], x["coins"]) for x in g[:14]])
            if g and nome.startswith("pt-BR tudo"):
                cru = json.dumps(data, ensure_ascii=False); i = cru.find('"diamond_count"'); print("   cru:", cru[max(0, i-900):i+300])
        except Exception as ex: print(nome, "ERRO", repr(ex)[:200])
        await asyncio.sleep(1)
    a, b = base.get("en") or {}, base.get("pt-BR tudo") or {}
    dif = [(i, a[i], b[i]) for i in a if i in b and a[i] != b[i]]
    print(f"\nem comum {len(set(a) & set(b))}, nome diferente {len(dif)}; so no BR {len(set(b)-set(a))}"); print(dif[:60])
    await c.web.close()
asyncio.run(main())
