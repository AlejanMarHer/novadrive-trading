/** Cierre de sesión por inactividad. La preferencia y la última actividad viven solo en este dispositivo. */
export const IDLE_OPTIONS = [
  { minutes: 30, label: "30 minutos" },
  { minutes: 8 * 60, label: "8 horas" },
  { minutes: 7 * 24 * 60, label: "7 días" },
];
export const DEFAULT_IDLE = 8 * 60;
const LAST = "iia-actividad";
const PREF = "iia-inactividad";

export function idleMinutes(raw: string | null): number {
  const n = Number(raw);
  return IDLE_OPTIONS.some((o) => o.minutes === n) ? n : DEFAULT_IDLE;
}

export function isIdle(last: string | null, minutes: number, now: number): boolean {
  const at = Number(last);
  return Boolean(last) && Number.isFinite(at) && now - at > minutes * 60_000;
}

export const getIdleMinutes = () => idleMinutes(localStorage.getItem(PREF));
export const setIdleMinutes = (m: number) => localStorage.setItem(PREF, String(m));
export const markActivity = () => localStorage.setItem(LAST, String(Date.now()));
export const forgetActivity = () => localStorage.removeItem(LAST);
export const sessionIsIdle = () => isIdle(localStorage.getItem(LAST), getIdleMinutes(), Date.now());
