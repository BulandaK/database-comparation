# Opis techniczny części: MySQL i MongoDB

**Temat:** Porównanie wydajności CRUD w bazach relacyjnych i nierelacyjnych na przykładzie aplikacji kolekcjonerskiej.

**Metoda danych:** pozyskane autentyczne tekstowe metadane kart Pokémon (TCGdex), Yu-Gi-Oh! (YGOPRODeck), 47 wydań MLP Kayou (MLP Merch); rzeczywiste informacje o grupach K-pop (KDAPI) służą do przygotowania **syntetycznych** wariantów photocard. Faker i deterministyczny generator budują użytkowników, fizyczne egzemplarze, kolekcje, ulubione, oferty i transakcje. Nie pobieramy grafik ani informacji o osobach będących realnymi klientami.

**Modele:** 12 tabel MySQL z PK/FK/UNIQUE, oraz MongoDB (zagnieżdżone właściwości i dane karty w dokumentach). Dwa adaptery wykonują jednakowe scenariusze biznesowe. Jedna zamrożona migawka danych + stałe ziarno losowości gwarantują powtarzalność i spójność między bazami.

**Zakres 3.0:** 12 scenariuszy, po trzy z CREATE/READ/UPDATE/DELETE; 3 powtórzenia, 3 rozmiary (10 tys., 100 tys., 1 mln egzemplarzy), eksport CSV, statystyki i wykresy. Wyniki rzeczywiste dopiero po uruchomieniu benchmarków na komputerze.

**Współpraca:** PostgreSQL i Redis będą zasilane przez te same dane `shared/catalog/cards_catalog.json` oraz eksport 12 plików CSV/JSONL; brak ich implementacji w tej paczce. Możliwa późniejsza rozbudowa na 4/5.0 (24 scenariusze, indeksy, EXPLAIN i hipoteza).
