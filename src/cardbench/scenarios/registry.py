"""Rejestr 12 scenariuszy testowych (poziom 3.0: po 3 na każdą operację CRUD).

Semantyka każdego scenariusza jest wspólna dla wszystkich silników (kontrakt w docs/contract.md).
Parametry wejściowe tworzy generator (data/<size>/scenario_params.json): 4 zestawy na scenariusz –
zestaw 0 to rozgrzewka, 1–3 to mierzone próby. Zestawy jednego scenariusza dotyczą rozłącznych rekordów.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

OPS = 100          # liczba pojedynczych operacji w scenariuszach "po jednej"
OFFER_BATCH = 1000  # C2: partia nowych ofert
PRICE_BATCH = 250   # U3: partia zmian cen
DELETE_BATCH = 50   # D1: partia usuwanych ofert (40 anulowanych + 10 aktywnych, które trzeba pominąć)
SEARCHES = 20       # R2: liczba wyszukiwań
SEARCH_LIMIT = 50
TRIALS = 3          # liczba mierzonych prób (wymóg regulaminu)


@dataclass(frozen=True)
class Scenario:
    id: str
    crud: str
    title: str
    description: str

    @property
    def mutating(self) -> bool:
        return self.crud != "READ"


SCENARIOS: list[Scenario] = [
    Scenario("C1", "CREATE", "Dodanie użytkowników",
             f"{OPS} użytkowników dodawanych pojedynczo, z kontrolą unikalności nazwy i e-maila."),
    Scenario("C2", "CREATE", "Partia ofert sprzedaży z walidacją",
             f"{OFFER_BATCH} ofert w jednej operacji atomowej; odrzucane są oferty, w których sprzedający "
             "nie jest właścicielem egzemplarza albo egzemplarz ma już aktywną ofertę."),
    Scenario("C3", "CREATE", "Dodanie do ulubionych",
             f"{OPS} par (użytkownik, wzór) dodawanych pojedynczo."),
    Scenario("R1", "READ", "Wzór karty po ID",
             f"{OPS} odczytów wzoru z cechami, serią i kategorią."),
    Scenario("R2", "READ", "Wyszukiwanie aktywnych ofert",
             f"{SEARCHES} wyszukiwań aktywnych ofert wg kategorii, rzadkości i przedziału cen, "
             f"sortowanie po cenie, limit {SEARCH_LIMIT}."),
    Scenario("R3", "READ", "Ulubione wzory użytkownika",
             f"Ulubione wzory (ID i nazwa karty) dla {OPS} użytkowników."),
    Scenario("U1", "UPDATE", "Zmiana ceny oferty z historią",
             f"{OPS} zmian ceny aktywnej oferty, każda atomowo z wpisem w historii cen."),
    Scenario("U2", "UPDATE", "Zmiana stanu egzemplarza",
             f"{OPS} zmian pola card_condition pojedynczych egzemplarzy."),
    Scenario("U3", "UPDATE", "Partia obniżek cen z historią",
             f"Obniżka ceny o 10% dla {PRICE_BATCH} aktywnych ofert w jednej operacji atomowej, z historią cen."),
    Scenario("D1", "DELETE", "Usunięcie anulowanych ofert z historią",
             f"Partia {DELETE_BATCH} ofert w jednej operacji; usuwane są tylko anulowane (razem z historią cen)."),
    Scenario("D2", "DELETE", "Usunięcie z ulubionych",
             f"{OPS} par (użytkownik, wzór) usuwanych pojedynczo."),
    Scenario("D3", "DELETE", "Usunięcie egzemplarza z kolekcji",
             f"{OPS} egzemplarzy usuwanych pojedynczo z kolekcji."),
]

BY_ID = {s.id: s for s in SCENARIOS}


def result_hash(result: object) -> str:
    """Skrót znormalizowanego wyniku – porównywany między silnikami (zgodność wyniku)."""
    payload = json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]
