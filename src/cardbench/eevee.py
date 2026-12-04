"""Przykład z koncepcji (rozdz. 5–6): karta Radiant Eevee i powiązane rekordy.

Oferta 9001 jest w stanie "active" (etap wystawienia, z historią 30,00 zł -> 25,00 zł).
Dodatkowe rekordy (5002, 5003, 9002, 9003) pozwalają sprawdzić reguły biznesowe scenariuszy:
anulowaną ofertę do usunięcia, egzemplarz bez oferty i zakończoną sprzedaż (transakcja 9999).
"""
from cardbench.model import Dataset

TS = "2026-11-17T12:00:00+00:00"


def eevee_dataset() -> Dataset:
    return Dataset(rows={
        "card_categories": [{"category_id": 1, "name": "Pokémon"}],
        "card_sets": [{"set_id": 10, "category_id": 1, "set_name": "Pokémon GO"}],
        "card_templates": [
            {"template_id": 1001, "set_id": 10, "card_name": "Radiant Eevee", "rarity": "Radiant"},
        ],
        "card_properties": [
            {"property_id": 1, "template_id": 1001, "property_name": "hp", "property_value": "90"},
            {"property_id": 2, "template_id": 1001, "property_name": "card_no", "property_value": "SWSH230"},
            {"property_id": 3, "template_id": 1001, "property_name": "attack", "property_value": "Boost Dash (50)"},
        ],
        "users": [
            {"user_id": 15, "username": "pokemonfan123", "email": "pokemonfan123@example.com"},
            {"user_id": 27, "username": "kupujacy27", "email": "kupujacy27@example.com"},
        ],
        "owned_cards": [
            {"owned_id": 5001, "template_id": 1001, "owner_id": 15, "card_condition": "mint"},
            {"owned_id": 5002, "template_id": 1001, "owner_id": 15, "card_condition": "good"},
            {"owned_id": 5003, "template_id": 1001, "owner_id": 27, "card_condition": "near_mint"},
        ],
        "collections": [{"collection_id": 7001, "user_id": 15, "collection_name": "pokemony"}],
        "collection_items": [{"collection_item_id": 8001, "collection_id": 7001, "owned_id": 5001}],
        "favorites": [{"favorite_id": 1, "user_id": 27, "template_id": 1001}],
        "sale_offers": [
            {"offer_id": 9001, "owned_id": 5001, "seller_id": 15, "price": 2500, "status": "active",
             "created_at": "2026-11-10T10:00:00+00:00"},
            {"offer_id": 9002, "owned_id": 5002, "seller_id": 15, "price": 1800, "status": "cancelled",
             "created_at": "2026-11-11T10:00:00+00:00"},
            {"offer_id": 9003, "owned_id": 5003, "seller_id": 15, "price": 2700, "status": "sold",
             "created_at": "2026-11-01T10:00:00+00:00"},
        ],
        "offer_price_history": [
            {"history_id": 9501, "offer_id": 9001, "old_price": 3000, "new_price": 2500, "changed_at": TS},
            {"history_id": 9502, "offer_id": 9002, "old_price": 2000, "new_price": 1800, "changed_at": TS},
        ],
        "transactions": [
            {"transaction_id": 9999, "offer_id": 9003, "buyer_id": 27, "final_price": 2700,
             "bought_at": "2026-11-05T10:00:00+00:00"},
        ],
    })
