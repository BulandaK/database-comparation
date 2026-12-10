from app.benchmark import SCENARIOS, run_scenario
from app.data import offer_row, params, owned_tpl, owned_user, tpl_set, RESERVED_OWNED


class FakeBackend:
    engine = "mock"

    def __init__(self, n):
        self.n = n
        self.offers = {i: offer_row(i, n) for i in range(1, n // 5 + 1)}
        self.favorites = {}
        self.owned = {i: {'owned_id': i, 'template_id': owned_tpl(i,n),
                           'owner_id': owned_user(i,n),
                           'card_condition': ['Mint','Near Mint','Good'][i%3]}
                      for i in range(1,n+RESERVED_OWNED+1)}
        self.collections = {i:{'collection_id':i,'collection_name':f'Kolekcja {i}'}
                            for i in range(1,params(n)['users']+1)}
        self.histories = {}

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

    # Pomocnicza implementacja operacji 4.0, bez prawdziwych baz.
    def insert_collections(self,rows):
        for r in rows:self.collections[r['collection_id']] = dict(r)
    def fetch_collection(self,i):return self.collections.get(i)
    def delete_collections(self,ids):
        for i in ids:self.collections.pop(i,None)

    def insert_price_history(self,rows):
        for r in rows:self.histories[r['history_id']]=dict(r)
    def fetch_history(self,i):return self.histories.get(i)
    def delete_price_history(self,ids):
        for i in ids:self.histories.pop(i,None)

    def insert_owned(self,rows):
        for r in rows:self.owned[r['owned_id']]=dict(r)
    def fetch_owned(self,i):return self.owned.get(i)
    def delete_owned(self,ids):
        for i in ids:self.owned.pop(i,None)

    def cheapest_active(self,low,high,limit):
        rows=[(r['price_grosze'],i) for i,r in self.offers.items()
              if r['status']=='active' and low<=r['price_grosze']<=high]
        return [i for _price,i in sorted(rows)[:limit]]
    def list_owner(self,owner_id,limit):
        return sorted(i for i,row in self.owned.items() if row['owner_id']==owner_id)[:limit]
    def list_set_templates(self,set_id,limit):
        return [i for i in range(1,params(self.n)['templates']+1) if tpl_set(i)==set_id][:limit]

    def update_owned_conditions(self,ids,condition):
        for i in ids:self.owned[i]['card_condition']=condition
    def restore_owned_conditions(self,ids):
        for i in ids:self.owned[i]['card_condition']=['Mint','Near Mint','Good'][i%3]
    def rename_collections(self,ids,name):
        for i in ids:self.collections[i]['collection_name']=name
    def restore_collection_names(self,ids):
        for i in ids:self.collections[i]['collection_name']=f'Kolekcja {i}'
    def update_offer_both(self,ids,price,status):
        for i in ids:
            self.offers[i]['price_grosze']=price
            self.offers[i]['status']=status


def test_24_scenariusze_trzy_proby_i_reset():
    n = 5000
    backend = FakeBackend(n)
    baseline = {i: dict(r) for i, r in backend.offers.items()}
    base_owned={i:dict(r) for i,r in backend.owned.items()}
    base_collections={i:dict(r) for i,r in backend.collections.items()}
    assert len(SCENARIOS) == 24
    for sc in SCENARIOS:
        for trial in range(1, 4):
            result = run_scenario(backend, sc, n, trial)
            assert result["weryfikacja"] == "OK"
            assert result["czas_ms"] >= 0
            assert backend.offers == baseline, f"Scenariusz {sc.code} zmienił bazę po próbie"
            assert backend.favorites == {}
            assert backend.owned == base_owned, f'{sc.code} zmienił egzemplarze'
            assert backend.collections == base_collections, f'{sc.code} zmienił kolekcje'
            assert backend.histories == {}, f'{sc.code} pozostawił historię cen' 
