# Pochodzenie danych i prawa do użycia

## 1. Pokémon — TCGdex

Źródło: https://tcgdex.dev/ oraz https://github.com/tcgdex/cards-database (deklarowana licencja MIT dla bazy). Mechanizm: GET do `https://api.tcgdex.net/v2/en/sets/{set_id}`, a dla części kart dodatkowo `https://api.tcgdex.net/v2/en/cards/{card_id}`. Importujemy tekst: ID, nazwę, numer, serię, dostępną rarity/HP/typ/ataki. Brak wartości -> `Unknown`/brak właściwości, niczego nie wymyślamy. Nie pobieramy zdjęć.

## 2. Yu-Gi-Oh! — YGOPRODeck

Źródło: https://ygoprodeck.com/api-guide/ ; `https://db.ygoprodeck.com/api/v7/cardinfo.php?num=...&offset=...`. API jest darmowe, obowiązuje limit 20 żądań/s. Pobieramy porcjami i zachowujemy pierwszy wariant wydania z `card_sets`, razem z zestawem, kodem, rarity, type, race, atk, def itp. Nie pobieramy zdjęć ani nie wyciągamy cen z API (ceny ofert są symulowane). Dostępność API nie jest automatycznie zgodą na ponowne publikowanie całej bazy; zapoznaj się z warunkami.

## 3. My Little Pony — MLP Merch / Kayou

Źródło: https://data.mlpmerch.com/kayou-cards/subset/series-1/ . W projekcie zawarty jest **mały ręcznie spisany CSV (47 prawdziwych wydań)** z nazwą, numerem, seriami i rzadkością. Skrypt nie skrobie serwisu i nie pobiera grafik. To nie jest pełna baza 564 wydań. Nie traktuj opublikowania tego CSV jako przyznania licencji na hurtową redystrybucję danych MLP Merch. Możesz dopisywać zweryfikowane pozycje tylko zgodnie z zasadami korzystania ze źródła.

## 4. K-pop — KDAPI / własne dane

Źródło danych grup: https://github.com/castdrian/kdapi ; repozytorium deklaruje MIT. Pobierany plik `data/groups.json`. **To nie jest katalog photocard.** Skrypt używa realnych nazw grup, ale tworzy opisane jako symulowane warianty kart (kind = `synthetic_card_real_group`). Jeśli potrzebujesz rzeczywistych photocard, dodaj legalnie pozyskane i zweryfikowane rekordy do `data/manual/kpop_verified_cards.csv` z rzeczywistymi URL i numerami. Nie skrobiemy Bias Room/Bibliocards bez uprawnienia.

## 5. Faker i symulacja systemu

`Faker('pl_PL')` z ustalonym seed tworzy fragmenty nazw użytkowników; ich identyfikatory i e-maile są bezpiecznie fikcyjne. Własny generator tworzy relacje, stany kart, daty, ceny ofert, ulubione i transakcje deterministycznie. **Nie są to rzeczywiste transakcje ani dane użytkowników.** Liczba wzorów kart jest inna niż liczba fizycznych egzemplarzy; np. 2000 rzeczywistych wzorów może posłużyć do symulacji miliona egzemplarzy.

## 6. Przepływ i reproducibility

Internet jest używany **raz** do wygenerowania `shared/catalog/cards_catalog.json`. Dataset w SQL/JSONL pochodzi zawsze z tej samej migawki. `sources_manifest.json` podaje źródła, datę, SHA256 i podział `real_catalogued/synthetic_card_real_group`. Snapshot trzeba przekazać współautorowi. Generator nie zmienia źródeł między trzema próbami.

## 7. Metodologiczne zastrzeżenia do benchmarku

Testy porównują **konkretne modele + sterowniki**, nie abstrakcyjną wydajność silnika. MongoDB trzyma część danych w dokumencie oferty i ma indeksy specyficzne dla filtra; MySQL stosuje złączenia JOIN oraz ograniczenia FK. W sprawozdaniu opisz różnice i konfigurację. Na 4/5.0 trzeba zbadać indeksy przed/po i plany zapytań, rozszerzyć do 24 scenariuszy oraz zweryfikować hipotezę. Trzy próby mogą być niestabilne przy szybkich operacjach — pokaż odchylenia.
