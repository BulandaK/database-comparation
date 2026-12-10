"""Automatyczne zestawienia i wykresy dla obu wariantów indeksowania."""
from __future__ import annotations
from pathlib import Path


def make_reports(csv_path:Path):
    import pandas as pd
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    csv_path=Path(csv_path)
    data=pd.read_csv(csv_path,sep=';')
    if 'indeksy' not in data.columns:
        data['indeksy']='baseline'  # obsługa starego CSV poziomu 3.0
    required={'silnik','rozmiar_owned_cards','indeksy','scenariusz','crud','czas_ms','proba'}
    if not required.issubset(data.columns):
        raise ValueError(f'Brak: {sorted(required-set(data.columns))}')
    out=csv_path.parent
    summary=data.groupby(['rozmiar_owned_cards','indeksy','scenariusz','crud','silnik'],as_index=False).agg(
        srednia_ms=('czas_ms','mean'),mediana_ms=('czas_ms','median'),
        min_ms=('czas_ms','min'),max_ms=('czas_ms','max'),
        odch_std_ms=('czas_ms','std'),liczba_prob=('czas_ms','count'))
    summary.to_csv(out/'podsumowanie.csv',sep=';',index=False,encoding='utf-8-sig')
    order=[f'{op}{i}' for op in 'CRUD' for i in range(1,7)]
    for n in sorted(summary.rozmiar_owned_cards.unique()):
        for mode in sorted(summary.indeksy.unique()):
            part=summary[(summary.rozmiar_owned_cards==n)&(summary.indeksy==mode)]
            pivot=part.pivot(index='scenariusz',columns='silnik',values='srednia_ms')
            pivot=pivot.reindex([s for s in order if s in pivot.index])
            if pivot.empty:continue
            ax=pivot.plot.bar(figsize=(max(14,len(pivot)*0.66),6),width=0.8)
            ax.set(title=f'CRUD — {int(n):,} egzemplarzy — {mode}',xlabel='Scenariusz',ylabel='Średni czas [ms], skala log')
            ax.set_yscale('log');ax.grid(axis='y',alpha=0.2)
            plt.xticks(rotation=0);plt.tight_layout()
            plt.savefig(out/f'wykres_{n}_{mode}.png',dpi=150);plt.close()
    modes=set(summary['indeksy'].unique())
    if {'baseline','optimized'}<=modes:
        baseline=summary[summary.indeksy=='baseline']
        optimized=summary[summary.indeksy=='optimized']
        keys=['rozmiar_owned_cards','scenariusz','crud','silnik']
        compare=baseline.merge(optimized,on=keys,suffixes=('_przed','_po'))
        compare['przyspieszenie_x']=(compare['srednia_ms_przed']/compare['srednia_ms_po'].clip(lower=1e-12))
        compare['zmiana_proc']=100*(compare['srednia_ms_po']-compare['srednia_ms_przed'])/compare['srednia_ms_przed'].clip(lower=1e-12)
        compare.to_csv(out/'porownanie_indeksow.csv',sep=';',index=False,encoding='utf-8-sig')
        for n in sorted(compare.rozmiar_owned_cards.unique()):
            for engine in sorted(compare.silnik.unique()):
                part=compare[(compare.rozmiar_owned_cards==n)&(compare.silnik==engine)]
                pivot=part.set_index('scenariusz')[['srednia_ms_przed','srednia_ms_po']]
                pivot=pivot.reindex([s for s in order if s in pivot.index])
                ax=pivot.plot.bar(figsize=(max(14,len(pivot)*0.68),6),width=0.8)
                ax.set(title=f'Wpływ indeksów — {engine} — {int(n):,}',
                       xlabel='Scenariusz',ylabel='Średni czas [ms], skala log')
                ax.set_yscale('log');ax.grid(axis='y',alpha=0.2)
                ax.legend(['Przed','Po'])
                plt.xticks(rotation=0);plt.tight_layout()
                plt.savefig(out/f'indeksy_{n}_{engine}.png',dpi=150);plt.close()
    return out/'podsumowanie.csv'
