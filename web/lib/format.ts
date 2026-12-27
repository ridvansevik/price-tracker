import type { Product } from "./types";

const nf = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 2 });
const nf0 = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 0 });

export const num = (x: number) => nf.format(x);
export const TL = (x: number | null | undefined) => (x == null ? "—" : `${nf.format(x)} TL`);
/** Büyük fiyatlarda kuruş gürültüdür; 1.000 TL üstünde gösterilmez. */
export const whole = (x: number) => (x >= 1000 ? nf0.format(x) : nf.format(x));

export function ago(sec: number) {
  sec = Math.round(sec);
  if (sec < 60) return `${sec} sn`;
  const m = Math.round(sec / 60);
  return m < 60 ? `${m} dk` : `${Math.floor(m / 60)} sa ${m % 60} dk`;
}

export const span = (h: number) => (h < 1 ? `${Math.round(h * 60)} dakika` : h < 48 ? `${Math.round(h)} saat` : `${Math.round(h / 24)} gün`);

/** "2026-12-09 14:53" -> "09.12 14:53" */
export const day = (t?: string | null) => (t ? `${t.slice(8, 10)}.${t.slice(5, 7)} ${t.slice(11, 16)}`.trim() : "—");
export const ms = (t: string) => new Date(t.replace(" ", "T")).getTime();

export const isHit = (u: Product) => u.son != null && !!u.hedef_fiyat && u.son < u.hedef_fiyat;
export const isNear = (u: Product) => u.son != null && !!u.hedef_fiyat && !isHit(u) && u.son <= u.hedef_fiyat * 1.05;

/** Hedefe uzaklık oranı; hedefsizler ve fiyatsızlar sona düşer. */
export const gap = (u: Product) => (u.son == null ? 9 : u.hedef_fiyat ? (u.son - u.hedef_fiyat) / u.hedef_fiyat : 5);

export function drop24(u: Product) {
  const g = u.gecmis;
  if (!g.length || u.son == null) return 0;
  const since = Date.now() - 864e5;
  const old = g.find((p) => ms(p[0]) >= since) ?? g[g.length - 1];
  return (old[1] - u.son) / old[1];
}

export const SORTS = { hedef: "Hedefe en yakın", dusus: "Bugün en çok düşen", ekleme: "Eklenme sırası", ad: "Ada göre" } as const;
export type Sort = keyof typeof SORTS;

export function sortProducts(items: Product[], sort: Sort) {
  const by: Record<Sort, (a: Product, b: Product) => number> = {
    hedef: (a, b) => gap(a) - gap(b),
    dusus: (a, b) => drop24(b) - drop24(a),
    ekleme: () => 0,
    ad: (a, b) => a.ad.localeCompare(b.ad, "tr"),
  };
  return [...items].sort((a, b) => Number(b.aktif) - Number(a.aktif) || by[sort](a, b));
}
