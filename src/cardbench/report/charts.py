"""Opracowanie wyników: średnia z 3 prób, odchylenie, zgodność wyników między silnikami, wykresy.

Wejście: jeden lub więcej plików CSV z results/raw/ (także pliki z adapterów MySQL/MongoDB,
jeśli mają te same kolumny). Wyjście w results/report/<nazwa>/:
- summary.csv, summary.md – tabele do sprawozdania,
- crud_<operacja>.png – słupki: scenariusze × silniki, osobno dla każdego rozmiaru,
- scaling.png – czas w funkcji rozmiaru zbioru dla każdego scenariusza,
- relative.png – czas względem PostgreSQL (ile razy szybciej / wolniej).
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import textwrap  # noqa: E402

from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter  # noqa: E402

from cardbench.generator.generate import SIZES  # noqa: E402
from cardbench.scenarios.registry import BY_ID, SCENARIOS  # noqa: E402

# kolor przypisany do silnika (nie do kolejności) – stały we wszystkich wykresach
ENGINE_STYLE = {
    "postgresql": ("PostgreSQL", "#2a78d6"),
    "redis": ("Redis", "#eb6834"),
    "mysql": ("MySQL", "#1baf7a"),
    "mongodb": ("MongoDB", "#eda100"),
}
SIZE_ORDER = ["small", "medium", "large"]
CRUD_ORDER = ["CREATE", "READ", "UPDATE", "DELETE"]
SURFACE = "#fcfcfb"
INK = "#2b2b29"
INK_MUTED = "#6b6a63"
GRID = "#e4e3de"


def _size_label(size: str) -> str:
    n = SIZES.get(size, {}).get("owned_cards")
    return f"{size}\n({n:,} egz.)".replace(",", " ") if n else size


def _style() -> None:
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": GRID, "axes.labelcolor": INK_MUTED, "axes.titlecolor": INK,
        "xtick.color": INK_MUTED, "ytick.color": INK_MUTED, "text.color": INK,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
        "axes.spines.top": False, "axes.spines.right": False, "font.size": 10,
        "axes.titlesize": 11, "axes.titleweight": "bold", "legend.frameon": False,
    })


def _ms(value: float, _pos=None) -> str:
    if value >= 1000:
        return f"{value / 1000:g} s"
    return f"{value:g} ms"


def _log_axis(axis) -> None:
    """Skala logarytmiczna z czytelnymi etykietami 1-2-5 (bez notacji 6×10¹)."""
    axis.set_major_locator(LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
    axis.set_major_formatter(FuncFormatter(_ms))
    axis.set_minor_formatter(NullFormatter())


def _engines(df: pd.DataFrame) -> list[str]:
    known = [e for e in ENGINE_STYLE if e in set(df["engine"])]
    return known + sorted(set(df["engine"]) - set(known))


def _label(engine: str) -> str:
    return ENGINE_STYLE.get(engine, (engine, None))[0]


def _color(engine: str, i: int) -> str:
    return ENGINE_STYLE.get(engine, (engine, ["#e87ba4", "#008300"][i % 2]))[1]


def load_results(csv_paths: list[Path]) -> pd.DataFrame:
    frames = [pd.read_csv(p) for p in csv_paths]
    df = pd.concat(frames, ignore_index=True)
    required = {"engine", "size", "scenario", "crud", "trial", "time_ms", "result_hash"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Brak kolumn w CSV: {sorted(missing)}")
    return df


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(["size", "engine", "crud", "scenario"])
    summary = g["time_ms"].agg(mean_ms="mean", std_ms="std", min_ms="min", max_ms="max", trials="count").reset_index()
    summary["rows_affected"] = g["rows_affected"].mean().values if "rows_affected" in df else None
    summary["title"] = summary["scenario"].map(lambda s: BY_ID[s].title if s in BY_ID else s)
    summary["size"] = pd.Categorical(summary["size"], [s for s in SIZE_ORDER if s in set(summary["size"])] +
                                      sorted(set(summary["size"]) - set(SIZE_ORDER)), ordered=True)
    return summary.sort_values(["size", "scenario", "engine"]).reset_index(drop=True)


def consistency(df: pd.DataFrame) -> pd.DataFrame:
    """Czy wszystkie silniki zwróciły ten sam wynik dla tych samych parametrów (rozmiar, scenariusz, próba)."""
    g = df.groupby(["size", "scenario", "trial"])
    out = g.agg(engines=("engine", "nunique"), distinct_results=("result_hash", "nunique")).reset_index()
    out["consistent"] = out["distinct_results"] == 1
    return out


def _markdown(summary: pd.DataFrame, cons: pd.DataFrame, engines: list[str]) -> str:
    lines = ["# Wyniki pomiarów", "",
             "Średni czas z 3 prób (± odchylenie standardowe), w milisekundach. "
             "Czas obejmuje cały scenariusz (np. 100 pojedynczych operacji albo jedną partię).", ""]
    for size in summary["size"].cat.categories:
        part = summary[summary["size"] == size]
        if part.empty:
            continue
        lines += [f"## Zbiór {size} ({SIZES.get(size, {}).get('owned_cards', '?'):,} egzemplarzy)".replace(",", " "), ""]
        header = "| Scenariusz | CRUD | " + " | ".join(_label(e) for e in engines) + " |"
        lines += [header, "|" + "---|" * (2 + len(engines))]
        for sc in SCENARIOS:
            row = part[part["scenario"] == sc.id]
            if row.empty:
                continue
            cells = []
            for e in engines:
                r = row[row["engine"] == e]
                cells.append("–" if r.empty else f"{r['mean_ms'].iloc[0]:.2f} ± {r['std_ms'].iloc[0]:.2f}")
            lines.append(f"| {sc.id} – {sc.title} | {sc.crud} | " + " | ".join(cells) + " |")
        lines.append("")
    total = len(cons)
    ok = int(cons["consistent"].sum())
    lines += ["## Zgodność wyników", "",
              f"Ten sam wynik we wszystkich silnikach: {ok} z {total} pomiarów (rozmiar × scenariusz × próba).", ""]
    bad = cons[~cons["consistent"]]
    if not bad.empty:
        lines += ["Niezgodne:", "", bad.to_markdown(index=False), ""]
    return "\n".join(lines)


def _crud_chart(summary: pd.DataFrame, crud: str, engines: list[str], path: Path) -> None:
    sizes = [s for s in summary["size"].cat.categories if not summary[summary["size"] == s].empty]
    scenario_ids = [s.id for s in SCENARIOS if s.crud == crud and s.id in set(summary["scenario"])]
    if not scenario_ids:
        return
    fig, axes = plt.subplots(1, len(sizes), figsize=(4.2 * len(sizes), 4.2), sharey=True, squeeze=False)
    width = 0.8 / len(engines)
    for ax, size in zip(axes[0], sizes):
        part = summary[(summary["size"] == size) & (summary["crud"] == crud)]
        for i, e in enumerate(engines):
            vals, errs = [], []
            for sid in scenario_ids:
                r = part[(part["scenario"] == sid) & (part["engine"] == e)]
                vals.append(r["mean_ms"].iloc[0] if not r.empty else float("nan"))
                errs.append(r["std_ms"].iloc[0] if not r.empty else 0)
            xs = [x + (i - (len(engines) - 1) / 2) * width for x in range(len(scenario_ids))]
            bars = ax.bar(xs, vals, width=width * 0.92, color=_color(e, i), label=_label(e),
                          yerr=errs, error_kw={"elinewidth": 1, "ecolor": INK_MUTED, "capsize": 2})
            # skala liniowa (długość słupka = czas), więc krótkie słupki podpisujemy wartością
            ax.bar_label(bars, labels=["" if v != v else (f"{v:.0f}" if v >= 10 else f"{v:.1f}") for v in vals],
                         padding=2, fontsize=7, color=INK_MUTED)
        ax.set_xticks(range(len(scenario_ids)))
        ax.set_xticklabels([f"{sid}\n" + textwrap.fill(BY_ID[sid].title, 16) for sid in scenario_ids], fontsize=8)
        ax.set_title(_size_label(size).replace("\n", " "))
        ax.yaxis.set_major_formatter(FuncFormatter(_ms))
        ax.margins(y=0.12)
        ax.grid(axis="x", visible=False)
    axes[0][0].set_ylabel("średni czas scenariusza")
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=len(engines))
    fig.suptitle(f"{crud}: średni czas z 3 prób", x=0.01, ha="left", fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(path, dpi=160)
    plt.close(fig)


def _scaling_chart(summary: pd.DataFrame, engines: list[str], path: Path) -> None:
    sizes = [s for s in summary["size"].cat.categories if not summary[summary["size"] == s].empty]
    scenario_ids = [s.id for s in SCENARIOS if s.id in set(summary["scenario"])]
    cols = 3
    rows = (len(scenario_ids) + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(4 * cols, 2.9 * rows), squeeze=False)
    for ax, sid in zip(axes.flat, scenario_ids):
        part = summary[summary["scenario"] == sid]
        for i, e in enumerate(engines):
            r = part[part["engine"] == e].set_index("size").reindex(sizes)
            ax.errorbar(range(len(sizes)), r["mean_ms"], yerr=r["std_ms"], color=_color(e, i), label=_label(e),
                        linewidth=2, marker="o", markersize=7, markeredgecolor=SURFACE, markeredgewidth=1.5,
                        elinewidth=1, capsize=2)
        ax.set_title(f"{sid} – {BY_ID[sid].title}", fontsize=9.5)
        ax.set_xticks(range(len(sizes)))
        ax.set_xticklabels([_size_label(s) for s in sizes], fontsize=8)
        ax.set_yscale("log")
        _log_axis(ax.yaxis)
        ax.grid(axis="x", visible=False)
    for ax in list(axes.flat)[len(scenario_ids):]:
        ax.set_visible(False)
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=len(engines))
    fig.suptitle("Czas scenariusza w zależności od rozmiaru zbioru (średnia z 3 prób, skala log.)",
                 x=0.01, ha="left", fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(path, dpi=160)
    plt.close(fig)


def _relative_chart(summary: pd.DataFrame, engines: list[str], path: Path, reference: str = "postgresql") -> None:
    others = [e for e in engines if e != reference]
    if reference not in engines or not others:
        return
    sizes = [s for s in summary["size"].cat.categories if not summary[summary["size"] == s].empty]
    scenario_ids = [s.id for s in SCENARIOS if s.id in set(summary["scenario"])]
    fig, axes = plt.subplots(1, len(sizes), figsize=(4.2 * len(sizes), 5), sharey=True, squeeze=False)
    height = 0.8 / len(others)
    for ax, size in zip(axes[0], sizes):
        part = summary[summary["size"] == size].set_index(["scenario", "engine"])["mean_ms"]
        for i, e in enumerate(others):
            ratios = []
            for sid in scenario_ids:
                try:
                    ratios.append(part[(sid, e)] / part[(sid, reference)])
                except KeyError:
                    ratios.append(float("nan"))
            ys = [y + (i - (len(others) - 1) / 2) * height for y in range(len(scenario_ids))]
            # słupek od linii 1× do wartości ilorazu (w lewo = szybciej, w prawo = wolniej)
            bars = ax.barh(ys, [r - 1 for r in ratios], left=1, height=height * 0.92,
                           color=_color(e, engines.index(e)), label=_label(e))
            ax.bar_label(bars, labels=[f"{r:.2f}×" for r in ratios], padding=3, fontsize=7, color=INK_MUTED)
        ax.axvline(1, color=INK, linewidth=1)
        ax.set_xscale("log")
        ax.set_xlim(0.1, 10)
        ax.set_xticks([0.1, 0.2, 0.5, 1, 2, 5, 10])
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _p: f"{v:g}×"))
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.set_yticks(range(len(scenario_ids)))
        ax.set_yticklabels([f"{sid} {BY_ID[sid].title}" for sid in scenario_ids], fontsize=8)
        ax.invert_yaxis()
        ax.set_title(_size_label(size).replace("\n", " "))
        ax.grid(axis="y", visible=False)
        ax.set_xlabel(f"czas względem {_label(reference)} (<1× = szybciej)")
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=len(others))
    fig.suptitle(f"Czas względem {_label(reference)}", x=0.01, ha="left", fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(path, dpi=160)
    plt.close(fig)


def build_report(csv_paths: list[Path], out_dir: Path) -> Path:
    _style()
    out_dir.mkdir(parents=True, exist_ok=True)
    df = load_results(csv_paths)
    engines = _engines(df)
    summary = summarize(df)
    cons = consistency(df)
    summary.to_csv(out_dir / "summary.csv", index=False)
    cons.to_csv(out_dir / "consistency.csv", index=False)
    (out_dir / "summary.md").write_text(_markdown(summary, cons, engines), encoding="utf-8")
    for crud in CRUD_ORDER:
        _crud_chart(summary, crud, engines, out_dir / f"crud_{crud.lower()}.png")
    _scaling_chart(summary, engines, out_dir / "scaling.png")
    _relative_chart(summary, engines, out_dir / "relative.png")
    return out_dir
