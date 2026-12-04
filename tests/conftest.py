import pytest

from cardbench.adapters.base import ENGINES, get_adapter

TEST_PG_DATABASE = "cardbench_test"


def make_adapter(engine: str):
    # Uwaga: Redis Query Engine działa tylko na bazie 0, więc testy czyszczą dane Redis.
    if engine == "postgresql":
        return get_adapter(engine, database=TEST_PG_DATABASE)
    return get_adapter(engine)


@pytest.fixture(params=ENGINES)
def engine(request):
    return request.param


def available(engine: str) -> bool:
    try:
        adapter = make_adapter(engine)
        if engine == "redis":
            adapter.connect()
        adapter.ping()
        adapter.close()
        return True
    except Exception:
        return False
