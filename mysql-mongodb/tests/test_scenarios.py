from app.benchmark import SCENARIOS, run_scenario
from app.data import offer_row


class FakeBackend:
    engine = "mock"

    def __init__(self, n):
        self.n = n
        self.offers = {i: offer_row(i, n) for i in range(1, n // 5 + 1)}
        self.favorites = {}

    def insert_favorites(self, rows):
        for r in rows:
            assert r["favorite_id"] not in self.favorites
            self.favorites[r["favorite_id"]] = dict(r)

    def fetch_favorite(self, i):
        return self.favorites.get(i)

    def delete_favorites(self, ids):
        for i in ids:
            self.favorites.pop(i, None)

    def insert_offers(self, rows):
        for row in rows:
            if row["offer_id"] in self.offers:
                raise ValueError("duplikat")
            self.offers[row["offer_id"]] = dict(row)

    def fetch_offer(self, i):
        row = self.offers.get(i)
        return None if row is None else dict(row)

    def list_seller(self, seller, limit):
        return sorted(i for i, row in self.offers.items() if row["seller_id"] == seller)[:limit]

    def count_filtered(self, category_id, low, high):
        return sum(1 for row in self.offers.values() if row["category_id"] == category_id
                   and row["status"] == "active" and low <= row["price_grosze"] <= high)

    def update_price(self, ids, price):
        for i in ids:
            self.offers[i]["price_grosze"] = price

    def update_status(self, ids, status):
        for i in ids:
            self.offers[i]["status"] = status

    def restore_base_offers(self, ids, n):
        for i in ids:
            self.offers[i] = offer_row(i, n)

    def delete_offers(self, ids):
        for i in ids:
            self.offers.pop(i, None)


def test_12_scenariuszy_trzy_proby_i_reset():
    n = 5000
    backend = FakeBackend(n)
    baseline = {i: dict(r) for i, r in backend.offers.items()}
    assert len(SCENARIOS) == 12
    for sc in SCENARIOS:
        for trial in range(1, 4):
            result = run_scenario(backend, sc, n, trial)
            assert result["weryfikacja"] == "OK"
            assert result["czas_ms"] >= 0
            assert backend.offers == baseline, f"Scenariusz {sc.code} zmienił bazę po próbie"
            assert backend.favorites == {}
