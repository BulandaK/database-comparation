from app.backends import BACKENDS, MySQLBackend, MongoBackend
from app.benchmark import SCENARIOS
from app.data import SQL_FIELDS


def test_only_mysql_and_mongodb_enabled():
    assert tuple(BACKENDS) == ("mysql", "mongodb")
    assert BACKENDS["mysql"] is MySQLBackend
    assert BACKENDS["mongodb"] is MongoBackend


def test_scenario_counts_unchanged():
    assert len(SCENARIOS) == 12
    assert {kind: sum(sc.operation == kind for sc in SCENARIOS)
            for kind in ("CREATE", "READ", "UPDATE", "DELETE")} == {
                "CREATE": 3, "READ": 3, "UPDATE": 3, "DELETE": 3,
            }
    assert len(SQL_FIELDS) == 12
