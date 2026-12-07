"""Generator danych i scenariusze MUSZĄ być identyczne z częścią MySQL/MongoDB,
inaczej porównanie czterech baz traci sens. Test pilnuje kopii 1:1."""
import hashlib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1] / "app"
SIBLING = Path(__file__).resolve().parents[2] / "mysql-mongodb" / "app"
SHARED = ["data.py", "benchmark.py", "reports.py"]


@pytest.mark.parametrize("name", SHARED)
def test_shared_module_identical_to_mysql_mongodb(name):
    if not (SIBLING / name).exists():
        pytest.skip("Brak folderu ../mysql-mongodb obok - nie ma z czym porównać.")
    ours = hashlib.sha256((HERE / name).read_bytes()).hexdigest()
    theirs = hashlib.sha256((SIBLING / name).read_bytes()).hexdigest()
    assert ours == theirs, (
        f"app/{name} różni się od mysql-mongodb/app/{name}. "
        f"Zmieniaj oba pliki razem (cp ../mysql-mongodb/app/{name} app/{name})."
    )
