# 24 scenariusze CRUD — wszystkie cztery silniki

Każdy scenariusz jest wykonywany **3 razy**, na **3 rozmiarach** danych, osobno **baseline** i **optimized**. Przygotowanie/weryfikacja/odtworzenie rekordu odbywają się poza mierzeniem. Weryfikacja testów zbiorczych skupia się na sprawdzeniu wybranych rekordów; pełne audytowanie wszystkich wpisów to możliwy kolejny etap.

| Kod | Rodzaj | Operacja | Liczba | Przykład |
|---|---|---|---:|---|
| C1 | CREATE | Dodanie oferty sprzedaży | 1 | Wystawienie pojedynczego egzemplarza |
| C2 | CREATE | Dodanie ofert sprzedaży | 100 | Partie ofert |
| C3 | CREATE | Dodanie ulubionych | 1000 | Powiązanie użytkownik–wzór |
| C4 | CREATE | Utworzenie kolekcji | 10 | Nowe kolekcje użytkowników |
| C5 | CREATE | Dodanie historii zmian ceny | 100 | Zapisy dawnych cen |
| C6 | CREATE | Dodanie egzemplarzy kart | 500 | Egzemplarze odwołujące się do wzoru i właściciela |
| R1 | READ | Odczyt oferty po ID | 1 | `offer_id=1` |
| R2 | READ | Lista ofert sprzedawcy | max 20 | `seller_id=1`, sortowanie po ID |
| R3 | READ | Liczba aktywnych ofert Pokémon za 50–200 zł | wynik agregacji | Warunki status + kategoria + przedział ceny |
| R4 | READ | Najtańsze aktywne oferty za 50–200 zł | max 20 | Sortowanie cena, potem ID |
| R5 | READ | Egzemplarze jednego właściciela | max 20 | `owner_id=1` |
| R6 | READ | Wzory kart z jednej serii | max 20 | `set_id` wzoru nr 1 |
| U1 | UPDATE | Nowa cena jednej oferty | 1 | 777,77 zł |
| U2 | UPDATE | Nowe ceny ofert | 100 | 888,88 zł |
| U3 | UPDATE | Status ofert na `cancelled` | 1000 | Przed pomiarem ustawienie `active` |
| U4 | UPDATE | Stan egzemplarzy | 100 | `Damaged` |
| U5 | UPDATE | Nazwy kolekcji | 10 | `Po zmianie` |
| U6 | UPDATE | Cena i status ofert | 50 | 456,78 zł + `cancelled` |
| D1 | DELETE | Usunięcie oferty testowej | 1 | Usunięcie tymczasowego rekordu |
| D2 | DELETE | Usunięcie ofert testowych | 100 | Usunięcie partii |
| D3 | DELETE | Usunięcie ulubionych | 1000 | Powiązania użytkownik–wzór |
| D4 | DELETE | Usunięcie pustych kolekcji | 10 | Brak zależnych elementów |
| D5 | DELETE | Usunięcie historii cen | 100 | Tymczasowe rekordy historii |
| D6 | DELETE | Usunięcie egzemplarzy testowych | 500 | Brak powiązanych ofert i kolekcji |

## Indeksy w badaniu

- **MySQL:** 3 dodatkowe indeksy: status/cena/ID oferty, sprzedawca/ID oferty, właściciel/ID egzemplarza.
- **MongoDB:** 5 dodatkowych indeksów: sprzedawca, kategoria/status/cena, status/cena, właściciel, seria.
- **PostgreSQL:** 3 dodatkowe indeksy analogiczne do MySQL, oprócz indeksów potrzebnych do PK, UNIQUE i relacji.
- **Redis:** w obu wariantach ma podstawowe SET/ZSET. W wariancie optimized tworzy dodatkowe ZSET dla najtańszych ofert, właścicieli egzemplarzy i serii wzorów. Te struktury są utrzymywane również podczas zmian danych.

## Metodologia

W bazach SQL mierzymy zapytanie z perspektywy klienta łącznie z COMMIT. W MongoDB mierzymy wywołanie PyMongo. W Redis mierzymy komendy i skrypty Lua. Nie są to identyczne wewnętrzne instrukcje. `baseline` to indeksy niezbędne do pracy modelu, a nie całkowity brak indeksów.

Plany natywne: MySQL, PostgreSQL, MongoDB. Redis — ręczne zestawienie komend w postaci JSON, jawnie oznaczone jako manualne; brak natywnego SQL EXPLAIN.
