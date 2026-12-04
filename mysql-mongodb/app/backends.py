"""Adaptery MySQL i MongoDB. Obydwa korzystają z tych samych danych logicznych.

UWAGA: reset() usuwa dane benchmarkowe z tabel/kolekcji tego projektu.
Używaj wyłącznie dedykowanych baz `cards_bench`.
"""
from __future__ import annotations

import os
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
        self.db.offers.create_index([("seller_id", 1), ("offer_id", 1)])
        self.db.offers.create_index([("category_id", 1), ("status", 1), ("price_grosze", 1)])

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


BACKENDS = {
    "mysql": MySQLBackend,
    "mongodb": MongoBackend,
}
