from app.data import iter_tables, params, test_offer_rows as make_benchmark_offers, test_favorite_rows as make_benchmark_favorites, offer_row, template_properties


def test_spojnosc_kluczy_i_relacji():
    n = 5000
    rows = {name: list(it) for name, it in iter_tables(n)}
    ids = {table: {next(iter(row.values())) for row in values} for table, values in rows.items()}
    assert len(rows) == 12
    assert len(rows["owned_cards"]) == n + 1000
    assert len(rows["sale_offers"]) == n // 5
    assert len(rows["card_properties"]) == params(n)["templates"] * 2
    for row in rows["card_sets"]:
        assert row["category_id"] in ids["card_categories"]
    for row in rows["card_templates"]:
        assert row["set_id"] in ids["card_sets"]
    for row in rows["owned_cards"]:
        assert row["template_id"] in ids["card_templates"]
        assert row["owner_id"] in ids["users"]
    for row in rows["sale_offers"]:
        assert row["owned_id"] in ids["owned_cards"]
        assert row["seller_id"] in ids["users"]
    assert len({r["owned_id"] for r in rows["collection_items"]}) == len(rows["collection_items"])
    assert len({(r["user_id"], r["template_id"]) for r in rows["favorites"]}) == len(rows["favorites"])
    assert all(r["offer_id"] % 20 == 0 for r in rows["transactions"])
    assert offer_row(1, n)["card_name"] == "Radiant Eevee"
    assert template_properties(1)["HP"] == "90"
    assert len(list(make_benchmark_offers(n, 1000))) == 1000
    fav = list(make_benchmark_favorites(n, 1000))
    assert len({(r["user_id"], r["template_id"]) for r in fav}) == 1000
    assert not ({(r["user_id"], r["template_id"]) for r in fav} &
                {(r["user_id"], r["template_id"]) for r in rows["favorites"]})
