"""Schemat kluczy Redis.

Dokumenty JSON odpowiadają wierszom tabel; tam, gdzie odczyt tego wymaga, dane są zdenormalizowane
(karta zawiera cechy, nazwę serii i kategorii; oferta zawiera dane wzoru karty).
Relacje 1:N i N:M, po których się nawiguje, są zapisane jako zbiory (Set) lub listy (List).
"""


def category(cid) -> str: return f"category:{cid}"
def card_set(sid) -> str: return f"set:{sid}"
def card(tid) -> str: return f"card:{tid}"
def user(uid) -> str: return f"user:{uid}"
def username(name) -> str: return f"username:{name}"                     # String -> user_id (unikalność)
def email(addr) -> str: return f"email:{addr}"                           # String -> user_id (unikalność)
def owned(oid) -> str: return f"owned:{oid}"
def active_offer(oid) -> str: return f"owned:{oid}:active_offer"         # String -> offer_id (max 1 aktywna)
def collection(cid) -> str: return f"collection:{cid}"
def collection_items(cid) -> str: return f"collection:{cid}:items"       # Set owned_id
def favorites(uid) -> str: return f"favorites:user:{uid}"                # Set template_id
def offer(oid) -> str: return f"offer:{oid}"
def offer_history(oid) -> str: return f"offer_history:{oid}"             # List history_id
def history(hid) -> str: return f"history:{hid}"
def transaction(tid) -> str: return f"transaction:{tid}"

OFFER_INDEX = "idx:offers"
