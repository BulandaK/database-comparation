"""Uruchamianie: python -m app.cli smoke/run/charts ..."""
from __future__ import annotations

import argparse
import csv
import json
import platform
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from .backends import BACKENDS, ROOT
from .benchmark import SCENARIOS, run_scenario
from .data import params, catalog_sha256, catalog_path

load_dotenv(ROOT / ".env")


def engines_arg(text):
    engines = [x.strip().lower() for x in text.split(",") if x.strip()]
    if not engines or len(engines) != len(set(engines)) or any(x not in BACKENDS for x in engines):
        raise argparse.ArgumentTypeError("Silniki: mysql,mongodb (oddzielone przecinkami).")
    return engines


def sizes_arg(text):
    try:
        sizes = [int(x) for x in text.split(",")]
        for n in sizes:
            params(n)
        if len(set(sizes)) != len(sizes):
            raise ValueError("powtarzające się rozmiary")
        return sizes
    except (ValueError, TypeError) as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def run(args):
    from .reports import make_reports

    output = Path(args.output) if args.output else ROOT / "wyniki" / datetime.now().strftime("pomiar_%Y%m%d_%H%M%S")
    output.mkdir(parents=True, exist_ok=True)
    csv_path = output / "pomiary.csv"
    columns = ["silnik", "rozmiar_owned_cards", "scenariusz", "crud", "opis", "proba", "czas_ms", "liczba_rekordow", "weryfikacja", "uwagi"]
    meta = {
        "engines": args.engines, "sizes": args.sizes, "repeats": args.repeats,
        "batch_size": args.batch_size, "katalog": str(catalog_path()), "katalog_sha256": catalog_sha256(), "platform": platform.platform(),
        "python": sys.version.split()[0], "utc_generated": datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "note": "Czas operacji z perspektywy klienta, razem z komunikacją i potwierdzeniem zapisu.",
    }
    (output / "metadane.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columns, delimiter=";")
        writer.writeheader()
        for n in args.sizes:
            print(f"\n=== Rozmiar: {n:,} egzemplarzy, oferty: {n // 5:,} ===", flush=True)
            for name in args.engines:
                print(f"\n[{name}] Łączenie...", flush=True)
                backend = BACKENDS[name]()
                try:
                    print(f"[{name}] Reset struktur wyłącznie w dedykowanej bazie `cards_bench`...", flush=True)
                    backend.reset()
                    print(f"[{name}] Ładowanie danych...", flush=True)
                    started = time.monotonic()
                    backend.load(n, args.batch_size)
                    print(f"[{name}] Załadowano w {time.monotonic() - started:.1f} s (poza pomiarami).", flush=True)
                    # Rozgrzewka odczytów i podstawowe sprawdzenie dostępności
                    if backend.fetch_offer(1) is None:
                        raise AssertionError("Wczytano bazę bez oferty 1")
                    backend.list_seller(1, 20)
                    backend.count_filtered(1, 5000, 20000)
                    for scenario in SCENARIOS:
                        for trial in range(1, args.repeats + 1):
                            row = run_scenario(backend, scenario, n, trial)
                            writer.writerow(row)
                            f.flush()  # wyniki zapisywane po każdej próbie, również gdy kolejna się nie powiedzie
                            print(f"  {scenario.code} próba {trial}/{args.repeats}: {row['czas_ms']:.3f} ms  [OK]", flush=True)
                finally:
                    backend.close()
    summary_path = make_reports(csv_path)
    print(f"\nKONIEC: {csv_path}\nPodsumowanie: {summary_path}\nWykresy w: {output}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Porównanie CRUD: MySQL i MongoDB")
    sub = parser.add_subparsers(dest="action", required=True)
    p_smoke = sub.add_parser("smoke", help="Test lokalny: MySQL i MongoDB, 5000 egzemplarzy, 1 próba")
    p_smoke.add_argument("--size", type=int, default=5000)
    p_smoke.add_argument("--engines", type=engines_arg, default=["mysql", "mongodb"])
    p_smoke.add_argument("--batch-size", type=int, default=1000)
    p_smoke.add_argument("--output", type=str)

    p_run = sub.add_parser("run", help="Właściwy benchmark: MySQL i MongoDB, trzy rozmiary, trzy próby")
    p_run.add_argument("--sizes", type=sizes_arg, default=[10000, 100000, 1000000])
    p_run.add_argument("--engines", type=engines_arg, default=list(BACKENDS))
    p_run.add_argument("--repeats", type=int, default=3)
    p_run.add_argument("--batch-size", type=int, default=1000)
    p_run.add_argument("--output", type=str)

    p_charts = sub.add_parser("charts", help="Ponowne tworzenie wykresów z istniejącego CSV")
    p_charts.add_argument("--csv", type=Path, required=True)

    args = parser.parse_args()
    if args.action == "charts":
        from .reports import make_reports
        print("Zapisano:", make_reports(args.csv))
        return
    if args.action == "smoke":
        params(args.size)
        args.sizes, args.repeats = [args.size], 1
    if args.repeats < 1 or args.batch_size < 1:
        parser.error("--repeats i --batch-size muszą być dodatnie")
    run(args)


if __name__ == "__main__":
    main()
