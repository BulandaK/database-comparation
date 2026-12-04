"""Adapter Redis (RedisJSON + Redis Query Engine, wbudowane w redis:8).

Ładowanie: pipeline bez transakcji, paczki po kilka tysięcy komend; potem indeks FT.CREATE.
Migawka: SAVE do pliku RDB; restore() = DEBUG RELOAD NOSAVE (wczytanie RDB) i odczekanie na indeks.
Operacje modyfikujące są skryptami Lua – każda wykonuje się atomowo w jednym zapytaniu do serwera,
co odpowiada transakcji w PostgreSQL. Reguły biznesowe (unikalność, max 1 aktywna oferta,
egzemplarz w max 1 kolekcji) są sprawdzane w skryptach, bo Redis nie ma ograniczeń deklaratywnych.
"""
from __future__ import annotations

import json
import re
import time
from collections import defaultdict

import redis

from cardbench.adapters.base import Adapter
from cardbench.adapters.redis import keys as K
from cardbench.config import RedisConfig
from cardbench.model import ENTITIES, Dataset

PIPELINE_CHUNK = 5000

OFFER_INDEX_SCHEMA = [
    "$.offer_id", "AS", "offer_id", "NUMERIC", "SORTABLE",
    "$.status", "AS", "status", "TAG", "CASESENSITIVE",
    "$.price", "AS", "price", "NUMERIC", "SORTABLE",
    "$.category_id", "AS", "category_id", "NUMERIC",
    "$.rarity", "AS", "rarity", "TAG", "SEPARATOR", "|", "CASESENSITIVE",
    "$.seller_id", "AS", "seller_id", "NUMERIC",
]

# --- skrypty Lua -------------------------------------------------------------------

LUA_C1 = """
-- KEYS: user:{id}, username:{name}, email:{addr}; ARGV: user_id, dokument JSON
if redis.call('EXISTS', KEYS[1], KEYS[2], KEYS[3]) > 0 then return 0 end
redis.call('SET', KEYS[2], ARGV[1])
redis.call('SET', KEYS[3], ARGV[1])
redis.call('JSON.SET', KEYS[1], '$', ARGV[2])
return 1
"""

LUA_C2 = """
-- ARGV: created_at, JSON [{offer_id, owned_id, seller_id, price}]
local offers = cjson.decode(ARGV[2])
local created, rejected = {}, {}
for _, o in ipairs(offers) do
  local ok = false
  local owned_key = 'owned:' .. o.owned_id
  local raw = redis.call('JSON.GET', owned_key)
  if raw then
    local owned = cjson.decode(raw)
    local marker = owned_key .. ':active_offer'
    if owned.owner_id == o.seller_id and redis.call('EXISTS', marker) == 0 then
      local card = cjson.decode(redis.call('JSON.GET', 'card:' .. owned.template_id,
                                           '$.card_name', '$.rarity', '$.category_id'))
      local doc = {
        offer_id = o.offer_id, owned_id = o.owned_id, seller_id = o.seller_id, price = o.price,
        status = 'active', created_at = ARGV[1], template_id = owned.template_id,
        card_name = card['$.card_name'][1], rarity = card['$.rarity'][1],
        category_id = card['$.category_id'][1]
      }
      redis.call('JSON.SET', 'offer:' .. o.offer_id, '$', cjson.encode(doc))
      redis.call('SET', marker, o.offer_id)
      ok = true
    end
  end
  if ok then table.insert(created, o.offer_id) else table.insert(rejected, o.offer_id) end
end
return {created, rejected}
"""

LUA_U1 = """
-- KEYS: offer:{id}, history:{hid}, offer_history:{id}; ARGV: offer_id, new_price, history_id, changed_at
local raw = redis.call('JSON.GET', KEYS[1], '$.status', '$.price')
if not raw then return false end
local d = cjson.decode(raw)
if d['$.status'][1] ~= 'active' then return false end
local old = d['$.price'][1]
redis.call('JSON.SET', KEYS[1], '$.price', ARGV[2])
redis.call('JSON.SET', KEYS[2], '$', cjson.encode({
  history_id = tonumber(ARGV[3]), offer_id = tonumber(ARGV[1]),
  old_price = old, new_price = tonumber(ARGV[2]), changed_at = ARGV[4]}))
redis.call('RPUSH', KEYS[3], ARGV[3])
return old
"""

LUA_U3 = """
-- ARGV: JSON [offer_id], procent, pierwszy history_id, changed_at
local ids = cjson.decode(ARGV[1])
table.sort(ids)
local pct = tonumber(ARGV[2])
local hid = tonumber(ARGV[3])
local out = {}
for _, id in ipairs(ids) do
  local key = 'offer:' .. id
  local raw = redis.call('JSON.GET', key, '$.status', '$.price')
  if raw then
    local d = cjson.decode(raw)
    if d['$.status'][1] == 'active' then
      local old = d['$.price'][1]
      local new = math.floor(old * pct / 100)
      redis.call('JSON.SET', key, '$.price', new)
      redis.call('JSON.SET', 'history:' .. hid, '$', cjson.encode({
        history_id = hid, offer_id = id, old_price = old, new_price = new, changed_at = ARGV[4]}))
      redis.call('RPUSH', 'offer_history:' .. id, hid)
      hid = hid + 1
      table.insert(out, {id, old, new})
    end
  end
end
return out
"""

LUA_D1 = """
-- ARGV: JSON [offer_id]; usuwa tylko oferty anulowane, razem z historią cen
local ids = cjson.decode(ARGV[1])
local out = {}
for _, id in ipairs(ids) do
  local key = 'offer:' .. id
  local raw = redis.call('JSON.GET', key, '$.status')
  if raw and cjson.decode(raw)[1] == 'cancelled' then
    local hkey = 'offer_history:' .. id
    for _, h in ipairs(redis.call('LRANGE', hkey, 0, -1)) do
      redis.call('DEL', 'history:' .. h)
    end
    redis.call('DEL', hkey, key)
    table.insert(out, id)
  end
end
return out
"""

LUA_D3 = """
-- KEYS: owned:{id}; ARGV: owned_id
local raw = redis.call('JSON.GET', KEYS[1], '$.collection_id')
if not raw then return false end
local cid = cjson.decode(raw)[1]
if cid == nil or cid == cjson.null then return false end
redis.call('SREM', 'collection:' .. cid .. ':items', ARGV[1])
redis.call('JSON.SET', KEYS[1], '$.collection_id', 'null')
return cid
"""

_TAG_SPECIAL = re.compile(r"([,.<>{}\[\]\"':;!@#$%^&*()\-+=~|/\\ ?])")


def escape_tag(value: str) -> str:
    return _TAG_SPECIAL.sub(r"\\\1", value)


def _dumps(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":"))


class _Writer:
    """Pipeline bez transakcji, wysyłany co PIPELINE_CHUNK komend."""

    def __init__(self, client: redis.Redis):
        self.pipe = client.pipeline(transaction=False)
        self.pending = 0

    def __call__(self, *args) -> None:
        self.pipe.execute_command(*args)
        self.pending += 1
        if self.pending >= PIPELINE_CHUNK:
            self.flush()

    def flush(self) -> None:
        if self.pending:
            self.pipe.execute()
            self.pending = 0


class RedisAdapter(Adapter):
    name = "redis"

    def __init__(self, config: RedisConfig | None = None, url: str | None = None):
        self.cfg = config or RedisConfig()
        self.url = url or self.cfg.url
        self.r: redis.Redis | None = None
        self._dataset: Dataset | None = None
        self._loaded_counts: dict[str, int] = {}

    # --- połączenie ------------------------------------------------------------
    def connect(self) -> None:
        # długi limit: DEBUG RELOAD i SAVE dla zbioru large trwają kilka sekund
        self.r = redis.Redis.from_url(self.url, decode_responses=True, socket_timeout=600,
                                      socket_connect_timeout=10)
        self._lua = {name: self.r.register_script(src) for name, src in {
            "c1": LUA_C1, "c2": LUA_C2, "u1": LUA_U1, "u3": LUA_U3, "d1": LUA_D1, "d3": LUA_D3}.items()}

    def close(self) -> None:
        if self.r is not None:
            self.r.close()
            self.r = None

    def ping(self) -> str:
        info = self.r.info("server")
        modules = {m["name"] for m in self.r.module_list()} if hasattr(self.r, "module_list") else set()
        return f"{info['redis_version']} (moduły: {', '.join(sorted(modules)) or 'brak'})"

    # --- indeks ----------------------------------------------------------------
    def _drop_index(self) -> None:
        try:
            self.r.execute_command("FT.DROPINDEX", K.OFFER_INDEX)
        except redis.ResponseError:
            pass

    def _create_index(self) -> None:
        self._drop_index()
        self.r.execute_command("FT.CREATE", K.OFFER_INDEX, "ON", "JSON", "PREFIX", "1", "offer:",
                               "SCHEMA", *OFFER_INDEX_SCHEMA)
        self._wait_for_index()

    def _wait_for_index(self, timeout: float = 600) -> None:
        deadline = time.monotonic() + timeout
        while True:
            try:
                raw = self.r.execute_command("FT.INFO", K.OFFER_INDEX)
                info = raw if isinstance(raw, dict) else dict(zip(raw[::2], raw[1::2]))
                if str(info.get("indexing")) == "0" and float(info.get("percent_indexed", 1)) >= 1:
                    return
            except redis.ResponseError:
                pass  # indeks jeszcze nie istnieje po przeładowaniu
            if time.monotonic() > deadline:
                raise TimeoutError("Indeks Redis nie zakończył budowy")
            time.sleep(0.05)

    # --- ładowanie i migawka -----------------------------------------------------
    def create_schema(self) -> None:
        """Pusta baza z indeksem – używane w testach."""
        self.r.flushdb()
        self._create_index()

    def load(self, dataset: Dataset) -> dict[str, int]:
        self._dataset = dataset
        self._drop_index()
        self.r.flushdb()
        self.insert_rows(dataset)
        self._create_index()
        self.r.save()
        return self.counts()

    def insert_rows(self, dataset: Dataset) -> None:
        w = _Writer(self.r)
        n = defaultdict(int)

        categories = {c["category_id"]: c for c in dataset.rows("card_categories")}
        for c in categories.values():
            w("JSON.SET", K.category(c["category_id"]), "$", _dumps(c))
        sets = {s["set_id"]: s for s in dataset.rows("card_sets")}
        for s in sets.values():
            w("JSON.SET", K.card_set(s["set_id"]), "$", _dumps(s))

        properties = defaultdict(list)
        for pr in dataset.rows("card_properties"):
            properties[pr["template_id"]].append({k: pr[k] for k in ("property_id", "property_name", "property_value")})
        templates = {}
        for t in dataset.rows("card_templates"):
            s = sets[t["set_id"]]
            templates[t["template_id"]] = (t["card_name"], t["rarity"], s["category_id"])
            w("JSON.SET", K.card(t["template_id"]), "$", _dumps({
                **t, "set_name": s["set_name"], "category_id": s["category_id"],
                "category_name": categories[s["category_id"]]["name"],
                "properties": properties.get(t["template_id"], [])}))
        n["card_properties"] = sum(len(v) for v in properties.values())
        del properties

        for u in dataset.rows("users"):
            w("JSON.SET", K.user(u["user_id"]), "$", _dumps(u))
            w("SET", K.username(u["username"]), u["user_id"])
            w("SET", K.email(u["email"]), u["user_id"])

        for c in dataset.rows("collections"):
            w("JSON.SET", K.collection(c["collection_id"]), "$", _dumps(c))
        collection_of = {}
        for ci in dataset.rows("collection_items"):
            collection_of[ci["owned_id"]] = ci["collection_id"]
            w("SADD", K.collection_items(ci["collection_id"]), ci["owned_id"])

        owned_template = {}
        for oc in dataset.rows("owned_cards"):
            owned_template[oc["owned_id"]] = oc["template_id"]
            w("JSON.SET", K.owned(oc["owned_id"]), "$",
              _dumps({**oc, "collection_id": collection_of.get(oc["owned_id"])}))
        del collection_of

        for f in dataset.rows("favorites"):
            w("SADD", K.favorites(f["user_id"]), f["template_id"])

        for o in dataset.rows("sale_offers"):
            template_id = owned_template[o["owned_id"]]
            card_name, rarity, category_id = templates[template_id]
            w("JSON.SET", K.offer(o["offer_id"]), "$", _dumps({
                **o, "template_id": template_id, "card_name": card_name,
                "rarity": rarity, "category_id": category_id}))
            if o["status"] == "active":
                w("SET", K.active_offer(o["owned_id"]), o["offer_id"])
        del owned_template

        for h in dataset.rows("offer_price_history"):
            w("JSON.SET", K.history(h["history_id"]), "$", _dumps(h))
            w("RPUSH", K.offer_history(h["offer_id"]), h["history_id"])

        for t in dataset.rows("transactions"):
            w("JSON.SET", K.transaction(t["transaction_id"]), "$", _dumps(t))
        w.flush()

    def restore(self) -> None:
        try:
            self.r.execute_command("DEBUG", "RELOAD", "NOSAVE")
        except redis.ResponseError:
            # DEBUG wyłączony w konfiguracji – odtwarzamy dane od nowa
            if self._dataset is None:
                raise
            self.load(self._dataset)
            return
        self._wait_for_index()

    def counts(self) -> dict[str, int]:
        prefixes = {
            "category": "card_categories", "set": "card_sets", "card": "card_templates", "user": "users",
            "owned": "owned_cards", "collection": "collections", "offer": "sale_offers",
            "history": "offer_price_history", "transaction": "transactions",
        }
        result = {e: 0 for e in ENTITIES}
        set_keys = {"favorites": [], "collection_items": []}
        card_keys = []
        for key in self.r.scan_iter(count=10_000):
            parts = key.split(":")
            if parts[0] == "favorites":
                set_keys["favorites"].append(key)
            elif parts[0] == "collection" and len(parts) == 3:
                set_keys["collection_items"].append(key)
            elif len(parts) == 2 and parts[0] in prefixes:
                result[prefixes[parts[0]]] += 1
                if parts[0] == "card":
                    card_keys.append(key)
        for entity, keys_ in set_keys.items():
            pipe = self.r.pipeline(transaction=False)
            for k in keys_:
                pipe.scard(k)
            result[entity] = sum(pipe.execute())
        pipe = self.r.pipeline(transaction=False)
        for k in card_keys:
            pipe.execute_command("JSON.ARRLEN", k, "$.properties")
        result["card_properties"] = sum(v[0] for v in pipe.execute())
        return result

    # --- CREATE ----------------------------------------------------------------
    def c1(self, p: dict) -> object:
        created, rejected = [], []
        for u in p["users"]:
            ok = self._lua["c1"](keys=[K.user(u["user_id"]), K.username(u["username"]), K.email(u["email"])],
                                 args=[u["user_id"], _dumps(u)])
            (created if ok else rejected).append(u["user_id"])
        return {"created": sorted(created), "rejected": sorted(rejected)}

    def c2(self, p: dict) -> object:
        created, rejected = self._lua["c2"](keys=[], args=[p["created_at"], _dumps(p["offers"])])
        return {"created": sorted(created), "rejected": sorted(rejected)}

    def c3(self, p: dict) -> object:
        created = []
        for f in p["favorites"]:
            if self.r.sadd(K.favorites(f["user_id"]), f["template_id"]):
                created.append([f["user_id"], f["template_id"]])
        return {"created": sorted(created)}

    # --- READ ------------------------------------------------------------------
    def r1(self, p: dict) -> object:
        out = []
        for tid in p["template_ids"]:
            raw = self.r.execute_command("JSON.GET", K.card(tid))
            if raw is None:
                out.append(None)
                continue
            d = json.loads(raw)
            props = sorted([pr["property_name"], pr["property_value"]] for pr in d["properties"])
            out.append([d["template_id"], d["card_name"], d["rarity"], d["set_name"], d["category_name"], props])
        return out

    def r2(self, p: dict) -> object:
        out = []
        for q in p["queries"]:
            query = (f"@status:{{active}} @category_id:[{q['category_id']} {q['category_id']}] "
                     f"@rarity:{{{escape_tag(q['rarity'])}}} @price:[{q['price_min']} {q['price_max']}]")
            res = self.r.execute_command(
                "FT.AGGREGATE", K.OFFER_INDEX, query,
                "LOAD", "2", "@offer_id", "@price",
                "SORTBY", "4", "@price", "ASC", "@offer_id", "ASC", "MAX", str(p["limit"]),
                "DIALECT", "2")
            if isinstance(res, dict):   # odpowiedź RESP3
                found = [r["extra_attributes"] for r in res["results"]]
            else:                       # odpowiedź RESP2: [liczba, [pole, wartość, …], …]
                found = [dict(zip(row[::2], row[1::2])) for row in res[1:]]
            rows = [[int(float(d["offer_id"])), int(float(d["price"]))] for d in found]
            out.append(rows)
        return out

    def r3(self, p: dict) -> object:
        out = []
        for uid in p["user_ids"]:
            template_ids = sorted(int(t) for t in self.r.smembers(K.favorites(uid)))
            names = []
            if template_ids:
                raw = self.r.execute_command("JSON.MGET", *[K.card(t) for t in template_ids], "$.card_name")
                names = [json.loads(x)[0] for x in raw]
            out.append([uid, [[t, n] for t, n in zip(template_ids, names)]])
        return out

    # --- UPDATE ----------------------------------------------------------------
    def u1(self, p: dict) -> object:
        changed = []
        for ch in p["changes"]:
            oid, hid = ch["offer_id"], ch["history_id"]
            old = self._lua["u1"](keys=[K.offer(oid), K.history(hid), K.offer_history(oid)],
                                  args=[oid, ch["new_price"], hid, p["changed_at"]])
            if old is not None:
                changed.append([oid, int(old), ch["new_price"]])
        return sorted(changed)

    def u2(self, p: dict) -> object:
        updated = []
        for ch in p["changes"]:
            try:
                res = self.r.execute_command("JSON.SET", K.owned(ch["owned_id"]), "$.card_condition",
                                             json.dumps(ch["card_condition"]), "XX")
            except redis.ResponseError:
                res = None
            if res:
                updated.append(ch["owned_id"])
        return {"updated": sorted(updated)}

    def u3(self, p: dict) -> object:
        rows = self._lua["u3"](keys=[], args=[_dumps(p["offer_ids"]), p["percent"],
                                              p["history_id_start"], p["changed_at"]])
        return [list(r) for r in rows]

    # --- DELETE ----------------------------------------------------------------
    def d1(self, p: dict) -> object:
        return {"deleted": sorted(self._lua["d1"](keys=[], args=[_dumps(p["offer_ids"])]))}

    def d2(self, p: dict) -> object:
        deleted = []
        for f in p["favorites"]:
            if self.r.srem(K.favorites(f["user_id"]), f["template_id"]):
                deleted.append([f["user_id"], f["template_id"]])
        return {"deleted": sorted(deleted)}

    def d3(self, p: dict) -> object:
        removed = []
        for oid in p["owned_ids"]:
            cid = self._lua["d3"](keys=[K.owned(oid)], args=[oid])
            if cid is not None:
                removed.append([oid, int(cid)])
        return sorted(removed)
