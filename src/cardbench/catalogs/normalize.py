"""Normalizacja surowych katalogów do catalogs/cards.jsonl (jeden format dla wszystkich źródeł).

Rekord: {source, source_id, category, set_name, card_name, card_no, rarity, properties{nazwa: tekst}}.
Dla każdej kategorii zapisujemy deterministyczną próbkę (MAX_PER_CATEGORY), wystarczającą dla
największego zbioru (10 000 wzorów), żeby plik w repozytorium nie był zbyt duży.

Karty K-pop są SYMULOWANE: prawdziwe grupy, członkowie i wytwórnie z kdapi, a album, wersja,
numer i rzadkość karty są wygenerowane (source = "simulated-kpop").
"""
from __future__ import annotations

import json
import random
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from cardbench.model import write_jsonl

CATALOG_SEED = 2026
MAX_PER_CATEGORY = 6000

POKEMON = "Pokémon"
YUGIOH = "Yu-Gi-Oh!"
KPOP = "K-pop"


def _pokemon(raw_dir: Path) -> list[dict]:
    cards = json.loads((raw_dir / "tcgdex" / "cards.json").read_text(encoding="utf-8"))
    out = []
    for c in cards:
        if not c or not c.get("rarity") or c["rarity"] == "None" or not c.get("set"):
            continue
        props = {"card_no": str(c["localId"])}
        if c.get("hp") is not None:
            props["hp"] = str(c["hp"])
        if c.get("types"):
            props["types"] = ", ".join(c["types"])
        if c.get("stage"):
            props["stage"] = c["stage"]
        out.append({
            "source": "tcgdex", "source_id": c["id"], "category": POKEMON,
            "set_name": c["set"]["name"], "card_name": c["name"], "card_no": str(c["localId"]),
            "rarity": c["rarity"].strip(), "properties": props,
        })
    return out


def _yugioh(raw_dir: Path) -> list[dict]:
    data = json.loads((raw_dir / "ygoprodeck" / "cardinfo.json").read_text(encoding="utf-8"))["data"]
    out, seen = [], set()
    for c in data:
        base = {"type": c.get("type", "")}
        for field in ("attribute", "race", "level", "atk", "def"):
            if c.get(field) is not None:
                base[field] = str(c[field])
        # wzór = konkretny nadruk karty w serii (rzadkość jest cechą nadruku)
        for printing in c.get("card_sets") or []:
            key = (printing.get("set_code"), printing.get("set_rarity"))
            if not all(key) or key in seen:
                continue
            seen.add(key)
            out.append({
                "source": "ygoprodeck", "source_id": f"{c['id']}:{printing['set_code']}", "category": YUGIOH,
                "set_name": printing["set_name"], "card_name": c["name"], "card_no": printing["set_code"],
                "rarity": printing["set_rarity"].strip(), "properties": {**base, "card_no": printing["set_code"]},
            })
    return out


KPOP_ALBUM_KINDS = ["1st Mini Album", "2nd Mini Album", "3rd Mini Album", "1st Full Album",
                    "2nd Full Album", "1st Single Album", "Special Album", "Repackage Album"]
KPOP_VERSIONS = ["Ver. A", "Ver. B", "Digipack Ver.", "Photobook Ver.", "Jewel Case Ver."]
KPOP_RARITIES = [("Album Photocard", 70), ("Pre-order Benefit", 18), ("Lucky Draw", 9), ("Signed", 3)]


def _kpop(raw_dir: Path, rng: random.Random) -> list[dict]:
    groups_raw = json.loads((raw_dir / "kdapi" / "groups.json").read_text(encoding="utf-8"))
    groups = [g for key in ("girlGroups", "boyGroups", "coedGroups") for g in groups_raw.get(key, [])
              if g.get("active") and len((g.get("memberHistory") or {}).get("currentMembers") or []) >= 2]
    groups.sort(key=lambda g: g["id"])
    rarity_names = [r for r, _ in KPOP_RARITIES]
    rarity_weights = [w for _, w in KPOP_RARITIES]
    out = []
    for g in groups:
        name = (g["groupInfo"]["names"].get("stage") or "").strip()
        if not name:
            continue
        members = [m["name"] for m in g["memberHistory"]["currentMembers"] if m.get("name")]
        company = (g.get("company") or {}).get("current") or ""
        for album in rng.sample(KPOP_ALBUM_KINDS, k=rng.randint(1, 3)):
            set_name = f"{name} – {album}"
            for version in rng.sample(KPOP_VERSIONS, k=rng.randint(1, 2)):
                for i, member in enumerate(members, start=1):
                    rarity = rng.choices(rarity_names, rarity_weights)[0]
                    card_no = f"{version.split()[0][:2].upper()}-{i:02d}"
                    out.append({
                        "source": "simulated-kpop", "source_id": f"{g['id']}:{album}:{version}:{member}",
                        "category": KPOP, "set_name": set_name, "card_name": f"{member} ({name})",
                        "card_no": card_no, "rarity": rarity,
                        "properties": {"group": name, "member": member, "album": album, "version": version,
                                       "company": company, "card_no": card_no},
                    })
    return out


def normalize(raw_dir: Path, catalog_dir: Path, log=print) -> dict:
    rng = random.Random(CATALOG_SEED)
    per_category = {POKEMON: _pokemon(raw_dir), YUGIOH: _yugioh(raw_dir), KPOP: _kpop(raw_dir, rng)}
    selected: list[dict] = []
    stats = {}
    for category, cards in per_category.items():
        cards.sort(key=lambda c: c["source_id"])
        sample = cards if len(cards) <= MAX_PER_CATEGORY else rng.sample(cards, MAX_PER_CATEGORY)
        sample.sort(key=lambda c: (c["set_name"], c["card_no"], c["source_id"]))
        selected.extend(sample)
        stats[category] = {"available": len(cards), "selected": len(sample),
                           "sets": len({c["set_name"] for c in sample}),
                           "rarities": len({c["rarity"] for c in sample})}
        log(f"  {category}: {len(cards)} dostępnych, wybrano {len(sample)}")
    write_jsonl(catalog_dir / "cards.jsonl", selected)
    fetch_info_path = raw_dir / "fetch_info.json"
    fetch_info = json.loads(fetch_info_path.read_text()) if fetch_info_path.exists() else {}
    _write_sources(catalog_dir, stats, fetch_info, Counter(c["source"] for c in selected))
    return stats


def _write_sources(catalog_dir: Path, stats: dict, fetch_info: dict, by_source: Counter) -> None:
    fetched = fetch_info.get("fetched_at", "nieznana")
    lines = [
        "# Źródła katalogu kart",
        "",
        f"Plik `cards.jsonl` wygenerowano {datetime.now(timezone.utc).date()} "
        f"z danych pobranych {fetched} (`cardbench fetch-catalogs`).",
        "",
        "| Kategoria | Źródło | Licencja / warunki | Dostępne wzory | Wybrane | Serie | Rzadkości |",
        "|---|---|---|---|---|---|---|",
        f"| Pokémon | [TCGdex](https://tcgdex.dev/) (GraphQL) | dane karty © Nintendo/Creatures/GAME FREAK; "
        f"API TCGdex | {stats[POKEMON]['available']} | {stats[POKEMON]['selected']} | "
        f"{stats[POKEMON]['sets']} | {stats[POKEMON]['rarities']} |",
        f"| Yu-Gi-Oh! | [YGOPRODeck](https://ygoprodeck.com/api-guide/) (`cardinfo.php`) | tekst kart © Konami; "
        f"API: max 20 zapytań/s, dane przechowywane lokalnie | {stats[YUGIOH]['available']} | "
        f"{stats[YUGIOH]['selected']} | {stats[YUGIOH]['sets']} | {stats[YUGIOH]['rarities']} |",
        f"| K-pop | **symulacja** na danych [kdapi](https://github.com/castdrian/kdapi) (grupy, członkowie, "
        f"wytwórnie) | kdapi: MIT | {stats[KPOP]['available']} | {stats[KPOP]['selected']} | "
        f"{stats[KPOP]['sets']} | {stats[KPOP]['rarities']} |",
        "",
        "Wzór Yu-Gi-Oh! odpowiada konkretnemu nadrukowi karty w serii (kod `set_code` + rzadkość).",
        "Karty K-pop są oznaczone `source = simulated-kpop`: album, wersja, numer i rzadkość są wygenerowane "
        f"(seed {CATALOG_SEED}).",
        "Obrazki kart nie są pobierane ani przechowywane – projekt używa wyłącznie metadanych.",
        "My Little Pony (data.mlpmerch.com) pominięto: serwis nie udostępnia API.",
        "",
        "Liczba wzorów według źródła: " + ", ".join(f"{k}: {v}" for k, v in sorted(by_source.items())),
        "",
    ]
    (catalog_dir / "SOURCES.md").write_text("\n".join(lines), encoding="utf-8")
