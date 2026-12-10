"""Dwanaście DODATKOWYCH scenariuszy (C4-C6/R4-R6/U4-U6/D4-D6).

Tylko wywołanie metody backendu jest mierzone, a przygotowanie, kontrola i
przywrócenie danych pozostają poza stoperem. Każdy test jest niezależny.
"""
from __future__ import annotations
from time import perf_counter_ns

from .data import params
from .extra_data import (
    new_collection_rows, new_history_rows, new_owned_rows,
    expected_owner, expected_set, expected_cheapest,
)


def run_extra(backend, scenario, n, trial):
    code=scenario.code
    elapsed=0
    checked=scenario.affected
    note=''

    if code in {'C4','D4','C5','D5','C6','D6'}:
        if code[1]=='4':
            rows=new_collection_rows(n,10)
            insert, delete, fetch=backend.insert_collections,backend.delete_collections,backend.fetch_collection
            ids=[r['collection_id'] for r in rows]
            match='collection_name'
        elif code[1]=='5':
            rows=new_history_rows(n,100)
            insert,delete,fetch=backend.insert_price_history,backend.delete_price_history,backend.fetch_history
            ids=[r['history_id'] for r in rows]
            match='offer_id'
        else:
            rows=new_owned_rows(n,500)
            insert,delete,fetch=backend.insert_owned,backend.delete_owned,backend.fetch_owned
            ids=[r['owned_id'] for r in rows]
            match='template_id'
        delete(ids)
        try:
            if code.startswith('D'):
                insert(rows)
                assert fetch(ids[0]) is not None, f'{code}: brak przygotowanych danych'
                start=perf_counter_ns()
                delete(ids)
                elapsed=perf_counter_ns()-start
                assert fetch(ids[0]) is None and fetch(ids[-1]) is None, f'{code}: rekord pozostał'
            else:
                start=perf_counter_ns()
                insert(rows)
                elapsed=perf_counter_ns()-start
                for j in (0,-1):
                    result=fetch(ids[j])
                    assert result is not None and result[match]==rows[j][match], f'{code}: błędny zapis'
        finally:
            delete(ids)
        note='dane tymczasowe, kontrola pierwszego i ostatniego'

    elif code=='R4':
        start=perf_counter_ns()
        found=backend.cheapest_active(5000,20000,20)
        elapsed=perf_counter_ns()-start
        expected=expected_cheapest(n,5000,20000,20)
        assert found==expected,f'R4: {found} zamiast {expected}'
        checked=len(found)
        note='sortowanie cena, ID; maks. 20'

    elif code=='R5':
        start=perf_counter_ns()
        found=backend.list_owner(1,20)
        elapsed=perf_counter_ns()-start
        expected=expected_owner(n,1,20)
        assert found==expected,f'R5: {found} zamiast {expected}'
        checked=len(found)

    elif code=='R6':
        from .data import tpl_set
        set_id=tpl_set(1)
        start=perf_counter_ns()
        found=backend.list_set_templates(set_id,20)
        elapsed=perf_counter_ns()-start
        expected=expected_set(n,set_id,20)
        assert found==expected,f'R6: {found} zamiast {expected}'
        checked=len(found)

    elif code=='U4':
        ids=list(range(1,101))
        backend.restore_owned_conditions(ids)
        try:
            start=perf_counter_ns()
            backend.update_owned_conditions(ids,'Damaged')
            elapsed=perf_counter_ns()-start
            assert backend.fetch_owned(ids[0])['card_condition']=='Damaged'
            assert backend.fetch_owned(ids[-1])['card_condition']=='Damaged'
        finally:
            backend.restore_owned_conditions(ids)

    elif code=='U5':
        ids=list(range(1,11))
        backend.restore_collection_names(ids)
        try:
            start=perf_counter_ns()
            backend.rename_collections(ids,'Po zmianie')
            elapsed=perf_counter_ns()-start
            assert backend.fetch_collection(ids[0])['collection_name']=='Po zmianie'
            assert backend.fetch_collection(ids[-1])['collection_name']=='Po zmianie'
        finally:
            backend.restore_collection_names(ids)

    elif code=='U6':
        ids=list(range(1,51))
        # Każda z 50 ofert ZMIENI status; przygotowanie poza pomiarem.
        backend.update_status(ids,'active')
        try:
            start=perf_counter_ns()
            backend.update_offer_both(ids,45678,'cancelled')
            elapsed=perf_counter_ns()-start
            for i in (ids[0],ids[-1]):
                d=backend.fetch_offer(i)
                assert d['price_grosze']==45678 and d['status']=='cancelled', 'U6: błędna aktualizacja'
        finally:
            backend.restore_base_offers(ids,n)

    else:
        raise ValueError(f'Nieznany test 4.0: {code}')

    return {
        'silnik':backend.engine,'rozmiar_owned_cards':n,'scenariusz':code,
        'crud':scenario.operation,'opis':scenario.description,
        'proba':trial,'czas_ms':round(elapsed/1_000_000,6),
        'liczba_rekordow':checked,'weryfikacja':'OK','uwagi':note,
    }
