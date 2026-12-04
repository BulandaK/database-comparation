"""Adapter PostgreSQL.

Ładowanie: COPY, potem indeksy wtórne (indexes.sql) i VACUUM ANALYZE.
Migawka: kopia bazy jako baza-szablon `<db>_seed`; restore() = DROP + CREATE DATABASE … TEMPLATE.
Każda pojedyncza operacja scenariusza to osobna transakcja (autocommit albo jawny BEGIN/COMMIT).
"""
from __future__ import annotations

from importlib import resources

import psycopg
from psycopg import sql

from cardbench.adapters.base import Adapter
from cardbench.config import PostgresConfig
from cardbench.model import ENTITIES, Dataset


def _read_sql(name: str) -> str:
    return resources.files("cardbench.adapters.postgres").joinpath(name).read_text(encoding="utf-8")


class PostgresAdapter(Adapter):
    name = "postgresql"

    def __init__(self, config: PostgresConfig | None = None, database: str | None = None):
        self.cfg = config or PostgresConfig()
        self.database = database or self.cfg.database
        self.seed_database = f"{self.database}_seed"
        self.conn: psycopg.Connection | None = None

    # --- połączenie ------------------------------------------------------------
    def _admin(self) -> psycopg.Connection:
        return psycopg.connect(self.cfg.dsn("postgres"), autocommit=True)

    def connect(self) -> None:
        try:
            self.conn = psycopg.connect(self.cfg.dsn(self.database), autocommit=True)
        except psycopg.OperationalError:
            # baza jeszcze nie istnieje (pierwsze uruchomienie) – tworzymy pustą
            with self._admin() as admin:
                exists = admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (self.database,)).fetchone()
                if exists:
                    raise
                admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(self.database)))
            self.conn = psycopg.connect(self.cfg.dsn(self.database), autocommit=True)

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def ping(self) -> str:
        with self._admin() as admin:
            return admin.execute("SHOW server_version").fetchone()[0]

    # --- struktura, ładowanie, migawka -------------------------------------------
    def _recreate_database(self) -> None:
        self.close()
        with self._admin() as admin:
            for db in (self.database, self.seed_database):
                admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(db)))
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(self.database)))
        self.connect()
        self.conn.execute(_read_sql("schema.sql"))

    def create_schema(self) -> None:
        """Pusta struktura (bez danych i bez migawki) – używane w testach."""
        self._recreate_database()
        self.conn.execute(_read_sql("indexes.sql"))

    def load(self, dataset: Dataset) -> dict[str, int]:
        self._recreate_database()
        with self.conn.transaction(), self.conn.cursor() as cur:
            for table, columns in ENTITIES.items():
                stmt = sql.SQL("COPY {} ({}) FROM STDIN").format(
                    sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, columns)))
                with cur.copy(stmt) as copy:
                    for row in dataset.rows(table):
                        copy.write_row([row[c] for c in columns])
        self.conn.execute(_read_sql("indexes.sql"))
        self.conn.execute("VACUUM ANALYZE")
        self._snapshot()
        return self.counts()

    def _snapshot(self) -> None:
        self.close()
        with self._admin() as admin:
            admin.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(self.seed_database)))
            admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(self.seed_database), sql.Identifier(self.database)))
        self.connect()

    def restore(self) -> None:
        self.close()
        with self._admin() as admin:
            admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(self.database)))
            admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(self.database), sql.Identifier(self.seed_database)))
        self.connect()

    def counts(self) -> dict[str, int]:
        result = {}
        for table in ENTITIES:
            q = sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
            result[table] = self.conn.execute(q).fetchone()[0]
        return result

    def insert_rows(self, dataset: Dataset) -> None:
        """Zwykłe INSERT-y (bez migawki) – do małych zestawów w testach."""
        with self.conn.transaction(), self.conn.cursor() as cur:
            for table, columns in ENTITIES.items():
                stmt = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(map(sql.Identifier, columns)),
                    sql.SQL(", ").join(sql.Placeholder() * len(columns)))
                rows = [[r[c] for c in columns] for r in dataset.rows(table)]
                if rows:
                    cur.executemany(stmt, rows)

    # --- CREATE ----------------------------------------------------------------
    def c1(self, p: dict) -> object:
        created, rejected = [], []
        with self.conn.cursor() as cur:
            for u in p["users"]:
                cur.execute(
                    "INSERT INTO users (user_id, username, email) VALUES (%s, %s, %s) "
                    "ON CONFLICT DO NOTHING RETURNING user_id",
                    (u["user_id"], u["username"], u["email"]))
                (created if cur.fetchone() else rejected).append(u["user_id"])
        return {"created": sorted(created), "rejected": sorted(rejected)}

    def c2(self, p: dict) -> object:
        offers = p["offers"]
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.execute(
                """
                WITH input AS (
                    SELECT * FROM unnest(%s::bigint[], %s::bigint[], %s::bigint[], %s::int[])
                        AS i(offer_id, owned_id, seller_id, price)
                ), valid AS (
                    SELECT i.* FROM input i
                    JOIN owned_cards oc ON oc.owned_id = i.owned_id AND oc.owner_id = i.seller_id
                    WHERE NOT EXISTS (SELECT 1 FROM sale_offers so
                                      WHERE so.owned_id = i.owned_id AND so.status = 'active')
                )
                INSERT INTO sale_offers (offer_id, owned_id, seller_id, price, status, created_at)
                SELECT offer_id, owned_id, seller_id, price, 'active', %s FROM valid
                RETURNING offer_id
                """,
                ([o["offer_id"] for o in offers], [o["owned_id"] for o in offers],
                 [o["seller_id"] for o in offers], [o["price"] for o in offers], p["created_at"]))
            created = {r[0] for r in cur.fetchall()}
        rejected = [o["offer_id"] for o in offers if o["offer_id"] not in created]
        return {"created": sorted(created), "rejected": sorted(rejected)}

    def c3(self, p: dict) -> object:
        created = []
        with self.conn.cursor() as cur:
            for f in p["favorites"]:
                cur.execute(
                    "INSERT INTO favorites (favorite_id, user_id, template_id) VALUES (%s, %s, %s) "
                    "ON CONFLICT DO NOTHING RETURNING user_id, template_id",
                    (f["favorite_id"], f["user_id"], f["template_id"]))
                row = cur.fetchone()
                if row:
                    created.append(list(row))
        return {"created": sorted(created)}

    # --- READ ------------------------------------------------------------------
    def r1(self, p: dict) -> object:
        out = []
        with self.conn.cursor() as cur:
            for tid in p["template_ids"]:
                cur.execute(
                    """
                    SELECT t.template_id, t.card_name, t.rarity, s.set_name, c.name,
                           COALESCE(json_agg(json_build_array(pr.property_name, pr.property_value))
                                    FILTER (WHERE pr.property_id IS NOT NULL), '[]')
                    FROM card_templates t
                    JOIN card_sets s ON s.set_id = t.set_id
                    JOIN card_categories c ON c.category_id = s.category_id
                    LEFT JOIN card_properties pr ON pr.template_id = t.template_id
                    WHERE t.template_id = %s
                    GROUP BY t.template_id, s.set_name, c.name
                    """, (tid,))
                row = cur.fetchone()
                if row is None:
                    out.append(None)
                    continue
                template_id, card_name, rarity, set_name, category, props = row
                out.append([template_id, card_name, rarity, set_name, category, sorted(props)])
        return out

    def r2(self, p: dict) -> object:
        out = []
        with self.conn.cursor() as cur:
            for q in p["queries"]:
                cur.execute(
                    """
                    SELECT o.offer_id, o.price
                    FROM sale_offers o
                    JOIN owned_cards oc   ON oc.owned_id = o.owned_id
                    JOIN card_templates t ON t.template_id = oc.template_id
                    JOIN card_sets s      ON s.set_id = t.set_id
                    WHERE o.status = 'active' AND s.category_id = %s AND t.rarity = %s
                      AND o.price BETWEEN %s AND %s
                    ORDER BY o.price, o.offer_id
                    LIMIT %s
                    """, (q["category_id"], q["rarity"], q["price_min"], q["price_max"], p["limit"]))
                out.append([list(r) for r in cur.fetchall()])
        return out

    def r3(self, p: dict) -> object:
        out = []
        with self.conn.cursor() as cur:
            for uid in p["user_ids"]:
                cur.execute(
                    "SELECT t.template_id, t.card_name FROM favorites f "
                    "JOIN card_templates t ON t.template_id = f.template_id WHERE f.user_id = %s",
                    (uid,))
                out.append([uid, sorted(list(r) for r in cur.fetchall())])
        return out

    # --- UPDATE ----------------------------------------------------------------
    def u1(self, p: dict) -> object:
        changed = []
        with self.conn.cursor() as cur:
            for ch in p["changes"]:
                with self.conn.transaction():
                    cur.execute("SELECT price FROM sale_offers WHERE offer_id = %s AND status = 'active' FOR UPDATE",
                                (ch["offer_id"],))
                    row = cur.fetchone()
                    if row is None:
                        continue
                    cur.execute("UPDATE sale_offers SET price = %s WHERE offer_id = %s",
                                (ch["new_price"], ch["offer_id"]))
                    cur.execute(
                        "INSERT INTO offer_price_history (history_id, offer_id, old_price, new_price, changed_at) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (ch["history_id"], ch["offer_id"], row[0], ch["new_price"], p["changed_at"]))
                    changed.append([ch["offer_id"], row[0], ch["new_price"]])
        return sorted(changed)

    def u2(self, p: dict) -> object:
        updated = []
        with self.conn.cursor() as cur:
            for ch in p["changes"]:
                cur.execute("UPDATE owned_cards SET card_condition = %s WHERE owned_id = %s",
                            (ch["card_condition"], ch["owned_id"]))
                if cur.rowcount:
                    updated.append(ch["owned_id"])
        return {"updated": sorted(updated)}

    def u3(self, p: dict) -> object:
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.execute(
                """
                WITH old AS (
                    SELECT offer_id, price FROM sale_offers
                    WHERE offer_id = ANY(%(ids)s::bigint[]) AND status = 'active'
                    FOR UPDATE
                ), upd AS (
                    UPDATE sale_offers o SET price = old.price * %(pct)s / 100
                    FROM old WHERE o.offer_id = old.offer_id
                    RETURNING o.offer_id, old.price AS old_price, o.price AS new_price
                ), hist AS (
                    INSERT INTO offer_price_history (history_id, offer_id, old_price, new_price, changed_at)
                    SELECT %(hstart)s + row_number() OVER (ORDER BY offer_id) - 1,
                           offer_id, old_price, new_price, %(ts)s
                    FROM upd
                    RETURNING offer_id, old_price, new_price
                )
                SELECT offer_id, old_price, new_price FROM hist ORDER BY offer_id
                """,
                {"ids": p["offer_ids"], "pct": p["percent"], "hstart": p["history_id_start"],
                 "ts": p["changed_at"]})
            return [list(r) for r in cur.fetchall()]

    # --- DELETE ----------------------------------------------------------------
    def d1(self, p: dict) -> object:
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.execute("DELETE FROM sale_offers WHERE offer_id = ANY(%s::bigint[]) AND status = 'cancelled' "
                        "RETURNING offer_id", (p["offer_ids"],))
            return {"deleted": sorted(r[0] for r in cur.fetchall())}

    def d2(self, p: dict) -> object:
        deleted = []
        with self.conn.cursor() as cur:
            for f in p["favorites"]:
                cur.execute("DELETE FROM favorites WHERE user_id = %s AND template_id = %s",
                            (f["user_id"], f["template_id"]))
                if cur.rowcount:
                    deleted.append([f["user_id"], f["template_id"]])
        return {"deleted": sorted(deleted)}

    def d3(self, p: dict) -> object:
        removed = []
        with self.conn.cursor() as cur:
            for oid in p["owned_ids"]:
                cur.execute("DELETE FROM collection_items WHERE owned_id = %s RETURNING collection_id", (oid,))
                row = cur.fetchone()
                if row:
                    removed.append([oid, row[0]])
        return sorted(removed)
