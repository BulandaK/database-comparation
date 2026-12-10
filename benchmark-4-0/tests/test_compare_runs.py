import json
import pandas as pd
import pytest
from app.compare_results import compare_runs


def _sample(folder, engine, catalog_hash):
    folder.mkdir()
    rows = []
    for index in ('baseline', 'optimized'):
        for trial in (1, 2, 3):
            rows.append({'silnik':engine, 'rozmiar_owned_cards':5000, 'indeksy':index,
                         'scenariusz':'R1', 'crud':'READ', 'opis':'Odczyt', 'proba':trial,
                         'czas_ms':trial/10, 'liczba_rekordow':1,
                         'weryfikacja':'OK','uwagi':''})
    pd.DataFrame(rows).to_csv(folder/'pomiary.csv',sep=';',index=False)
    (folder/'metadane.json').write_text(json.dumps({
        'katalog_sha256':catalog_hash,'poziom':4,'repeats':3,
    }))


def test_merge_csv_four_engines(tmp_path):
    folders=[]
    for x in ('mysql','mongodb','postgresql','redis'):
        f=tmp_path/x
        _sample(f,x,'a'*64)
        folders.append(f)
    result=compare_runs(folders,tmp_path/'wynik')
    df=pd.read_csv(result/'pomiary.csv',sep=';')
    assert len(df)==24
    assert (result/'podsumowanie.csv').exists()
    assert (result/'porownanie_indeksow.csv').exists()


def test_reject_different_catalog_versions(tmp_path):
    one=tmp_path/'one';two=tmp_path/'two'
    _sample(one,'mysql','a'*64)
    _sample(two,'mongodb','b'*64)
    with pytest.raises(ValueError,match='katalog_sha256'):
        compare_runs([one,two],tmp_path/'bad')
