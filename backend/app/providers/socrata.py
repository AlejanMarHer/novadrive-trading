"""Cliente mínimo de datos.gov.co (Socrata). Conjuntos públicos, sin clave; licencia CC BY-SA 4.0."""
from __future__ import annotations

import time

import httpx

from app.providers.base import ProviderError

BASE = "https://www.datos.gov.co/resource"
TIMEOUT = httpx.Timeout(25.0, connect=10.0)
RETRY_STATUS = {429, 500, 502, 503, 504}


def dataset_page(dataset: str) -> str:
    return f"https://www.datos.gov.co/d/{dataset}"


def query(dataset: str, params: dict[str, str], *, attempts: int = 2, client: httpx.Client | None = None) -> list[dict]:
    """Ejecuta una consulta SoQL. Reintenta una vez los errores pasajeros."""
    own = client is None
    client = client or httpx.Client(timeout=TIMEOUT, headers={"User-Agent": "investment-intelligence/1.0", "Accept": "application/json"})
    try:
        last = "sin respuesta"
        for i in range(attempts):
            if i:
                time.sleep(1.0)
            try:
                res = client.get(f"{BASE}/{dataset}.json", params=params)
            except httpx.HTTPError as exc:
                last = f"sin conexión ({type(exc).__name__})"
                continue
            if res.status_code in RETRY_STATUS:
                last = f"respondió {res.status_code}"
                continue
            if res.status_code != 200:
                raise ProviderError(f"datos.gov.co respondió {res.status_code}")
            try:
                data = res.json()
            except ValueError as exc:
                raise ProviderError("datos.gov.co no devolvió datos en el formato esperado") from exc
            if not isinstance(data, list):
                raise ProviderError("datos.gov.co no devolvió datos en el formato esperado")
            return data
        raise ProviderError(f"datos.gov.co no está disponible: {last}")
    finally:
        if own:
            client.close()
