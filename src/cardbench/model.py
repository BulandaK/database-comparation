"""Opis 12 encji modelu (zgodny z tabelami PostgreSQL i plikami JSONL generatora).

Kolejność ENTITIES to kolejność ładowania (najpierw tabele nadrzędne).
Ceny są w groszach (int), daty jako tekst ISO 8601 w UTC.
"""
from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from pathlib import Path

ENTITIES: dict[str, list[str]] = {
    "card_categories": ["category_id", "name"],
    "card_sets": ["set_id", "category_id", "set_name"],
    "card_templates": ["template_id", "set_id", "card_name", "rarity"],
    "card_properties": ["property_id", "template_id", "property_name", "property_value"],
    "users": ["user_id", "username", "email"],
    "owned_cards": ["owned_id", "template_id", "owner_id", "card_condition"],
    "collections": ["collection_id", "user_id", "collection_name"],
    "collection_items": ["collection_item_id", "collection_id", "owned_id"],
    "favorites": ["favorite_id", "user_id", "template_id"],
    "sale_offers": ["offer_id", "owned_id", "seller_id", "price", "status", "created_at"],
    "offer_price_history": ["history_id", "offer_id", "old_price", "new_price", "changed_at"],
    "transactions": ["transaction_id", "offer_id", "buyer_id", "final_price", "bought_at"],
}

CARD_CONDITIONS = ["mint", "near_mint", "excellent", "good", "played", "poor"]
OFFER_STATUSES = ["active", "sold", "cancelled"]


class Dataset:
    """Źródło wierszy dla loaderów: katalog z plikami JSONL albo słownik w pamięci (testy)."""

    def __init__(self, rows: dict[str, list[dict]] | None = None, directory: Path | None = None):
        if (rows is None) == (directory is None):
            raise ValueError("Podaj dokładnie jedno: rows albo directory")
        self._rows = rows
        self.directory = directory

    @classmethod
    def from_dir(cls, directory: Path) -> "Dataset":
        if not (directory / "manifest.json").exists():
            raise FileNotFoundError(f"Brak {directory / 'manifest.json'} – uruchom najpierw `cardbench generate`")
        return cls(directory=directory)

    def rows(self, entity: str) -> Iterator[dict]:
        if self._rows is not None:
            yield from self._rows.get(entity, [])
            return
        path = self.directory / f"{entity}.jsonl"
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    yield json.loads(line)


def write_jsonl(path: Path, rows: Iterable[dict]) -> int:
    count = 0
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
            fh.write("\n")
            count += 1
    return count
