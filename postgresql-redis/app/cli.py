"""Uruchamianie: python -m app.cli smoke/run/charts/compare ..."""
from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
SIBLING_CATALOG = ROOT.parent / "mysql-mongodb" / "shared" / "catalog" / "cards_catalog.json"
OWN_CATALOG = ROOT / "shared" / "catalog" / "cards_catalog.json"

load_dotenv(ROOT / ".env")


def _configure_catalog():
    """Ten sam katalog kart co w części MySQL/MongoDB.

    Kolejność: KARTY_CATALOG z .env (ścieżka względna liczona od folderu
    postgresql-redis/), potem własne shared/catalog/, potem katalog z
    ../mysql-mongodb/shared/catalog/.
    """
    value = os.environ.get("KARTY_CATALOG")
    if value:
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = ROOT / path
    elif OWN_CATALOG.exists():
        path = OWN_CATALOG
    else:
        path = SIBLING_CATALOG
    os.environ["KARTY_CATALOG"] = str(path.resolve())


_configure_catalog()

from .backends import BACKENDS  # noqa: E402
from .benchmark import SCENARIOS, run_scenario  # noqa: E402
from .data import params, catalog_sha256, catalog_path  # noqa: E402

COLUMNS = ["silnik", "rozmiar_owned_cards", "scenariusz", "crud", "opis", "proba", "czas_ms", "liczba_rekordow", "weryfikacja", "uwagi"]


def engines_arg(text):
    engines = [x.strip().lower() for x in text.split(",") if x.strip()]
    if not engines or len(engines) != len(set(engines)) or any(x not in BACKENDS for x in engines):
        raise argparse.ArgumentTypeError(f"Silniki: {','.join(BACKENDS)} (oddzielone przecinkami).")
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
    meta = {
        "engines": args.engines, "sizes": args.sizes, "repeats": args.repeats,
        "batch_size": args.batch_size, "katalog": str(catalog_path()), "katalog_sha256": catalog_sha256(), "platform": platform.platform(),
        "python": sys.version.split()[0], "utc_generated": datetime.now(timezone.utc).isoformat(),
        "server_versions": {},
        "note": "Czas operacji z perspektywy klienta, razem z komunikacją i potwierdzeniem zapisu.",
    }

    def write_meta():
        (output / "metadane.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    write_meta()

    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, delimiter=";")
        writer.writeheader()
        for n in args.sizes:
            print(f"\n=== Rozmiar: {n:,} egzemplarzy, oferty: {n // 5:,} ===", flush=True)
            for name in args.engines:
                print(f"\n[{name}] Łączenie...", flush=True)
                backend = BACKENDS[name]()
                try:
                    meta["server_versions"][name] = backend.server_version()
                    write_meta()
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


def compare(args):
    """Połącz pomiary z kilku katalogów wyników (np. MySQL/MongoDB + PostgreSQL/Redis)."""
    import pandas as pd
    from .reports import make_reports

    frames, metas = [], {}
    for folder in args.folders:
        folder = Path(folder)
        csv_file = folder / "pomiary.csv" if folder.is_dir() else folder
        frames.append(pd.read_csv(csv_file, sep=";", encoding="utf-8-sig"))
        meta_file = csv_file.parent / "metadane.json"
        metas[str(csv_file.parent)] = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}

    hashes = {m.get("katalog_sha256") for m in metas.values()}
    if len(hashes) != 1 or None in hashes:
        msg = "Pomiary pochodzą z RÓŻNYCH (lub nieznanych) migawek katalogu kart: " + json.dumps(
            {k: v.get("katalog_sha256") for k, v in metas.items()}, indent=2)
        if not args.force:
            raise SystemExit(msg + "\nDane nie są porównywalne. Użyj --force tylko do podglądu.")
        print("UWAGA:", msg, flush=True)

    merged = pd.concat(frames, ignore_index=True)
    dup = merged.duplicated(["silnik", "rozmiar_owned_cards", "scenariusz", "proba"])
    if dup.any():
        raise SystemExit("Ten sam silnik/rozmiar/scenariusz/próba występuje w kilku plikach - podaj rozłączne pomiary.")

    output = Path(args.output) if args.output else ROOT / "wyniki" / datetime.now().strftime("porownanie_%Y%m%d_%H%M%S")
    output.mkdir(parents=True, exist_ok=True)
    csv_path = output / "pomiary.csv"
    merged[COLUMNS].to_csv(csv_path, sep=";", index=False, encoding="utf-8-sig")
    (output / "metadane.json").write_text(json.dumps(
        {"zrodla": metas, "utc_generated": datetime.now(timezone.utc).isoformat()}, indent=2, ensure_ascii=False),
        encoding="utf-8")
    summary = make_reports(csv_path)
    engines = sorted(merged["silnik"].unique())
    print(f"Połączono {len(merged)} pomiarów ({', '.join(engines)}).\nPodsumowanie: {summary}\nWykresy w: {output}")


def main():
    parser = argparse.ArgumentParser(description="Porównanie CRUD: PostgreSQL i Redis")
    sub = parser.add_subparsers(dest="action", required=True)
    p_smoke = sub.add_parser("smoke", help="Test lokalny: PostgreSQL i Redis, 5000 egzemplarzy, 1 próba")
    p_smoke.add_argument("--size", type=int, default=5000)
    p_smoke.add_argument("--engines", type=engines_arg, default=list(BACKENDS))
    p_smoke.add_argument("--batch-size", type=int, default=1000)
    p_smoke.add_argument("--output", type=str)

    p_run = sub.add_parser("run", help="Właściwy benchmark: PostgreSQL i Redis, trzy rozmiary, trzy próby")
    p_run.add_argument("--sizes", type=sizes_arg, default=[10000, 100000, 1000000])
    p_run.add_argument("--engines", type=engines_arg, default=list(BACKENDS))
    p_run.add_argument("--repeats", type=int, default=3)
    p_run.add_argument("--batch-size", type=int, default=1000)
    p_run.add_argument("--output", type=str)

    p_charts = sub.add_parser("charts", help="Ponowne tworzenie wykresów z istniejącego CSV")
    p_charts.add_argument("--csv", type=Path, required=True)

    p_cmp = sub.add_parser("compare", help="Połącz wyniki kilku pomiarów (np. 4 silniki) we wspólne wykresy")
    p_cmp.add_argument("folders", nargs="+", help="Foldery wyniki/pomiar_* (albo pliki pomiary.csv)")
    p_cmp.add_argument("--output", type=str)
    p_cmp.add_argument("--force", action="store_true", help="Połącz mimo różnych migawek katalogu (tylko podgląd)")

    args = parser.parse_args()
    if args.action == "charts":
        from .reports import make_reports
        print("Zapisano:", make_reports(args.csv))
        return
    if args.action == "compare":
        compare(args)
        return
    if args.action == "smoke":
        params(args.size)
        args.sizes, args.repeats = [args.size], 1
    if args.repeats < 1 or args.batch_size < 1:
        parser.error("--repeats i --batch-size muszą być dodatnie")
    run(args)


if __name__ == "__main__":
    main()
