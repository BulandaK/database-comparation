-- Indeksy wtórne konfiguracji bazowej (poziom 3.0).
-- PostgreSQL nie tworzy indeksów na kluczach obcych automatycznie.
-- Na poziomie 4.0 pomiar "bez indeksów" = pominięcie tego pliku.

-- klucze obce
CREATE INDEX card_sets_category_idx          ON card_sets (category_id);
CREATE INDEX card_templates_set_idx          ON card_templates (set_id);
CREATE INDEX card_properties_template_idx    ON card_properties (template_id);
CREATE INDEX owned_cards_template_idx        ON owned_cards (template_id);
CREATE INDEX owned_cards_owner_idx           ON owned_cards (owner_id);
CREATE INDEX collections_user_idx            ON collections (user_id);
CREATE INDEX collection_items_collection_idx ON collection_items (collection_id);
CREATE INDEX favorites_template_idx          ON favorites (template_id);
CREATE INDEX sale_offers_owned_idx           ON sale_offers (owned_id);
CREATE INDEX sale_offers_seller_idx          ON sale_offers (seller_id);
CREATE INDEX offer_price_history_offer_idx   ON offer_price_history (offer_id);
CREATE INDEX transactions_buyer_idx          ON transactions (buyer_id);

-- wyszukiwanie ofert (scenariusz R2)
CREATE INDEX sale_offers_status_price_idx    ON sale_offers (status, price);
CREATE INDEX card_templates_rarity_idx       ON card_templates (rarity);
