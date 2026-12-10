"""Rozszerzenie dwóch adapterów kolegi (PostgreSQL / Redis) do poziomu 4.0.

Bazowe operacje C1-C3, R1-R3, U1-U3, D1-D3 pozostają zachowane
z postgresql-redis/app/backends.py. Tu dodajemy C4-D6, indeksy, plany
odczytów i jawny opis ograniczeń Redis 7.4 (brak SQL EXPLAIN).
"""
from __future__ import annotations

import json
from itertools import islice

from .data import SQL_FIELDS, offer_row, tpl_set
from .postgres_redis_backends import PostgresBackend, RedisBackend


class Postgres4Backend(PostgresBackend):
    """Ten sam zestaw 24 scenariuszy co MySQL/MongoDB."""

    def _insert_extra(self, table, rows):
        if rows:
            self._insert_rows(table, rows)

    def _delete_extra(self, table, key, ids):
        if not ids:
            return
        with self.conn.cursor() as cur:
            cur.execute(f"DELETE FROM {table} WHERE {key} = ANY(%s)", (list(ids),))
        self.conn.commit()

    def _fetch_extra(self, table, key, id_value, cols):
        with self.conn.cursor() as cur:
            cur.execute(f"SELECT {','.join(cols)} FROM {table} WHERE {key}=%s", (id_value,))
            record = cur.fetchone()
        return dict(zip(cols, record)) if record else None

    def _update_extra(self, table, values, key, ids):
        if not ids:
            return
        pairs = list(values.items())
        sets = ','.join(f'{col}=%s' for col, _ in pairs)
        with self.conn.cursor() as cur:
            cur.execute(f"UPDATE {table} SET {sets} WHERE {key}=ANY(%s)",
                        tuple(v for _, v in pairs) + (list(ids),))
        self.conn.commit()

    def insert_collections(self, rows): self._insert_extra('collections', rows)
    def fetch_collection(self, id_value):
        return self._fetch_extra('collections', 'collection_id', id_value,
                                 ('collection_id', 'collection_name'))
    def delete_collections(self, ids): self._delete_extra('collections', 'collection_id', ids)
    def insert_price_history(self, rows): self._insert_extra('offer_price_history', rows)
    def fetch_history(self, id_value):
        return self._fetch_extra('offer_price_history', 'history_id', id_value,
                                 ('history_id', 'offer_id'))
    def delete_price_history(self, ids): self._delete_extra('offer_price_history', 'history_id', ids)
    def insert_owned(self, rows): self._insert_extra('owned_cards', rows)
    def fetch_owned(self, id_value):
        return self._fetch_extra('owned_cards', 'owned_id', id_value,
                                 ('owned_id', 'template_id', 'owner_id', 'card_condition'))
    def delete_owned(self, ids): self._delete_extra('owned_cards', 'owned_id', ids)

    def cheapest_active(self, low, high, limit):
        with self.conn.cursor() as cur:
            cur.execute("SELECT offer_id FROM sale_offers WHERE status='active' "
                        "AND price_grosze BETWEEN %s AND %s "
                        "ORDER BY price_grosze,offer_id LIMIT %s", (low, high, limit))
            return [int(row[0]) for row in cur.fetchall()]

    def list_owner(self, owner_id, limit):
        with self.conn.cursor() as cur:
            cur.execute("SELECT owned_id FROM owned_cards WHERE owner_id=%s "
                        "ORDER BY owned_id LIMIT %s", (owner_id, limit))
            return [int(row[0]) for row in cur.fetchall()]

    def list_set_templates(self, set_id, limit):
        with self.conn.cursor() as cur:
            cur.execute("SELECT template_id FROM card_templates WHERE set_id=%s "
                        "ORDER BY template_id LIMIT %s", (set_id, limit))
            return [int(row[0]) for row in cur.fetchall()]

    def update_owned_conditions(self, ids, condition):
        self._update_extra('owned_cards', {'card_condition': condition}, 'owned_id', ids)

    def restore_owned_conditions(self, ids):
        with self.conn.cursor() as cur:
            cur.executemany("UPDATE owned_cards SET card_condition=%s WHERE owned_id=%s",
                            [(['Mint', 'Near Mint', 'Good'][i % 3], i) for i in ids])
        self.conn.commit()

    def rename_collections(self, ids, name):
        self._update_extra('collections', {'collection_name': name}, 'collection_id', ids)

    def restore_collection_names(self, ids):
        with self.conn.cursor() as cur:
            cur.executemany("UPDATE collections SET collection_name=%s WHERE collection_id=%s",
                            [(f'Kolekcja {i}', i) for i in ids])
        self.conn.commit()

    def update_offer_both(self, ids, price, status):
        self._update_extra('sale_offers', {'price_grosze': price, 'status': status}, 'offer_id', ids)

    def set_index_mode(self, mode):
        if mode not in ('baseline', 'optimized'):
            raise ValueError(mode)
        indexes = (
            ('idx_bench_offer_status_price', 'sale_offers', '(status,price_grosze,offer_id)'),
            ('idx_bench_offer_seller_id', 'sale_offers', '(seller_id,offer_id)'),
            ('idx_bench_owned_owner_id', 'owned_cards', '(owner_id,owned_id)'),
        )
        with self.conn.cursor() as cur:
            for name, table, cols in indexes:
                if mode == 'optimized':
                    cur.execute(f'CREATE INDEX IF NOT EXISTS {name} ON {table} {cols}')
                else:
                    cur.execute(f'DROP INDEX IF EXISTS {name}')
            cur.execute('ANALYZE')
        self.conn.commit()

    def list_index_metadata(self):
        with self.conn.cursor() as cur:
            cur.execute("SELECT tablename,indexname,indexdef FROM pg_indexes "
                        "WHERE schemaname=current_schema() ORDER BY tablename,indexname")
            return [dict(zip(('table', 'name', 'definition'), row)) for row in cur.fetchall()]

    def explain_reads(self):
        # EXPLAIN ANALYZE uruchamia odczyt, ale to jest poza benchmarkiem czasu.
        sql = {
            'R1': ("SELECT offer_id,price_grosze,status FROM sale_offers WHERE offer_id=%s", (1,)),
            'R2': ("SELECT offer_id FROM sale_offers WHERE seller_id=%s ORDER BY offer_id ASC LIMIT %s", (1, 20)),
            'R3': ("SELECT COUNT(*) FROM sale_offers o "
                   "JOIN owned_cards oc ON oc.owned_id=o.owned_id "
                   "JOIN card_templates t ON t.template_id=oc.template_id "
                   "JOIN card_sets s ON s.set_id=t.set_id "
                   "WHERE s.category_id=%s AND o.status='active' "
                   "AND o.price_grosze BETWEEN %s AND %s", (1, 5000, 20000)),
            'R4': ("SELECT offer_id FROM sale_offers WHERE status='active' "
                   "AND price_grosze BETWEEN %s AND %s ORDER BY price_grosze,offer_id LIMIT %s",
                   (5000, 20000, 20)),
            'R5': ("SELECT owned_id FROM owned_cards WHERE owner_id=%s ORDER BY owned_id LIMIT %s", (1, 20)),
            'R6': ("SELECT template_id FROM card_templates WHERE set_id=%s "
                   "ORDER BY template_id LIMIT %s", (tpl_set(1), 20)),
        }
        result = {}
        with self.conn.cursor() as cur:
            for code, (statement, params) in sql.items():
                cur.execute('EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) ' + statement, params)
                plan = cur.fetchone()[0]
                if isinstance(plan, str):
                    plan = json.loads(plan)
                result[code] = {'query': statement, 'params': params, 'plan': plan,
                                'plan_type': 'postgresql_explain_analyze'}
        self.conn.commit()
        return result


LUA_UPDATE_OFFER_BOTH = """
local price = ARGV[1]
local status = ARGV[2]
if status ~= 'active' and status ~= 'sold' and status ~= 'cancelled' then
  return redis.error_reply('CHECK status: ' .. status)
end
local updated = 0
for i = 3, #ARGV do
  local id = ARGV[i]
  local key = 'sale_offers:' .. id
  local v = redis.call('HMGET', key, 'category_id')
  if v[1] then
    redis.call('HSET', key, 'price_grosze', price, 'status', status)
    local idx = 'idx:sale_offers:active:category:' .. v[1]
    if status == 'active' then
      redis.call('ZADD', idx, price, id)
    else
      redis.call('ZREM', idx, id)
    end
    updated = updated + 1
  end
end
return updated
"""


class Redis4Backend(RedisBackend):
    """Key-value model HASH+SET+ZSET, without relying on Redis Stack modules.

    Existing indexes maintained in teammate's version: seller ZSET, active/category
    ZSET, unique favorites SET. Experimental new indexes: global active price ZSET,
    owner ZSET, set/template ZSET. Redis does not have native query EXPLAIN.
    """
    PRICE_IDX = 'idx:bench:active_price'
    OWNER_PREFIX = 'idx:bench:owned:owner:'
    SET_PREFIX = 'idx:bench:templates:set:'

    def __init__(self):
        super().__init__()
        self.index_mode = 'baseline'
        self._both_sha = self.r.script_load(LUA_UPDATE_OFFER_BOTH)

    @staticmethod
    def _member(offer_id):
        # Padded IDs guarantee numeric tie-order with Redis lexicographic ZSET ties.
        return f'{int(offer_id):016d}'

    @staticmethod
    def _chunks(iterator, size=1000):
        it = iter(iterator)
        while batch := list(islice(it, size)):
            yield batch

    def _scan_hash(self, pattern, attrs):
        """Server SCAN + pipelined HMGET; ignores derived property keys."""
        cur = 0
        while True:
            cur, raw_keys = self.r.scan(cursor=cur, match=pattern, count=1500)
            keys = [k for k in raw_keys if k.count(':') == 1 and k.split(':')[1].isdigit()]
            if keys:
                pipe = self.r.pipeline(transaction=False)
                for key in keys:
                    pipe.hmget(key, *attrs)
                for key, fields in zip(keys, pipe.execute()):
                    if fields and fields[0] is not None:
                        yield int(key.split(':', 1)[1]), fields
            if cur == 0:
                break

    def _refresh_price(self, ids):
        if self.index_mode != 'optimized' or not ids:
            return
        p = self.r.pipeline(transaction=False)
        for oid in ids:
            p.hmget(f'sale_offers:{oid}', 'status', 'price_grosze')
        values = p.execute()
        p = self.r.pipeline(transaction=False)
        for oid, row in zip(ids, values):
            member = self._member(oid)
            if row[0] == 'active' and row[1] is not None:
                p.zadd(self.PRICE_IDX, {member: int(row[1])})
            else:
                p.zrem(self.PRICE_IDX, member)
        p.execute()

    def insert_offers(self, rows):
        super().insert_offers(rows)
        self._refresh_price([r['offer_id'] for r in rows])

    def delete_offers(self, ids):
        super().delete_offers(ids)
        if self.index_mode == 'optimized' and ids:
            for batch in self._chunks(ids):
                self.r.zrem(self.PRICE_IDX, *(self._member(i) for i in batch))

    def update_price(self, ids, price):
        super().update_price(ids, price)
        self._refresh_price(ids)

    def update_status(self, ids, status):
        super().update_status(ids, status)
        self._refresh_price(ids)

    def restore_base_offers(self, ids, n):
        super().restore_base_offers(ids, n)
        self._refresh_price(ids)

    def update_offer_both(self, ids, price, status):
        if not ids:
            return
        self.r.evalsha(self._both_sha, 0, price, status, *ids)
        self._refresh_price(ids)

    def _hash_insert(self, table, rows, key):
        if not rows:
            return
        p = self.r.pipeline(transaction=False)
        for r in rows:
            p.hset(f'{table}:{r[key]}', mapping={k: r[k] for k in SQL_FIELDS[table]})
        p.execute()

    def _hash_delete(self, table, ids):
        if not ids:
            return
        for batch in self._chunks(ids):
            self.r.delete(*(f'{table}:{i}' for i in batch))

    def _hash_fetch(self, table, id_value, keys):
        raw = self.r.hmget(f'{table}:{id_value}', *keys)
        if raw[0] is None:
            return None
        result = dict(zip(keys, raw))
        for k in ('collection_id', 'history_id', 'offer_id', 'owned_id', 'template_id', 'owner_id'):
            if k in result and result[k] is not None:
                result[k] = int(result[k])
        return result

    def insert_collections(self, rows): self._hash_insert('collections', rows, 'collection_id')
    def fetch_collection(self, i):
        return self._hash_fetch('collections', i, ('collection_id', 'collection_name'))
    def delete_collections(self, ids): self._hash_delete('collections', ids)
    def insert_price_history(self, rows): self._hash_insert('offer_price_history', rows, 'history_id')
    def fetch_history(self, i):
        return self._hash_fetch('offer_price_history', i, ('history_id', 'offer_id'))
    def delete_price_history(self, ids): self._hash_delete('offer_price_history', ids)

    def insert_owned(self, rows):
        self._hash_insert('owned_cards', rows, 'owned_id')
        if self.index_mode == 'optimized' and rows:
            p = self.r.pipeline(transaction=False)
            for r in rows:
                p.zadd(f'{self.OWNER_PREFIX}{r["owner_id"]}', {str(r['owned_id']): r['owned_id']})
            p.execute()

    def fetch_owned(self, i):
        return self._hash_fetch('owned_cards', i,
                                ('owned_id', 'template_id', 'owner_id', 'card_condition'))

    def delete_owned(self, ids):
        if self.index_mode == 'optimized' and ids:
            p = self.r.pipeline(transaction=False)
            for oid in ids:
                # Must lookup owner BEFORE deleting its HASH.
                p.hget(f'owned_cards:{oid}', 'owner_id')
            owners = p.execute()
            p = self.r.pipeline(transaction=False)
            for oid, owner in zip(ids, owners):
                if owner is not None:
                    p.zrem(f'{self.OWNER_PREFIX}{owner}', str(oid))
            p.execute()
        self._hash_delete('owned_cards', ids)

    def cheapest_active(self, low, high, limit):
        if self.index_mode == 'optimized':
            result = self.r.zrangebyscore(self.PRICE_IDX, low, high, start=0, num=limit)
            return [int(oid) for oid in result]
        # The base model already maintains an index per category for R3.
        # Combine its top price candidates and break ties numerically.
        candidates = []
        for cat_id in (1, 2, 3, 4):
            zset = f'idx:sale_offers:active:category:{cat_id}'
            leading = self.r.zrangebyscore(zset, low, high, start=0, num=limit,
                                            withscores=True)
            if not leading:
                continue
            threshold = leading[-1][1]
            candidates.extend((int(price), int(oid)) for oid, price in
                              self.r.zrangebyscore(zset, low, threshold, withscores=True))
        candidates.sort()
        return [oid for _, oid in candidates[:limit]]

    def list_owner(self, owner_id, limit):
        if self.index_mode == 'optimized':
            return [int(i) for i in self.r.zrange(f'{self.OWNER_PREFIX}{owner_id}', 0, limit - 1)]
        matches = [oid for oid, fields in self._scan_hash('owned_cards:*', ('owner_id',))
                   if int(fields[0]) == owner_id]
        return sorted(matches)[:limit]

    def list_set_templates(self, set_id, limit):
        if self.index_mode == 'optimized':
            return [int(i) for i in self.r.zrange(f'{self.SET_PREFIX}{set_id}', 0, limit - 1)]
        matches = [tid for tid, fields in self._scan_hash('card_templates:*', ('set_id',))
                   if int(fields[0]) == set_id]
        return sorted(matches)[:limit]

    def update_owned_conditions(self, ids, condition):
        p = self.r.pipeline(transaction=False)
        for oid in ids:
            p.hset(f'owned_cards:{oid}', 'card_condition', condition)
        p.execute()

    def restore_owned_conditions(self, ids):
        p = self.r.pipeline(transaction=False)
        for oid in ids:
            p.hset(f'owned_cards:{oid}', 'card_condition', ['Mint', 'Near Mint', 'Good'][oid % 3])
        p.execute()

    def rename_collections(self, ids, name):
        p = self.r.pipeline(transaction=False)
        for oid in ids:
            p.hset(f'collections:{oid}', 'collection_name', name)
        p.execute()

    def restore_collection_names(self, ids):
        p = self.r.pipeline(transaction=False)
        for oid in ids:
            p.hset(f'collections:{oid}', 'collection_name', f'Kolekcja {oid}')
        p.execute()

    def set_index_mode(self, mode):
        if mode not in ('baseline', 'optimized'):
            raise ValueError(mode)
        if mode == 'baseline':
            self.index_mode = 'baseline'
            # After a previous optimized run, clear experimental keys.
            for prefix in (self.PRICE_IDX, self.OWNER_PREFIX + '*', self.SET_PREFIX + '*'):
                keys = [prefix] if '*' not in prefix else list(self.r.scan_iter(match=prefix, count=1000))
                for batch in self._chunks(keys):
                    self.r.delete(*batch)
            return
        # First use baseline state, then construct experimental structures.
        self.set_index_mode('baseline')
        # R4: global index can be derived from maintained per-category ZSETs.
        p = self.r.pipeline(transaction=False)
        counter = 0
        for cat_id in (1, 2, 3, 4):
            zset = f'idx:sale_offers:active:category:{cat_id}'
            for member, price in self.r.zscan_iter(zset, count=1500):
                p.zadd(self.PRICE_IDX, {self._member(member): price})
                counter += 1
                if counter % 1000 == 0:
                    p.execute()
                    p = self.r.pipeline(transaction=False)
        p.execute()
        # R5 and R6: owner/set search indexes, built outside measured time.
        p = self.r.pipeline(transaction=False)
        counter = 0
        for owned_id, fields in self._scan_hash('owned_cards:*', ('owner_id',)):
            p.zadd(f'{self.OWNER_PREFIX}{fields[0]}', {str(owned_id): owned_id})
            counter += 1
            if counter % 1000 == 0:
                p.execute()
                p = self.r.pipeline(transaction=False)
        p.execute()
        p = self.r.pipeline(transaction=False)
        counter = 0
        for template_id, fields in self._scan_hash('card_templates:*', ('set_id',)):
            p.zadd(f'{self.SET_PREFIX}{fields[0]}', {str(template_id): template_id})
            counter += 1
            if counter % 1000 == 0:
                p.execute()
                p = self.r.pipeline(transaction=False)
        p.execute()
        self.index_mode = 'optimized'

    def list_index_metadata(self):
        return {
            'index_model': 'Redis HASH, SET and ZSET; secondary indexes manually maintained',
            'mode': self.index_mode,
            'basic_indexes_always_present': [
                'idx:sale_offers:seller:{seller_id}',
                'idx:sale_offers:active:category:{category_id}',
                'uq:favorites:user:{user_id}',
            ],
            'experimental_indexes': [self.PRICE_IDX, self.OWNER_PREFIX + '*', self.SET_PREFIX + '*']
            if self.index_mode == 'optimized' else [],
            'redis_native_explain': False,
        }

    def explain_reads(self):
        optimized = self.index_mode == 'optimized'
        procedures = {
            'R1': ['HMGET sale_offers:1'],
            'R2': ['ZRANGE idx:sale_offers:seller:{seller_id}'],
            'R3': ['ZCOUNT idx:sale_offers:active:category:{category_id}'],
            'R4': ['ZRANGEBYSCORE ' + (self.PRICE_IDX if optimized else
                                       'idx:sale_offers:active:category:{1..4}, then merge+sort')],
            'R5': ['ZRANGE idx:bench:owned:owner:{owner_id}' if optimized else
                   'SCAN owned_cards:* + pipelined HMGET owner_id'],
            'R6': ['ZRANGE idx:bench:templates:set:{set_id}' if optimized else
                   'SCAN card_templates:* + pipelined HMGET set_id'],
        }
        return {
            code: {'query': steps, 'plan': {'stage': 'APP_MANUAL_PLAN',
                                           'commands': steps, 'mode': self.index_mode,
                                           'note': ('Redis 7.4 nie udostepnia natywnego EXPLAIN. '
                                                    'To opis wykonywanych komend aplikacji, '
                                                    'a nie silnikowy plan optymalizatora.')},
                   'plan_type': 'redis_manual_command_plan'}
            for code, steps in procedures.items()
        }
