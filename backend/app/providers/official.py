"""Fuentes oficiales colombianas verificadas el 2026-12-22 (ver docs/proveedores.md).

Las tasas llegan en porcentaje EA ("12.3") y se convierten a fracción (0.123). Una fila con valores
imposibles se descarta; si no queda ninguna, la fuente se considera caída (nunca se inventa un dato).
"""
from __future__ import annotations

import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

from app.providers import socrata
from app.providers.base import FetchResult, Provider, ProviderError

# subcuenta de la SFC → (clave del plazo, días mínimos, días máximos, texto).
# La subcuenta 40 se excluye: la fuente la rotula «A 30 DIAS», igual que la 10, y no se puede saber cuál es.
CDT_TERMS: dict[str, tuple[str, int, int, str]] = {
    "10": ("30", 30, 30, "30 días"),
    "20": ("31-44", 31, 44, "31 a 44 días"),
    "30": ("45", 45, 45, "45 días"),
    "50": ("60", 46, 60, "60 días"),
    "60": ("61-89", 61, 89, "61 a 89 días"),
    "70": ("90", 90, 90, "90 días"),
    "80": ("91-119", 91, 119, "91 a 119 días"),
    "90": ("120", 120, 120, "120 días"),
    "100": ("121-179", 121, 179, "121 a 179 días"),
    "110": ("180", 180, 180, "180 días"),
    "120": ("181-359", 181, 359, "181 a 359 días"),
    "130": ("360", 360, 366, "360 días"),
    "140": ("361+", 367, 3650, "más de 360 días"),
}
TERM_LABELS = {v[0]: v[3] for v in CDT_TERMS.values()}


def term_for_days(days: int) -> str | None:
    """Rango oficial que corresponde a un plazo en días (365 días se compara con el de 360)."""
    for key, lo, hi, _ in CDT_TERMS.values():
        if lo <= days <= hi:
            return key
    return None


def _day(text: str) -> date:
    return date.fromisoformat(text[:10])


def _pct(value) -> float | None:
    try:
        n = float(value) / 100
    except (TypeError, ValueError):
        return None
    return n if -1 < n < 5 else None


def _num(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class SfcCdtRates(Provider):
    key = "sfc_cdt"
    label = "Tasas de captación de CDT (Superintendencia Financiera)"
    dataset = "axk9-g2nh"
    info_url = socrata.dataset_page(dataset)
    every_days = 3
    max_age_days = 14
    window_days = 7

    def ping(self) -> bool:
        return bool(socrata.query(self.dataset, {"$select": "fechacorte", "$limit": "1"}))

    def fetch(self, today: date) -> FetchResult:
        since = today - timedelta(days=21)
        rows = socrata.query(
            self.dataset,
            {
                "$select": "fechacorte,tipoentidad,codigoentidad,nombreentidad,subcuenta,tasa,monto",
                "$where": f"uca='1' and fechacorte >= '{since.isoformat()}T00:00:00'",
                "$order": "fechacorte DESC",
                "$limit": "20000",
            },
        )
        return self.parse(rows)

    def parse(self, rows: list[dict]) -> FetchResult:
        """Promedios ponderados por monto de los últimos 7 días con datos, por plazo: del sistema y por entidad."""
        clean = []
        for r in rows:
            term = CDT_TERMS.get(str(r.get("subcuenta")))
            rate, amount = _pct(r.get("tasa")), _num(r.get("monto"))
            if term is None or rate is None or not amount or amount <= 0 or not 0 < rate < 1:
                continue
            clean.append((_day(r["fechacorte"]), int(r["tipoentidad"]), int(r["codigoentidad"]), r.get("nombreentidad"), term[0], rate, amount))
        if not clean:
            raise ProviderError("La Superintendencia Financiera no publicó tasas de CDT en las últimas semanas")
        as_of = max(c[0] for c in clean)
        start = as_of - timedelta(days=self.window_days - 1)
        acc: dict[tuple, list] = defaultdict(lambda: [0.0, 0.0, None])
        for day, etype, code, name, term, rate, amount in clean:
            if day < start:
                continue
            for k in (("sistema", 0, 0, term), ("entidad", etype, code, term)):
                acc[k][0] += rate * amount
                acc[k][1] += amount
                acc[k][2] = name if k[0] == "entidad" else None
        out = [
            {
                "scope": scope, "entity_type": etype, "entity_code": code, "entity_name": (name or "")[:200] or None,
                "term_key": term, "rate_ea": round(num / den, 6), "amount_cop": round(den * 1000, 2), "window_start": start,
            }
            for (scope, etype, code, term), (num, den, name) in acc.items()
        ]
        return FetchResult(as_of, "Superintendencia Financiera de Colombia – tasas de captación (datos.gov.co)", self.info_url, out)


ENTITY_TYPES = {
    1: "Banco", 2: "Corporación financiera", 4: "Compañía de financiamiento", 5: "Sociedad fiduciaria",
    32: "Cooperativa financiera", 85: "Comisionista de bolsa", 128: "Sociedad de depósitos electrónicos (SEDPE)",
}
_CUT = re.compile(
    r"(,|\(| y/o | o simplemente| pudi[eé]ndo| no obstante| podr[áa]| y podr[áa]| pero | quien | que | cuya | la cual| usar[áa]| es la denominaci[óo]n"
    r"| y en | y utilizar[áa]|\s*sigla:? | o BANCO DAVIVIENDA$| o MUNDO MUJER).*$",
    re.IGNORECASE | re.DOTALL,
)
_LEGAL = re.compile(r"[\s,.\-]+(s\.?\s?a\.?s?\.?|sigla)\s*$", re.IGNORECASE)


def short_name(official: str) -> str:
    """Nombre corto legible a partir de la razón social completa."""
    text = _CUT.sub("", " ".join(official.split())).strip(" .,-")
    text = re.sub(r"\bS\.\s?A\.?(?=\s|$)", "", text)
    text = " ".join(_LEGAL.sub("", text).split()).strip(" .,-")
    return (text or official)[:160]


class SfcEntities(Provider):
    """Entidades vigiladas. No se guardan los datos personales del conjunto (representante, correo)."""

    key = "sfc_entidades"
    label = "Entidades vigiladas (Superintendencia Financiera)"
    dataset = "sr9n-792w"
    info_url = socrata.dataset_page(dataset)
    every_days = 7
    max_age_days = 45

    def ping(self) -> bool:
        return bool(socrata.query(self.dataset, {"$select": "cod_entidad", "$limit": "1"}))

    def fetch(self, today: date) -> FetchResult:
        types = ",".join(f"'{t}'" for t in ENTITY_TYPES)
        rows = socrata.query(
            self.dataset,
            {"$select": "tipo_entidad,cod_entidad,razon_social,uripaginaweb", "$where": f"tipo_entidad in ({types})", "$limit": "2000"},
        )
        return self.parse(rows, today)

    def parse(self, rows: list[dict], today: date) -> FetchResult:
        out = []
        for r in rows:
            try:
                etype, code = int(r["tipo_entidad"]), int(r["cod_entidad"])
            except (KeyError, ValueError):
                continue
            name = " ".join(str(r.get("razon_social") or "").split())
            if etype not in ENTITY_TYPES or not name:
                continue
            web = str(r.get("uripaginaweb") or "").strip().split(" ")[0].lower()
            out.append(
                {
                    "entity_type": etype, "entity_code": code, "type_name": ENTITY_TYPES[etype], "sfc_name": name,
                    "display_name": short_name(name), "website": web if re.fullmatch(r"www\.[a-z0-9.\-]+", web) else None,
                }
            )
        if len(out) < 20:  # una lista casi vacía dejaría como «no vigiladas» a entidades que sí lo son
            raise ProviderError("La lista de entidades vigiladas llegó incompleta")
        return FetchResult(today, "Superintendencia Financiera de Colombia – entidades vigiladas (datos.gov.co)", self.info_url, out)


class FogafinEntities(Provider):
    key = "fogafin"
    label = "Entidades inscritas en Fogafín"
    dataset = "j54b-d3i3"
    info_url = socrata.dataset_page(dataset)
    every_days = 7
    max_age_days = 45

    def ping(self) -> bool:
        return bool(socrata.query(self.dataset, {"$limit": "1"}))

    def fetch(self, today: date) -> FetchResult:
        return self.parse(socrata.query(self.dataset, {"$limit": "1000"}), today)

    def parse(self, rows: list[dict], today: date) -> FetchResult:
        out = []
        for r in rows:
            try:
                etype, code = int(r["codigo_tipo_entidad_de_la"]), int(r["codigo_entidad_de_la"])
            except (KeyError, ValueError):
                continue
            name = " ".join(str(r.get("nombre_entidad_de_la") or "").split())
            if code == 0 or not name:  # código 0 = aún sin asignar; no se puede cruzar con la SFC
                continue
            try:
                registered = datetime.strptime(str(r.get("fecha_de_inscripcion_a_fogafin")), "%d/%m/%Y").date()
            except ValueError:
                registered = None
            out.append({"entity_type": etype, "entity_code": code, "fogafin_name": name, "registered_on": registered})
        if len(out) < 20:
            raise ProviderError("La lista de Fogafín llegó incompleta")
        return FetchResult(today, "Fogafín – entidades inscritas (datos.gov.co)", self.info_url, out)


class LiquidityFunds(Provider):
    key = "fic"
    label = "Rentabilidad de fondos de inversión colectiva (Superintendencia Financiera)"
    dataset = "qhpu-8ixx"
    info_url = socrata.dataset_page(dataset)
    every_days = 7
    max_age_days = 14
    subtypes = ("FIC DE MERCADO MONETARIO", "FIC DE TIPO GENERAL")
    history_years = 3

    def ping(self) -> bool:
        return bool(socrata.query(self.dataset, {"$select": "fecha_corte", "$limit": "1"}))

    def fetch(self, today: date) -> FetchResult:
        since = today - timedelta(days=21)
        latest = socrata.query(
            self.dataset, {"$select": "max(fecha_corte) as d", "$where": f"fecha_corte >= '{since.isoformat()}T00:00:00'"}
        )
        if not latest or not latest[0].get("d"):
            raise ProviderError("La Superintendencia Financiera no publicó datos de fondos en las últimas semanas")
        subtypes = ",".join(f"'{s}'" for s in self.subtypes)
        rows = socrata.query(
            self.dataset, {"$where": f"fecha_corte = '{latest[0]['d']}' and nombre_subtipo_patrimonio in ({subtypes})", "$limit": "5000"}
        )
        return self.parse(rows)

    def parse(self, rows: list[dict]) -> FetchResult:
        out = []
        for r in rows:
            try:
                item = {
                    "entity_type": int(r["tipo_entidad"]), "entity_code": int(r["codigo_entidad"]),
                    "entity_name": " ".join(r["nombre_entidad"].split())[:250], "fund_code": int(r["codigo_negocio"]),
                    "compartment": int(r["principal_compartimento"]), "participation": int(r["tipo_participacion"]),
                    "name": " ".join(r["nombre_patrimonio"].split())[:300], "subtype": r["nombre_subtipo_patrimonio"],
                }
            except (KeyError, ValueError):
                continue
            investors = _num(r.get("numero_inversionistas"))
            item.update(
                fund_value_cop=_num(r.get("valor_fondo_cierre_dia_t")), investors=int(investors) if investors is not None else None,
                return_monthly=_pct(r.get("rentabilidad_mensual")), return_semester=_pct(r.get("rentabilidad_semestral")),
                return_annual=_pct(r.get("rentabilidad_anual")),
            )
            if (item["fund_value_cop"] or 0) > 0:
                out.append(item)
        if not out:
            raise ProviderError("No llegaron datos de fondos")
        return FetchResult(
            max(_day(r["fecha_corte"]) for r in rows),
            "Superintendencia Financiera de Colombia – rentabilidad de FIC (datos.gov.co)", self.info_url, out,
        )

    def history(self, ref: dict, until: date) -> list[tuple[date, float]]:
        """Valor diario de la unidad de una participación. Se pide por años y en paralelo: la fuente es lenta."""
        base = " and ".join(
            f"{col}='{int(ref[k])}'"
            for col, k in (("tipo_entidad", "entity_type"), ("codigo_entidad", "entity_code"), ("codigo_negocio", "fund_code"),
                           ("principal_compartimento", "compartment"), ("tipo_participacion", "participation"))
        )

        def year(i: int) -> list[dict]:
            hi, lo = until - timedelta(days=365 * i), until - timedelta(days=365 * (i + 1))
            return socrata.query(
                self.dataset,
                {
                    "$select": "fecha_corte,valor_unidad_operaciones",
                    "$where": f"{base} and fecha_corte > '{lo.isoformat()}T00:00:00' and fecha_corte <= '{hi.isoformat()}T00:00:00'",
                    "$order": "fecha_corte", "$limit": "400",
                },
            )

        with ThreadPoolExecutor(self.history_years) as pool:
            rows = [r for part in pool.map(year, range(self.history_years)) for r in part]
        values = {_day(r["fecha_corte"]): _num(r.get("valor_unidad_operaciones")) for r in rows}
        return sorted((d, v) for d, v in values.items() if v and v > 0)


class Trm(Provider):
    key = "trm"
    label = "TRM – tasa representativa del mercado (Superintendencia Financiera)"
    dataset = "32sa-8pi3"
    info_url = socrata.dataset_page(dataset)
    every_days = 1
    max_age_days = 5

    def ping(self) -> bool:
        return bool(socrata.query(self.dataset, {"$limit": "1"}))

    def fetch(self, today: date) -> FetchResult:
        return self.parse(socrata.query(self.dataset, {"$order": "vigenciadesde DESC", "$limit": "10"}), today)

    def parse(self, rows: list[dict], today: date) -> FetchResult:
        """La TRM puede publicarse con vigencia futura (fines de semana): se toma la que rige hoy."""
        valid = []
        for r in rows:
            value = _num(r.get("valor"))
            if value is None or not 500 < value < 20000:
                continue
            start = _day(r["vigenciadesde"])
            if start <= today:
                valid.append((start, _day(r.get("vigenciahasta") or r["vigenciadesde"]), value))
        if not valid:
            raise ProviderError("No llegó una TRM vigente")
        start, end, value = max(valid)
        as_of = min(max(start, end), today)
        return FetchResult(as_of, "TRM – Superintendencia Financiera (datos.gov.co)", self.info_url, [{"as_of": start, "value": value}])


PROVIDERS: dict[str, Provider] = {p.key: p for p in (SfcCdtRates(), SfcEntities(), FogafinEntities(), LiquidityFunds(), Trm())}
