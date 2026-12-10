# GitHub — dodanie wspólnej wersji na 4.0 przez terminal VS Code (macOS)

Wspólne repozytorium: https://github.com/BulandaK/database-comparation

**Nie nadpisuj na razie `mysql-mongodb/` ani `postgresql-redis/`.** Wrzucamy nową, połączoną wersję do katalogu `benchmark-4-0/`. W ten sposób łatwo porównać obie stare części z integracją i nie skasować pracy drugiej osoby.

## Krok 1 — pobierz aktualny `main` i stwórz nową gałąź

W terminalu (poza folderem projektu):

```bash
cd ~/Documents/Studia/database-comparation
git status
# Jeśli masz niezapisane zmiany, zrób commit/stash przed zmianą gałęzi.
git checkout main
git pull origin main
git checkout -b feature/integracja-4-0
```

`git checkout -b` działa również na starszych wersjach Gita (gdzie `git switch` nie jest dostępny).

## Krok 2 — skopiuj nową wersję

Zakładamy, że rozpakowany ZIP znajduje się w `~/Downloads/Karty_Benchmark_4_0_4_bazy`.

```bash
mkdir -p benchmark-4-0
rsync -av \
  --exclude='.env' --exclude='.venv/' --exclude='wyniki/' \
  --exclude='__pycache__/' --exclude='.pytest_cache/' \
  --exclude='.DS_Store' --exclude='shared/catalog/cards_catalog.json' \
  --exclude='shared/catalog/cards_catalog.csv' \
  --exclude='shared/catalog/sources_manifest.json' \
  ~/Downloads/Karty_Benchmark_4_0_4_bazy/ ./benchmark-4-0/
```

**Ważne:** na GitHub wysyłamy kod, CSV z 47 pozycjami MLP, dokumentację i schematy. Nie wysyłamy `.env`, haseł, `.venv`, wielkich zbiorów danych ani świeżo pobranej migawki katalogu. Zobacz `benchmark-4-0/.gitignore`.

## Krok 3 — zweryfikuj i wyślij

```bash
git status --short
git add benchmark-4-0
git status --short
git commit -m "Scalono cztery silniki i 24 scenariusze CRUD na 4.0"
git push -u origin feature/integracja-4-0
```

Jeśli `git push` odmawia ze względu na dostęp do repozytorium, poproś właściciela o uprawnienia do zapisu; nie wykonuj `push --force`.

## Krok 4 — Pull Request

Na GitHubie otwórz repozytorium, wybierz gałąź `feature/integracja-4-0`, a następnie `Compare & pull request` z `base: main`. Kolega powinien sprawdzić kod i wykonać smoke test. Dopiero potem scalić z `main`.

## Krok 5 — uruchamiaj z repozytorium

```bash
cd ~/Documents/Studia/database-comparation/benchmark-4-0
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m app.sources fetch
python -m app.sources inspect
docker compose up -d mysql mongodb postgres redis
python -m app.cli smoke
```

Po scaleniu nowe zmiany robimy na osobnych gałęziach i regularnie `git pull` aktualnej głównej gałęzi. Nie musisz co aktualizację wysyłać nowego ZIP-a.
