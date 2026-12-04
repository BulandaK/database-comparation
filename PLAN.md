# Plan implementacji – poziom 3.0 (Python, PostgreSQL + Redis)

Źródła:
- *Koncepcja projektu – System zarządzania kolekcjami kart kolekcjonerskich*,
- *Regulamin zajęć ZTB 26/27* – wymagania na ocenę 3.0.

Cel tego etapu: spełnić **wszystkie wymagania na 3.0**, a przy tym zbudować kod tak, żeby przejście na 4.0
(indeksy, EXPLAIN, 24 scenariusze, większe zbiory) było rozbudową, a nie przepisywaniem.

---

## 0. Wymagania na 3.0 i sposób ich realizacji

| # | Wymaganie z regulaminu | Realizacja | Gdzie |
|---|---|---|---|
| 1 | Cel i zakres pracy | gotowe w koncepcji, sekcja 1 | sprawozdanie |
| 2 | Opis wybranych SZBD | tekst | sprawozdanie |
| 3 | Zalety i wady, udogodnienia i ograniczenia | tekst | sprawozdanie |
| 4 | Awaryjność, bezpieczeństwo, migracje, integracje, skalowalność | tekst (część teoretyczna) | sprawozdanie |
| 5 | Obszary zastosowań biznesowych | tekst | sprawozdanie |
| 6 | Opis zbioru danych – min. **5 tabel** | 12 tabel z koncepcji + `manifest.json` z licznościami | kod + sprawozdanie |
| 7 | Krótki opis aplikacji testowej (wymagania, technologie, działanie) | ta sama treść co sekcje 1, 2, 7 tego planu | sprawozdanie |
| 8 | Testy CRUD dla zbioru **małego, średniego i dużego** (np. 10 tys./100 tys./1 mln) | generator z rozmiarami `small`/`medium`/`large` | kod |
| 9 | **Co najmniej 4 SZBD: 2 relacyjne + 2 nierelacyjne** | PostgreSQL + Redis (ten plan), MySQL + MongoDB (druga osoba z zespołu) – wspólny kontrakt w sekcji 9 | kod |
| 10 | **Min. 12 scenariuszy, min. 3 na każdą operację CRUD** | 12 scenariuszy (sekcja 5) | kod |
| 11 | **Średnia z 3 prób** dla każdego scenariusza | runner: 3 próby, liczona średnia (+ odchylenie) | kod |
| 12 | Opracowanie wyników: opis + wykresy, sprawozdanie i prezentacja | `cardbench report` generuje wykresy PNG i tabele CSV/Markdown | kod + sprawozdanie + prezentacja |

Pozycje 1–5 i 7 to praca pisemna – kod ich nie wytwarza, ale wykresy i tabele z punktu 12 mają być gotowe do
wklejenia do sprawozdania i prezentacji.

---

## 1. Stos technologiczny

| Element | Wybór |
|---|---|
| Język | Python 3.12 |
| Uruchamianie baz | Docker Compose (`compose.yaml`) |
| PostgreSQL | obraz `postgres:17`, sterownik `psycopg[binary]` 3 |
| Redis | obraz `redis:8` (wbudowane RedisJSON + Query Engine), sterownik `redis` (redis-py) |
| Katalogi kart | TCGdex (`tcgdex-sdk` lub REST), YGOPRODeck (REST), kdapi (dane idoli/grup K-pop) – pobierane raz, `httpx` |
| Generowanie danych | `Faker` (tylko nazwy użytkowników) + własny generator na `random.Random(seed)` |
| CLI | `typer` |
| Wyniki i wykresy | `pandas`, `matplotlib` |
| Testy poprawności | `pytest` |

---

## 2. Struktura repozytorium

```
compose.yaml
pyproject.toml
.env.example
src/cardbench/
  config.py
  model.py                  # dataclassy encji – wspólne dla generatora i adapterów
  catalogs/
    fetch_tcgdex.py         # Pokémon → catalogs/raw/tcgdex/
    fetch_ygoprodeck.py     # Yu-Gi-Oh! → catalogs/raw/ygoprodeck/
    fetch_kdapi.py          # grupy i członkowie K-pop → catalogs/raw/kdapi/
    simulate_kpop.py        # symulowane karty K-pop na bazie kdapi
    normalize.py            # → catalogs/cards.jsonl (jeden format dla wszystkich źródeł)
  generator/
    generate.py             # → data/<size>/*.jsonl + manifest.json
  adapters/
    base.py                 # wspólny interfejs dla wszystkich silników
    postgres/{schema.sql, indexes.sql, adapter.py}
    redis/{keys.py, indexes.py, adapter.py}
    # później: mysql/, mongodb/ – ten sam interfejs
  scenarios/
    registry.py             # 12 scenariuszy (id, CRUD, opis)
    params.py               # deterministyczne parametry wejściowe
  bench/
    runner.py               # restore → rozgrzewka → 3 próby → zapis
    results.py              # CSV
  report/
    charts.py               # wykresy + tabele zbiorcze
  cli.py
tests/
  test_eevee_example.py     # przykład Radiant Eevee – CRUD na pustej bazie
  test_scenarios_parity.py  # ten sam wynik scenariuszy we wszystkich silnikach
catalogs/
  raw/       (.gitignore)   # surowe odpowiedzi API, pobierane raz
  cards.jsonl               # znormalizowany katalog – w repo, wspólny dla całego zespołu
  SOURCES.md                # źródła, daty pobrania, licencje
docs/
  contract.md               # wspólny kontrakt z adapterami MySQL/MongoDB (sekcja 9)
data/      (.gitignore)
results/
```

---

## 3. Model danych

### 3.1 PostgreSQL – 12 tabel (wymóg: min. 5)

Ceny w **groszach** (`INTEGER`), daty `TIMESTAMPTZ`, ID `BIGINT` nadawane przez generator, żeby wszystkie silniki
miały identyczne identyfikatory.

| Tabela | Kolumny | Ograniczenia |
|---|---|---|
| card_categories | category_id PK, name | UNIQUE(name) |
| card_sets | set_id PK, category_id FK, set_name | |
| card_templates | template_id PK, set_id FK, card_name, rarity | |
| card_properties | property_id PK, template_id FK, property_name, property_value | ON DELETE CASCADE |
| users | user_id PK, username, email | UNIQUE(username), UNIQUE(email) |
| owned_cards | owned_id PK, template_id FK, owner_id FK→users, card_condition | CHECK na stan karty |
| collections | collection_id PK, user_id FK, collection_name | |
| collection_items | collection_item_id PK, collection_id FK, owned_id FK | UNIQUE(owned_id) – max 1 kolekcja |
| favorites | favorite_id PK, user_id FK, template_id FK | UNIQUE(user_id, template_id) |
| sale_offers | offer_id PK, owned_id FK, seller_id FK→users, price, status, created_at | CHECK status ∈ {active, sold, cancelled}; częściowy UNIQUE(owned_id) WHERE status='active' |
| offer_price_history | history_id PK, offer_id FK, old_price, new_price, changed_at | ON DELETE CASCADE |
| transactions | transaction_id PK, offer_id FK, buyer_id FK→users, final_price, bought_at | UNIQUE(offer_id) |

**Indeksy na 3.0:** jedna, stała konfiguracja „bazowa” – indeksy na kluczach obcych i polach używanych
w wyszukiwaniu ofert (`sale_offers(status, price)`, `owned_cards(owner_id)`, `owned_cards(template_id)` itd.)
w osobnym pliku `indexes.sql`. Porównanie *bez/z indeksami* to wymóg 4.0 – wtedy wystarczy nie wykonać tego pliku.

### 3.2 Redis – klucze JSON i zbiory

| Klucz | Typ | Zawartość |
|---|---|---|
| `category:{id}`, `set:{id}` | JSON | jak w tabelach |
| `card:{id}` | JSON | wzór + zagnieżdżone `properties` + `set_name`, `category_id` |
| `user:{id}` | JSON | username, email |
| `username:{name}`, `email:{addr}` | String | user_id – emulacja UNIQUE |
| `owned:{id}` | JSON | template_id, owner_id, card_condition, collection_id |
| `collection:{id}` + `collection:{id}:items` | JSON + Set | kolekcja i ID egzemplarzy |
| `offer:{id}` | JSON | owned_id, seller_id, price, status, created_at + kopia template_id, card_name, rarity, category_id |
| `history:{id}` + `offer_history:{id}` | JSON + List | wpisy historii cen |
| `transaction:{id}` | JSON | offer_id, buyer_id, final_price, bought_at |
| `favorites:user:{id}` | Set | template_id |
| `owned:{id}:active_offer` | String | emulacja „max 1 aktywna oferta” (`SET NX`) |

Indeks `idx:offers` (`FT.CREATE … ON JSON PREFIX offer:`): `status` TAG, `price` NUMERIC, `category_id` NUMERIC,
`rarity` TAG, `seller_id` NUMERIC – potrzebny do scenariusza wyszukiwania ofert (R2).
Operacje modyfikujące są skryptami Lua (atomowe, jedno zapytanie do serwera); reguły biznesowe sprawdza skrypt.

---

## 4. Dane: katalogi kart i generator

### 4.1 Skąd pochodzą dane

| Dane | Źródło |
|---|---|
| Kategorie, serie, nazwy, numery i rzadkości kart | **katalog zewnętrzny** (Pokémon, Yu-Gi-Oh!) lub **oznaczona symulacja** (K-pop) |
| Cechy wzoru (`card_properties`) | katalog: Pokémon – HP, typ, numer w serii; Yu-Gi-Oh! – ATK, DEF, poziom, atrybut, typ; K-pop – grupa, członek, album, wersja |
| Nazwy użytkowników | **Faker** (z sufiksem, żeby były unikalne) |
| ID użytkowników, e-maile (z nazwy użytkownika i ID, domena `example.com`) | generator |
| Fizyczne egzemplarze, stan karty (mint…poor), przypisanie właściciela | generator |
| Kolekcje i ulubione | generator |
| Ceny ofert, daty | generator (ceny w groszach, rozkład zależny od rzadkości) |
| Transakcje i historia cen | generator |

### 4.2 Katalogi kart – pobierane raz, trzymane w repo

`cardbench fetch-catalogs` pobiera dane **jednorazowo**, zapisuje surowe odpowiedzi w `catalogs/raw/`, a potem
`normalize.py` tworzy `catalogs/cards.jsonl` w jednym formacie:

```json
{"source": "tcgdex", "source_id": "swsh3-136", "category": "Pokémon", "set_name": "Darkness Ablaze",
 "card_name": "...", "card_no": "136", "rarity": "Rare", "properties": {"hp": 90, "type": "Colorless"}}
```

Znormalizowany plik jest commitowany, więc pomiary nie zależą od sieci ani od zmian w API, a koleżanka ładuje
do MySQL/MongoDB dokładnie te same wzory. Obrazki kart **nie są pobierane** (koncepcja: tylko metadane).

| Źródło | Co daje | Jak pobrać | Uwagi |
|---|---|---|---|
| [TCGdex](https://tcgdex.dev/) | karty Pokémon: `id`, `localId`, `name`, `rarity`, `set`, `hp`, `types`, `attacks` | REST (`/sets`, `/sets/{id}`, `/cards/{id}`) albo oficjalny SDK Python | limitu zapytań nie podano – pobierać po kolei z małym opóźnieniem |
| [YGOPRODeck](https://ygoprodeck.com/api-guide/) | karty Yu-Gi-Oh!: `id`, `name`, `type`, `atk`, `def`, `level`, `attribute`, `card_sets[].set_name/set_code/set_rarity` | `https://db.ygoprodeck.com/api/v7/cardinfo.php` (bez parametrów = wszystkie karty), `cardsets.php` | **limit 20 zapytań/s** (przekroczenie = blokada na godzinę); regulamin wymaga zapisania danych lokalnie; nie linkować obrazków |
| [kdapi](https://github.com/castdrian/kdapi) | **nie karty**, tylko idole i grupy K-pop (nazwy, członkowie, wytwórnie); MIT | pliki `data/groups.json`, `data/idols.json` z repozytorium | karty K-pop są **symulowane**: prawdziwa grupa i członek + wygenerowany album, wersja, numer i rzadkość; w danych `source = "simulated-kpop"` |
| [MLP Merch](https://data.mlpmerch.com/) | strona HTML z bazą gadżetów, w tym ok. 2 900 kart Kayou | **brak API** – trzeba by parsować HTML | licencja CC BY-NC 4.0; **na 3.0 pomijamy**, ewentualnie później jako 4. kategoria |

Pochodzenie danych zapisujemy w `card_properties` (`data_source`, `source_id`), więc schemat 12 tabel się nie zmienia,
a w sprawozdaniu da się pokazać, które wzory są prawdziwe, a które symulowane. `catalogs/SOURCES.md` zawiera
źródła, daty pobrania i licencje – do przepisania do sprawozdania.

Kategorie zmieniają się względem koncepcji (Pokémon, K-pop, **sport** → Pokémon, **Yu-Gi-Oh!**, K-pop) –
trzeba to poprawić w koncepcji/sprawozdaniu.

### 4.3 Generator

- Jeden zestaw danych → `data/<size>/<encja>.jsonl`; **wszystkie** silniki ładują te same pliki.
- Wzory losowane z `catalogs/cards.jsonl` w ustalonych proporcjach (np. Pokémon 40%, Yu-Gi-Oh! 35%, K-pop 25%);
  serie i kategorie biorą się z wylosowanych wzorów.
- Ten sam seed daje identyczne dane; `manifest.json` zapisuje seed, wersję katalogu i liczności wszystkich tabel.
- Rozmiar mierzony liczbą egzemplarzy (`owned_cards`), zgodnie z koncepcją i przykładem z regulaminu:

| Encja | small | medium | large |
|---|---|---|---|
| owned_cards | **10 000** | **100 000** | **1 000 000** |
| card_templates | 500 | 3 000 | 10 000 |
| users | 300 | 3 000 | 30 000 |
| sale_offers | 2 000 | 20 000 | 200 000 |
| favorites | 1 500 | 15 000 | 150 000 |
| pozostałe | wyliczane regułami (3–6 cech na wzór, 1–3 kolekcje na użytkownika, ~30% egzemplarzy w kolekcjach, 0–3 zmian ceny na ofertę, transakcja dla każdej oferty `sold`) | | |

Rozmiary są parametrem, nie stałą w kodzie – na 4.0 trzeba będzie dojść do 500 tys./1 mln/10 mln.

---

## 5. Scenariusze testowe – 12 (3 na każdą operację CRUD)

| ID | CRUD | Operacja | PostgreSQL | Redis |
|---|---|---|---|---|
| C1 | CREATE | dodanie użytkownika | `INSERT users` | `JSON.SET user:{id}` |
| C2 | CREATE | partia 1 000 nowych ofert z kontrolą poprawności (egzemplarz istnieje, sprzedawca = właściciel, brak aktywnej oferty) | transakcja + `executemany` | pipeline + `SET NX` |
| C3 | CREATE | dodanie wzoru do ulubionych | `INSERT favorites` | `SADD favorites:user:{id}` |
| R1 | READ | wzór po ID z cechami, serią i kategorią | `SELECT … JOIN` po PK | `JSON.GET card:{id}` |
| R2 | READ | aktywne oferty wg kategorii, przedziału cen i rzadkości, sort. po cenie, limit 50 | `JOIN + WHERE + ORDER BY` | `FT.SEARCH idx:offers` |
| R3 | READ | ulubione wzory użytkownika z nazwami | `JOIN favorites–card_templates` | `SMEMBERS` + `JSON.MGET` |
| U1 | UPDATE | zmiana ceny oferty + wpis w historii | transakcja: `UPDATE` + `INSERT` | `MULTI`: `JSON.SET` + historia |
| U2 | UPDATE | zmiana stanu egzemplarza | `UPDATE owned_cards` | `JSON.SET owned:{id} $.card_condition` |
| U3 | UPDATE | partia: obniżka ceny o 10% dla 1 000 ofert + historia | jedno `UPDATE … RETURNING` + `INSERT` | pipeline |
| D1 | DELETE | usunięcie wskazanych nieaktywnych ofert testowych wraz z historią | `DELETE` (CASCADE) | pipeline `DEL` |
| D2 | DELETE | usunięcie z ulubionych | `DELETE favorites` | `SREM` |
| D3 | DELETE | usunięcie egzemplarza z kolekcji | `DELETE collection_items` | `SREM` + `JSON.SET … collection_id null` |

Wielkość scenariuszy: operacje „pojedyncze” (C1, C3, R1, R3, U1, U2, D2, D3) to 100 osobnych operacji w jednym pomiarze; R2 = 20 wyszukiwań; C2 = partia 1 000 ofert (5% ze złym sprzedawcą, 5% na egzemplarze z aktywną ofertą); U3 = partia 250 ofert; D1 = partia 50 ofert (40 anulowanych + 10 aktywnych, które muszą zostać). W Redis C1, C2, U1, U3, D1 i D3 to skrypty Lua.

Parametry (ID, przedziały cen) losowane z tym samym seedem, więc każdy silnik dostaje identyczne wejście.
Każdy scenariusz zwraca znormalizowany wynik (posortowane ID / liczniki) – test `parity` sprawdza, że silniki
zwracają to samo.

---

## 6. Pomiar

Dla każdej kombinacji **silnik × rozmiar × scenariusz**:
1. scenariusz zmieniający dane (C, U, D) → baza odtwarzana do stanu po załadowaniu
   (PostgreSQL: baza-szablon `CREATE DATABASE … TEMPLATE`; Redis: `DEBUG RELOAD` z pliku RDB) – czas odtwarzania nie wchodzi do wyniku,
2. 1 przebieg rozgrzewkowy, niezapisywany,
3. **3 próby**, czas `time.perf_counter_ns()` po stronie klienta, połączenie otwarte wcześniej,
4. zapis do `results/raw/<run_id>.csv`: `run_id, engine, size, scenario, crud, trial, time_ms, rows_affected, result_hash, measured_at`;
   zgodność wyników między silnikami liczy raport (`consistency.csv`).

`cardbench report` liczy **średnią z 3 prób** (wymóg 11) i odchylenie standardowe, a następnie generuje:
- tabelę zbiorczą (CSV + Markdown do sprawozdania),
- wykres słupkowy dla każdej operacji CRUD: silniki × rozmiary,
- wykres skalowania: czas vs rozmiar zbioru dla każdego scenariusza (skala log).

Wszystkie pomiary na jednym komputerze, stałe wersje obrazów, limity pamięci w `compose.yaml`.

---

## 7. Etapy realizacji (do 3.0)

Stan: etapy 1–8 zrealizowane (część PostgreSQL + Redis); brakuje adapterów MySQL i MongoDB (koleżanka).

| Etap | Zakres | Kryterium ukończenia |
|---|---|---|
| 1 | `compose.yaml`, `pyproject.toml`, config, szkielet CLI | `docker compose up -d` + `cardbench ping` łączy się z bazami |
| 2 | Schemat PostgreSQL (12 tabel) i schemat kluczy Redis | `cardbench init` tworzy struktury |
| 3 | Przykład Radiant Eevee (ID 1, 10, 1001, 15, 27, 5001, 7001, 8001, 9001, 9501, 9999) | `pytest tests/test_eevee_example.py` – CRUD działa w obu bazach |
| 4 | Pobranie i normalizacja katalogów (TCGdex, YGOPRODeck, kdapi + symulacja K-pop), `docs/contract.md` | `catalogs/cards.jsonl` w repo z ≥ 10 000 wzorów; kontrakt przekazany koleżance |
| 5 | Generator + ładowanie (`COPY` w PG, pipeline w Redis) | `generate` + `load` dla 3 rozmiarów, liczności zgodne z `manifest.json`; pliki `data/` przekazane koleżance |
| 6 | 12 scenariuszy w obu adapterach | `pytest tests/test_scenarios_parity.py` zielony |
| 7 | Runner + eksport CSV | `cardbench bench --size all` daje 2 silniki × 3 rozmiary × 12 scenariuszy × 3 próby |
| 8 | Raport: tabele i wykresy dla **4 silników** (łączy nasze CSV z CSV koleżanki) | `cardbench report` tworzy pliki do sprawozdania i prezentacji |

---

## 8. Co zostawiamy na później (4.0 / 5.0)

- porównanie bez/z indeksami i analiza `EXPLAIN` (4.0),
- rozszerzenie do 24 scenariuszy (6 na CRUD) i zbiorów 500 tys./1 mln/10 mln (4.0),
- hipoteza H1 i co najmniej dwa elementy zaawansowane, np. automatyzacja całego przebiegu i dane JSON (5.0).

Projekt już teraz przygotowuje się do tego: indeksy w osobnym pliku, scenariusze w rejestrze, rozmiary jako parametr.

---

## 9. Podział pracy i wspólny kontrakt

| Osoba | Zakres |
|---|---|
| ja | PostgreSQL, Redis, katalogi kart, generator danych, runner, raport zbiorczy |
| koleżanka | MySQL, MongoDB |

Regulamin wymaga porównania 4 silników **w jednym zestawieniu**, więc wyniki muszą być porównywalne. Kontrakt
(`docs/contract.md`) ustalamy na początku, przed etapem 5:

1. **Dane wejściowe** – wszyscy ładują te same `data/<size>/*.jsonl` z `manifest.json` (ten sam seed i te same ID).
   Opis pól każdej encji w kontrakcie.
2. **Scenariusze** – te same 12 ID (`C1…D3`) i ta sama semantyka (sekcja 5); parametry wejściowe z jednego pliku
   `data/<size>/scenario_params.json`.
3. **Metodyka** – odtworzenie stanu przed C/U/D, 1 rozgrzewka, 3 próby, czas po stronie klienta bez nawiązywania połączenia.
4. **Wynik scenariusza** – znormalizowany (posortowane ID / liczniki) + hash, żeby sprawdzić zgodność wyników między silnikami.
5. **Format wyników** – CSV z kolumnami `run_id, engine, size, scenario, crud, trial, time_ms, rows_affected, result_hash, measured_at`;
   `cardbench report` łączy pliki z `results/raw/` wszystkich osób.
6. **Środowisko** – wspólny `compose.yaml` z 4 usługami i stałymi wersjami obrazów; pomiary końcowe na jednym komputerze.

Najprościej, jeśli koleżanka też pisze w Pythonie i dopisuje `adapters/mysql/` i `adapters/mongodb/` do tego
repozytorium – wtedy runner i raport działają od razu dla 4 silników. Jeśli wybierze inny język, wystarczy, że trzyma się
punktów 1–6.

Do poprawienia w koncepcji/sprawozdaniu: aplikacja w **Pythonie** zamiast Javy oraz kategorie kart (sekcja 4.2).
