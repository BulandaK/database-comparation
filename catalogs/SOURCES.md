# Źródła katalogu kart

Plik `cards.jsonl` wygenerowano 2026-12-04 z danych pobranych 2026-12-04T18:35:14+00:00 (`cardbench fetch-catalogs`).

| Kategoria | Źródło | Licencja / warunki | Dostępne wzory | Wybrane | Serie | Rzadkości |
|---|---|---|---|---|---|---|
| Pokémon | [TCGdex](https://tcgdex.dev/) (GraphQL) | dane karty © Nintendo/Creatures/GAME FREAK; API TCGdex | 19796 | 6000 | 185 | 38 |
| Yu-Gi-Oh! | [YGOPRODeck](https://ygoprodeck.com/api-guide/) (`cardinfo.php`) | tekst kart © Konami; API: max 20 zapytań/s, dane przechowywane lokalnie | 45025 | 6000 | 619 | 41 |
| K-pop | **symulacja** na danych [kdapi](https://github.com/castdrian/kdapi) (grupy, członkowie, wytwórnie) | kdapi: MIT | 5531 | 5531 | 752 | 4 |

Wzór Yu-Gi-Oh! odpowiada konkretnemu nadrukowi karty w serii (kod `set_code` + rzadkość).
Karty K-pop są oznaczone `source = simulated-kpop`: album, wersja, numer i rzadkość są wygenerowane (seed 2026).
Obrazki kart nie są pobierane ani przechowywane – projekt używa wyłącznie metadanych.
My Little Pony (data.mlpmerch.com) pominięto: serwis nie udostępnia API.

Liczba wzorów według źródła: simulated-kpop: 5531, tcgdex: 6000, ygoprodeck: 6000
