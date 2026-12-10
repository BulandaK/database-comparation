"""Adaptery MySQL i MongoDB. Obydwa korzystają z tych samych danych logicznych.

UWAGA: reset() usuwa dane benchmarkowe z tabel/kolekcji tego projektu.
Używaj wyłącznie dedykowanych baz `cards_bench`.
"""
from __future__ import annotations

import os
import json
from pathlib import Path

from .data import (
    SQL_FIELDS, TEST_START, batched, iter_tables, offer_row,
    template_properties, tpl_cat, tpl_set, template_name, set_name, CATEGORY_NAMES,
)

ROOT = Path(__file__).resolve().parents[1]
TABLES = tuple(SQL_FIELDS)


def _env(k, default):
    return os.environ.get(k, default)


class MySQLBackend:
    engine = "mysql"

    def __init__(self):
        import mysql.connector
        self.conn = mysql.connector.connect(
            host=_env("MYSQL_HOST", "127.0.0.1"),
            port=int(_env("MYSQL_PORT", "3310")),
            user="cards_app",
            password=os.environ["MYSQL_PASSWORD"],
            database="cards_bench",
            connection_timeout=15,
        )
        self.ph = "%s"

    def server_version(self):
        cur=self.conn.cursor()
        try:
            cur.execute('SELECT VERSION()')
            return str(cur.fetchone()[0])
        finally:cur.close()

    def close(self):
        self.conn.close()

    def reset(self):
        """Przebuduj WYŁĄCZNIE dedykowaną bazę cards_bench."""
        cur = self.conn.cursor()
        try:
            cur.execute("SET FOREIGN_KEY_CHECKS=0")
            try:
                for table in reversed(TABLES):
                    cur.execute(f"DROP TABLE IF EXISTS {table}")
                self.conn.commit()
            finally:
                cur.execute("SET FOREIGN_KEY_CHECKS=1")
            script = (ROOT / "sql" / "mysql.sql").read_text(encoding="utf-8")
            for statement in script.split(";"):
                statement = "\n".join(
                    line for line in statement.splitlines()
                    if not line.lstrip().startswith("--")
                ).strip()
                if statement:
                    cur.execute(statement)
            self.conn.commit()
        finally:
            cur.close()

    def _insert_rows(self, table, rows):
        fields = SQL_FIELDS[table]
        marks = ",".join([self.ph] * len(fields))
        sql = f"INSERT INTO {table} ({','.join(fields)}) VALUES ({marks})"
        cur = self.conn.cursor()
        try:
            cur.executemany(sql, [tuple(row[k] for k in fields) for row in rows])
            self.conn.commit()
        finally:
            cur.close()

    def load(self, n: int, batch_size: int):
        for table, rows in iter_tables(n):
            cnt = 0
            for batch in batched(rows, batch_size):
                self._insert_rows(table, batch)
                cnt += len(batch)
            print(f"    {table}: {cnt:,}", flush=True)

    def insert_offers(self, rows):
        if rows:
            self._insert_rows("sale_offers", rows)

    def insert_favorites(self, rows):
        if rows:
            self._insert_rows("favorites", rows)

    def fetch_favorite(self, favorite_id):
        cur = self.conn.cursor()
        try:
            cur.execute("SELECT favorite_id, user_id, template_id FROM favorites WHERE favorite_id=%s", (favorite_id,))
            row = cur.fetchone()
            return None if row is None else {"favorite_id": int(row[0]), "user_id": int(row[1]), "template_id": int(row[2])}
        finally:
            cur.close()

    def delete_favorites(self, ids):
        if not ids:
            return
        cur = self.conn.cursor()
        try:
            marks = ",".join(["%s"] * len(ids))
            cur.execute(f"DELETE FROM favorites WHERE favorite_id IN ({marks})", tuple(ids))
            self.conn.commit()
        finally:
            cur.close()

    def fetch_offer(self, offer_id: int):
        cur = self.conn.cursor()
        try:
            cur.execute("SELECT offer_id, price_grosze, status FROM sale_offers WHERE offer_id=%s", (offer_id,))
            row = cur.fetchone()
            return None if row is None else {"offer_id": int(row[0]), "price_grosze": int(row[1]), "status": row[2]}
        finally:
            cur.close()

    def list_seller(self, seller_id: int, limit: int):
        cur = self.conn.cursor()
        try:
            cur.execute("SELECT offer_id FROM sale_offers WHERE seller_id=%s ORDER BY offer_id ASC LIMIT %s", (seller_id, limit))
            return [int(row[0]) for row in cur.fetchall()]
        finally:
            cur.close()

    def count_filtered(self, category_id: int, low: int, high: int):
        sql = """
            SELECT COUNT(*) FROM sale_offers AS o
            JOIN owned_cards AS oc ON oc.owned_id=o.owned_id
            JOIN card_templates AS t ON t.template_id=oc.template_id
            JOIN card_sets AS s ON s.set_id=t.set_id
            WHERE s.category_id=%s AND o.status='active'
              AND o.price_grosze BETWEEN %s AND %s
        """
        cur = self.conn.cursor()
        try:
            cur.execute(sql, (category_id, low, high))
            return int(cur.fetchone()[0])
        finally:
            cur.close()

    def update_price(self, ids, price: int):
        cur = self.conn.cursor()
        try:
            marks = ",".join(["%s"] * len(ids))
            cur.execute(f"UPDATE sale_offers SET price_grosze=%s WHERE offer_id IN ({marks})", (price, *ids))
            self.conn.commit()
        finally:
            cur.close()

    def update_status(self, ids, status: str):
        cur = self.conn.cursor()
        try:
            marks = ",".join(["%s"] * len(ids))
            cur.execute(f"UPDATE sale_offers SET status=%s WHERE offer_id IN ({marks})", (status, *ids))
            self.conn.commit()
        finally:
            cur.close()

    def restore_base_offers(self, ids, n):
        rows = [offer_row(i, n) for i in ids]
        cur = self.conn.cursor()
        try:
            cur.executemany(
                "UPDATE sale_offers SET price_grosze=%s, status=%s WHERE offer_id=%s",
                [(r["price_grosze"], r["status"], r["offer_id"]) for r in rows],
            )
            self.conn.commit()
        finally:
            cur.close()

    def delete_offers(self, ids):
        cur = self.conn.cursor()
        try:
            marks = ",".join(["%s"] * len(ids))
            cur.execute(f"DELETE FROM sale_offers WHERE offer_id IN ({marks})", tuple(ids))
            self.conn.commit()
        finally:
            cur.close()


    # ---------- Dodatkowe operacje CRUD (zakres 4.0) ----------
    def _delete_by_ids(self, table, column, ids):
        if not ids:return
        cur=self.conn.cursor()
        try:
            marks=','.join(['%s']*len(ids))
            cur.execute(f'DELETE FROM {table} WHERE {column} IN ({marks})',tuple(ids))
            self.conn.commit()
        finally:cur.close()

    def _fetch_row(self, table, key, key_value, fields):
        cur=self.conn.cursor(dictionary=True)
        try:
            cur.execute(f'SELECT {",".join(fields)} FROM {table} WHERE {key}=%s',(key_value,))
            return cur.fetchone()
        finally:cur.close()

    def _update_in(self, table, field_map, key, ids):
        if not ids:return
        cur=self.conn.cursor()
        try:
            marks=','.join(['%s']*len(ids))
            updates=','.join(f'{f}=%s' for f in field_map)
            cur.execute(f'UPDATE {table} SET {updates} WHERE {key} IN ({marks})',
                        tuple(field_map.values())+tuple(ids))
            self.conn.commit()
        finally:cur.close()

    def insert_collections(self,rows):
        if rows:self._insert_rows('collections',rows)
    def fetch_collection(self,i):
        return self._fetch_row('collections','collection_id',i,['collection_id','collection_name'])
    def delete_collections(self,ids):self._delete_by_ids('collections','collection_id',ids)

    def insert_price_history(self,rows):
        if rows:self._insert_rows('offer_price_history',rows)
    def fetch_history(self,i):
        return self._fetch_row('offer_price_history','history_id',i,['history_id','offer_id'])
    def delete_price_history(self,ids):self._delete_by_ids('offer_price_history','history_id',ids)

    def insert_owned(self,rows):
        if rows:self._insert_rows('owned_cards',rows)
    def fetch_owned(self,i):
        return self._fetch_row('owned_cards','owned_id',i,['owned_id','template_id','card_condition'])
    def delete_owned(self,ids):self._delete_by_ids('owned_cards','owned_id',ids)

    def cheapest_active(self,low,high,limit):
        cur=self.conn.cursor()
        try:
            cur.execute("SELECT offer_id FROM sale_offers WHERE status='active' "
                        'AND price_grosze BETWEEN %s AND %s '
                        'ORDER BY price_grosze,offer_id LIMIT %s',(low,high,limit))
            return [int(r[0]) for r in cur.fetchall()]
        finally:cur.close()

    def list_owner(self,owner_id,limit):
        cur=self.conn.cursor()
        try:
            cur.execute('SELECT owned_id FROM owned_cards WHERE owner_id=%s ORDER BY owned_id LIMIT %s',
                        (owner_id,limit))
            return [int(r[0]) for r in cur.fetchall()]
        finally:cur.close()

    def list_set_templates(self,set_id,limit):
        cur=self.conn.cursor()
        try:
            cur.execute('SELECT template_id FROM card_templates WHERE set_id=%s ORDER BY template_id LIMIT %s',
                        (set_id,limit))
            return [int(r[0]) for r in cur.fetchall()]
        finally:cur.close()

    def update_owned_conditions(self,ids,condition):
        self._update_in('owned_cards',{'card_condition':condition},'owned_id',ids)

    def restore_owned_conditions(self,ids):
        cur=self.conn.cursor()
        try:
            cur.executemany('UPDATE owned_cards SET card_condition=%s WHERE owned_id=%s',
                           [(['Mint','Near Mint','Good'][i%3],i) for i in ids])
            self.conn.commit()
        finally:cur.close()

    def rename_collections(self,ids,name):
        self._update_in('collections',{'collection_name':name},'collection_id',ids)

    def restore_collection_names(self,ids):
        cur=self.conn.cursor()
        try:
            cur.executemany('UPDATE collections SET collection_name=%s WHERE collection_id=%s',
                           [(f'Kolekcja {i}',i) for i in ids])
            self.conn.commit()
        finally:cur.close()

    def update_offer_both(self,ids,price,status):
        self._update_in('sale_offers',{'price_grosze':price,'status':status},'offer_id',ids)

    # ---------- 4.0: dwa tryby indeksów + plany zapytań ----------
    def set_index_mode(self,mode):
        if mode not in ('baseline','optimized'):raise ValueError(mode)
        specs=[('idx_bench_offer_status_price','sale_offers',
                '(status,price_grosze,offer_id)'),
               ('idx_bench_offer_seller_id','sale_offers','(seller_id,offer_id)'),
               ('idx_bench_owned_owner_id','owned_cards','(owner_id,owned_id)')]
        cur=self.conn.cursor()
        try:
            for name,table,cols in specs:
                cur.execute('SELECT COUNT(*) FROM information_schema.statistics '
                            'WHERE table_schema=DATABASE() AND table_name=%s AND index_name=%s',
                            (table,name))
                exists=cur.fetchone()[0]>0
                if mode=='optimized' and not exists:cur.execute(f'CREATE INDEX {name} ON {table} {cols}')
                elif mode=='baseline' and exists:cur.execute(f'DROP INDEX {name} ON {table}')
            self.conn.commit()
        finally:cur.close()

    def list_index_metadata(self):
        cur=self.conn.cursor(dictionary=True)
        try:
            cur.execute('SELECT table_name,index_name,column_name,seq_in_index,non_unique '
                        'FROM information_schema.statistics WHERE table_schema=DATABASE() '
                        'ORDER BY table_name,index_name,seq_in_index')
            return cur.fetchall()
        finally:cur.close()

    def explain_reads(self):
        sql={
          'R1':('SELECT offer_id,price_grosze,status FROM sale_offers WHERE offer_id=%s',(1,)),
          'R2':('SELECT offer_id FROM sale_offers WHERE seller_id=%s ORDER BY offer_id ASC LIMIT %s',(1,20)),
          'R3':('SELECT COUNT(*) FROM sale_offers o '
                'JOIN owned_cards oc ON oc.owned_id=o.owned_id '
                'JOIN card_templates t ON t.template_id=oc.template_id '
                'JOIN card_sets s ON s.set_id=t.set_id '
                "WHERE s.category_id=%s AND o.status='active' AND o.price_grosze BETWEEN %s AND %s",
                (1,5000,20000)),
          'R4':("SELECT offer_id FROM sale_offers WHERE status='active' "
                'AND price_grosze BETWEEN %s AND %s ORDER BY price_grosze,offer_id LIMIT %s',(5000,20000,20)),
          'R5':('SELECT owned_id FROM owned_cards WHERE owner_id=%s ORDER BY owned_id LIMIT %s',(1,20)),
          'R6':('SELECT template_id FROM card_templates WHERE set_id=%s ORDER BY template_id LIMIT %s',(tpl_set(1),20)),
        }
        result={}
        cur=self.conn.cursor()
        try:
            for code,(query,params) in sql.items():
                cur.execute('EXPLAIN FORMAT=JSON '+query,params)
                data=json.loads(cur.fetchone()[0])
                result[code]={'query':query,'params':params,'plan':data}
        finally:cur.close()
        return result


COLL_MAP = {
    "card_categories": ("categories", "category_id"),
    "card_sets": ("sets", "set_id"),
    "card_templates": ("cards", "template_id"),
    "users": ("users", "user_id"),
    "owned_cards": ("owned_cards", "owned_id"),
    "collections": ("collections", "collection_id"),
    "collection_items": ("collection_items", "collection_item_id"),
    "favorites": ("favorites", "favorite_id"),
    "sale_offers": ("offers", "offer_id"),
    "offer_price_history": ("offer_price_history", "history_id"),
    "transactions": ("transactions", "transaction_id"),
}


def document(table: str, row: dict):
    """Przekształcenie rekordu relacyjnego do dokumentu MongoDB."""
    _coll, id_col = COLL_MAP[table]
    result = {"_id": row[id_col], **row}
    if table == "card_templates":
        tid = row["template_id"]
        result.update({
            "category_id": tpl_cat(tid),
            "category_name": CATEGORY_NAMES[tpl_cat(tid)],
            "set_name": set_name(tid),
            "properties": template_properties(tid),
        })
    if table == "sale_offers":
        result["card"] = {
            "template_id": row["template_id"],
            "name": row["card_name"],
            "category_id": row["category_id"],
            "set": row["set_name"],
        }
    return result


class MongoBackend:
    engine = "mongodb"

    def __init__(self):
        from pymongo import MongoClient
        self.client = MongoClient(
            host=_env("MONGO_HOST", "127.0.0.1"), port=int(_env("MONGO_PORT", "27019")),
            username="cards_admin", password=os.environ["MONGO_PASSWORD"],
            authSource="admin", serverSelectionTimeoutMS=15000,
        )
        self.client.admin.command("ping")
        self.db = self.client["cards_bench"]

    def server_version(self):
        return str(self.client.server_info().get('version','unknown'))

    def close(self):
        self.client.close()

    def reset(self):
        for coll, _id in COLL_MAP.values():
            self.db[coll].drop()

    def load(self, n, batch_size):
        for table, rows in iter_tables(n):
            if table == "card_properties":
                continue  # właściwości są zagnieżdżone w `cards`
            coll = self.db[COLL_MAP[table][0]]
            count = 0
            for batch in batched(rows, batch_size):
                coll.insert_many([document(table, r) for r in batch], ordered=False)
                count += len(batch)
            print(f"    {coll.name}: {count:,}", flush=True)
        # 4.0: dodatkowe indeksy badawcze zakładamy dopiero w set_index_mode('optimized').

    def insert_offers(self, rows):
        if rows:
            self.db.offers.insert_many([document("sale_offers", r) for r in rows], ordered=False)

    def insert_favorites(self, rows):
        if rows:
            self.db.favorites.insert_many([document("favorites", r) for r in rows], ordered=False)

    def fetch_favorite(self, favorite_id):
        d = self.db.favorites.find_one({"_id": favorite_id})
        return None if d is None else {"favorite_id": d["favorite_id"], "user_id": d["user_id"], "template_id": d["template_id"]}

    def delete_favorites(self, ids):
        if ids:
            self.db.favorites.delete_many({"_id": {"$in": list(ids)}})

    def fetch_offer(self, offer_id):
        row = self.db.offers.find_one({"_id": offer_id}, {"_id": 1, "price_grosze": 1, "status": 1})
        return None if row is None else {"offer_id": row["_id"], "price_grosze": row["price_grosze"], "status": row["status"]}

    def list_seller(self, seller_id, limit):
        docs = self.db.offers.find({"seller_id": seller_id}, {"_id": 1}).sort("_id", 1).limit(limit)
        return [r["_id"] for r in docs]

    def count_filtered(self, category_id, low, high):
        return self.db.offers.count_documents({
            "category_id": category_id, "status": "active",
            "price_grosze": {"$gte": low, "$lte": high},
        })

    def update_price(self, ids, price):
        self.db.offers.update_many({"_id": {"$in": list(ids)}}, {"$set": {"price_grosze": price}})

    def update_status(self, ids, status):
        self.db.offers.update_many({"_id": {"$in": list(ids)}}, {"$set": {"status": status}})

    def restore_base_offers(self, ids, n):
        from pymongo import UpdateOne
        self.db.offers.bulk_write([
            UpdateOne({"_id": i}, {"$set": {
                "price_grosze": offer_row(i, n)["price_grosze"],
                "status": offer_row(i, n)["status"],
            }}) for i in ids
        ], ordered=False)

    def delete_offers(self, ids):
        self.db.offers.delete_many({"_id": {"$in": list(ids)}})


    # ---------- Dodatkowe operacje CRUD (zakres 4.0) ----------
    def insert_collections(self,rows):
        if rows:self.db.collections.insert_many([document('collections',r) for r in rows])
    def fetch_collection(self,i):
        return self.db.collections.find_one({'_id':i},{'_id':0,'collection_id':1,'collection_name':1})
    def delete_collections(self,ids):
        if ids:self.db.collections.delete_many({'_id':{'$in':list(ids)}})

    def insert_price_history(self,rows):
        if rows:self.db.offer_price_history.insert_many([document('offer_price_history',r) for r in rows])
    def fetch_history(self,i):
        return self.db.offer_price_history.find_one({'_id':i},{'_id':0,'history_id':1,'offer_id':1})
    def delete_price_history(self,ids):
        if ids:self.db.offer_price_history.delete_many({'_id':{'$in':list(ids)}})

    def insert_owned(self,rows):
        if rows:self.db.owned_cards.insert_many([document('owned_cards',r) for r in rows])
    def fetch_owned(self,i):
        return self.db.owned_cards.find_one({'_id':i},{'_id':0,'owned_id':1,'template_id':1,'card_condition':1})
    def delete_owned(self,ids):
        if ids:self.db.owned_cards.delete_many({'_id':{'$in':list(ids)}})

    def cheapest_active(self,low,high,limit):
        q={'status':'active','price_grosze':{'$gte':low,'$lte':high}}
        return [r['_id'] for r in self.db.offers.find(q,{'_id':1})
                .sort([('price_grosze',1),('_id',1)]).limit(limit)]

    def list_owner(self,owner_id,limit):
        return [r['_id'] for r in self.db.owned_cards.find({'owner_id':owner_id},{'_id':1})
                .sort('_id',1).limit(limit)]

    def list_set_templates(self,set_id,limit):
        return [r['_id'] for r in self.db.cards.find({'set_id':set_id},{'_id':1})
                .sort('_id',1).limit(limit)]

    def update_owned_conditions(self,ids,condition):
        self.db.owned_cards.update_many({'_id':{'$in':list(ids)}},{'$set':{'card_condition':condition}})

    def restore_owned_conditions(self,ids):
        from pymongo import UpdateOne
        if ids:self.db.owned_cards.bulk_write([
            UpdateOne({'_id':i},{'$set':{'card_condition':['Mint','Near Mint','Good'][i%3]}})
            for i in ids],ordered=False)

    def rename_collections(self,ids,name):
        self.db.collections.update_many({'_id':{'$in':list(ids)}},{'$set':{'collection_name':name}})

    def restore_collection_names(self,ids):
        from pymongo import UpdateOne
        if ids:self.db.collections.bulk_write([
            UpdateOne({'_id':i},{'$set':{'collection_name':f'Kolekcja {i}'}})
            for i in ids],ordered=False)

    def update_offer_both(self,ids,price,status):
        self.db.offers.update_many({'_id':{'$in':list(ids)}},
                                   {'$set':{'price_grosze':price,'status':status}})

    # ---------- 4.0: dwa tryby indeksów + plany zapytań ----------
    def set_index_mode(self,mode):
        if mode not in ('baseline','optimized'):raise ValueError(mode)
        specs={
          'offers':[
              ([('seller_id',1),('_id',1)],'idx_bench_seller'),
              ([('category_id',1),('status',1),('price_grosze',1)],'idx_bench_category'),
              ([('status',1),('price_grosze',1),('_id',1)],'idx_bench_status_price'),
          ],
          'owned_cards':[([('owner_id',1),('_id',1)],'idx_bench_owner')],
          'cards':[([('set_id',1),('_id',1)],'idx_bench_set')],
        }
        for collection,indexes in specs.items():
            coll=self.db[collection]
            if mode=='optimized':
                for keys,name in indexes:coll.create_index(keys,name=name)
            else:
                for _keys,name in indexes:
                    if name in coll.index_information():coll.drop_index(name)

    def list_index_metadata(self):
        result=[]
        for coll in ('offers','owned_cards','cards'):
            for doc in self.db[coll].list_indexes():
                result.append({'collection':coll,'name':doc['name'],
                               'key':list(doc['key'].items())})
        return result

    def explain_reads(self):
        q3={'category_id':1,'status':'active','price_grosze':{'$gte':5000,'$lte':20000}}
        q4={'status':'active','price_grosze':{'$gte':5000,'$lte':20000}}
        queries={
          'R1':{'find':'offers','filter':{'_id':1},'projection':{'_id':1,'price_grosze':1,'status':1}},
          'R2':{'find':'offers','filter':{'seller_id':1},'projection':{'_id':1},'sort':{'_id':1},'limit':20},
          'R3':{'aggregate':'offers','pipeline':[{'$match':q3},{'$count':'total'}],'cursor':{}},
          'R4':{'find':'offers','filter':q4,'projection':{'_id':1},
                'sort':{'price_grosze':1,'_id':1},'limit':20},
          'R5':{'find':'owned_cards','filter':{'owner_id':1},'projection':{'_id':1},'sort':{'_id':1},'limit':20},
          'R6':{'find':'cards','filter':{'set_id':tpl_set(1)},'projection':{'_id':1},'sort':{'_id':1},'limit':20},
        }
        from bson.json_util import dumps,loads
        result={}
        for code,query in queries.items():
            plan=self.db.command('explain',query,verbosity='executionStats')
            result[code]={'query':query,'plan':loads(dumps(plan))}
        return result


BACKENDS = {
    "mysql": MySQLBackend,
    "mongodb": MongoBackend,
}
