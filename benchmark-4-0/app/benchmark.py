"""24 scenariusze: po 6 dla każdej operacji CRUD.

Mierzony czas obejmuje operację klient-serwer (i commit dla SQL), ale NIE
obejmuje przygotowania, kontrolnego odczytu ani przywracania stanu danych.
"""
from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter_ns

from .data import (
    test_offer_rows, test_favorite_rows, offer_row, expected_filtered, expected_seller, TEST_START,
)


@dataclass(frozen=True)
class Scenario:
    code: str
    operation: str
    description: str
    affected: int


SCENARIOS = [
    Scenario("C1", "CREATE", "Dodaj 1 ofertę", 1),
    Scenario("C2", "CREATE", "Dodaj 100 ofert", 100),
    Scenario("C3", "CREATE", "Dodaj 1000 kart do ulubionych", 1000),
    Scenario("R1", "READ", "Odczytaj 1 ofertę po ID", 1),
    Scenario("R2", "READ", "Pobierz 20 ofert sprzedawcy", 20),
    Scenario("R3", "READ", "Policz aktywne oferty Pokemon w cenie 50–200 zł", -1),
    Scenario("U1", "UPDATE", "Zmień cenę 1 oferty", 1),
    Scenario("U2", "UPDATE", "Zmień cenę 100 ofert", 100),
    Scenario("U3", "UPDATE", "Zmień status 1000 ofert", 1000),
    Scenario("D1", "DELETE", "Usuń 1 ofertę", 1),
    Scenario("D2", "DELETE", "Usuń 100 ofert", 100),
    Scenario("D3", "DELETE", "Usuń 1000 kart z ulubionych", 1000),
]
# Oryginalny zakres 3.0 pozostaje bez zmian.
SCENARIOS_3 = list(SCENARIOS)
SCENARIOS.extend([
    Scenario('C4','CREATE','Dodaj 10 kolekcji',10),
    Scenario('C5','CREATE','Dodaj 100 wpisów historii cen',100),
    Scenario('C6','CREATE','Dodaj 500 egzemplarzy kart',500),
    Scenario('R4','READ','Znajdź 20 najtańszych aktywnych ofert za 50-200 zł',20),
    Scenario('R5','READ','Pobierz 20 egzemplarzy użytkownika',20),
    Scenario('R6','READ','Pobierz do 20 wzorów kart z serii',20),
    Scenario('U4','UPDATE','Zmień stan 100 egzemplarzy',100),
    Scenario('U5','UPDATE','Zmień nazwy 10 kolekcji',10),
    Scenario('U6','UPDATE','Zmień cenę i status 50 ofert',50),
    Scenario('D4','DELETE','Usuń 10 kolekcji testowych',10),
    Scenario('D5','DELETE','Usuń 100 wpisów historii cen',100),
    Scenario('D6','DELETE','Usuń 500 egzemplarzy testowych',500),
])
SCENARIOS.sort(key=lambda s: ('CRUD'.index(s.code[0]), int(s.code[1:])))
SCENARIO_MAP = {s.code: s for s in SCENARIOS}


def _check(condition: bool, message: str):
    if not condition:
        raise AssertionError(message)


def run_scenario(backend, scenario: Scenario, n: int, trial: int) -> dict:
    if scenario.code[1] in '456':
        from .benchmark4 import run_extra
        return run_extra(backend, scenario, n, trial)
    code = scenario.code
    amount = scenario.affected
    elapsed = 0
    checked = 0
    details = ""

    if code in {"C3", "D3"}:
        rows = list(test_favorite_rows(n, amount))
        ids = [r["favorite_id"] for r in rows]
        backend.delete_favorites(ids)
        try:
            if code == "D3":
                backend.insert_favorites(rows)
                _check(backend.fetch_favorite(ids[0]) is not None, "Brak ulubionych przed D3")
                start = perf_counter_ns()
                backend.delete_favorites(ids)
                elapsed = perf_counter_ns() - start
                _check(backend.fetch_favorite(ids[0]) is None, "D3: rekord pozostał")
                _check(backend.fetch_favorite(ids[-1]) is None, "D3: ostatni rekord pozostał")
            else:
                start = perf_counter_ns()
                backend.insert_favorites(rows)
                elapsed = perf_counter_ns() - start
                for idx in {0, amount - 1}:
                    item = backend.fetch_favorite(ids[idx])
                    _check(item is not None and item["template_id"] == rows[idx]["template_id"],
                           "C3: niezgodne ulubione")
            checked = amount
            details = "polubienia użytkownik–wzór karty"
        finally:
            backend.delete_favorites(ids)

    elif code.startswith("C") or code.startswith("D"):

        ids = [TEST_START + k for k in range(1, amount + 1)]
        rows = list(test_offer_rows(n, amount))
        backend.delete_offers(ids)
        try:
            if code.startswith("D"):
                backend.insert_offers(rows)  # przygotowanie poza pomiarem
                _check(backend.fetch_offer(ids[0]) is not None, "Brak oferty przed DELETE")
                start = perf_counter_ns()
                backend.delete_offers(ids)
                elapsed = perf_counter_ns() - start
                _check(backend.fetch_offer(ids[0]) is None, "DELETE nie usunął pierwszej oferty")
                _check(backend.fetch_offer(ids[-1]) is None, "DELETE nie usunął ostatniej oferty")
            else:
                start = perf_counter_ns()
                backend.insert_offers(rows)
                elapsed = perf_counter_ns() - start
                for idx in {0, amount - 1}:
                    r = backend.fetch_offer(ids[idx])
                    _check(r is not None and r["price_grosze"] == rows[idx]["price_grosze"],
                           "CREATE nie zapisał oczekiwanych danych")
            checked = amount
            details = "kontrola pierwszego i ostatniego rekordu"
        finally:
            backend.delete_offers(ids)  # posprzątanie poza pomiarem

    elif code == "R1":
        start = perf_counter_ns()
        found = backend.fetch_offer(1)
        elapsed = perf_counter_ns() - start
        expected = offer_row(1, n)
        _check(found is not None and found["price_grosze"] == expected["price_grosze"]
               and found["status"] == expected["status"], "R1: niezgodne dane oferty")
        checked = 1

    elif code == "R2":
        start = perf_counter_ns()
        found = backend.list_seller(1, 20)
        elapsed = perf_counter_ns() - start
        expected = expected_seller(n, 1, 20)
        _check(found == expected, f"R2: inne identyfikatory ofert: {found} zamiast {expected}")
        checked = len(found)

    elif code == "R3":
        start = perf_counter_ns()
        count = backend.count_filtered(category_id=1, low=5000, high=20000)
        elapsed = perf_counter_ns() - start
        expected = expected_filtered(n, 1, 5000, 20000)
        _check(count == expected, f"R3: oczekiwano {expected}, baza zwróciła {count}")
        checked = count
        details = "wynik to liczba ofert"

    elif code.startswith("U"):
        ids = list(range(1, amount + 1))
        backend.restore_base_offers(ids, n)  # odtworzenie warunków
        if code == 'U3':
            # Wszystkie 1000 statusów będą zmienione, a nie tylko część.
            backend.update_status(ids, 'active')
        try:
            start = perf_counter_ns()
            if code in {"U1", "U2"}:
                new_price = 77777 if code == "U1" else 88888
                backend.update_price(ids, new_price)
            else:
                backend.update_status(ids, "cancelled")
            elapsed = perf_counter_ns() - start
            for i in {ids[0], ids[-1]}:
                got = backend.fetch_offer(i)
                _check(got is not None, "U: brak modyfikowanej oferty")
                if code == "U3":
                    _check(got["status"] == "cancelled", "UPDATE status: niepoprawny wynik")
                else:
                    _check(got["price_grosze"] == new_price, "UPDATE ceny: niepoprawny wynik")
            checked = amount
        finally:
            backend.restore_base_offers(ids, n)  # poza pomiarem

    else:
        raise ValueError(f"Nieznany scenariusz: {code}")

    return {
        "silnik": backend.engine,
        "rozmiar_owned_cards": n,
        "scenariusz": code,
        "crud": scenario.operation,
        "opis": scenario.description,
        "proba": trial,
        "czas_ms": round(elapsed / 1_000_000, 6),
        "liczba_rekordow": checked,
        "weryfikacja": "OK",
        "uwagi": details,
    }
