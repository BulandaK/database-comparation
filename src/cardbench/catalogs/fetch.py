"""Jednorazowe pobranie katalogów kart do catalogs/raw/.

- TCGdex (Pokémon) – GraphQL, stronicowanie, przerwa między zapytaniami.
- YGOPRODeck (Yu-Gi-Oh!) – jedno zapytanie cardinfo.php (wszystkie karty). Regulamin API:
  max 20 zapytań/s i obowiązek przechowywania danych lokalnie – dlatego pobieramy raz.
- kdapi (K-pop) – plik z danymi grup (z członkami) z repozytorium GitHub (licencja MIT).
Obrazki kart nie są pobierane.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

USER_AGENT = "cardbench/0.1 (student database benchmark)"
TCGDEX_GRAPHQL = "https://api.tcgdex.net/v2/graphql"
YGO_CARDINFO = "https://db.ygoprodeck.com/api/v7/cardinfo.php"
KDAPI_RAW = "https://raw.githubusercontent.com/castdrian/kdapi/dev/data/{name}.json"

TCGDEX_QUERY = """
query ($page: Int!, $count: Int) {
  cards(filters: {category: "Pokemon"}, pagination: {page: $page, itemsPerPage: $count}) {
    id localId name rarity hp types stage set { id name }
  }
}
"""


def _client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=120, follow_redirects=True)


def fetch_tcgdex(raw_dir: Path, page_size: int = 500, delay: float = 0.5, log=print) -> int:
    out = raw_dir / "tcgdex"
    out.mkdir(parents=True, exist_ok=True)
    cards: list[dict] = []
    with _client() as client:
        page = 1
        while True:
            resp = client.post(TCGDEX_GRAPHQL, json={"query": TCGDEX_QUERY,
                                                      "variables": {"page": page, "count": page_size}})
            resp.raise_for_status()
            body = resp.json()
            batch = (body.get("data") or {}).get("cards")
            if batch is None:
                if not body.get("data"):
                    raise RuntimeError(f"TCGdex: błąd zapytania: {body.get('errors')}")
                # strona z błędem (np. karta bez rzadkości) – pobieramy ją mniejszymi kawałkami
                batch = _tcgdex_page_fallback(client, page, page_size, delay)
            cards.extend(c for c in batch if c)
            log(f"  TCGdex: strona {page}, razem {len(cards)} kart")
            if len(batch) < page_size:
                break
            page += 1
            time.sleep(delay)
    (out / "cards.json").write_text(json.dumps(cards, ensure_ascii=False), encoding="utf-8")
    return len(cards)


def _tcgdex_page_fallback(client: httpx.Client, page: int, page_size: int, delay: float) -> list[dict]:
    small = 50
    result: list[dict] = []
    first = (page - 1) * page_size // small + 1
    for sub in range(first, first + page_size // small):
        time.sleep(delay)
        body = client.post(TCGDEX_GRAPHQL, json={"query": TCGDEX_QUERY,
                                                  "variables": {"page": sub, "count": small}}).json()
        batch = (body.get("data") or {}).get("cards")
        if batch:
            result.extend(batch)
    if not result:
        return []
    # zwracamy pełną długość strony, żeby pętla główna nie zakończyła się przedwcześnie
    return result + [None] * max(0, page_size - len(result))


def fetch_ygoprodeck(raw_dir: Path, log=print) -> int:
    out = raw_dir / "ygoprodeck"
    out.mkdir(parents=True, exist_ok=True)
    with _client() as client:
        resp = client.get(YGO_CARDINFO)
        resp.raise_for_status()
    (out / "cardinfo.json").write_bytes(resp.content)
    n = len(resp.json()["data"])
    log(f"  YGOPRODeck: {n} kart")
    return n


def fetch_kdapi(raw_dir: Path, log=print) -> int:
    out = raw_dir / "kdapi"
    out.mkdir(parents=True, exist_ok=True)
    total = 0
    with _client() as client:
        for name in ("groups",):  # członkowie grup są w groups.json – idols.json nie jest potrzebny
            resp = client.get(KDAPI_RAW.format(name=name))
            resp.raise_for_status()
            (out / f"{name}.json").write_bytes(resp.content)
            total += len(resp.content)
    log(f"  kdapi: pobrano {total // 1024} KB danych grup")
    return total


def fetch_all(raw_dir: Path, log=print) -> dict:
    raw_dir.mkdir(parents=True, exist_ok=True)
    info = {
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tcgdex_cards": fetch_tcgdex(raw_dir, log=log),
        "ygoprodeck_cards": fetch_ygoprodeck(raw_dir, log=log),
        "kdapi_bytes": fetch_kdapi(raw_dir, log=log),
    }
    (raw_dir / "fetch_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info
