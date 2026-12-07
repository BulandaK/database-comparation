import re
from pathlib import Path

from app.backends import BACKENDS, PostgresBackend, RedisBackend, OFFER_FIELDS, ROOT
from app.benchmark import SCENARIOS
from app.data import SQL_FIELDS, offer_row


def test_only_postgresql_and_redis_enabled():
    assert tuple(BACKENDS) == ("postgresql", "redis")
    assert BACKENDS["postgresql"] is PostgresBackend
    assert BACKENDS["redis"] is RedisBackend


def test_scenario_counts_unchanged():
    assert len(SCENARIOS) == 12
    assert {kind: sum(sc.operation == kind for sc in SCENARIOS)
            for kind in ("CREATE", "READ", "UPDATE", "DELETE")} == {
                "CREATE": 3, "READ": 3, "UPDATE": 3, "DELETE": 3,
            }
    assert len(SQL_FIELDS) == 12


def test_postgres_schema_has_same_tables_and_columns_as_generator():
    script = (ROOT / "sql" / "postgresql.sql").read_text(encoding="utf-8")
    tables = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+) \((.*?)\n\);", script, re.S)
    assert [t for t, _ in tables] == list(SQL_FIELDS)
    for table, body in tables:
        cols = [m.group(1) for m in re.finditer(r"^\s{4}(\w+) [A-Z]", body, re.M)
                if m.group(1) not in {"CONSTRAINT"}]
        assert tuple(cols) == SQL_FIELDS[table], table


def test_redis_offer_hash_contains_all_sql_columns():
    assert set(SQL_FIELDS["sale_offers"]) <= set(OFFER_FIELDS)
    assert set(OFFER_FIELDS) <= set(offer_row(1, 5000))
