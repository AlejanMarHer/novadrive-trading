// Formato de montos y tasas para Colombia. Solo presentación: los cálculos los hace el backend.

export function formatCOP(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = Math.round(Number(value));
  if (!Number.isFinite(n)) return "—";
  const abs = Math.abs(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${n < 0 ? "-" : ""}$${abs}`;
}

export function formatPct(fraction: number | string | null | undefined, decimals = 1): string {
  if (fraction === null || fraction === undefined || fraction === "") return "—";
  const n = Number(fraction) * 100;
  if (!Number.isFinite(n)) return "—";
  return `${n.toFixed(decimals).replace(".", ",")} %`;
}

/** "2.400.000" o "$ 2.400.000" → 2400000. Acepta coma decimal. Devuelve null si no es un número. */
export function parseMoney(text: string): number | null {
  const clean = text.replace(/[$\s]/g, "").replace(/\./g, "").replace(",", ".");
  if (clean === "") return null;
  const n = Number(clean);
  return Number.isFinite(n) ? n : null;
}

/** "28,5" (porcentaje) → 0.285 */
export function parsePct(text: string): number | null {
  const clean = text.replace(/[%\s]/g, "").replace(",", ".");
  if (clean === "") return null;
  const n = Number(clean);
  return Number.isFinite(n) ? n / 100 : null;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${y}`;
}

/** Fecha de hoy en el dispositivo (AAAA-MM-DD). `toISOString` daría la fecha de mañana en la noche colombiana. */
export function localToday(now = new Date()): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}`;
}

/** Fecha y hora locales: "22/12/2026, 3:05 p. m." */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("es-CO", { day: "2-digit", month: "2-digit", year: "numeric", hour: "numeric", minute: "2-digit" });
}

/** Dólares con dos decimales: "US$ 1.234,50", con espacio fijo para que no se parta en dos líneas. */
export function formatUSD(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const [int, dec] = Math.abs(value).toFixed(2).split(".");
  return `${value < 0 ? "-" : ""}US$\u00a0${int.replace(/\B(?=(\d{3})+(?!\d))/g, ".")},${dec}`;
}

/** Cantidades largas en pesos o dólares para ejes: 1500000 → "$1,5 M". */
export function formatShort(value: number): string {
  const n = value / 1_000_000;
  return `$${n.toFixed(n < 10 && n % 1 ? 1 : 0).replace(".", ",")} M`;
}
