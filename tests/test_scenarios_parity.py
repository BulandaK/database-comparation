"""Zgodność wyników: te same parametry => ten sam wynik w każdym silniku (zbiór small).

Test sprawdza też odtwarzanie stanu (restore) i to, że scenariusze nie zwracają pustych wyników.
Wymaga data/small (cardbench generate --size small) i działających kontenerów.
"""
import json

import pytest

from cardbench.adapters.base import ENGINES
from cardbench.config import DATA_DIR
from cardbench.model import Dataset
from cardbench.scenarios.registry import SCENARIOS, result_hash
from conftest import available, make_adapter

pytestmark = pytest.mark.integration
SMALL = DATA_DIR / "small"


@pytest.fixture(scope="module")
def results():
    if not (SMALL / "manifest.json").exists():
        pytest.skip("Brak data/small – uruchom `cardbench generate --size small`")
    for engine in ENGINES:
        if not available(engine):
            pytest.skip(f"{engine} niedostępny – uruchom `docker compose up -d`")
    manifest = json.loads((SMALL / "manifest.json").read_text(encoding="utf-8"))
    params = json.loads((SMALL / "scenario_params.json").read_text(encoding="utf-8"))
    out = {}
    for engine in ENGINES:
        adapter = make_adapter(engine)
        adapter.connect()
        try:
            assert adapter.load(Dataset.from_dir(SMALL)) == manifest["counts"]
            for sc in SCENARIOS:
                for i, p in enumerate(params[sc.id]):
                    out[(engine, sc.id, i)] = adapter.run(sc.id, p)
                if sc.mutating:
                    adapter.restore()
                    assert adapter.counts() == manifest["counts"], f"{engine}: restore po {sc.id}"
        finally:
            adapter.close()
    return out


@pytest.mark.parametrize("scenario", [s.id for s in SCENARIOS])
def test_same_result_in_all_engines(results, scenario):
    for i in range(4):
        hashes = {e: result_hash(results[(e, scenario, i)]) for e in ENGINES}
        assert len(set(hashes.values())) == 1, (
            f"{scenario}, zestaw {i}: różne wyniki "
            f"{ {e: str(results[(e, scenario, i)])[:300] for e in ENGINES} }")


def test_results_are_meaningful(results):
    r = {sid: results[("postgresql", sid, 1)] for sid in [s.id for s in SCENARIOS]}
    assert len(r["C1"]["created"]) == 95 and len(r["C1"]["rejected"]) == 5
    assert len(r["C2"]["created"]) == 900 and len(r["C2"]["rejected"]) == 100
    assert len(r["C3"]["created"]) == 100
    assert all(row is not None for row in r["R1"])
    assert all(len(q) >= 1 for q in r["R2"])
    assert sum(len(f) for _, f in r["R3"]) > 0
    assert len(r["U1"]) == 100 and len(r["U2"]["updated"]) == 100 and len(r["U3"]) == 250
    assert len(r["D1"]["deleted"]) == 40 and len(r["D2"]["deleted"]) == 100 and len(r["D3"]) == 90
