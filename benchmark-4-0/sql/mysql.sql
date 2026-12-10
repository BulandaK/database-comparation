-- Schemat relacyjny zgodny z przyjętą koncepcją: 12 tabel.
-- MySQL automatycznie wykonuje ten plik podczas PIERWSZEGO uruchomienia pustego wolumenu.
-- Wstępny etap: tylko niezbędne indeksy PK, UNIQUE i FK. Indeksy badawcze dodamy później.

CREATE TABLE IF NOT EXISTS card_categories (
    category_id BIGINT UNSIGNED PRIMARY KEY,
    name VARCHAR(60) NOT NULL UNIQUE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS card_sets (
    set_id BIGINT UNSIGNED PRIMARY KEY,
    category_id BIGINT UNSIGNED NOT NULL,
    set_name VARCHAR(150) NOT NULL,
    CONSTRAINT fk_sets_category FOREIGN KEY (category_id)
        REFERENCES card_categories(category_id),
    CONSTRAINT uq_set_category_name UNIQUE (category_id, set_name)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS card_templates (
    template_id BIGINT UNSIGNED PRIMARY KEY,
    set_id BIGINT UNSIGNED NOT NULL,
    card_name VARCHAR(150) NOT NULL,
    card_number VARCHAR(50) NOT NULL,
    rarity VARCHAR(60) NOT NULL,
    CONSTRAINT fk_templates_set FOREIGN KEY (set_id)
        REFERENCES card_sets(set_id),
    CONSTRAINT uq_template_set_number UNIQUE (set_id, card_number)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS card_properties (
    property_id BIGINT UNSIGNED PRIMARY KEY,
    template_id BIGINT UNSIGNED NOT NULL,
    property_name VARCHAR(80) NOT NULL,
    property_value TEXT NOT NULL,
    CONSTRAINT fk_properties_template FOREIGN KEY (template_id)
        REFERENCES card_templates(template_id),
    CONSTRAINT uq_property_name_for_template UNIQUE (template_id, property_name)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS users (
    user_id BIGINT UNSIGNED PRIMARY KEY,
    username VARCHAR(80) NOT NULL UNIQUE,
    email VARCHAR(180) NOT NULL UNIQUE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS owned_cards (
    owned_id BIGINT UNSIGNED PRIMARY KEY,
    template_id BIGINT UNSIGNED NOT NULL,
    owner_id BIGINT UNSIGNED NOT NULL,
    card_condition VARCHAR(30) NOT NULL,
    acquired_at DATETIME NOT NULL,
    CONSTRAINT fk_owned_template FOREIGN KEY (template_id)
        REFERENCES card_templates(template_id),
    CONSTRAINT fk_owned_user FOREIGN KEY (owner_id)
        REFERENCES users(user_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS collections (
    collection_id BIGINT UNSIGNED PRIMARY KEY,
    user_id BIGINT UNSIGNED NOT NULL,
    collection_name VARCHAR(120) NOT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_collections_user FOREIGN KEY (user_id)
        REFERENCES users(user_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS collection_items (
    collection_item_id BIGINT UNSIGNED PRIMARY KEY,
    collection_id BIGINT UNSIGNED NOT NULL,
    owned_id BIGINT UNSIGNED NOT NULL UNIQUE,
    CONSTRAINT fk_colitems_collection FOREIGN KEY (collection_id)
        REFERENCES collections(collection_id),
    CONSTRAINT fk_colitems_owned FOREIGN KEY (owned_id)
        REFERENCES owned_cards(owned_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS favorites (
    favorite_id BIGINT UNSIGNED PRIMARY KEY,
    user_id BIGINT UNSIGNED NOT NULL,
    template_id BIGINT UNSIGNED NOT NULL,
    CONSTRAINT fk_favorite_user FOREIGN KEY (user_id)
        REFERENCES users(user_id),
    CONSTRAINT fk_favorite_template FOREIGN KEY (template_id)
        REFERENCES card_templates(template_id),
    CONSTRAINT uq_user_favorite_template UNIQUE (user_id, template_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS sale_offers (
    offer_id BIGINT UNSIGNED PRIMARY KEY,
    owned_id BIGINT UNSIGNED NOT NULL,
    seller_id BIGINT UNSIGNED NOT NULL,
    price_grosze INT UNSIGNED NOT NULL,
    status VARCHAR(16) NOT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_offer_owned FOREIGN KEY (owned_id)
        REFERENCES owned_cards(owned_id),
    CONSTRAINT fk_offer_seller FOREIGN KEY (seller_id)
        REFERENCES users(user_id),
    CONSTRAINT chk_offer_status CHECK (status IN ('active', 'sold', 'cancelled'))
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS offer_price_history (
    history_id BIGINT UNSIGNED PRIMARY KEY,
    offer_id BIGINT UNSIGNED NOT NULL,
    old_price_grosze INT UNSIGNED NOT NULL,
    new_price_grosze INT UNSIGNED NOT NULL,
    changed_at DATETIME NOT NULL,
    CONSTRAINT fk_history_offer FOREIGN KEY (offer_id)
        REFERENCES sale_offers(offer_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS transactions (
    transaction_id BIGINT UNSIGNED PRIMARY KEY,
    offer_id BIGINT UNSIGNED NOT NULL UNIQUE,
    buyer_id BIGINT UNSIGNED NOT NULL,
    final_price_grosze INT UNSIGNED NOT NULL,
    bought_at DATETIME NOT NULL,
    CONSTRAINT fk_transaction_offer FOREIGN KEY (offer_id)
        REFERENCES sale_offers(offer_id),
    CONSTRAINT fk_transaction_buyer FOREIGN KEY (buyer_id)
        REFERENCES users(user_id)
) ENGINE=InnoDB;
