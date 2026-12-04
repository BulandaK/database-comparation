"""CRUD na przykładzie Radiant Eevee – w każdym silniku te same wyniki."""
import pytest

from cardbench.eevee import TS, eevee_dataset
from conftest import available, make_adapter

pytestmark = pytest.mark.integration


@pytest.fixture
def db(engine):
    if not available(engine):
        pytest.skip(f"{engine} niedostępny – uruchom `docker compose up -d`")
    adapter = make_adapter(engine)
    adapter.connect()
    adapter.create_schema()
    adapter.insert_rows(eevee_dataset())
    yield adapter
    adapter.close()


def test_counts(db):
    c = db.counts()
    assert c["card_templates"] == 1 and c["card_properties"] == 3
    assert c["owned_cards"] == 3 and c["sale_offers"] == 3 and c["favorites"] == 1
    assert c["collection_items"] == 1 and c["offer_price_history"] == 2 and c["transactions"] == 1


def test_read_template(db):
    assert db.r1({"template_ids": [1001, 4242]}) == [
        [1001, "Radiant Eevee", "Radiant", "Pokémon GO", "Pokémon",
         [["attack", "Boost Dash (50)"], ["card_no", "SWSH230"], ["hp", "90"]]],
        None,
    ]


def test_search_offers(db):
    q = {"category_id": 1, "rarity": "Radiant", "price_min": 1000, "price_max": 3000}
    # 9002 jest anulowana, 9003 sprzedana – zostaje tylko aktywna 9001
    assert db.r2({"queries": [q, {**q, "price_max": 2000}], "limit": 50}) == [[[9001, 2500]], []]


def test_favorites(db):
    assert db.r3({"user_ids": [27, 15]}) == [[27, [[1001, "Radiant Eevee"]]], [15, []]]
    assert db.c3({"favorites": [{"favorite_id": 2, "user_id": 15, "template_id": 1001},
                                {"favorite_id": 3, "user_id": 27, "template_id": 1001}]}) == {"created": [[15, 1001]]}
    assert db.d2({"favorites": [{"user_id": 27, "template_id": 1001}]}) == {"deleted": [[27, 1001]]}
    assert db.r3({"user_ids": [27, 15]}) == [[27, []], [15, [[1001, "Radiant Eevee"]]]]


def test_create_users(db):
    result = db.c1({"users": [
        {"user_id": 30, "username": "nowy", "email": "nowy@example.com"},
        {"user_id": 31, "username": "pokemonfan123", "email": "inny@example.com"},  # zajęta nazwa
        {"user_id": 32, "username": "inny", "email": "nowy@example.com"},           # zajęty e-mail
    ]})
    assert result == {"created": [30], "rejected": [31, 32]}
    assert db.counts()["users"] == 3


def test_create_offers_with_validation(db):
    result = db.c2({"created_at": TS, "offers": [
        {"offer_id": 9100, "owned_id": 5002, "seller_id": 15, "price": 1500},  # OK (9002 tylko anulowana)
        {"offer_id": 9101, "owned_id": 5001, "seller_id": 15, "price": 1500},  # ma aktywną ofertę 9001
        {"offer_id": 9102, "owned_id": 5003, "seller_id": 15, "price": 1500},  # właścicielem jest 27
        {"offer_id": 9103, "owned_id": 7777, "seller_id": 15, "price": 1500},  # nie istnieje
    ]})
    assert result == {"created": [9100], "rejected": [9101, 9102, 9103]}
    q = {"category_id": 1, "rarity": "Radiant", "price_min": 0, "price_max": 10_000}
    assert db.r2({"queries": [q], "limit": 50}) == [[[9100, 1500], [9001, 2500]]]


def test_price_changes(db):
    assert db.u1({"changed_at": TS, "changes": [
        {"offer_id": 9001, "new_price": 2200, "history_id": 9600},
        {"offer_id": 9002, "new_price": 1000, "history_id": 9601},  # anulowana – bez zmian
    ]}) == [[9001, 2500, 2200]]
    assert db.u3({"changed_at": TS, "offer_ids": [9001, 9003], "percent": 90,
                  "history_id_start": 9700}) == [[9001, 2200, 1980]]
    assert db.counts()["offer_price_history"] == 4
    q = {"category_id": 1, "rarity": "Radiant", "price_min": 0, "price_max": 10_000}
    assert db.r2({"queries": [q], "limit": 50}) == [[[9001, 1980]]]


def test_update_condition(db):
    assert db.u2({"changes": [{"owned_id": 5001, "card_condition": "good"},
                              {"owned_id": 9999999, "card_condition": "good"}]}) == {"updated": [5001]}


def test_delete_cancelled_offers(db):
    assert db.d1({"offer_ids": [9001, 9002, 9003]}) == {"deleted": [9002]}
    c = db.counts()
    assert c["sale_offers"] == 2 and c["offer_price_history"] == 1


def test_remove_from_collection(db):
    assert db.d3({"owned_ids": [5001, 5002]}) == [[5001, 7001]]
    assert db.d3({"owned_ids": [5001]}) == []
    assert db.counts()["collection_items"] == 0
