"""Adaptery PostgreSQL i Redis. Korzystają z tych samych danych logicznych co
MySQL i MongoDB (app/data.py jest kopią 1:1 z mysql-mongodb/app/data.py).

UWAGA: reset() usuwa dane benchmarkowe:
  * PostgreSQL - tylko 12 tabel benchmarku w dedykowanej bazie `cards_bench`,
  * Redis      - FLUSHDB na dedykowanej bazie (domyślnie nr 0 kontenera z compose.yaml).
Nie wskazuj tych adapterów na serwery z ważnymi danymi.
"""
from __future__ import annotations

import os
from pathlib import Path

from .data import SQL_FIELDS, batched, iter_tables, offer_row

ROOT = Path(__file__).resolve().parents[1]
TABLES = tuple(SQL_FIELDS)


def _env(k, default):
    return os.environ.get(k, default)


# --------------------------------------------------------------------------- #
# PostgreSQL
# --------------------------------------------------------------------------- #

class PostgresBackend:
    """Model relacyjny 1:1 z MySQL (12 tabel, PK/FK/UNIQUE/CHECK).

    Zasady zgodne z adapterem MySQL, by porównanie było uczciwe:
      * autocommit wyłączony, każda operacja zapisu = instrukcja + COMMIT,
      * wielowierszowy INSERT jedną instrukcją (MySQL Connector robi to samo
        w executemany dla INSERT),
      * brak automatycznie przygotowywanych zapytań (prepare_threshold=None),
        bo MySQL Connector domyślnie ich nie używa.
    """

    engine = "postgresql"

    def __init__(self):
        import psycopg
        self.conn = psycopg.connect(
            host=_env("POSTGRES_HOST", "127.0.0.1"),
            port=int(_env("POSTGRES_PORT", "5434")),
            user=_env("POSTGRES_USER", "cards_app"),
            password=os.environ["POSTGRES_PASSWORD"],
            dbname="cards_bench",
            connect_timeout=15,
            autocommit=False,
            prepare_threshold=None,
        )

    def close(self):
        self.conn.close()

    def server_version(self):
        with self.conn.cursor() as cur:
            cur.execute("SHOW server_version")
            version = cur.fetchone()[0]
        self.conn.commit()
        return version

    def reset(self):
        """Przebuduj WYŁĄCZNIE tabele benchmarku w bazie cards_bench."""
        with self.conn.cursor() as cur:
            for table in reversed(TABLES):
                cur.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
            script = (ROOT / "sql" / "postgresql.sql").read_text(encoding="utf-8")
            for statement in script.split(";"):
                statement = "\n".join(
                    line for line in statement.splitlines()
                    if not line.lstrip().startswith("--")
                ).strip()
                if statement:
                    cur.execute(statement)
        self.conn.commit()

    def load(self, n: int, batch_size: int):
        """Ładowanie przez COPY (poza pomiarem), potem ANALYZE dla planisty."""
        with self.conn.cursor() as cur:
            for table, rows in iter_tables(n):
                fields = SQL_FIELDS[table]
                cnt = 0
                with cur.copy(f"COPY {table} ({','.join(fields)}) FROM STDIN") as copy:
                    for row in rows:
                        copy.write_row(tuple(row[k] for k in fields))
                        cnt += 1
                self.conn.commit()
                print(f"    {table}: {cnt:,}", flush=True)
            # InnoDB aktualizuje statystyki automatycznie; w PostgreSQL robi to
            # autovacuum z opóźnieniem, więc wymuszamy je przed pomiarami.
            cur.execute("ANALYZE")
        self.conn.commit()

    def _insert_rows(self, table, rows):
        fields = SQL_FIELDS[table]
        one = "(" + ",".join(["%s"] * len(fields)) + ")"
        sql = f"INSERT INTO {table} ({','.join(fields)}) VALUES " + ",".join([one] * len(rows))
        params = [row[k] for row in rows for k in fields]
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
        self.conn.commit()

    def insert_offers(self, rows):
        if rows:
            self._insert_rows("sale_offers", rows)

    def insert_favorites(self, rows):
        if rows:
            self._insert_rows("favorites", rows)

    def fetch_favorite(self, favorite_id):
        with self.conn.cursor() as cur:
            cur.execute("SELECT favorite_id, user_id, template_id FROM favorites WHERE favorite_id=%s", (favorite_id,))
            row = cur.fetchone()
        return None if row is None else {"favorite_id": int(row[0]), "user_id": int(row[1]), "template_id": int(row[2])}

    def delete_favorites(self, ids):
        if not ids:
            return
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM favorites WHERE favorite_id = ANY(%s)", (list(ids),))
        self.conn.commit()

    def fetch_offer(self, offer_id: int):
        with self.conn.cursor() as cur:
            cur.execute("SELECT offer_id, price_grosze, status FROM sale_offers WHERE offer_id=%s", (offer_id,))
            row = cur.fetchone()
        return None if row is None else {"offer_id": int(row[0]), "price_grosze": int(row[1]), "status": row[2]}

    def list_seller(self, seller_id: int, limit: int):
        with self.conn.cursor() as cur:
            cur.execute("SELECT offer_id FROM sale_offers WHERE seller_id=%s ORDER BY offer_id ASC LIMIT %s", (seller_id, limit))
            return [int(row[0]) for row in cur.fetchall()]

    def count_filtered(self, category_id: int, low: int, high: int):
        sql = """
            SELECT COUNT(*) FROM sale_offers AS o
            JOIN owned_cards AS oc ON oc.owned_id=o.owned_id
            JOIN card_templates AS t ON t.template_id=oc.template_id
            JOIN card_sets AS s ON s.set_id=t.set_id
            WHERE s.category_id=%s AND o.status='active'
              AND o.price_grosze BETWEEN %s AND %s
        """
        with self.conn.cursor() as cur:
            cur.execute(sql, (category_id, low, high))
            return int(cur.fetchone()[0])

    def update_price(self, ids, price: int):
        with self.conn.cursor() as cur:
            cur.execute("UPDATE sale_offers SET price_grosze=%s WHERE offer_id = ANY(%s)", (price, list(ids)))
        self.conn.commit()

    def update_status(self, ids, status: str):
        with self.conn.cursor() as cur:
            cur.execute("UPDATE sale_offers SET status=%s WHERE offer_id = ANY(%s)", (status, list(ids)))
        self.conn.commit()

    def restore_base_offers(self, ids, n):
        rows = [offer_row(i, n) for i in ids]
        with self.conn.cursor() as cur:
            cur.executemany(
                "UPDATE sale_offers SET price_grosze=%s, status=%s WHERE offer_id=%s",
                [(r["price_grosze"], r["status"], r["offer_id"]) for r in rows],
            )
        self.conn.commit()

    def delete_offers(self, ids):
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM sale_offers WHERE offer_id = ANY(%s)", (list(ids),))
        self.conn.commit()


# --------------------------------------------------------------------------- #
# Redis
# --------------------------------------------------------------------------- #
#
# Model klucz-wartość:
#   {tabela}:{pk}                          HASH  - jeden wiersz (12 tabel jak w SQL)
#   card_templates:{id}:properties         HASH  - właściwości karty (zamiast card_properties)
#   sale_offers:{id}                       HASH  - oferta + zdenormalizowane dane karty (jak w MongoDB)
#   idx:sale_offers:seller:{seller_id}     ZSET  - score = offer_id          (R2)
#   idx:sale_offers:active:category:{cid}  ZSET  - score = price_grosze,     (R3)
#                                                  tylko oferty o statusie 'active'
#   uq:favorites:user:{user_id}            SET   - template_id; odpowiednik UNIQUE(user_id, template_id)
#
# Redis nie ma indeksów wtórnych ani ograniczeń, więc adapter utrzymuje je sam.
# Operacje mierzone są skryptami Lua: jeden round-trip, atomowe, ze sprawdzeniem
# duplikatów PK/UNIQUE przed zapisem (jak ograniczenia w bazach SQL).
# Kluczy obcych Redis nie sprawdza - to różnica modelu, do opisania w sprawozdaniu.

OFFER_FIELDS = (
    "offer_id", "owned_id", "seller_id", "price_grosze", "status", "created_at",
    "template_id", "category_id", "card_name", "set_name",
)
FAVORITE_FIELDS = SQL_FIELDS["favorites"]
MARKER_KEY = "cards_bench:marker"
OFFER_STATUSES = ("active", "sold", "cancelled")

_LUA_ROWS_HEADER = """
local nf = tonumber(ARGV[1])
local names, pos = {}, {}
for i = 1, nf do names[i] = ARGV[1 + i]; pos[ARGV[1 + i]] = i end
local base = 1 + nf
local nrows = (#ARGV - base) / nf
local function val(r, name) return ARGV[base + r * nf + pos[name]] end
local function hset_args(r)
  local a = {}
  for i = 1, nf do a[#a + 1] = names[i]; a[#a + 1] = ARGV[base + r * nf + i] end
  return a
end
"""

LUA_INSERT_OFFERS = _LUA_ROWS_HEADER + """
local seen = {}
for r = 0, nrows - 1 do
  local id = val(r, 'offer_id')
  if seen[id] or redis.call('EXISTS', 'sale_offers:' .. id) == 1 then
    return redis.error_reply('DUPLICATE sale_offers.offer_id=' .. id)
  end
  local st = val(r, 'status')
  if st ~= 'active' and st ~= 'sold' and st ~= 'cancelled' then
    return redis.error_reply('CHECK status: ' .. st)
  end
  seen[id] = true
end
for r = 0, nrows - 1 do
  local id = val(r, 'offer_id')
  redis.call('HSET', 'sale_offers:' .. id, unpack(hset_args(r)))
  redis.call('ZADD', 'idx:sale_offers:seller:' .. val(r, 'seller_id'), id, id)
  if val(r, 'status') == 'active' then
    redis.call('ZADD', 'idx:sale_offers:active:category:' .. val(r, 'category_id'), val(r, 'price_grosze'), id)
  end
end
return nrows
"""

LUA_INSERT_FAVORITES = _LUA_ROWS_HEADER + """
local seen = {}
for r = 0, nrows - 1 do
  local id, u, t = val(r, 'favorite_id'), val(r, 'user_id'), val(r, 'template_id')
  if seen[id] or redis.call('EXISTS', 'favorites:' .. id) == 1 then
    return redis.error_reply('DUPLICATE favorites.favorite_id=' .. id)
  end
  if seen[u .. ':' .. t] or redis.call('SISMEMBER', 'uq:favorites:user:' .. u, t) == 1 then
    return redis.error_reply('UNIQUE (user_id, template_id)=' .. u .. ',' .. t)
  end
  seen[id] = true; seen[u .. ':' .. t] = true
end
for r = 0, nrows - 1 do
  redis.call('HSET', 'favorites:' .. val(r, 'favorite_id'), unpack(hset_args(r)))
  redis.call('SADD', 'uq:favorites:user:' .. val(r, 'user_id'), val(r, 'template_id'))
end
return nrows
"""

LUA_DELETE_FAVORITES = """
local n = 0
for _, id in ipairs(ARGV) do
  local k = 'favorites:' .. id
  local v = redis.call('HMGET', k, 'user_id', 'template_id')
  if v[1] then
    redis.call('SREM', 'uq:favorites:user:' .. v[1], v[2])
    redis.call('DEL', k)
    n = n + 1
  end
end
return n
"""

LUA_DELETE_OFFERS = """
local n = 0
for _, id in ipairs(ARGV) do
  local k = 'sale_offers:' .. id
  local v = redis.call('HMGET', k, 'seller_id', 'category_id')
  if v[1] then
    redis.call('ZREM', 'idx:sale_offers:seller:' .. v[1], id)
    redis.call('ZREM', 'idx:sale_offers:active:category:' .. v[2], id)
    redis.call('DEL', k)
    n = n + 1
  end
end
return n
"""

LUA_UPDATE_PRICE = """
local price = ARGV[1]
local n = 0
for i = 2, #ARGV do
  local id = ARGV[i]
  local k = 'sale_offers:' .. id
  local v = redis.call('HMGET', k, 'status', 'category_id')
  if v[1] then
    redis.call('HSET', k, 'price_grosze', price)
    if v[1] == 'active' then
      redis.call('ZADD', 'idx:sale_offers:active:category:' .. v[2], price, id)
    end
    n = n + 1
  end
end
return n
"""

LUA_UPDATE_STATUS = """
local status = ARGV[1]
if status ~= 'active' and status ~= 'sold' and status ~= 'cancelled' then
  return redis.error_reply('CHECK status: ' .. status)
end
local n = 0
for i = 2, #ARGV do
  local id = ARGV[i]
  local k = 'sale_offers:' .. id
  local v = redis.call('HMGET', k, 'price_grosze', 'category_id')
  if v[1] then
    redis.call('HSET', k, 'status', status)
    local idx = 'idx:sale_offers:active:category:' .. v[2]
    if status == 'active' then redis.call('ZADD', idx, v[1], id) else redis.call('ZREM', idx, id) end
    n = n + 1
  end
end
return n
"""


def _flat_rows(fields, rows):
    out = [len(fields), *fields]
    for row in rows:
        out.extend(row[k] for k in fields)
    return out


class RedisBackend:
    engine = "redis"

    def __init__(self):
        import redis
        self.r = redis.Redis(
            host=_env("REDIS_HOST", "127.0.0.1"),
            port=int(_env("REDIS_PORT", "6380")),
            password=os.environ.get("REDIS_PASSWORD") or None,
            db=int(_env("REDIS_DB", "0")),
            decode_responses=True,
            socket_connect_timeout=15,
        )
        self.r.ping()
        # Skrypty ładowane z góry, by pierwszy pomiar nie płacił za SCRIPT LOAD.
        self._sha = {
            name: self.r.script_load(src) for name, src in {
                "insert_offers": LUA_INSERT_OFFERS,
                "insert_favorites": LUA_INSERT_FAVORITES,
                "delete_offers": LUA_DELETE_OFFERS,
                "delete_favorites": LUA_DELETE_FAVORITES,
                "update_price": LUA_UPDATE_PRICE,
                "update_status": LUA_UPDATE_STATUS,
            }.items()
        }

    def _call(self, name, args):
        return self.r.evalsha(self._sha[name], 0, *args)

    def close(self):
        self.r.close()

    def server_version(self):
        return self.r.info("server").get("redis_version")

    def reset(self):
        """FLUSHDB, ale tylko na bazie pustej albo oznaczonej jako benchmarkowa."""
        size = self.r.dbsize()
        if size and not self.r.exists(MARKER_KEY):
            raise RuntimeError(
                f"Baza Redis nr {self.r.connection_pool.connection_kwargs.get('db')} zawiera {size} kluczy "
                f"i nie ma znacznika {MARKER_KEY}. Odmawiam FLUSHDB - użyj dedykowanego kontenera z compose.yaml."
            )
        self.r.flushdb()
        self.r.set(MARKER_KEY, "karty-benchmark")

    def load(self, n: int, batch_size: int):
        for table, rows in iter_tables(n):
            pk = SQL_FIELDS[table][0]
            count = 0
            for batch in batched(rows, batch_size):
                pipe = self.r.pipeline(transaction=False)
                for row in batch:
                    if table == "card_properties":
                        pipe.hset(f"card_templates:{row['template_id']}:properties",
                                  row["property_name"], row["property_value"])
                    elif table == "sale_offers":
                        self._queue_offer(pipe, row)
                    elif table == "favorites":
                        pipe.hset(f"favorites:{row['favorite_id']}", mapping={k: row[k] for k in FAVORITE_FIELDS})
                        pipe.sadd(f"uq:favorites:user:{row['user_id']}", row["template_id"])
                    else:
                        pipe.hset(f"{table}:{row[pk]}", mapping={k: row[k] for k in SQL_FIELDS[table]})
                pipe.execute()
                count += len(batch)
            print(f"    {table}: {count:,}", flush=True)

    @staticmethod
    def _queue_offer(pipe, row):
        oid = row["offer_id"]
        pipe.hset(f"sale_offers:{oid}", mapping={k: row[k] for k in OFFER_FIELDS})
        pipe.zadd(f"idx:sale_offers:seller:{row['seller_id']}", {oid: oid})
        if row["status"] == "active":
            pipe.zadd(f"idx:sale_offers:active:category:{row['category_id']}", {oid: row["price_grosze"]})

    def insert_offers(self, rows):
        if rows:
            self._call("insert_offers", _flat_rows(OFFER_FIELDS, rows))

    def insert_favorites(self, rows):
        if rows:
            self._call("insert_favorites", _flat_rows(FAVORITE_FIELDS, rows))

    def fetch_favorite(self, favorite_id):
        v = self.r.hmget(f"favorites:{favorite_id}", "favorite_id", "user_id", "template_id")
        return None if v[0] is None else {"favorite_id": int(v[0]), "user_id": int(v[1]), "template_id": int(v[2])}

    def delete_favorites(self, ids):
        if ids:
            self._call("delete_favorites", list(ids))

    def fetch_offer(self, offer_id):
        v = self.r.hmget(f"sale_offers:{offer_id}", "offer_id", "price_grosze", "status")
        return None if v[0] is None else {"offer_id": int(v[0]), "price_grosze": int(v[1]), "status": v[2]}

    def list_seller(self, seller_id, limit):
        return [int(x) for x in self.r.zrange(f"idx:sale_offers:seller:{seller_id}", 0, limit - 1)]

    def count_filtered(self, category_id, low, high):
        return int(self.r.zcount(f"idx:sale_offers:active:category:{category_id}", low, high))

    def update_price(self, ids, price):
        self._call("update_price", [price, *ids])

    def update_status(self, ids, status):
        self._call("update_status", [status, *ids])

    def restore_base_offers(self, ids, n):
        pipe = self.r.pipeline(transaction=True)
        for i in ids:
            row = offer_row(i, n)
            pipe.hset(f"sale_offers:{i}", mapping={"price_grosze": row["price_grosze"], "status": row["status"]})
            idx = f"idx:sale_offers:active:category:{row['category_id']}"
            if row["status"] == "active":
                pipe.zadd(idx, {i: row["price_grosze"]})
            else:
                pipe.zrem(idx, i)
        pipe.execute()

    def delete_offers(self, ids):
        if ids:
            self._call("delete_offers", list(ids))


BACKENDS = {
    "postgresql": PostgresBackend,
    "redis": RedisBackend,
}
