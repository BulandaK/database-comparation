# Karty kolekcjonerskie — benchmark CRUD, część MySQL + MongoDB (3.0)

**Gotowa baza kodu do repozytorium GitHub**, przeznaczona do uruchomienia lokalnie na macOS.

- **[START_MACOS.md](START_MACOS.md)** — dokładne komendy od zera do CSV i wykresów.
- **[GITHUB_DESKTOP_KROK_PO_KROKU.md](GITHUB_DESKTOP_KROK_PO_KROKU.md)** — jak wrzucić projekt i współpracować w dwie osoby.
- **[ZAKRES_3_0.md](ZAKRES_3_0.md)** — jakie są scenariusze i czego jeszcze potrzeba do pełnego 3.0.
- **[README_DLA_KOLEGI.md](README_DLA_KOLEGI.md)** — jak przekazać identyczne dane do PostgreSQL/Redis.

> Nie umieszczaj `.env`, `.venv`, pełnych zewnętrznych katalogów ani dużych wyników w repozytorium. Zamrożony katalog do badań prześlij koledze osobno. Program resetuje własne `cards_bench` podczas testów.

---


**Część 1 (Twoja):** MySQL i MongoDB, 12 scenariuszy CRUD, 3 rozmiary danych, 3 powtórzenia, CSV i wykresy. **Część 2 (kolega):** PostgreSQL i Redis — dostaje identyczne dane wejściowe w CSV/JSONL, sam dodaje adaptery.

## Co jest naprawdę prawdziwe, a co generowane?

| Zbiór | Pochodzenie | Typ |
|---|---|---|
| Pokémon TCG | TCGdex — publiczne REST API | Rzeczywiste wzory kart/serie, dostępne metadane |
| Yu-Gi-Oh! | YGOPRODeck — publiczne REST API | Rzeczywiste karty/drukowane zestawy, cechy ATK/DEF itp. |
| My Little Pony Kayou | MLP Merch — **47 ręcznie spisanych rekordów** z publicznego katalogu (CSV w projekcie) | Rzeczywiste karty, numery, rzadkości |
| K-pop | KDAPI — rzeczywiste grupy (jeśli można pobrać); **warianty kart wygenerowane** | Warianty photocard są **symulowane**, nie rzeczywiste. Można je zastąpić zweryfikowanym CSV. |
| Użytkownicy | Faker (pl_PL) | Syntetyczni |
| Egzemplarze, oferty, ulubione, transakcje, ceny, daty | Własny deterministyczny generator | Syntetyczne — ceny NIE są rynkowe |

**Nie pobieramy grafik ani danych osobowych.** Nazwy/numery kart pochodzą ze źródeł zewnętrznych. Przy publikowaniu danych zweryfikuj warunki źródeł — publiczne API nie zawsze oznacza licencję na redystrybucję całych katalogów. Więcej: `ZRODLA_I_ZALOZENIA.md`.

## MacOS — uruchom krok po kroku

W terminalu VS Code, w katalogu, w którym jest `compose.yaml`:

```bash
# 1. Przygotowanie
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

# 2. POBIERANIE (jeden raz, wymaga internetu)
python -m app.sources fetch
python -m app.sources inspect

# 3. Testy Pythona, bez baz
python -m pytest -q

# 4. Docker Desktop musi być włączony
# UWAGA: Ten projekt używa portów 3310 i 27019
# i kasuje dane WŁASNEJ bazy cards_bench podczas run/smoke.
docker compose up -d mysql mongodb
docker compose ps

# 5. Kontrola 12 scenariuszy (mała próbka)
python -m app.cli smoke

# 6. Pierwsze 3 próby na 10 tys. egzemplarzy
python -m app.cli run --sizes 10000 --repeats 3

# 7. Dopiero gdy mniejsze działają: pełne 3 rozmiary
python -m app.cli run --sizes 10000,100000,1000000 --repeats 3
```

Nie mierz podczas pobierania danych. API używane jest **tylko w kroku 2**; benchmark i kolega korzystają wyłącznie z lokalnej migawki `cards_catalog.json`.

**Jeśli katalog ma mniej niż 400 kart** lub pojawił się błąd HTTP, program nie udaje prawdziwych danych — zgłosi problem. Sprawdź połączenie, ponów `fetch`, a gdy któreś API jest niedostępne, na razie nie używaj wyników jako ostatecznych.

**Uwaga dotycząca `fetch`:** ponowne pobranie może zmienić katalog i identyfikatory `template_id`. Gdy rozpoczniesz pomiary, zamroź plik `shared/catalog/cards_catalog.json`; metadane wyniku zawierają jego SHA256.

## Co dokładnie robi `fetch`?

1. Odczytuje 47 prawdziwych pozycji MLP Kayou z `data/manual/mlp_kayou_verified.csv`; **nie skanuje stron MLP Merch**.
2. Wysyła żądania GET do kilku zestawów TCGdex. Pobiera nazwę, numer, zestaw, a dla części kart szczegóły HP, typu, ataków.
3. Wysyła stronicowane zapytania GET do YGOPRODeck i bierze nazwę karty, jej pierwszy odnotowany zestaw/numer i cechy.
4. Próbuje pobrać dane grup K-pop z KDAPI. Tworzy wyraźnie oznaczone symulowane warianty photocard; możesz dopisać prawdziwe do `data/manual/kpop_verified_cards.csv`.
5. Wspólnie normalizuje źródła, usuwa powtórzenia `(kategoria, zestaw, numer)`, przeplata kategorie i zapisuje lokalne:
   - `shared/catalog/cards_catalog.json` — **główna migawka** dla generatora;
   - `shared/catalog/cards_catalog.csv` — podgląd w Excel/VS Code;
   - `shared/catalog/sources_manifest.json` — źródła, liczności, typy i SHA256.

Nie musisz samodzielnie pobierać dodatkowych ZIP-ów ani kluczy API dla Pokémon i Yu-Gi-Oh. Poza kodem projektu potrzebne są Docker, Python i internet do jednorazowego pobrania.

## Te same dane dla kolegi (PostgreSQL / Redis)

```bash
# Eksport 12 tabel do CSV i JSONL
python -m app.export --size 10000

# Wszystko w jednym ZIP do przekazania koledze
python -m app.team_pack --size 10000
```

Otrzymasz `shared/PRZEKAZ_KOLEGA_10000.zip`. Są tam **identyczne rekordy logiczne** używane przez MySQL i MongoDB, klucze, katalog kart oraz manifest SHA256. CSV: średnik + nagłówek; JSONL: jeden obiekt na wiersz; pliki mają wartości liczbowe bez separatorów tysięcy.

**Nie musisz wysyłać koledze miliona gotowych rekordów**, jeśli oboje macie identyczny `cards_catalog.json`, kod generatora i wersję Fakera. Dla najwyższej pewności wyeksportuj CSV/JSONL u siebie i przekaż mu gotowy zestaw — zwłaszcza dla wyników końcowych. Dokładna instrukcja: `README_DLA_KOLEGI.md`.

## 12 scenariuszy CRUD (bez zmian)

| ID | Operacja | Znaczenie |
|---|---|---|
| C1 | CREATE | Dodanie jednej oferty |
| C2 | CREATE | Dodanie 100 ofert |
| C3 | CREATE | Dodanie 1000 wpisów do ulubionych |
| R1 | READ | Odczyt oferty po ID |
| R2 | READ | Do 20 ofert wybranego sprzedawcy |
| R3 | READ | Zliczenie aktywnych ofert Pokémon za 50–200 zł |
| U1 | UPDATE | Zmiana ceny jednej oferty |
| U2 | UPDATE | Zmiana ceny 100 ofert |
| U3 | UPDATE | Zmiana statusu 1000 ofert |
| D1 | DELETE | Usunięcie jednej oferty |
| D2 | DELETE | Usunięcie 100 ofert |
| D3 | DELETE | Usunięcie 1000 polubień |

**Dokładne pomiary:** 2 bazy × 12 scenariuszy × 3 próby × 3 rozmiary = **216 pomiarów**. Pomiar obejmuje operację klient-serwer i commit SQL; nie obejmuje budowy danych, kontroli wyniku i sprzątania. Wyniki w `wyniki/pomiar_*/pomiary.csv`, `podsumowanie.csv`, PNG i `metadane.json`.

## Lista plików

- `app/sources.py` — pobieranie TCGdex/YGOPRODeck/KDAPI, import CSV MLP/K-pop, zamrożenie katalogu.
- `app/data.py` — wspólny generator 12 tabel, Faker, relacje i deterministyczne ceny/daty.
- `app/export.py` — CSV/JSONL wszystkich 12 tabel dla PostgreSQL/Redis.
- `app/team_pack.py` — ZIP do przekazania koledze.
- `app/backends.py` — adaptery **tylko MySQL i MongoDB**.
- `app/benchmark.py` — 12 scenariuszy i mierzenie czasu.
- `app/cli.py` — kolejność eksperymentu, liczba prób i rozmiar danych.
- `app/reports.py` — CSV, statystyki, wykresy.
- `sql/mysql.sql` — 12 tabel SQL, ograniczenia PK/FK/UNIQUE.
- `data/manual/` — MLP Kayou (47 ręcznych rekordów), szablon autentycznych K-pop photocard.
- `shared/catalog/` — po `fetch`: ten sam katalog kart na obu stanowiskach.
- `tests/` — testy poprawności kodu (bez serwerów).
- `compose.yaml` — tylko MySQL i MongoDB.

## GitHub

Do repozytorium wysyłaj kod, instrukcje, schemat SQL i CSV 47 kart MLP. **Nie wysyłaj `.env`, `.venv/`, wolumenów Docker, wielkich eksportów danych**. Katalog `shared/catalog/` ignorowany domyślnie, aby nie publikować bez sprawdzenia warunków źródeł. Przekaż koledze snapshot ZIP osobno, albo umieść go we wspólnej prywatnej przestrzeni po sprawdzeniu prawa do użycia. Ważne: nie uruchamiaj `fetch` samodzielnie na obu komputerach, gdy zależy Wam na identycznych ID; korzystajcie z **tej samej migawki**.

## Co dalej na 4.0/5.0?

Obecny format nie blokuje dalszej rozbudowy: rozszerzacie `SCENARIOS` do 24, dodajecie pomiary przed/po indeksach i EXPLAIN, testy JSON i automatyczną walidację hipotezy. Najpierw porównajcie **realne pomiary** z 3 prób, nie tylko wyniki testów `pytest`.

### Bezpieczeństwo

`python -m app.cli smoke` i `run` **resetują wyłącznie benchmarkowe `cards_bench`** w MySQL i MongoDB. Nie uruchamiaj ich na bazach z ważnymi danymi. Nie rób `docker compose down -v`, jeśli chcesz zachować zawartość wolumenów.
