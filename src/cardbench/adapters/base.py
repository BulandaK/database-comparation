"""Wspólny interfejs adapterów bazodanowych.

Każdy adapter implementuje 12 metod scenariuszy (c1 … d3). Metoda przyjmuje słownik parametrów
z scenario_params.json i zwraca znormalizowany wynik (listy posortowane, same liczby i teksty),
który musi być identyczny we wszystkich silnikach.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from cardbench.model import Dataset


class Adapter(ABC):
    name: str = "abstract"

    @abstractmethod
    def connect(self) -> None: ...

    @abstractmethod
    def close(self) -> None: ...

    @abstractmethod
    def ping(self) -> str:
        """Wersja serwera – do sprawdzenia połączenia i do opisu środowiska."""

    @abstractmethod
    def load(self, dataset: Dataset) -> dict[str, int]:
        """Utwórz od zera strukturę, załaduj dane, zbuduj indeksy i zapamiętaj stan (migawka).

        Zwraca liczności rekordów po załadowaniu."""

    @abstractmethod
    def restore(self) -> None:
        """Przywróć stan z migawki zrobionej w load() (przed kolejnym scenariuszem modyfikującym)."""

    @abstractmethod
    def counts(self) -> dict[str, int]: ...

    def run(self, scenario_id: str, params: dict) -> object:
        return getattr(self, scenario_id.lower())(params)

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()

    # --- scenariusze -------------------------------------------------------------
    @abstractmethod
    def c1(self, p: dict) -> object: ...
    @abstractmethod
    def c2(self, p: dict) -> object: ...
    @abstractmethod
    def c3(self, p: dict) -> object: ...
    @abstractmethod
    def r1(self, p: dict) -> object: ...
    @abstractmethod
    def r2(self, p: dict) -> object: ...
    @abstractmethod
    def r3(self, p: dict) -> object: ...
    @abstractmethod
    def u1(self, p: dict) -> object: ...
    @abstractmethod
    def u2(self, p: dict) -> object: ...
    @abstractmethod
    def u3(self, p: dict) -> object: ...
    @abstractmethod
    def d1(self, p: dict) -> object: ...
    @abstractmethod
    def d2(self, p: dict) -> object: ...
    @abstractmethod
    def d3(self, p: dict) -> object: ...


def get_adapter(engine: str, **kwargs) -> Adapter:
    if engine == "postgresql":
        from cardbench.adapters.postgres.adapter import PostgresAdapter
        return PostgresAdapter(**kwargs)
    if engine == "redis":
        from cardbench.adapters.redis.adapter import RedisAdapter
        return RedisAdapter(**kwargs)
    raise ValueError(f"Nieznany silnik: {engine}")


ENGINES = ["postgresql", "redis"]
