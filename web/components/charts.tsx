"use client";

import * as m from "motion/react-m";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { TL, ms, num } from "@/lib/format";
import type { Point } from "@/lib/types";

const EASE = [0.2, 0.8, 0.2, 1] as const;

/** Basamaklı çizgi: fiyat bir sonraki ölçüme kadar aynı kalır. */
function step(pts: [number, number][], x: (t: number) => number, y: (v: number) => number) {
  let d = "";
  pts.forEach(([t, v], i) => {
    const X = x(t).toFixed(1), Y = y(v).toFixed(1);
    d += i ? `H${X}V${Y}` : `M${X} ${Y}`;
  });
  return d;
}

export function Spark({ points, className = "h-12" }: { points: Point[]; className?: string }) {
  const d = useMemo(() => {
    if (points.length < 2) return "";
    const p = points.map(([t, v]) => [ms(t), v] as [number, number]);
    const vs = p.map((q) => q[1]);
    let lo = Math.min(...vs), hi = Math.max(...vs);
    if (hi - lo < 1) { lo -= 1; hi += 1; }
    const t0 = p[0][0], span = Math.max(1, p[p.length - 1][0] - t0);
    return step(p, (t) => ((t - t0) / span) * 200, (v) => 3 + ((hi - v) / (hi - lo)) * 42);
  }, [points]);
  if (!d) return <p className={`${className} flex items-end text-sm opacity-75`}>Grafik için veri birikiyor</p>;
  return (
    <svg viewBox="0 0 200 48" preserveAspectRatio="none" className={`block w-full overflow-visible ${className}`} aria-hidden="true">
      <m.path d={d} fill="none" stroke="currentColor" strokeWidth={2} strokeLinejoin="round" vectorEffect="non-scaling-stroke"
        initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.6, delay: 0.2 }} />
    </svg>
  );
}

/** Hedefe giden yol: sol uç bugüne kadarki en yüksek fiyat, sağ uç hedef. */
export function Track({ price, target, high, tone }: { price: number; target: number; high: number; tone: "tile" | "hero" | "tag" }) {
  const top = Math.max(high, price, target * 1.08);
  const done = Math.min(1, Math.max(0.03, (top - price) / (top - target)));
  const c = {
    tile: ["bg-line", "bg-action"],
    hero: ["bg-hero-line", "bg-tag"],
    tag: ["bg-tag-ink/15", "bg-tag-ink"],
  }[tone];
  return (
    <div className={`h-1.5 overflow-hidden rounded-full ${c[0]}`} role="img" aria-label={`Hedefe giden yolun yüzde ${Math.round(done * 100)}'i tamam`}>
      <m.div className={`h-full origin-left rounded-full ${c[1]}`} initial={{ scaleX: 0 }} animate={{ scaleX: done }} transition={{ duration: 0.9, delay: 0.25, ease: EASE }} />
    </div>
  );
}

const RANGES = [[1, "24 saat"], [7, "7 gün"], [30, "30 gün"], [0, "Tümü"]] as const;

export function PriceChart({ points, target }: { points: Point[]; target: number }) {
  const [days, setDays] = useState(7);
  const [w, setW] = useState(0);
  const [hover, setHover] = useState<number | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const clip = useId();
  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setW(Math.round(e.contentRect.width)));
    ro.observe(box.current!);
    return () => ro.disconnect();
  }, []);

  const all = useMemo(() => points.map(([t, v]) => [ms(t), v] as [number, number]), [points]);
  const since = days ? Date.now() - days * 864e5 : 0;
  const pts = all.filter((p) => p[0] >= since);
  const H = 220, L = 4, R = 4, T = 14, B = 26;

  let body = null;
  if (w && pts.length >= 2) {
    const vs = pts.map((p) => p[1]);
    const min = Math.min(...vs), max = Math.max(...vs);
    let lo = min, hi = max;
    if (target && target < lo && target > lo * 0.9) lo = target;
    if (target && target > hi) hi = Math.min(target, hi * 1.1);
    const pad = (hi - lo) * 0.12 || hi * 0.01;
    lo -= pad; hi += pad;
    const t0 = pts[0][0], t1 = pts[pts.length - 1][0];
    const x = (t: number) => L + ((t - t0) * (w - L - R)) / Math.max(1, t1 - t0);
    const y = (v: number) => T + ((hi - v) * (H - T - B)) / (hi - lo);
    const d = step(pts, x, y);
    const date = (t: number) => new Date(t).toLocaleString("tr-TR", days === 1 ? { hour: "2-digit", minute: "2-digit" } : { day: "numeric", month: "short" });
    const p = hover == null ? null : pts[Math.min(hover, pts.length - 1)];
    const move = (e: React.PointerEvent<SVGSVGElement>) => {
      const mx = e.clientX - e.currentTarget.getBoundingClientRect().left;
      let best = 0;
      pts.forEach((q, i) => { if (Math.abs(x(q[0]) - mx) < Math.abs(x(pts[best][0]) - mx)) best = i; });
      setHover(best);
    };
    body = (
      <>
        <p className="tnum flex min-h-6 flex-wrap gap-x-5 text-sm text-muted" aria-live="off">
          {p ? (
            <span><b className="font-semibold text-ink">{TL(p[1])}</b> · {new Date(p[0]).toLocaleString("tr-TR", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" })}</span>
          ) : (
            <><span>En düşük <b className="font-semibold text-ink">{TL(min)}</b></span><span>En yüksek <b className="font-semibold text-ink">{TL(max)}</b></span></>
          )}
        </p>
        <svg width={w} height={H} className="mt-2 block touch-pan-y" role="img" aria-label={`Fiyat grafiği, en düşük ${TL(min)}, en yüksek ${TL(max)}`}
          onPointerMove={move} onPointerDown={move} onPointerLeave={() => setHover(null)}>
          <clipPath id={clip}><m.rect key={days} x={0} y={0} height={H} initial={{ width: 0 }} animate={{ width: w }} transition={{ duration: 0.7, ease: EASE }} /></clipPath>
          <g clipPath={`url(#${clip})`}>
            <path d={`${d}V${H - B}H${x(t0)}Z`} fill="var(--action)" opacity={0.08} />
            <path d={d} fill="none" stroke="var(--action)" strokeWidth={2} strokeLinejoin="round" />
          </g>
          {target >= lo && target <= hi && (
            <g>
              <line x1={L} x2={w - R} y1={y(target)} y2={y(target)} stroke="var(--ink)" strokeDasharray="2 5" strokeLinecap="round" strokeWidth={1.5} />
              <rect x={L} y={y(target) - 10} rx={5} width={62 + num(target).length * 7} height={20} fill="var(--tag)" />
              <text x={L + 8} y={y(target) + 4} fontSize={12} fontWeight={600} fill="var(--tag-ink)">Hedef {num(target)}</text>
            </g>
          )}
          {p && (
            <g>
              <line x1={x(p[0])} x2={x(p[0])} y1={T} y2={H - B} stroke="var(--muted)" strokeWidth={1} />
              <circle cx={x(p[0])} cy={y(p[1])} r={5} fill="var(--action)" stroke="var(--tile)" strokeWidth={2} />
            </g>
          )}
          <text x={L} y={H - 6} fontSize={12} fill="var(--muted)">{date(t0)}</text>
          <text x={w - R} y={H - 6} fontSize={12} fill="var(--muted)" textAnchor="end">{date(t1)}</text>
        </svg>
      </>
    );
  }
  return (
    <div>
      <div className="mb-4 flex gap-1 rounded-full bg-well p-1" role="group" aria-label="Zaman aralığı">
        {RANGES.map(([n, label]) => (
          <button key={n} type="button" aria-pressed={days === n} onClick={() => { setDays(n); setHover(null); }}
            className="min-h-9 flex-1 rounded-full text-sm text-muted transition aria-pressed:bg-tile aria-pressed:font-medium aria-pressed:text-ink">{label}</button>
        ))}
      </div>
      <div ref={box}>{body ?? <p className="grid h-[250px] place-items-center text-sm text-muted">{w ? "Bu aralıkta yeterli veri yok." : ""}</p>}</div>
    </div>
  );
}
