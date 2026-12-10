"""Połącz niepokrywające się pomiary z różnych komputerów/przebiegów.

Sprawdza zgodność katalogu oraz ustawień zanim zestawi wyniki czterech silników.
Wolno porównywać dwa różne katalogi tylko po jawnym rozstrzygnięciu problemu;
ten program świadomie nie oferuje --force.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path


def compare_runs(folders, output=None):
    import pandas as pd
    from .reports import make_reports
    sources=[]
    metas=[]
    for folder in folders:
        folder=Path(folder)
        csv_path=folder/'pomiary.csv' if folder.is_dir() else folder
        meta_file=csv_path.parent/'metadane.json'
        if not csv_path.is_file() or not meta_file.is_file():
            raise FileNotFoundError(f'Brak pomiary.csv lub metadane.json obok: {csv_path}')
        meta=json.loads(meta_file.read_text(encoding='utf-8'))
        data=pd.read_csv(csv_path,sep=';',encoding='utf-8-sig')
        metas.append(meta)
        sources.append(data)
    checks=('katalog_sha256','poziom','repeats')
    for field in checks:
        if any(m.get(field)!=metas[0].get(field) for m in metas):
            raise ValueError(f'Różne {field}; wyników nie można bezpiecznie połączyć.')
    concat=pd.concat(sources,ignore_index=True)
    keys=['silnik','rozmiar_owned_cards','indeksy','scenariusz','proba']
    if concat.duplicated(keys).any():
        raise ValueError('Powtórzone pomiary dla tych samych silników, rozmiarów i prób.')
    out=Path(output) if output else Path('wyniki')/('porownanie_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
    out.mkdir(parents=True,exist_ok=True)
    concat.to_csv(out/'pomiary.csv',sep=';',index=False,encoding='utf-8-sig')
    (out/'metadane.json').write_text(json.dumps({
        'katalog_sha256':metas[0]['katalog_sha256'],
        'poziom':metas[0].get('poziom'),
        'engines':sorted(concat.silnik.unique().tolist()),
        'sizes':sorted(map(int,concat.rozmiar_owned_cards.unique())),
        'inputs':[str(f) for f in folders],
        'uwagi':'Połączone osobne przebiegi. Porównanie różnych maszyn może być metodologicznie nieuczciwe.'
    },indent=2,ensure_ascii=False),encoding='utf-8')
    make_reports(out/'pomiary.csv')
    return out
