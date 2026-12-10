-- Schemat relacyjny PostgreSQL: te same 12 tabel co w mysql-mongodb/sql/mysql.sql.
-- Program wykonuje ten plik przy każdym `reset()` (po usunięciu tabel benchmarku).
--
-- Różnice wobec MySQL, które trzeba opisać w sprawozdaniu:
--  * PostgreSQL nie ma typów UNSIGNED -> BIGINT/INTEGER + CHECK (>= 0) dla cen.
--  * DATETIME -> TIMESTAMP (bez strefy czasowej, jak w MySQL).
--  * InnoDB (MySQL) AUTOMATYCZNIE tworzy indeks dla każdej kolumny klucza obcego.
--    PostgreSQL tego nie robi, więc indeksy ix_* poniżej odtwarzają dokładnie
--    ten sam zestaw indeksów, jaki ma MySQL. To NIE są dodatkowe "indeksy badawcze".

CREATE TABLE IF NOT EXISTS card_categories (
    category_id BIGINT PRIMARY KEY,
    name VARCHAR(60) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS card_sets (
    set_id BIGINT PRIMARY KEY,
    category_id BIGINT NOT NULL,
    set_name VARCHAR(150) NOT NULL,
    CONSTRAINT fk_sets_category FOREIGN KEY (category_id)
        REFERENCES card_categories(category_id),
    CONSTRAINT uq_set_category_name UNIQUE (category_id, set_name)
);

CREATE TABLE IF NOT EXISTS card_templates (
    template_id BIGINT PRIMARY KEY,
    set_id BIGINT NOT NULL,
    card_name VARCHAR(150) NOT NULL,
    card_number VARCHAR(50) NOT NULL,
    rarity VARCHAR(60) NOT NULL,
    CONSTRAINT fk_templates_set FOREIGN KEY (set_id)
        REFERENCES card_sets(set_id),
    CONSTRAINT uq_template_set_number UNIQUE (set_id, card_number)
);

CREATE TABLE IF NOT EXISTS card_properties (
    property_id BIGINT PRIMARY KEY,
    template_id BIGINT NOT NULL,
    property_name VARCHAR(80) NOT NULL,
    property_value TEXT NOT NULL,
    CONSTRAINT fk_properties_template FOREIGN KEY (template_id)
        REFERENCES card_templates(template_id),
    CONSTRAINT uq_property_name_for_template UNIQUE (template_id, property_name)
);

CREATE TABLE IF NOT EXISTS users (
    user_id BIGINT PRIMARY KEY,
    username VARCHAR(80) NOT NULL UNIQUE,
    email VARCHAR(180) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS owned_cards (
    owned_id BIGINT PRIMARY KEY,
    template_id BIGINT NOT NULL,
    owner_id BIGINT NOT NULL,
    card_condition VARCHAR(30) NOT NULL,
    acquired_at TIMESTAMP NOT NULL,
    CONSTRAINT fk_owned_template FOREIGN KEY (template_id)
        REFERENCES card_templates(template_id),
    CONSTRAINT fk_owned_user FOREIGN KEY (owner_id)
        REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS collections (
    collection_id BIGINT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    collection_name VARCHAR(120) NOT NULL,
    created_at TIMESTAMP NOT NULL,
    CONSTRAINT fk_collections_user FOREIGN KEY (user_id)
        REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS collection_items (
    collection_item_id BIGINT PRIMARY KEY,
    collection_id BIGINT NOT NULL,
    owned_id BIGINT NOT NULL UNIQUE,
    CONSTRAINT fk_colitems_collection FOREIGN KEY (collection_id)
        REFERENCES collections(collection_id),
    CONSTRAINT fk_colitems_owned FOREIGN KEY (owned_id)
        REFERENCES owned_cards(owned_id)
);

CREATE TABLE IF NOT EXISTS favorites (
    favorite_id BIGINT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    template_id BIGINT NOT NULL,
    CONSTRAINT fk_favorite_user FOREIGN KEY (user_id)
        REFERENCES users(user_id),
    CONSTRAINT fk_favorite_template FOREIGN KEY (template_id)
        REFERENCES card_templates(template_id),
    CONSTRAINT uq_user_favorite_template UNIQUE (user_id, template_id)
);

CREATE TABLE IF NOT EXISTS sale_offers (
    offer_id BIGINT PRIMARY KEY,
    owned_id BIGINT NOT NULL,
    seller_id BIGINT NOT NULL,
    price_grosze INTEGER NOT NULL CHECK (price_grosze >= 0),
    status VARCHAR(16) NOT NULL,
    created_at TIMESTAMP NOT NULL,
    CONSTRAINT fk_offer_owned FOREIGN KEY (owned_id)
        REFERENCES owned_cards(owned_id),
    CONSTRAINT fk_offer_seller FOREIGN KEY (seller_id)
        REFERENCES users(user_id),
    CONSTRAINT chk_offer_status CHECK (status IN ('active', 'sold', 'cancelled'))
);

CREATE TABLE IF NOT EXISTS offer_price_history (
    history_id BIGINT PRIMARY KEY,
    offer_id BIGINT NOT NULL,
    old_price_grosze INTEGER NOT NULL CHECK (old_price_grosze >= 0),
    new_price_grosze INTEGER NOT NULL CHECK (new_price_grosze >= 0),
    changed_at TIMESTAMP NOT NULL,
    CONSTRAINT fk_history_offer FOREIGN KEY (offer_id)
        REFERENCES sale_offers(offer_id)
);

CREATE TABLE IF NOT EXISTS transactions (
    transaction_id BIGINT PRIMARY KEY,
    offer_id BIGINT NOT NULL UNIQUE,
    buyer_id BIGINT NOT NULL,
    final_price_grosze INTEGER NOT NULL CHECK (final_price_grosze >= 0),
    bought_at TIMESTAMP NOT NULL,
    CONSTRAINT fk_transaction_offer FOREIGN KEY (offer_id)
        REFERENCES sale_offers(offer_id),
    CONSTRAINT fk_transaction_buyer FOREIGN KEY (buyer_id)
        REFERENCES users(user_id)
);

-- Odpowiedniki automatycznych indeksów FK z InnoDB. Kolumny, które już są
-- pierwszą kolumną PK/UNIQUE (np. card_properties.template_id,
-- favorites.user_id, collection_items.owned_id, transactions.offer_id,
-- card_sets.category_id), nie potrzebują osobnego indeksu - tak samo w InnoDB.
CREATE INDEX IF NOT EXISTS ix_templates_set ON card_templates(set_id);
CREATE INDEX IF NOT EXISTS ix_owned_template ON owned_cards(template_id);
CREATE INDEX IF NOT EXISTS ix_owned_user ON owned_cards(owner_id);
CREATE INDEX IF NOT EXISTS ix_collections_user ON collections(user_id);
CREATE INDEX IF NOT EXISTS ix_colitems_collection ON collection_items(collection_id);
CREATE INDEX IF NOT EXISTS ix_favorite_template ON favorites(template_id);
CREATE INDEX IF NOT EXISTS ix_offer_owned ON sale_offers(owned_id);
CREATE INDEX IF NOT EXISTS ix_offer_seller ON sale_offers(seller_id);
CREATE INDEX IF NOT EXISTS ix_history_offer ON offer_price_history(offer_id);
CREATE INDEX IF NOT EXISTS ix_transaction_buyer ON transactions(buyer_id);
