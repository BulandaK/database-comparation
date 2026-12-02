# Co obejmuje wersja 3.0?

**Ta paczka realizuje tylko część użytkowniczki: MySQL + MongoDB.** Pełne porównanie czterech silników wymaga też PostgreSQL i Redis, które przygotowuje druga osoba.

## Scenariusze pomiarowe (12)

| Kod | Typ | Działanie |
|---|---|---|
| C1 | CREATE | Dodanie 1 oferty |
| C2 | CREATE | Dodanie 100 ofert |
| C3 | CREATE | Dodanie 1000 wpisów do ulubionych |
| R1 | READ | Odczyt oferty po ID |
| R2 | READ | Pobranie do 20 ofert wybranego sprzedawcy |
| R3 | READ | Policzenie aktywnych ofert Pokémon w przedziale cen 50–200 zł |
| U1 | UPDATE | Zmiana ceny 1 oferty |
| U2 | UPDATE | Zmiana cen 100 ofert |
| U3 | UPDATE | Zmiana statusu 1000 ofert |
| D1 | DELETE | Usunięcie 1 oferty |
| D2 | DELETE | Usunięcie 100 ofert |
| D3 | DELETE | Usunięcie 1000 wpisów z ulubionych |

**216 pomiarów dla dwóch baz:** 12 scenariuszy × 3 próby × 3 rozmiary × 2 silniki. Wspólnie z kolegą: 432 pomiary dla czterech silników, przy założeniu tego samego protokołu.

## Dane

Trzy wielkości to **10 000 / 100 000 / 1 000 000 bazowych egzemplarzy** `owned_cards` plus 1000 rezerwowych do testów. Wzory kart są pobrane lub ręcznie ujęte w katalogu, natomiast użytkownicy, posiadanie, ceny, oferty, ulubione i transakcje są syntetyczne. K-pop photocard są oznaczone jako warianty symulowane.

## Mierzenie

`perf_counter_ns()` mierzy operację wykonaną przez sterownik bazy (w tym komunikację i potwierdzenie zapisu). Generowanie i ładowanie danych, kontrola poprawności oraz przywrócenie danych między próbami są poza pomiarem. Program zapisuje każdą próbę osobno i tworzy CSV oraz wykresy; nie zawiera jeszcze uzyskanych na Twoim komputerze wyników naukowych.

## Co trzeba jeszcze zrobić do zaliczenia na 3.0?

- Uruchomić faktycznie pomiary dla wszystkich trzech rozmiarów i zachować wyniki.
- Włączyć wyniki PostgreSQL oraz Redis kolegi, najlepiej uruchamiane na tym samym komputerze przy tym samym zestawie danych.
- Opisać cechy czterech baz (model, zastosowania, plusy/minusy), architekturę i procedurę testową.
- Przeanalizować średnie i wykresy; złożyć sprawozdanie i prezentację.

## Na 4.0 i 5.0

Można rozbudować tę samą bazę kodu o 24 scenariusze (6/CRUD), testy indeksów, `EXPLAIN`, warianty JSON, dodatkową automatyzację i hipotezę. Nie należy udawać, że te rozszerzenia są już wykonane.
