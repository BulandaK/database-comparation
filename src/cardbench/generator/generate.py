"""Generator zbiorów danych small / medium / large.

Wynik w data/<size>/:
- <encja>.jsonl dla 12 encji (jeden wspólny zestaw dla wszystkich silników),
- scenario_params.json – parametry wejściowe 12 scenariuszy (4 zestawy: rozgrzewka + 3 próby),
- manifest.json – seed, liczności, skrót katalogu.

Źródła wartości: wzory kart z catalogs/cards.jsonl, nazwy użytkowników z Fakera,
cała reszta (ID, e-maile, egzemplarze, stany, właściciele, kolekcje, ulubione, ceny, daty,
transakcje, historia cen) z tego generatora. Ten sam seed => identyczne dane.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import random
from array import array
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from faker import Faker

from cardbench.model import CARD_CONDITIONS, write_jsonl
from cardbench.scenarios import registry as R

SIZES: dict[str, dict[str, int]] = {
    "small":  {"owned_cards": 10_000,    "card_templates": 500,    "users": 300,    "sale_offers": 2_000,   "favorites": 1_500},
    "medium": {"owned_cards": 100_000,   "card_templates": 3_000,  "users": 3_000,  "sale_offers": 20_000,  "favorites": 15_000},
    "large":  {"owned_cards": 1_000_000, "card_templates": 10_000, "users": 30_000, "sale_offers": 200_000, "favorites": 150_000},
}
CATEGORY_SHARE = {"Pokémon": 0.40, "Yu-Gi-Oh!": 0.35, "K-pop": 0.25}
CONDITION_WEIGHTS = [15, 25, 20, 20, 15, 5]
STATUS_WEIGHTS = {"active": 75, "sold": 15, "cancelled": 10}
COLLECTIONS_PER_USER = ([0, 1, 2, 3], [20, 40, 25, 15])
COLLECTION_SHARE = 0.30
HISTORY_CHANGES = ([0, 1, 2, 3], [50, 30, 15, 5])
COLLECTION_THEMES = ["kolekcja główna", "do wymiany", "na sprzedaż", "ulubione", "segregator 1",
                     "segregator 2", "rzadkie", "duplikaty", "prezenty", "w drodze"]
PRICE_BASE = {1: 150, 2: 300, 3: 800, 4: 2_000, 5: 5_000, 6: 15_000}  # grosze

START = datetime(2024, 1, 1, tzinfo=timezone.utc)
END = datetime(2026, 11, 30, tzinfo=timezone.utc)
SCENARIO_TS = "2026-12-01T12:00:00+00:00"


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def rarity_tier(rarity: str) -> int:
    r = rarity.lower()
    if any(w in r for w in ("secret", "signed", "hyper", "special illustration", "starlight", "ghost",
                            "quarter century", "gold", "crown")):
        return 6
    if any(w in r for w in ("ultra", "lucky", "illustration", "ultimate", "collector", "prismatic",
                            "radiant", "amazing", "vmax", "vstar", "legend")):
        return 5
    if any(w in r for w in ("holo", "super", "shiny", "double rare", "ace spec", "pre-order", "premium")):
        return 4
    if "uncommon" in r:
        return 2
    if "common" in r or "album" in r:
        return 1
    return 3


def load_catalog(path: Path) -> dict[str, list[dict]]:
    if not path.exists():
        raise FileNotFoundError(f"Brak katalogu {path} – uruchom `cardbench fetch-catalogs`")
    by_category: dict[str, list[dict]] = defaultdict(list)
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                card = json.loads(line)
                by_category[card["category"]].append(card)
    return by_category


def _weights_zipf(n: int, rng: random.Random, s: float = 0.8) -> list[float]:
    """Wagi popularności (część wzorów i użytkowników jest dużo popularniejsza niż reszta)."""
    w = [1.0 / (rank ** s) for rank in range(1, n + 1)]
    rng.shuffle(w)
    return list(itertools.accumulate(w))


def generate(size: str, out_dir: Path, catalog_path: Path, seed: int = 42, log=print) -> dict:
    spec = SIZES[size]
    rng = random.Random(seed)
    fake = Faker("en_US")
    fake.seed_instance(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    catalog = load_catalog(catalog_path)

    # --- katalog: kategorie, serie, wzory, cechy ----------------------------------------
    n_templates = spec["card_templates"]
    chosen: list[dict] = []
    remaining = n_templates
    for i, (category, share) in enumerate(CATEGORY_SHARE.items()):
        k = remaining if i == len(CATEGORY_SHARE) - 1 else round(n_templates * share)
        pool = catalog.get(category, [])
        if len(pool) < k:
            raise ValueError(f"Katalog ma za mało wzorów kategorii {category}: {len(pool)} < {k}")
        chosen.extend(rng.sample(pool, k))
        remaining -= k
    chosen.sort(key=lambda c: (list(CATEGORY_SHARE).index(c["category"]), c["set_name"], c["card_no"], c["source_id"]))

    categories = [{"category_id": i, "name": name} for i, name in enumerate(CATEGORY_SHARE, start=1)]
    category_id = {c["name"]: c["category_id"] for c in categories}
    set_keys = sorted({(category_id[c["category"]], c["set_name"]) for c in chosen})
    set_id = {key: i for i, key in enumerate(set_keys, start=1)}
    card_sets = [{"set_id": sid, "category_id": cid, "set_name": name} for (cid, name), sid in set_id.items()]

    templates, properties = [], []
    template_rarity, template_category = {}, {}
    prop_id = itertools.count(1)
    for tid, c in enumerate(chosen, start=1):
        cid = category_id[c["category"]]
        templates.append({"template_id": tid, "set_id": set_id[(cid, c["set_name"])],
                          "card_name": c["card_name"], "rarity": c["rarity"]})
        template_rarity[tid] = c["rarity"]
        template_category[tid] = cid
        props = dict(c["properties"])
        props["data_source"] = c["source"]
        props["source_id"] = c["source_id"]
        for name in sorted(props):
            properties.append({"property_id": next(prop_id), "template_id": tid,
                               "property_name": name, "property_value": str(props[name])})

    # --- użytkownicy (nazwy z Fakera, reszta z generatora) ----------------------------------
    n_users = spec["users"]
    users, usernames = [], set()
    for uid in range(1, n_users + 1):
        name = fake.user_name().lower()
        if name in usernames:
            name = f"{name}{uid}"
        usernames.add(name)
        users.append({"user_id": uid, "username": name, "email": f"{name}@example.com"})

    # --- egzemplarze -----------------------------------------------------------------
    n_owned = spec["owned_cards"]
    template_cum = _weights_zipf(n_templates, rng)
    user_cum = _weights_zipf(n_users, rng, s=0.6)
    owned_template = array("i", [0]) + array("i", rng.choices(range(1, n_templates + 1), cum_weights=template_cum, k=n_owned))
    owned_owner = array("i", [0]) + array("i", rng.choices(range(1, n_users + 1), cum_weights=user_cum, k=n_owned))
    owned_condition = array("b", [0]) + array("b", rng.choices(range(len(CARD_CONDITIONS)), CONDITION_WEIGHTS, k=n_owned))

    # --- oferty, transakcje, historia cen -------------------------------------------------
    n_offers = spec["sale_offers"]
    offer_owned = rng.sample(range(1, n_owned + 1), n_offers)
    statuses = rng.choices(list(STATUS_WEIGHTS), list(STATUS_WEIGHTS.values()), k=n_offers)
    offers, transactions, history = [], [], []
    hist_id = itertools.count(1)
    span = int((END - START).total_seconds())
    for i, (oid_owned, status) in enumerate(zip(offer_owned, statuses), start=1):
        seller = owned_owner[oid_owned]
        rarity = template_rarity[owned_template[oid_owned]]
        price = max(50, int(PRICE_BASE[rarity_tier(rarity)] * rng.lognormvariate(0, 0.6)))
        created = START + timedelta(seconds=rng.randrange(span))
        closed = END
        if status == "sold":
            buyer = rng.randrange(1, n_users + 1)
            while buyer == seller:
                buyer = rng.randrange(1, n_users + 1)
            closed = min(END, created + timedelta(days=rng.uniform(0.5, 90)))
            transactions.append({"transaction_id": len(transactions) + 1, "offer_id": i, "buyer_id": buyer,
                                 "final_price": price, "bought_at": _iso(closed)})
            owned_owner[oid_owned] = buyer  # własność przechodzi na kupującego
        offers.append({"offer_id": i, "owned_id": oid_owned, "seller_id": seller, "price": price,
                       "status": status, "created_at": _iso(created)})
        k = rng.choices(*HISTORY_CHANGES)[0]
        if k:
            prices = [price]
            for _ in range(k):
                prices.append(int(prices[-1] * rng.uniform(1.05, 1.4)))
            prices.reverse()  # od najwyższej do aktualnej
            moments = sorted(created + (closed - created) * rng.random() for _ in range(k))
            for (old, new), when in zip(itertools.pairwise(prices), moments):
                history.append({"history_id": next(hist_id), "offer_id": i, "old_price": old,
                                "new_price": new, "changed_at": _iso(when)})

    # --- kolekcje ------------------------------------------------------------------
    collections, user_collections = [], defaultdict(list)
    for u in users:
        for _ in range(rng.choices(*COLLECTIONS_PER_USER)[0]):
            cid = len(collections) + 1
            theme = rng.choice(COLLECTION_THEMES)
            collections.append({"collection_id": cid, "user_id": u["user_id"],
                                "collection_name": f"{theme} #{len(user_collections[u['user_id']]) + 1}"})
            user_collections[u["user_id"]].append(cid)
    collection_items, owned_collection = [], {}
    for oid in range(1, n_owned + 1):
        mine = user_collections.get(owned_owner[oid])
        if mine and rng.random() < COLLECTION_SHARE:
            cid = rng.choice(mine)
            owned_collection[oid] = cid
            collection_items.append({"collection_item_id": len(collection_items) + 1,
                                     "collection_id": cid, "owned_id": oid})

    # --- ulubione --------------------------------------------------------------------
    favorites_set: set[tuple[int, int]] = set()
    while len(favorites_set) < spec["favorites"]:
        favorites_set.add((rng.choices(range(1, n_users + 1), cum_weights=user_cum)[0],
                           rng.choices(range(1, n_templates + 1), cum_weights=template_cum)[0]))
    favorites = [{"favorite_id": i, "user_id": u, "template_id": t}
                 for i, (u, t) in enumerate(sorted(favorites_set), start=1)]

    # --- zapis ---------------------------------------------------------------------
    def owned_rows():
        for oid in range(1, n_owned + 1):
            yield {"owned_id": oid, "template_id": owned_template[oid], "owner_id": owned_owner[oid],
                   "card_condition": CARD_CONDITIONS[owned_condition[oid]]}

    tables = {
        "card_categories": categories, "card_sets": card_sets, "card_templates": templates,
        "card_properties": properties, "users": users, "owned_cards": owned_rows(),
        "collections": collections, "collection_items": collection_items, "favorites": favorites,
        "sale_offers": offers, "offer_price_history": history, "transactions": transactions,
    }
    counts = {}
    for name, rows in tables.items():
        counts[name] = write_jsonl(out_dir / f"{name}.jsonl", rows)
        log(f"  {name}: {counts[name]}")

    state = _State(users=users, usernames=usernames, templates=n_templates, template_category=template_category,
                   template_rarity=template_rarity, owned_template=owned_template, owned_owner=owned_owner, owned_condition=owned_condition,
                   offers=offers, favorites=favorites_set, owned_collection=owned_collection,
                   max_history=len(history))
    params = scenario_params(state, random.Random(seed + 1), fake)
    (out_dir / "scenario_params.json").write_text(json.dumps(params, ensure_ascii=False), encoding="utf-8")

    manifest = {
        "size": size, "seed": seed, "spec": spec, "counts": counts,
        "catalog_sha1": hashlib.sha1(catalog_path.read_bytes()).hexdigest(),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scenario_sets": 1 + R.TRIALS,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


class _State:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def scenario_params(s: _State, rng: random.Random, fake: Faker) -> dict[str, list[dict]]:
    """Parametry 12 scenariuszy: 4 zestawy (0 = rozgrzewka, 1..3 = próby), rozłączne w obrębie scenariusza."""
    sets = 1 + R.TRIALS
    n_users = len(s.users)
    active = [o for o in s.offers if o["status"] == "active"]
    cancelled = [o for o in s.offers if o["status"] == "cancelled"]
    active_owned = {o["owned_id"] for o in active}
    n_owned = len(s.owned_owner) - 1
    next_user = itertools.count(n_users + 1)
    next_offer = itertools.count(len(s.offers) + 1)
    next_history = itertools.count(s.max_history + 1)
    next_favorite = itertools.count(len(s.favorites) + 1)

    def take(pool: list, k: int) -> list:
        """Losowanie bez zwracania – kolejne zestawy dostają rozłączne rekordy."""
        if len(pool) < k:
            raise ValueError("Za mało rekordów do rozłącznych zestawów parametrów")
        idx = rng.sample(range(len(pool)), k)
        chosen = [pool[i] for i in idx]
        for i in sorted(idx, reverse=True):  # usunięcie przez zamianę z ostatnim elementem
            pool[i] = pool[-1]
            pool.pop()
        return chosen

    params: dict[str, list[dict]] = {sid: [] for sid in R.BY_ID}
    existing_names = sorted(s.usernames)
    free_owned = [o for o in range(1, n_owned + 1) if o not in active_owned]
    active_owned_list = sorted(active_owned)
    active_pool = list(active)
    active_pool_u3 = list(active)
    cancelled_pool = list(cancelled)
    active_pool_d1 = list(active)
    owned_pool = list(range(1, n_owned + 1))
    in_collection = sorted(s.owned_collection)
    not_in_collection_pool = [o for o in range(1, min(n_owned, 50_000) + 1) if o not in s.owned_collection]
    favorites_pool = sorted(s.favorites)
    users_with_fav = sorted({u for u, _ in s.favorites})
    taken_pairs = set(s.favorites)

    for _ in range(sets):
        # C1: nowi użytkownicy; 5% z zajętą nazwą (powinni zostać odrzuceni)
        users = []
        for i in range(R.OPS):
            uid = next(next_user)
            name = rng.choice(existing_names) if i % 20 == 0 else f"{fake.user_name().lower()}_{uid}"
            users.append({"user_id": uid, "username": name, "email": f"new_{uid}@example.com"})
        params["C1"].append({"users": users})

        # C2: 90% poprawnych ofert, 5% zły sprzedawca, 5% egzemplarz z aktywną ofertą
        n_bad = R.OFFER_BATCH // 20
        offers = []
        for oid in take(free_owned, R.OFFER_BATCH - n_bad):
            offers.append({"owned_id": oid, "seller_id": s.owned_owner[oid]})
        for o in offers[:n_bad]:
            wrong = rng.randrange(1, n_users + 1)
            while wrong == o["seller_id"]:
                wrong = rng.randrange(1, n_users + 1)
            o["seller_id"] = wrong
        for oid in rng.sample(active_owned_list, n_bad):
            offers.append({"owned_id": oid, "seller_id": s.owned_owner[oid]})
        rng.shuffle(offers)
        for o in offers:
            o["offer_id"] = next(next_offer)
            o["price"] = rng.randint(100, 20_000)
        params["C2"].append({"created_at": SCENARIO_TS,
                             "offers": [{k: o[k] for k in ("offer_id", "owned_id", "seller_id", "price")} for o in offers]})

        # C3: nowe pary (użytkownik, wzór)
        favs = []
        while len(favs) < R.OPS:
            pair = (rng.randrange(1, n_users + 1), rng.randrange(1, s.templates + 1))
            if pair not in taken_pairs:
                taken_pairs.add(pair)
                favs.append({"favorite_id": next(next_favorite), "user_id": pair[0], "template_id": pair[1]})
        params["C3"].append({"favorites": favs})

        params["R1"].append({"template_ids": rng.sample(range(1, s.templates + 1), R.OPS)})

        # R2: zapytania budowane wokół istniejącej aktywnej oferty (wynik nie jest pusty)
        queries = []
        for o in rng.sample(active, R.SEARCHES):
            tid = s.owned_template[o["owned_id"]]
            lo = int(o["price"] * rng.uniform(0.3, 1.0))
            hi = int(o["price"] * rng.uniform(1.0, 3.0))
            queries.append({"category_id": s.template_category[tid], "rarity": s.template_rarity[tid],
                            "price_min": lo, "price_max": hi})
        params["R2"].append({"queries": queries, "limit": R.SEARCH_LIMIT})

        n_fav_users = min(len(users_with_fav), R.OPS * 4 // 5)
        user_ids = rng.sample(users_with_fav, n_fav_users)
        user_ids += rng.sample(range(1, n_users + 1), R.OPS - n_fav_users)
        rng.shuffle(user_ids)
        params["R3"].append({"user_ids": user_ids})

        params["U1"].append({"changed_at": SCENARIO_TS, "changes": [
            {"offer_id": o["offer_id"], "new_price": max(50, int(o["price"] * rng.uniform(0.7, 1.2))),
             "history_id": next(next_history)} for o in take(active_pool, R.OPS)]})

        changes = []
        for oid in take(owned_pool, R.OPS):
            current = s.owned_condition[oid]
            new = rng.choice([c for i, c in enumerate(CARD_CONDITIONS) if i != current])
            changes.append({"owned_id": oid, "card_condition": new})
        params["U2"].append({"changes": changes})

        start = next(next_history)
        for _ in range(R.PRICE_BATCH - 1):
            next(next_history)
        params["U3"].append({"changed_at": SCENARIO_TS, "percent": 90, "history_id_start": start,
                             "offer_ids": sorted(o["offer_id"] for o in take(active_pool_u3, R.PRICE_BATCH))})

        n_active = R.DELETE_BATCH // 5
        ids = [o["offer_id"] for o in take(cancelled_pool, R.DELETE_BATCH - n_active)]
        ids += [o["offer_id"] for o in take(active_pool_d1, n_active)]
        rng.shuffle(ids)
        params["D1"].append({"offer_ids": ids})

        params["D2"].append({"favorites": [{"user_id": u, "template_id": t} for u, t in take(favorites_pool, R.OPS)]})

        owned_ids = take(in_collection, R.OPS * 9 // 10) + take(not_in_collection_pool, R.OPS // 10)
        rng.shuffle(owned_ids)
        params["D3"].append({"owned_ids": owned_ids})
    return params
