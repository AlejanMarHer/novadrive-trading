"""Interfaz común de las fuentes: fetch(), health(), rate_limit_status() y classify_freshness()."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date

VIGENTE = "vigente"
DESACTUALIZADA = "desactualizada"
NO_DISPONIBLE = "no_disponible"


class ProviderError(Exception):
    """Falla de una fuente externa. El mensaje es apto para mostrarse: nunca incluye claves."""


@dataclass(frozen=True)
class FetchResult:
    as_of: date  # fecha del dato, no de la consulta
    source: str
    source_url: str
    rows: list[dict] = field(default_factory=list)


def classify(as_of: date | None, today: date, max_age_days: int) -> str:
    if as_of is None:
        return NO_DISPONIBLE
    return VIGENTE if (today - as_of).days <= max_age_days else DESACTUALIZADA


class Provider(ABC):
    key: str
    label: str
    info_url: str
    every_days: int  # cada cuánto se consulta
    max_age_days: int  # antigüedad a partir de la cual el dato bloquea lo que dependa de él

    @abstractmethod
    def fetch(self, today: date) -> FetchResult: ...

    def health(self) -> bool:
        """Consulta mínima para saber si la fuente responde."""
        try:
            return self.ping()
        except ProviderError:
            return False

    @abstractmethod
    def ping(self) -> bool: ...

    def rate_limit_status(self) -> dict:
        return {"limited": None, "note": "La fuente no informa un cupo."}

    def classify_freshness(self, as_of: date | None, today: date) -> str:
        return classify(as_of, today, self.max_age_days)
