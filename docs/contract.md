# Kontrakt między implementacjami (PostgreSQL/Redis ↔ MySQL/MongoDB)

Regulamin wymaga porównania 4 silników w jednym zestawieniu. Żeby wyniki były porównywalne, każda
implementacja trzyma się poniższych zasad. Najprościej jest dopisać adaptery `mysql` i `mongodb`
do tego repozytorium (`src/cardbench/adapters/<silnik>/adapter.py`, klasa dziedzicząca po `Adapter`
z `adapters/base.py`) – wtedy runner, testy zgodności i raport działają od razu.

## 1. Dane wejściowe

- Wszyscy ładują **te same pliki** `data/<size>/<encja>.jsonl`, wygenerowane poleceniem
  `cardbench generate --size all` (seed 42, katalog `catalogs/cards.jsonl` z repozytorium).
  Kontrola: `manifest.json` → `catalog_sha1` i `counts` muszą być identyczne.
- Identyfikatory pochodzą z plików (żadnych AUTO_INCREMENT / ObjectId jako klucza logicznego).
- Ceny w groszach (liczba całkowita), daty jako tekst ISO 8601 w UTC (np. `2026-12-01T12:00:00+00:00`).

| Encja (plik) | Pola |
|---|---|
| card_categories | category_id, name |
| card_sets | set_id, category_id, set_name |
| card_templates | template_id, set_id, card_name, rarity |
| card_properties | property_id, template_id, property_name, property_value (tekst) |
| users | user_id, username, email |
| owned_cards | owned_id, template_id, owner_id, card_condition (`mint`, `near_mint`, `excellent`, `good`, `played`, `poor`) |
| collections | collection_id, user_id, collection_name |
| collection_items | collection_item_id, collection_id, owned_id |
| favorites | favorite_id, user_id, template_id |
| sale_offers | offer_id, owned_id, seller_id, price, status (`active`, `sold`, `cancelled`), created_at |
| offer_price_history | history_id, offer_id, old_price, new_price, changed_at |
| transactions | transaction_id, offer_id, buyer_id, final_price, bought_at |

Reguły biznesowe, które każdy silnik musi egzekwować: unikalna nazwa i e-mail użytkownika,
egzemplarz w najwyżej jednej kolekcji, najwyżej jedna **aktywna** oferta na egzemplarz,
para (użytkownik, wzór) w ulubionych najwyżej raz.

## 2. Scenariusze i parametry

12 scenariuszy (`cardbench scenarios`, definicje w `src/cardbench/scenarios/registry.py`).
Parametry są w `data/<size>/scenario_params.json`: dla każdego ID **4 zestawy** – indeks 0 to rozgrzewka,
1–3 to mierzone próby. Zestawy jednego scenariusza dotyczą rozłącznych rekordów.

| ID | Parametry | Semantyka | Znormalizowany wynik |
|---|---|---|---|
| C1 | `users: [{user_id, username, email}]` | każdy użytkownik osobno (osobna transakcja); odrzucony, jeśli nazwa lub e-mail zajęte | `{"created": [id…], "rejected": [id…]}` (posortowane) |
| C2 | `created_at, offers: [{offer_id, owned_id, seller_id, price}]` | jedna operacja atomowa; oferta tworzona (status `active`), jeśli egzemplarz istnieje, `seller_id` = właściciel i egzemplarz nie ma aktywnej oferty | `{"created": […], "rejected": […]}` |
| C3 | `favorites: [{favorite_id, user_id, template_id}]` | każda para osobno; duplikat pomijany | `{"created": [[user_id, template_id]…]}` (posortowane) |
| R1 | `template_ids: […]` | każdy wzór osobnym zapytaniem, z serią, kategorią i cechami | lista w kolejności wejścia: `[template_id, card_name, rarity, set_name, category_name, [[property_name, property_value]… posortowane]]` lub `null` |
| R2 | `limit, queries: [{category_id, rarity, price_min, price_max}]` | każde zapytanie osobno: oferty `active` z kategorii (przez wzór → serię) o danej rzadkości, cena w przedziale domkniętym, sortowanie `price, offer_id` rosnąco, limit | lista list `[[offer_id, price]…]` |
| R3 | `user_ids: […]` | dla każdego użytkownika osobno jego ulubione wzory z nazwą | `[[user_id, [[template_id, card_name]… posortowane]]…]` w kolejności wejścia |
| U1 | `changed_at, changes: [{offer_id, new_price, history_id}]` | każda zmiana atomowo: tylko oferta `active`; nowa cena + wpis historii (old_price = poprzednia cena) | `[[offer_id, old_price, new_price]…]` (posortowane) |
| U2 | `changes: [{owned_id, card_condition}]` | każda zmiana osobno | `{"updated": [owned_id…]}` |
| U3 | `changed_at, percent, history_id_start, offer_ids: […]` | jedna operacja atomowa; dla ofert `active`: `new = old * percent / 100` (dzielenie całkowite), historia z kolejnymi `history_id` od `history_id_start` w kolejności rosnącego `offer_id` | `[[offer_id, old_price, new_price]…]` (wg offer_id) |
| D1 | `offer_ids: […]` | jedna operacja atomowa; usuwane tylko oferty `cancelled`, razem z historią cen | `{"deleted": [offer_id…]}` |
| D2 | `favorites: [{user_id, template_id}]` | każda para osobno | `{"deleted": [[user_id, template_id]…]}` |
| D3 | `owned_ids: […]` | każdy egzemplarz osobno usuwany z kolekcji (jeśli w niej jest) | `[[owned_id, collection_id]…]` (posortowane) |

Skrót wyniku: `sha1(json.dumps(wynik, sort_keys=True, separators=(",", ":"), ensure_ascii=False))[:16]`
(`result_hash` w `registry.py`). Liczby całkowite jako liczby (nie teksty).

## 3. Metodyka

1. Załaduj zbiór, zbuduj indeksy, zrób migawkę stanu (PostgreSQL: baza-szablon; Redis: plik RDB).
2. Dla każdego scenariusza: rozgrzewka (zestaw 0), potem 3 próby (zestawy 1–3), każda mierzona osobno.
3. Po scenariuszu C/U/D przywróć stan z migawki – każdy scenariusz startuje z identycznych danych.
4. Czas po stronie klienta (`time.perf_counter_ns()` lub odpowiednik), połączenie otwarte przed pomiarem;
   czasy ładowania i odtwarzania nie wchodzą do wyników.

## 4. Format wyników

CSV w `results/raw/<run_id>.csv`, kolumny:

`run_id, engine, size, scenario, crud, trial, time_ms, rows_affected, result_hash, measured_at`

`engine` ∈ `postgresql`, `redis`, `mysql`, `mongodb`. Raport dla 4 silników:

```
cardbench report --runs <nasz_run_id> --extra results/raw/<wyniki_mysql_mongodb>.csv
```

Raport sprawdza zgodność `result_hash` między silnikami dla każdej trójki (rozmiar, scenariusz, próba).

## 5. Środowisko

Wspólny `compose.yaml` – MySQL i MongoDB dopisujemy jako kolejne usługi ze stałą wersją obrazu
i limitem pamięci. Pomiary końcowe wszystkich 4 silników na jednym komputerze, jeden po drugim.
