"""Tabele wynikowe i 3 wykresy: po jednym na każdy rozmiar danych."""
from __future__ import annotations

from pathlib import Path


def make_reports(csv_path: Path):
    import pandas as pd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    csv_path = Path(csv_path)
    results = pd.read_csv(csv_path, sep=";")
    required = {"silnik", "rozmiar_owned_cards", "scenariusz", "crud", "czas_ms", "proba"}
    if not required.issubset(results.columns):
        raise ValueError(f"Brak kolumn: {sorted(required - set(results.columns))}")

    grouped = results.groupby(
        ["rozmiar_owned_cards", "scenariusz", "crud", "silnik"], as_index=False
    ).agg(
        srednia_ms=("czas_ms", "mean"),
        mediana_ms=("czas_ms", "median"),
        min_ms=("czas_ms", "min"),
        max_ms=("czas_ms", "max"),
        odch_std_ms=("czas_ms", "std"),
        liczba_prob=("czas_ms", "count"),
    )
    grouped.to_csv(csv_path.parent / "podsumowanie.csv", sep=";", index=False, encoding="utf-8-sig")

    for n in sorted(results["rozmiar_owned_cards"].unique()):
        part = grouped[grouped["rozmiar_owned_cards"] == n]
        wide = part.pivot(index="scenariusz", columns="silnik", values="srednia_ms")
        order = [f"{letter}{num}" for letter in "CRUD" for num in range(1, 4)]
        wide = wide.reindex([s for s in order if s in wide.index])
        ax = wide.plot.bar(figsize=(15, 6), width=0.8)
        ax.set_title(f"Średni czas scenariusza – {int(n):,} egzemplarzy")
        ax.set_xlabel("Scenariusz CRUD")
        ax.set_ylabel("Czas [ms] (skala logarytmiczna)")
        ax.set_yscale("log")
        ax.legend(title="Baza danych")
        ax.grid(axis="y", alpha=0.25)
        plt.xticks(rotation=0)
        plt.tight_layout()
        path = csv_path.parent / f"wykres_{n}.png"
        plt.savefig(path, dpi=160)
        plt.close()
    return csv_path.parent / "podsumowanie.csv"
