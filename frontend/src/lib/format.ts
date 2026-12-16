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
