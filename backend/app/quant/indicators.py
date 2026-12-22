"""Indicadores técnicos en Python puro. Cada función devuelve una lista del mismo largo que la entrada;
`None` significa que todavía no hay datos suficientes. Fórmulas clásicas (suavizado de Wilder en RSI, ATR y ADX),
comprobadas contra valores de referencia en tests/test_indicators.py."""
from __future__ import annotations

import math
from collections import deque

Line = list[float | None]


def sma(x: list[float], n: int) -> Line:
    out: Line = [None] * len(x)
    total = 0.0
    for i, v in enumerate(x):
        total += v - (x[i - n] if i >= n else 0.0)
        if i >= n - 1:
            out[i] = total / n
    return out


def ema(x: list[float], n: int, start: int = 0) -> Line:
    """Arranca con el promedio simple de los primeros `n` valores desde `start`."""
    out: Line = [None] * len(x)
    if len(x) < start + n:
        return out
    k, prev = 2 / (n + 1), sum(x[start : start + n]) / n
    out[start + n - 1] = prev
    for i in range(start + n, len(x)):
        prev += k * (x[i] - prev)
        out[i] = prev
    return out


def rsi(close: list[float], n: int = 14) -> Line:
    out: Line = [None] * len(close)
    if len(close) <= n:
        return out
    moves = [b - a for a, b in zip(close, close[1:])]
    up, down = sum(max(m, 0) for m in moves[:n]) / n, sum(max(-m, 0) for m in moves[:n]) / n
    for i in range(n, len(close)):
        if i > n:
            m = moves[i - 1]
            up, down = (up * (n - 1) + max(m, 0)) / n, (down * (n - 1) + max(-m, 0)) / n
        out[i] = 100 * up / (up + down) if up + down else 50.0
    return out


def macd(close: list[float], fast: int = 12, slow: int = 26, signal: int = 9) -> tuple[Line, Line]:
    """Línea MACD y su señal. Ambas medias empiezan en el mismo punto, como en las tablas de referencia."""
    a, b = ema(close, fast, slow - fast), ema(close, slow)
    line: Line = [x - y if x is not None and y is not None else None for x, y in zip(a, b)]
    if len(close) < slow + signal - 1:
        return line, [None] * len(close)
    return line, ema([v or 0.0 for v in line], signal, slow - 1)


def true_range(high: list[float], low: list[float], close: list[float]) -> list[float]:
    """El primero no tiene cierre anterior: es solo máximo menos mínimo."""
    return [high[0] - low[0]] + [max(h, c) - min(lo, c) for h, lo, c in zip(high[1:], low[1:], close)] if high else []


def atr(high: list[float], low: list[float], close: list[float], n: int = 14) -> Line:
    """Rango promedio: cuánto se mueve el precio en una vela típica."""
    out: Line = [None] * len(close)
    if len(close) <= n:
        return out
    tr = true_range(high, low, close)
    prev = sum(tr[1 : n + 1]) / n
    out[n] = prev
    for i in range(n + 1, len(close)):
        prev = (prev * (n - 1) + tr[i]) / n
        out[i] = prev
    return out


def bollinger(close: list[float], n: int = 20, k: float = 2.0) -> tuple[Line, Line, Line]:
    """Banda inferior, media y banda superior (desviación poblacional)."""
    mid = sma(close, n)
    low: Line = [None] * len(close)
    up: Line = [None] * len(close)
    for i in range(n - 1, len(close)):
        m = mid[i]
        sd = math.sqrt(sum((v - m) ** 2 for v in close[i - n + 1 : i + 1]) / n)
        low[i], up[i] = m - k * sd, m + k * sd
    return low, mid, up


def adx(high: list[float], low: list[float], close: list[float], n: int = 14) -> Line:
    """Fuerza de la tendencia (0 a 100), sin decir hacia dónde va."""
    size = len(close)
    out: Line = [None] * size
    if size < 2 * n:
        return out
    tr = true_range(high, low, close)
    s_tr = s_up = s_down = total = 0.0
    prev = None
    for i in range(1, size):
        up, down = high[i] - high[i - 1], low[i - 1] - low[i]
        dm_up, dm_down = (up if up > down and up > 0 else 0.0), (down if down > up and down > 0 else 0.0)
        if i < n:
            s_tr, s_up, s_down = s_tr + tr[i], s_up + dm_up, s_down + dm_down
            continue
        s_tr, s_up, s_down = s_tr - s_tr / n + tr[i], s_up - s_up / n + dm_up, s_down - s_down / n + dm_down
        both = s_up + s_down
        dx = 100 * abs(s_up - s_down) / both if both and s_tr else 0.0
        if i < 2 * n - 1:
            total += dx
        elif prev is None:
            prev = (total + dx) / n
        else:
            prev = (prev * (n - 1) + dx) / n
        out[i] = prev
    return out


def rolling_max(x: list[float], n: int) -> Line:
    """Máximo de las últimas `n` velas, incluida la actual."""
    out: Line = [None] * len(x)
    q: deque[int] = deque()
    for i, v in enumerate(x):
        while q and x[q[-1]] <= v:
            q.pop()
        q.append(i)
        if q[0] <= i - n:
            q.popleft()
        if i >= n - 1:
            out[i] = x[q[0]]
    return out


def rolling_min(x: list[float], n: int) -> Line:
    return [None if v is None else -v for v in rolling_max([-v for v in x], n)]


def pivots(high: list[float], low: list[float], side: int = 3) -> list[tuple[int, str, float]]:
    """Picos («alto») y valles («bajo») confirmados: superan a las `side` velas de cada lado."""
    out = []
    for i in range(side, len(high) - side):
        h, lo = high[i], low[i]
        if h == max(high[i - side : i + side + 1]) and h > high[i - 1]:
            out.append((i, "alto", h))
        if lo == min(low[i - side : i + side + 1]) and lo < low[i - 1]:
            out.append((i, "bajo", lo))
    return out


def structure(points: list[tuple[int, str, float]]) -> str:
    """alcista: picos y valles cada vez más altos; bajista: cada vez más bajos; lateral: lo demás."""
    highs, lows = [p for _, k, p in points if k == "alto"][-2:], [p for _, k, p in points if k == "bajo"][-2:]
    if len(highs) < 2 or len(lows) < 2:
        return "lateral"
    if highs[1] > highs[0] and lows[1] > lows[0]:
        return "alcista"
    return "bajista" if highs[1] < highs[0] and lows[1] < lows[0] else "lateral"


def levels(points: list[tuple[int, str, float]], price: float, tolerance: float, keep: int = 2) -> dict[str, list[dict]]:
    """Zonas donde el precio ya frenó varias veces. Agrupa picos y valles a menos de `tolerance` de distancia."""
    groups: list[list[float]] = []
    for p in sorted(p for _, _, p in points):
        if groups and p - groups[-1][0] <= tolerance:
            groups[-1].append(p)
        else:
            groups.append([p])
    zones = [{"price": sum(g) / len(g), "touches": len(g)} for g in groups if len(g) >= 2]
    below = [z for z in zones if z["price"] < price]
    above = [z for z in zones if z["price"] >= price]
    return {"support": below[::-1][:keep], "resistance": above[:keep]}
