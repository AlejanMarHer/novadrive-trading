"""Estrategias del laboratorio especulativo: solo al alza (sin cortos ni apalancamiento) y con reglas fijas y versionadas.

Todo se decide con velas ya cerradas: el valor en la posición `i` usa únicamente datos hasta el cierre de `i`.
Si cambias una regla, sube VERSION: las señales y las pruebas guardadas quedan ligadas a su versión.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from itertools import product

from app.quant import indicators as ind

VERSION = 1
TIMEFRAMES = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14_400, "1d": 86_400}  # segundos
WARMUP = 210  # velas para que la media de 200 exista
VALID_BARS = 3  # una señal deja de ser vigente después de estas velas


@dataclass
class Bars:
    """Velas cerradas y seguidas, de la más vieja a la más nueva. `t` es la apertura en segundos UTC."""

    t: list[int]
    o: list[float]
    h: list[float]
    l: list[float]  # noqa: E741
    c: list[float]
    v: list[float]

    def __post_init__(self):
        self._memo: dict = {}

    def __len__(self) -> int:
        return len(self.t)

    def get(self, name: str, *args) -> ind.Line:
        """Indicadores calculados una sola vez por serie."""
        key = (name, *args)
        if key not in self._memo:
            self._memo[key] = _COMPUTE[name](self, *args)
        return self._memo[key]


_COMPUTE: dict[str, Callable] = {
    "ema": lambda b, n: ind.ema(b.c, n),
    "rsi": lambda b: ind.rsi(b.c),
    "atr": lambda b: ind.atr(b.h, b.l, b.c),
    "adx": lambda b: ind.adx(b.h, b.l, b.c),
    "top": lambda b, n: ind.rolling_max(b.h, n),
    "volume": lambda b: ind.sma(b.v, 20),
}


@dataclass(frozen=True)
class Setup:
    """Una entrada hipotética detectada al cierre de una vela."""

    index: int
    price: float
    stop: float
    target: float


Params = dict[str, float]


def _trend(b: Bars, i: int, p: Params) -> bool:
    """La media corta cruza hacia arriba a la larga, con tendencia de fondo y fuerza."""
    fast, slow = b.get("ema", p["fast"]), b.get("ema", p["slow"])
    return fast[i - 1] <= slow[i - 1] and fast[i] > slow[i] and b.c[i] > b.get("ema", 200)[i] and b.get("adx")[i] >= 20


def _breakout(b: Bars, i: int, p: Params) -> bool:
    """El cierre supera el máximo de las velas anteriores, con más volumen que lo normal."""
    return b.c[i] > b.get("top", p["lookback"])[i - 1] and b.v[i] > 1.2 * b.get("volume")[i]


def _pullback(b: Bars, i: int, p: Params) -> bool:
    """Dentro de una subida de fondo, el precio descansó y empieza a recuperarse."""
    r, slow = b.get("rsi"), b.get("ema", 200)[i]
    return b.c[i] > slow and b.get("ema", 50)[i] > slow and r[i - 1] < p["dip"] <= r[i]


@dataclass(frozen=True)
class Strategy:
    key: str
    rule: Callable[[Bars, int, Params], bool]
    options: dict[str, list]
    max_bars: int  # si no llegó ni al objetivo ni a la salida, se cierra después de estas velas

    def grid(self) -> list[Params]:
        out = []
        for combo in product(*self.options.values()):
            p: Params = {}
            for name, value in zip(self.options, combo):
                p.update(value if isinstance(value, dict) else {name: value})
            out.append(p)
        return out


STRATEGIES = {
    s.key: s
    for s in (
        Strategy("tendencia", _trend, {"emas": [{"fast": 20, "slow": 50}, {"fast": 10, "slow": 30}], "stop_atr": [2.0, 3.0], "reward": [2.0, 3.0]}, 80),
        Strategy("ruptura", _breakout, {"lookback": [20, 55], "stop_atr": [2.0, 3.0], "reward": [2.0, 3.0]}, 60),
        Strategy("retroceso", _pullback, {"dip": [40, 45], "stop_atr": [2.0, 3.0], "reward": [1.5, 2.5]}, 40),
    )
}


def default_params(strategy: str) -> Params:
    return STRATEGIES[strategy].grid()[0]


@dataclass(frozen=True)
class Costs:
    """Fracciones por operación: lo que cobra la plataforma y lo que se pierde porque el precio se mueve al operar."""

    commission: float = 0.001
    slippage: float = 0.0005
    max_share: float = 0.25  # parte máxima del riesgo que pueden comerse los costos de entrar y salir

    @property
    def round_trip(self) -> float:
        return 2 * (self.commission + self.slippage)


def setup_at(b: Bars, i: int, strategy: Strategy, p: Params, costs: Costs) -> Setup | None:
    if i < WARMUP or not strategy.rule(b, i, p):
        return None
    price, distance = b.c[i], p["stop_atr"] * b.get("atr")[i]
    if not 0 < distance < price or costs.round_trip * price > costs.max_share * distance:
        return None  # el movimiento esperado no alcanza para pagar los costos
    return Setup(i, price, price - distance, price + p["reward"] * distance)


def find_setups(b: Bars, strategy: Strategy, p: Params, costs: Costs) -> dict[int, Setup]:
    found = (setup_at(b, i, strategy, p, costs) for i in range(WARMUP, len(b)))
    return {s.index: s for s in found if s}


def reading(b: Bars) -> dict:
    """Lectura educativa de la última vela cerrada. Describe lo que hay; no pronostica."""
    i, price = len(b) - 1, b.c[-1]
    atr, adx, rsi = b.get("atr")[i], b.get("adx")[i], b.get("rsi")[i]
    ema20, ema50, ema200 = (b.get("ema", n)[i] for n in (20, 50, 200))
    line, signal = ind.macd(b.c)
    low, mid, up = ind.bollinger(b.c)
    recent = 160
    points = ind.pivots(b.h[-recent:], b.l[-recent:])
    shape = ind.structure(points)
    moves = [a / c for a, c in zip(b.get("atr")[-recent:], b.c[-recent:]) if a]
    calm = sum(m <= atr / price for m in moves) / len(moves)
    average = b.get("volume")[i]
    above = price > ema50 > ema200
    below = price < ema50 < ema200
    direction = "alcista" if above and shape != "bajista" else "bajista" if below and shape != "alcista" else "lateral"
    return {
        "price": price, "direction": direction, "structure": shape,
        "strength": "fuerte" if adx >= 25 else "moderada" if adx >= 20 else "debil", "adx": round(adx, 1),
        "ema20": ema20, "ema50": ema50, "ema200": ema200, "sma20": mid[i],
        "rsi": round(rsi, 1), "rsi_state": "alto" if rsi >= 70 else "bajo" if rsi <= 30 else "normal",
        "macd": line[i], "macd_signal": signal[i], "momentum": "sube" if line[i] > signal[i] else "baja",
        "atr": atr, "atr_pct": round(atr / price, 5), "volatility": "alta" if calm >= 0.8 else "baja" if calm <= 0.2 else "normal",
        "band_low": low[i], "band_high": up[i], "band": "arriba" if price > up[i] else "abajo" if price < low[i] else "dentro",
        "volume_ratio": round(b.v[i] / average, 2) if average else None,
        **ind.levels(points, price, atr),
    }
