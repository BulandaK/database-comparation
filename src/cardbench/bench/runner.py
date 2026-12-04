"""Przebieg pomiarów.

Dla każdego rozmiaru i silnika: załadowanie danych (z migawką), potem dla każdego scenariusza:
1 przebieg rozgrzewkowy (zestaw parametrów 0, niezapisywany) i TRIALS mierzonych prób (zestawy 1..3).
Po scenariuszu modyfikującym baza jest odtwarzana z migawki, więc każdy scenariusz startuje
z identycznego stanu. Czas mierzony po stronie klienta (time.perf_counter_ns), połączenie otwarte wcześniej;
czas ładowania i odtwarzania nie wchodzi do wyników.
"""
from __future__ import annotations

import csv
import json
import platform
import time
from datetime import datetime, timezone
from pathlib import Path

from cardbench.adapters.base import get_adapter
from cardbench.model import Dataset
from cardbench.scenarios.registry import BY_ID, TRIALS, Scenario, result_hash

CSV_COLUMNS = ["run_id", "engine", "size", "scenario", "crud", "trial", "time_ms", "rows_affected",
               "result_hash", "measured_at"]


def rows_affected(scenario_id: str, result) -> int:
    """Liczba rekordów zwróconych lub zmienionych przez scenariusz (do opisu wyników)."""
    if scenario_id in ("C1", "C2", "C3"):
        return len(result["created"])
    if scenario_id == "U2":
        return len(result["updated"])
    if scenario_id in ("D1", "D2"):
        return len(result["deleted"])
    if scenario_id == "R1":
        return sum(1 for row in result if row is not None)
    if scenario_id == "R2":
        return sum(len(rows) for rows in result)
    if scenario_id == "R3":
        return sum(len(favs) for _, favs in result)
    return len(result)  # U1, U3, D3


def run_benchmark(engines: list[str], sizes: list[str], scenario_ids: list[str], data_root: Path,
                  results_dir: Path, log=print) -> Path:
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    raw_dir = results_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    csv_path = raw_dir / f"{run_id}.csv"
    meta = {"run_id": run_id, "engines": engines, "sizes": sizes, "scenarios": scenario_ids,
            "trials": TRIALS, "host": {"platform": platform.platform(), "python": platform.python_version(),
                                       "processor": platform.processor()},
            "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "datasets": {}}
    scenarios: list[Scenario] = [BY_ID[s] for s in scenario_ids]

    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for size in sizes:
            data_dir = data_root / size
            dataset = Dataset.from_dir(data_dir)
            params = json.loads((data_dir / "scenario_params.json").read_text(encoding="utf-8"))
            manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
            meta["datasets"][size] = {"seed": manifest["seed"], "counts": manifest["counts"], "engines": {}}
            for engine in engines:
                adapter = get_adapter(engine)
                adapter.connect()
                try:
                    version = adapter.ping()
                    log(f"[{size}] {engine} {version}: ładowanie danych…")
                    t0 = time.perf_counter()
                    counts = adapter.load(dataset)
                    load_s = time.perf_counter() - t0
                    mismatched = {k: (v, manifest["counts"][k]) for k, v in counts.items()
                                  if v != manifest["counts"][k]}
                    if mismatched:
                        raise RuntimeError(f"{engine}: liczności po załadowaniu różnią się od manifestu: {mismatched}")
                    log(f"[{size}] {engine}: załadowano w {load_s:.1f} s")
                    meta["datasets"][size]["engines"][engine] = {"version": version, "load_seconds": round(load_s, 2)}
                    for sc in scenarios:
                        sets = params[sc.id]
                        adapter.run(sc.id, sets[0])  # rozgrzewka
                        times = []
                        for trial in range(1, TRIALS + 1):
                            start = time.perf_counter_ns()
                            result = adapter.run(sc.id, sets[trial])
                            elapsed_ms = (time.perf_counter_ns() - start) / 1e6
                            times.append(elapsed_ms)
                            writer.writerow({
                                "run_id": run_id, "engine": engine, "size": size, "scenario": sc.id,
                                "crud": sc.crud, "trial": trial, "time_ms": round(elapsed_ms, 3),
                                "rows_affected": rows_affected(sc.id, result), "result_hash": result_hash(result),
                                "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            })
                        fh.flush()
                        log(f"[{size}] {engine} {sc.id}: " + ", ".join(f"{t:.1f}" for t in times)
                            + f" ms (średnio {sum(times) / len(times):.1f} ms)")
                        if sc.mutating:
                            adapter.restore()
                finally:
                    adapter.close()
    meta["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (raw_dir / f"{run_id}.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"Wyniki: {csv_path}")
    return csv_path
