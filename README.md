# cardbench – porównanie CRUD w PostgreSQL i Redis

Aplikacja testowa projektu *System zarządzania kolekcjami kart kolekcjonerskich*
(Zaawansowane technologie baz danych). Mierzy 12 scenariuszy CRUD (po 3 na operację) na trzech
rozmiarach danych: 10 000, 100 000 i 1 000 000 egzemplarzy kart. Plan i mapowanie na wymagania
oceny 3.0: [PLAN.md](PLAN.md). Zasady wspólne z implementacją MySQL/MongoDB: [docs/contract.md](docs/contract.md).

## Wymagania

- Docker Desktop (PostgreSQL 17 i Redis 8 w kontenerach),
- Python 3.12.

## Szybki start

```powershell
docker compose up -d
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
.venv\Scripts\cardbench ping
.venv\Scripts\cardbench generate --size all
.venv\Scripts\cardbench bench --size all
```

Wyniki surowe trafiają do `results/raw/<run_id>.csv`, a tabele i wykresy do `results/report/<run_id>/`.
Pełny przebieg (3 rozmiary × 2 silniki × 12 scenariuszy × 3 próby) trwa kilka minut; najdłużej
trwa ładowanie zbioru large.

## Komendy

| Komenda | Co robi |
|---|---|
| `cardbench ping` | sprawdza połączenie i wersje serwerów |
| `cardbench fetch-catalogs` | jednorazowo pobiera katalogi kart (TCGdex, YGOPRODeck, kdapi) i tworzy `catalogs/cards.jsonl`; plik jest w repozytorium, więc zwykle nie trzeba tego uruchamiać |
| `cardbench generate --size small,medium,large` | generuje dane i parametry scenariuszy do `data/<size>/` (seed 42) |
| `cardbench load --size small` | ładuje zbiór do obu baz bez pomiarów (np. żeby obejrzeć dane) |
| `cardbench bench --size all` | pomiary + raport |
| `cardbench report --runs <id> --extra <plik.csv>` | raport z wybranych pomiarów, także z wynikami innych silników |
| `cardbench scenarios` | lista scenariuszy |

## Jak to działa

```
catalogs/cards.jsonl ──generate──▶ data/<size>/*.jsonl + scenario_params.json + manifest.json
                                              │
                         ┌────────────────────┴────────────────────┐
                         ▼                                         ▼
               PostgreSQL (12 tabel, COPY)              Redis (JSON + Set + List,
                                                         indeks FT na ofertach)
                         └──────────── bench: rozgrzewka + 3 próby ─┘
                                              │
                         results/raw/*.csv ──report──▶ tabele + wykresy
```

- **Dane**: wzory kart z prawdziwych katalogów (Pokémon – TCGdex, Yu-Gi-Oh! – YGOPRODeck) i symulowane
  karty K-pop (prawdziwe grupy i członkowie z kdapi, reszta wygenerowana). Nazwy użytkowników z Fakera,
  reszta z generatora. Szczegóły i licencje: [catalogs/SOURCES.md](catalogs/SOURCES.md).
- **PostgreSQL**: 12 tabel z kluczami obcymi i regułami biznesowymi jako ograniczeniami
  ([schema.sql](src/cardbench/adapters/postgres/schema.sql)), indeksy wtórne w osobnym pliku
  ([indexes.sql](src/cardbench/adapters/postgres/indexes.sql)).
- **Redis**: dokumenty JSON (karta z zagnieżdżonymi cechami, oferta z danymi karty), zbiory dla ulubionych
  i zawartości kolekcji, indeks `idx:offers` do wyszukiwania ofert
  ([keys.py](src/cardbench/adapters/redis/keys.py)). Operacje modyfikujące to skrypty Lua – atomowe
  i wykonywane w jednym zapytaniu, a reguły biznesowe są sprawdzane w skrypcie.
- **Pomiar**: każdy scenariusz ma 4 zestawy parametrów (rozgrzewka + 3 próby). Po scenariuszu
  modyfikującym stan bazy jest odtwarzany (PostgreSQL – baza-szablon, Redis – `DEBUG RELOAD` z pliku RDB).
- **Zgodność**: każdy scenariusz zwraca znormalizowany wynik; raport sprawdza, czy wszystkie silniki
  zwróciły to samo.

## Testy

```powershell
.venv\Scripts\python -m pytest
```

- `test_eevee_example.py` – CRUD na przykładzie Radiant Eevee z koncepcji, w obu bazach.
- `test_scenarios_parity.py` – 12 scenariuszy na zbiorze small: identyczne wyniki w obu bazach,
  poprawne odtwarzanie stanu.

Uwaga: Redis Query Engine działa tylko na bazie 0, więc testy czyszczą dane w Redis (pomiary i tak
ładują dane od nowa). PostgreSQL w testach używa osobnej bazy `cardbench_test`.

## Porty

PostgreSQL jest wystawiony na **5433** (5432 bywa zajęty przez lokalną instalację), Redis na 6379.
Połączenia można zmienić w pliku `.env` (wzór: `.env.example`).

## Dodanie MySQL i MongoDB

1. Usługi w `compose.yaml`.
2. `src/cardbench/adapters/mysql/adapter.py` i `src/cardbench/adapters/mongodb/adapter.py` – klasy
   dziedziczące po `Adapter` z [base.py](src/cardbench/adapters/base.py), z metodami `c1` … `d3`
   zwracającymi wyniki w formacie z [docs/contract.md](docs/contract.md).
3. Wpisy w `get_adapter()` i `ENGINES` w `base.py` – wtedy `cardbench bench` i testy zgodności obejmą 4 silniki.
