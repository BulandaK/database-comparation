"""Deterministyczne, powiązane dane tymczasowe do scenariuszy poziomu 4.0.

Identyfikatory są odległe od danych bazowych. Dzięki temu scenariusze nie
uszkadzają podstawowego zbioru. Przygotowanie jest poza pomiarem czasu.
"""
from __future__ import annotations

from .data import DT, params, offer_row, owned_user, tpl_set, RESERVED_OWNED

TEMP_COLLECTION = 12_000_000_000
TEMP_HISTORY = 13_000_000_000
TEMP_OWNED = 14_000_000_000


def new_collection_rows(n: int, count: int):
    p = params(n)
    return [dict(collection_id=TEMP_COLLECTION+i, user_id=(i-1) % p['users']+1,
                 collection_name=f'Test kolekcja {i}', created_at=DT)
            for i in range(1,count+1)]


def new_history_rows(n: int, count: int):
    return [dict(history_id=TEMP_HISTORY+i, offer_id=i,
                 old_price_grosze=offer_row(i,n)['price_grosze']+500,
                 new_price_grosze=offer_row(i,n)['price_grosze'],changed_at=DT)
            for i in range(1,count+1)]


def new_owned_rows(n: int, count: int):
    p=params(n)
    return [dict(owned_id=TEMP_OWNED+i,template_id=(i-1)%p['templates']+1,
                 owner_id=(i-1)%p['users']+1,card_condition='Mint',acquired_at=DT)
            for i in range(1,count+1)]


def expected_owner(n: int, owner_id: int, limit: int):
    result=[]
    for i in range(1,n+RESERVED_OWNED+1):
        if owned_user(i,n)==owner_id:
            result.append(i)
            if len(result)==limit:break
    return result


def expected_set(n: int, set_id: int, limit: int):
    return [i for i in range(1,params(n)['templates']+1)
            if tpl_set(i)==set_id][:limit]


def expected_cheapest(n: int, low: int, high: int, limit: int):
    """Niezależna kontrola poprawności poza przedziałem pomiarowym."""
    from .data import params
    matching=[]
    for i in range(1,params(n)['offers']+1):
        r=offer_row(i,n)
        if r['status']=='active' and low<=r['price_grosze']<=high:
            matching.append((r['price_grosze'],i))
    matching.sort()
    return [i for _,i in matching[:limit]]
