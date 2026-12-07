# Karty kolekcjonerskie — benchmark CRUD, część PostgreSQL + Redis (3.0)

Druga połowa porównania czterech baz. Ten sam generator danych, te same 12 scenariuszy i ten sam pomiar co w [`../mysql-mongodb`](../mysql-mongodb/README.md); różnią się tylko adaptery baz.

## Co jest wspólne z częścią MySQL/MongoDB

| Plik | Status |
|---|---|
| `app/data.py` | **kopia 1:1** — generator 12 tabel |
| `app/benchmark.py` | **kopia 1:1** — 12 scenariuszy, pomiar `perf_counter_ns()`, weryfikacja wyników |
| `app/reports.py` | **kopia 1:1** — `podsumowanie.csv` i wykresy |
| `cards_catalog.json` | **ten sam plik** — domyślnie czytany z `../mysql-mongodb/shared/catalog/` |

Test `tests/test_shared_code_in_sync.py` sprawdza, czy kopie są identyczne z plikami z `mysql-mongodb/app/`. Zmieniasz generator lub scenariusz? Zmień go w obu folderach (`cp ../mysql-mongodb/app/data.py app/`). SHA256 katalogu trafia do `metadane.json`, a `compare` nie połączy wyników z różnych migawek.

## macOS — uruchom krok po kroku

Wymagania: Docker Desktop, Python 3.12, katalog kart pobrany w części MySQL/MongoDB (`python -m app.sources fetch` w `../mysql-mongodb`).

```bash
cd postgresql-redis
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

# Testy Pythona, bez baz
python -m pytest -q

# Porty 5434 (PostgreSQL) i 6380 (Redis) - nie kolidują z 3310/27019 z części MySQL/MongoDB
docker compose up -d --wait postgres redis

# Kontrola 12 scenariuszy (5000 egzemplarzy, 1 próba)
python -m app.cli smoke

# Właściwy pomiar
python -m app.cli run --sizes 10000 --repeats 3
python -m app.cli run --sizes 10000,100000,1000000 --repeats 3
```

Wyniki trafiają do `wyniki/pomiar_*/` w tym samym formacie co w części MySQL/MongoDB (`pomiary.csv`, `podsumowanie.csv`, `wykres_<rozmiar>.png`, `metadane.json` z wersjami serwerów).

### Wspólne wykresy dla czterech baz

```bash
python -m app.cli compare ../mysql-mongodb/wyniki/pomiar_XXXXXXXX_XXXXXX wyniki/pomiar_YYYYYYYY_YYYYYY
```

Polecenie łączy `pomiary.csv` z podanych folderów, sprawdza zgodność SHA256 katalogu kart i tworzy `wyniki/porownanie_*/` z podsumowaniem i wykresami (4 słupki na scenariusz). Dla rzetelnych wyników uruchamiaj obie części na tym samym komputerze, przy podobnym obciążeniu.

## Modele danych

### PostgreSQL — `sql/postgresql.sql`

12 tabel 1:1 z `mysql.sql` (PK, FK, UNIQUE, CHECK). Różnice wymuszone przez silnik:

- brak `UNSIGNED` → `BIGINT`/`INTEGER` + `CHECK (>= 0)` dla cen; `DATETIME` → `TIMESTAMP`;
- **InnoDB sam zakłada indeks na każdym kluczu obcym, PostgreSQL nie** — indeksy `ix_*` odtwarzają ten sam zestaw indeksów co w MySQL (bez nich R2 i R3 robiłyby pełne skany i porównanie byłoby nieuczciwe);
- ładowanie przez `COPY`, potem `ANALYZE` (poza pomiarem);
- tak jak w adapterze MySQL: zapis = instrukcja + `COMMIT`, INSERT wielu wierszy jedną instrukcją; automatyczne prepared statements psycopg są wyłączone, bo MySQL Connector ich nie używa.

### Redis — model klucz-wartość

| Klucz | Typ | Rola |
|---|---|---|
| `{tabela}:{pk}` | HASH | jeden wiersz każdej z tabel |
| `card_templates:{id}:properties` | HASH | właściwości karty (zamiast tabeli `card_properties`) |
| `sale_offers:{id}` | HASH | oferta + zdenormalizowane dane karty (jak dokument w MongoDB) |
| `idx:sale_offers:seller:{id}` | ZSET (score = `offer_id`) | R2 — oferty sprzedawcy po kolei |
| `idx:sale_offers:active:category:{id}` | ZSET (score = cena) | R3 — `ZCOUNT` aktywnych ofert w przedziale cen |
| `uq:favorites:user:{id}` | SET | odpowiednik `UNIQUE(user_id, template_id)` |

Redis nie ma zapytań, indeksów wtórnych ani ograniczeń, więc adapter utrzymuje indeksy sam. Mierzone zapisy to **skrypty Lua**: jeden round-trip, atomowe, ze sprawdzeniem duplikatów PK/UNIQUE i wartości `status` przed zapisem. Kluczy obcych Redis nie sprawdza.

`reset()` robi `FLUSHDB`, ale tylko na pustej bazie albo oznaczonej kluczem `cards_bench:marker` — nie wyczyści przypadkiem obcego Redisa.

## Zastrzeżenia metodologiczne (do sprawozdania)

- **Trwałość zapisu nie jest identyczna.** MySQL i PostgreSQL domyślnie robią fsync przy każdym COMMIT. Redis działa z AOF `appendfsync everysec` (zapis na dysk co sekundę). Ustaw `REDIS_APPENDFSYNC=always` w `.env` i zrestartuj kontener, jeśli chcesz porównać przy fsync każdego zapisu.
- **Pamięć:** PostgreSQL ma `shared_buffers=256MB` (jak `innodb-buffer-pool-size=256M` w MySQL i 0,25 GB cache w MongoDB). Redis trzyma wszystko w RAM — to jego model, nie ustawienie.
- R3 w Redisie to gotowy licznik po indeksie utrzymywanym przy każdym zapisie, a w bazach SQL zapytanie z 3 JOIN-ami. Szybki odczyt Redisa jest opłacony droższymi zapisami i logiką w aplikacji — warto to napisać wprost.
- Porównujemy konkretne modele + sterowniki (psycopg 3, redis-py), nie „czysty” silnik.

## Lista plików

- `app/backends.py` — adaptery PostgreSQL i Redis (z kodem Lua).
- `app/cli.py` — `smoke`, `run`, `charts`, `compare`; wybór katalogu kart.
- `app/data.py`, `app/benchmark.py`, `app/reports.py` — kopie z części MySQL/MongoDB.
- `sql/postgresql.sql` — 12 tabel + indeksy FK.
- `compose.yaml` — PostgreSQL 17 i Redis 7.4.
- `tests/` — testy bez serwerów (generator, scenariusze, schemat, zgodność kopii).

### Bezpieczeństwo

`smoke` i `run` kasują tabele benchmarku w bazie `cards_bench` (PostgreSQL) i robią `FLUSHDB` w Redisie z `compose.yaml`. Nie wskazuj ich na bazy z ważnymi danymi. `docker compose down -v` usuwa wolumeny.
