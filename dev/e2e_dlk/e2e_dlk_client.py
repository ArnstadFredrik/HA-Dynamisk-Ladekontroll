"""E2E-klient: liten REST/WS-hjelper mot dev-HA (brukes av e2e_dlk-skript)."""

from __future__ import annotations

import asyncio
import json
import os
import time
import urllib.error
import urllib.request

BASE = os.environ.get("HA_BASE", "http://127.0.0.1:8124")
TOKEN = os.environ["HA_TOKEN"]


def _req(method: str, path: str, body=None, timeout=20):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    try:
        return json.load(urllib.request.urlopen(r, timeout=timeout))
    except urllib.error.HTTPError as e:
        return {"_http_error": e.code, "body": e.read().decode()[:400]}


def lese_state(eid):
    return _req("GET", f"/api/states/{eid}")


def tjeneste(domain, navn, data, qs=""):
    return _req("POST", f"/api/services/{domain}/{navn}{qs}", data)


def ws_kall(payload, timeout=25):
    """Websocket call_service (for tjenester REST sier 400 paa)."""
    import aiohttp

    async def _kjor():
        async with aiohttp.ClientSession() as s:
            async with s.ws_connect(BASE.replace("http", "ws") + "/api/websocket") as w:
                await w.receive()
                await w.send_json({"type": "auth", "access_token": TOKEN})
                await w.receive()
                await w.send_json(payload)
                r = (await asyncio.wait_for(w.receive(), timeout)).json()
                while r.get("id") != payload.get("id"):
                    r = (await asyncio.wait_for(w.receive(), timeout)).json()
                return r

    return asyncio.run(_kjor())


def ant_nummer(entity_id, verdi):
    """Skriv number.set_value via ws (samma vei som integrasjonen)."""
    return ws_kall(
        {
            "id": 9,
            "type": "call_service",
            "domain": "number",
            "service": "set_value",
            "target": {"entity_id": entity_id},
            "service_data": {"value": verdi},
        }
    )


def venter(sekunder: float = 2.0) -> None:
    time.sleep(sekunder)


def vent(maks_s, sjekk, poll=2.0):
    """Poll til sjekk() er sann eller frist lo ut. Gir status-tekst."""
    frist = time.time() + maks_s
    while time.time() < frist:
        if sjekk():
            return True
        time.sleep(poll)
    return False


def klart(tekst):
    print(f"OK: {tekst}")


def feilet(tekst, detaljer=None):
    print(f"FEIL: {tekst}")
    if detaljer is not None:
        print(json.dumps(detaljer, ensure_ascii=False)[:600])
