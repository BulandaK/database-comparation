"""Interfejs wiersza poleceń: cardbench <komenda>."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import typer

from cardbench.adapters.base import ENGINES, get_adapter
from cardbench.config import CATALOG_DIR, DATA_DIR, RESULTS_DIR
from cardbench.generator.generate import SIZES
from cardbench.scenarios.registry import SCENARIOS

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

app = typer.Typer(add_completion=False, no_args_is_help=True,
                  help="Porównanie operacji CRUD w PostgreSQL i Redis na modelu kolekcji kart.")


def _split(value: str, allowed: list[str], what: str) -> list[str]:
    items = allowed if value == "all" else [v.strip() for v in value.split(",") if v.strip()]
    unknown = [v for v in items if v not in allowed]
    if unknown:
        raise typer.BadParameter(f"Nieznane {what}: {unknown}. Dostępne: {allowed}")
    return items


@app.command()
def ping(engines: str = typer.Option("all", help="postgresql,redis albo all")):
    """Sprawdź połączenie z bazami."""
    for engine in _split(engines, ENGINES, "silniki"):
        adapter = get_adapter(engine)
        try:
            if engine == "redis":
                adapter.connect()
            typer.echo(f"{engine}: OK, {adapter.ping()}")
        except Exception as exc:  # noqa: BLE001
            typer.echo(f"{engine}: BRAK POŁĄCZENIA ({exc})")
            raise typer.Exit(1)
        finally:
            adapter.close()


@app.command("fetch-catalogs")
def fetch_catalogs(skip_download: bool = typer.Option(False, help="Tylko normalizacja już pobranych danych")):
    """Pobierz katalogi kart (TCGdex, YGOPRODeck, kdapi) i zapisz catalogs/cards.jsonl."""
    from cardbench.catalogs.fetch import fetch_all
    from cardbench.catalogs.normalize import normalize
    raw = CATALOG_DIR / "raw"
    if not skip_download:
        typer.echo("Pobieranie katalogów (jednorazowo)…")
        fetch_all(raw, log=typer.echo)
    typer.echo("Normalizacja…")
    normalize(raw, CATALOG_DIR, log=typer.echo)
    typer.echo(f"Zapisano {CATALOG_DIR / 'cards.jsonl'} i {CATALOG_DIR / 'SOURCES.md'}")


@app.command()
def generate(sizes: str = typer.Option("all", "--size", help="small,medium,large albo all"),
             seed: int = typer.Option(42, help="Ziarno generatora (to samo => te same dane)")):
    """Wygeneruj zbiory danych i parametry scenariuszy do data/<size>/."""
    from cardbench.generator.generate import generate as run
    for size in _split(sizes, list(SIZES), "rozmiary"):
        typer.echo(f"Generowanie {size}…")
        t0 = time.perf_counter()
        manifest = run(size, DATA_DIR / size, CATALOG_DIR / "cards.jsonl", seed=seed, log=typer.echo)
        typer.echo(f"{size}: gotowe w {time.perf_counter() - t0:.1f} s "
                   f"({sum(manifest['counts'].values()):,} rekordów)".replace(",", " "))


@app.command()
def load(sizes: str = typer.Option("small", "--size", help="Rozmiar zbioru"),
         engines: str = typer.Option("all", help="postgresql,redis albo all")):
    """Załaduj zbiór do baz (bez pomiarów) – np. żeby obejrzeć dane."""
    from cardbench.model import Dataset
    size = _split(sizes, list(SIZES), "rozmiary")[0]
    dataset = Dataset.from_dir(DATA_DIR / size)
    for engine in _split(engines, ENGINES, "silniki"):
        adapter = get_adapter(engine)
        adapter.connect()
        t0 = time.perf_counter()
        counts = adapter.load(dataset)
        adapter.close()
        typer.echo(f"{engine}: załadowano w {time.perf_counter() - t0:.1f} s – {json.dumps(counts)}")


@app.command()
def bench(sizes: str = typer.Option("all", "--size", help="small,medium,large albo all"),
          engines: str = typer.Option("all", help="postgresql,redis albo all"),
          scenarios: str = typer.Option("all", help="np. C1,R2 albo all"),
          report: bool = typer.Option(True, help="Po pomiarach wygeneruj raport")):
    """Uruchom pomiary: rozgrzewka + 3 próby dla każdego scenariusza, wyniki do results/raw/."""
    from cardbench.bench.runner import run_benchmark
    csv_path = run_benchmark(_split(engines, ENGINES, "silniki"), _split(sizes, list(SIZES), "rozmiary"),
                             _split(scenarios, [s.id for s in SCENARIOS], "scenariusze"),
                             DATA_DIR, RESULTS_DIR, log=typer.echo)
    if report:
        _report([csv_path], csv_path.stem)


@app.command("report")
def report_cmd(runs: str = typer.Option("latest", help="ID pomiarów (nazwy plików z results/raw) albo latest"),
               extra: list[Path] = typer.Option([], help="Dodatkowe pliki CSV, np. wyniki MySQL/MongoDB"),
               name: str = typer.Option("", help="Nazwa katalogu raportu")):
    """Opracuj wyniki: tabele (średnia z 3 prób) i wykresy w results/report/<nazwa>/."""
    raw = RESULTS_DIR / "raw"
    if runs == "latest":
        files = sorted(raw.glob("*.csv"))
        if not files:
            raise typer.BadParameter("Brak wyników w results/raw – uruchom `cardbench bench`")
        paths = [files[-1]]
    else:
        paths = [raw / f"{r.strip()}.csv" for r in runs.split(",")]
    _report(paths + list(extra), name or paths[-1].stem)


def _report(paths: list[Path], name: str) -> None:
    from cardbench.report.charts import build_report
    out = build_report(paths, RESULTS_DIR / "report" / name)
    typer.echo(f"Raport: {out}")


@app.command()
def scenarios():
    """Wypisz scenariusze testowe."""
    for s in SCENARIOS:
        typer.echo(f"{s.id}  {s.crud:<6}  {s.title}: {s.description}")


if __name__ == "__main__":
    app()


