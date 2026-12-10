# Porównanie czterech silników baz danych — projekt na poziom 4.0

**MySQL 8.4 / MongoDB 8.0 / PostgreSQL 17 / Redis 7.4** · Python 3.13 · Docker Compose

Projekt łączy dwie wcześniej osobne części:
- `mysql-mongodb` — generator katalogów, Faker, **24 scenariusze** i badanie indeksów.
- `postgresql-redis` — **12 scenariuszy** PostgreSQL i Redis; w tym wydaniu zostały rozszerzone o C4–D6, warianty indeksowania i raportowanie planów.

**To nie jest tylko kopia dwóch folderów:** w `app/cli.py` istnieje wspólny punkt uruchamiania dla wszystkich czterech baz. Wszystkie korzystają z *tej samej* migawki katalogu i *tego samego* generatora `app/data.py`.

> **Ostrzeżenie:** komendy `smoke` i `run` kasują i odtwarzają dane testowe w dedykowanej bazie `cards_bench`. Redis używa `FLUSHDB`, ale adapter odmawia skasowania istniejącej bazy bez znacznika projektu. Uruchamiaj WYŁĄCZNIE na lokalnych kontenerach utworzonych przez ten `compose.yaml`.

## Szybki start na macOS (VS Code → Terminal)

Włącz Docker Desktop, rozpakuj ZIP i otwórz folder `Karty_Benchmark_4_0_4_bazy` w VS Code.

```bash
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

**Katalog kart trzeba przygotować raz** (internet jest potrzebny podczas tego kroku):

```bash
python -m app.sources fetch
python -m app.sources inspect
```

Program pobiera katalogi Pokémon i Yu-Gi-Oh!, czyta lokalny CSV MLP i dodaje oznaczone symulowane warianty K-pop. Zapisuje `shared/catalog/cards_catalog.json`, na którym opierają się wszystkie cztery silniki. Na potrzeby miliona egzemplarzy `inspect` musi pokazać przynajmniej **2000 wzorów**.

Jeżeli API zwróci niekompletną listę:

```bash
python -m app.sources fetch --yugioh-limit 3000
python -m app.sources inspect
```

**Jeśli masz już gotowy i zweryfikowany `cards_catalog.json`** w starym projekcie, możesz zamiast ponownego `fetch` skopiować ten *sam* plik oraz `sources_manifest.json` do `shared/catalog/`. Wspólna suma SHA256 w wynikach potwierdzi zgodność.

```bash
python -m pytest -q
python -m app.cli list --level 4
```

Uruchom cztery kontenery:

```bash
docker compose up -d mysql mongodb postgres redis
docker compose ps
```

Komendy powinny pokazać cztery zdrowe kontenery (`healthy`). W tej paczce ustawiono **inne porty** niż w starych projektach, żeby uniknąć kolizji:

| Silnik | Port hosta | Wersja | Model |
|---|---:|---|---|
| MySQL | 3311 | 8.4 | Relacyjny, 12 tabel |
| MongoDB | 27020 | 8.0 | Dokumenty BSON, 11 kolekcji |
| PostgreSQL | 5435 | 17 | Relacyjny, 12 tabel |
| Redis | 6381 | 7.4 | Klucz–wartość: HASH / SET / ZSET |

**Kontrolny przebieg na 5000 egzemplarzy (24 × 2 warianty × cztery bazy):**

```bash
python -m app.cli smoke
```

Możesz też sprawdzić tylko połowę — przydatne, jeśli na Macu 16 GB zabraknie RAM:

```bash
python -m app.cli smoke --engines mysql,mongodb
python -m app.cli smoke --engines postgresql,redis
```

**Pierwszy właściwy benchmark** (3 próby na 10 tys. egzemplarzy):

```bash
python -m app.cli run --sizes 10000 --repeats 3
```

**Cały zaplanowany zakres** (3 rozmiary):

```bash
python -m app.cli run --sizes 10000,100000,1000000 --repeats 3
```

Dla wszystkich czterech silników liczba pomiarów to **4 × 3 × 24 × 3 × 2 = 1728**. Eksporty EXPLAIN są osobne.

Można ustawić inne rozmiary, np. `100000,500000,1000000`. Przykładowe rozmiary z regulaminu (500 tys., 1 mln, 10 mln) są znacznie większe i mogą przekroczyć dostępną pamięć Maca M1 16 GB, zwłaszcza w Redis. Nie uruchamiaj 10 mln bez oszacowania RAM i przestrzeni dyskowej.

## Jeśli chcesz mierzyć silniki osobno

Cztery działające naraz bazy mogą konkurować o RAM i CPU. Najpierw przetestuj wszystkie, potem na końcowe pomiary warto uruchamiać **jeden silnik na raz**, ale na **tym samym** komputerze i z tym samym katalogiem. Przykład dwóch przebiegów:

```bash
python -m app.cli run --engines mysql,mongodb --sizes 10000 --repeats 3 --output wyniki/sql_mongo
python -m app.cli run --engines postgresql,redis --sizes 10000 --repeats 3 --output wyniki/pg_redis
python -m app.cli compare --folders wyniki/sql_mongo wyniki/pg_redis --output wyniki/wspolne
```

`compare` odmawia łączenia wyników, jeśli katalog kart ma inne SHA256, jest inny poziom albo liczba prób. Weryfikuje także brak zduplikowanych pomiarów. Dla uczciwej metodologii wykonaj pomiary przy porównywalnym obciążeniu systemu.

## Dane: prawdziwe wzory + syntetyczne użytkowanie

- **Pokémon:** TCGdex — nazwy serii, numery, właściwości dostępne w API.
- **Yu-Gi-Oh!:** YGOPRODeck — karty i wybrane metadane zestawów.
- **MLP Kayou:** `data/manual/mlp_kayou_verified.csv` — lokalny spis 47 pozycji.
- **K-pop:** realne nazwy grup z KDAPI lub listy rezerwowej; **warianty photocard są symulowane** i oznaczone `synthetic_card_real_group`.
- **Faker** (`pl_PL`, stałe ziarno) pomaga generować nazwy użytkowników.
- Dalsze dane — egzemplarze, kolekcje, oferty, ceny, historia cen, transakcje — są syntetyczne, ale relacyjnie spójne i deterministyczne.

Po `fetch` benchmark nie pobiera już nic z internetu. `cards_catalog.json` jest domyślnie wyłączony z Git, dlatego cztery silniki powinny korzystać z **tej samej skopiowanej migawki**, a nie z czterech osobnych odczytów API.

## Testy i indeksowanie

Zobacz [SCENARIUSZE.md](SCENARIUSZE.md) — opis wszystkich 24 scenariuszy i ich liczności.

- **baseline**: podstawowe klucze i indeksy, które już są konieczne do działania modelu. PostgreSQL ma indeksy FK odpowiadające InnoDB. MongoDB zachowuje `_id`. Redis zachowuje własne ZSET/SET potrzebne do scenariuszy R2/R3 i ograniczeń logicznych.
- **optimized**: dodatkowe indeksy badawcze dla filtrowania/sortowania ofert oraz wyszukiwania egzemplarzy i wzorów.
- **EXPLAIN:** MySQL `EXPLAIN FORMAT=JSON`, PostgreSQL `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`, MongoDB `explain` + `executionStats`.
- **Redis 7.4 NIE ma natywnego EXPLAIN dla HASH/ZSET.** W folderze planów zapisywany jest **jawnie oznaczony ręczny plan komend aplikacji**, nie plan optymalizatora. Nie nazywaj go wynikiem EXPLAIN.

Wszystkie scenariusze są implementowane pod tym samym API, ale nie są identycznymi instrukcjami niskiego poziomu: model relacyjny korzysta z JOIN, MongoDB z denormalizacji, Redis z aplikacyjnych indeksów. Badamy wydajność *przyjętych rozwiązań*, nie izolowaną prędkość samego serwera.

**Uwaga metodologiczna:** benchmark wykonuje `baseline` przed `optimized` i robi rozgrzewkę. Cache, stany indeksów oraz kolejność pomiarów mogą wpływać na wynik. Przy końcowym sprawozdaniu wykonaj osobne serie kontrolne, najlepiej zmieniając kolejność wariantów. Redis `appendfsync=everysec` nie gwarantuje takiej samej trwałości każdej zatwierdzonej operacji jak transakcja SQL. Czas operacji z poziomu Pythona obejmuje też komunikację i zachowanie sterowników.

## Gdzie są wyniki?

Każde `smoke` lub `run` zapisuje do `wyniki/pomiar_.../`:

| Plik | Znaczenie |
|---|---|
| `pomiary.csv` | Każdy pomiar oddzielnie, silnik, rozmiar, scenariusz, próba, wariant indeksu |
| `podsumowanie.csv` | Średnia, mediana, min, max, odchylenie standardowe |
| `porownanie_indeksow.csv` | Średnia przed/po i procentowa zmiana czasu |
| `wykres_*.png` | Porównanie CRUD dla silników i wariantów |
| `plany/.../R1.json`–`R6.json` | Plany odczytu / manualny plan Redis |
| `plany_podsumowanie.csv` | Wybrane użyte indeksy, etapy i statystyki |
| `metadane.json` | SHA256 katalogu, wersje baz, konfiguracja, Python, środowisko |

Sprawozdanie, rozbudowane wnioski i interpretacja rzeczywistych planów są **do wykonania po pomiarach** — nie ma tu zmyślonych wyników.

## Jak podejrzeć bazy?

**MySQL** (hasło `MYSQL_PASSWORD` z `.env`):

```bash
docker compose exec mysql mysql -u cards_app -p cards_bench
# W konsoli SQL:
# SHOW TABLES;
# SELECT COUNT(*) FROM owned_cards;
# SHOW INDEX FROM sale_offers;
```

**MongoDB** (hasło `MONGO_PASSWORD` z `.env`):

```bash
docker compose exec mongodb mongosh -u cards_admin -p --authenticationDatabase admin cards_bench
# W mongosh: show collections
# db.cards.find().limit(3).pretty()
# db.offers.getIndexes()
```

**PostgreSQL:**

```bash
docker compose exec postgres psql -U cards_app -d cards_bench
# W psql: \dt
# SELECT COUNT(*) FROM owned_cards;
# \di
```

**Redis:**

```bash
docker compose exec redis sh -c 'redis-cli -a "$REDIS_PASSWORD" --no-auth-warning DBSIZE'
docker compose exec redis sh -c 'redis-cli -a "$REDIS_PASSWORD" --no-auth-warning HGETALL sale_offers:1'
```

## Gdzie jest kod?

| Plik | Zadanie |
|---|---|
| `app/sources.py` | Pobranie i połączenie katalogów kart |
| `app/data.py` | Jeden deterministyczny generator logicznych 12 tabel |
| `app/backends.py` | Twoje MySQL/MongoDB, obsługa 3.0/4.0 |
| `app/postgres_redis_backends.py` | Niezmienione główne adaptery PostgreSQL/Redis kolegi (3.0) |
| `app/level4_partner.py` | Rozszerzenie dwóch adapterów o 12 scenariuszy + indeksy i plany 4.0 |
| `app/benchmark.py` | Lista 24 scenariuszy i oryginalne C1–D3 |
| `app/benchmark4.py` | Wykonanie C4–D6 |
| `app/cli.py` | Wspólny start wszystkich czterech baz i pomiarów |
| `app/reports.py`, `app/explain_reports.py` | CSV, wykresy, indeksy, plany |
| `app/compare_results.py` | Łączenie rozłącznych pomiarów przy tym samym SHA256 |
| `app/export.py`, `app/team_pack.py` | Eksport danych do innych narzędzi/zespołu |
| `sql/mysql.sql`, `sql/postgresql.sql` | Dwa schematy po 12 tabel |
| `tests/` | Testy offline poprawności generatora, scenariuszy i raportów |

## Wspólny GitHub

Instrukcja wrzucenia tej zintegrowanej wersji **bez usuwania** oryginalnych folderów kolegów znajduje się w [GITHUB_TERMINAL.md](GITHUB_TERMINAL.md). Dla starego Gita na macOS używamy `git checkout` zamiast `git switch`.
