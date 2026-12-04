-- Model relacyjny: 12 tabel. Identyfikatory nadaje generator (te same we wszystkich silnikach),
-- dlatego zamiast SERIAL jest zwykły BIGINT. Ceny w groszach.

CREATE TABLE card_categories (
    category_id   BIGINT PRIMARY KEY,
    name          TEXT NOT NULL UNIQUE
);

CREATE TABLE card_sets (
    set_id        BIGINT PRIMARY KEY,
    category_id   BIGINT NOT NULL REFERENCES card_categories (category_id),
    set_name      TEXT NOT NULL
);

CREATE TABLE card_templates (
    template_id   BIGINT PRIMARY KEY,
    set_id        BIGINT NOT NULL REFERENCES card_sets (set_id),
    card_name     TEXT NOT NULL,
    rarity        TEXT NOT NULL
);

CREATE TABLE card_properties (
    property_id    BIGINT PRIMARY KEY,
    template_id    BIGINT NOT NULL REFERENCES card_templates (template_id) ON DELETE CASCADE,
    property_name  TEXT NOT NULL,
    property_value TEXT NOT NULL
);

CREATE TABLE users (
    user_id       BIGINT PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    email         TEXT NOT NULL UNIQUE
);

CREATE TABLE owned_cards (
    owned_id       BIGINT PRIMARY KEY,
    template_id    BIGINT NOT NULL REFERENCES card_templates (template_id),
    owner_id       BIGINT NOT NULL REFERENCES users (user_id),
    card_condition TEXT NOT NULL
        CHECK (card_condition IN ('mint', 'near_mint', 'excellent', 'good', 'played', 'poor'))
);

CREATE TABLE collections (
    collection_id   BIGINT PRIMARY KEY,
    user_id         BIGINT NOT NULL REFERENCES users (user_id),
    collection_name TEXT NOT NULL
);

CREATE TABLE collection_items (
    collection_item_id BIGINT PRIMARY KEY,
    collection_id      BIGINT NOT NULL REFERENCES collections (collection_id) ON DELETE CASCADE,
    owned_id           BIGINT NOT NULL UNIQUE REFERENCES owned_cards (owned_id)  -- egzemplarz w max 1 kolekcji
);

CREATE TABLE favorites (
    favorite_id   BIGINT PRIMARY KEY,
    user_id       BIGINT NOT NULL REFERENCES users (user_id),
    template_id   BIGINT NOT NULL REFERENCES card_templates (template_id),
    UNIQUE (user_id, template_id)
);

CREATE TABLE sale_offers (
    offer_id      BIGINT PRIMARY KEY,
    owned_id      BIGINT NOT NULL REFERENCES owned_cards (owned_id),
    seller_id     BIGINT NOT NULL REFERENCES users (user_id),
    price         INTEGER NOT NULL CHECK (price > 0),
    status        TEXT NOT NULL CHECK (status IN ('active', 'sold', 'cancelled')),
    created_at    TIMESTAMPTZ NOT NULL
);
-- Egzemplarz może mieć wiele ofert w historii, ale najwyżej jedną aktywną.
CREATE UNIQUE INDEX sale_offers_one_active_per_card ON sale_offers (owned_id) WHERE status = 'active';

CREATE TABLE offer_price_history (
    history_id    BIGINT PRIMARY KEY,
    offer_id      BIGINT NOT NULL REFERENCES sale_offers (offer_id) ON DELETE CASCADE,
    old_price     INTEGER NOT NULL,
    new_price     INTEGER NOT NULL,
    changed_at    TIMESTAMPTZ NOT NULL
);

CREATE TABLE transactions (
    transaction_id BIGINT PRIMARY KEY,
    offer_id       BIGINT NOT NULL UNIQUE REFERENCES sale_offers (offer_id),  -- oferta -> 0..1 transakcji
    buyer_id       BIGINT NOT NULL REFERENCES users (user_id),
    final_price    INTEGER NOT NULL CHECK (final_price > 0),
    bought_at      TIMESTAMPTZ NOT NULL
);
