"use client";

import { useEffect, useRef } from "react";
import type { Offer } from "@/lib/types";
import { TL, num } from "@/lib/format";

const PATHS = {
  plus: "M12 5v14M5 12h14",
  refresh: "M20 11a8 8 0 0 0-14.5-4L3 9.5M3 4v5.5h5.5M4 13a8 8 0 0 0 14.5 4l2.5-2.5M21 20v-5.5h-5.5",
  play: "M8 5.5v13l10.5-6.5z",
  pause: "M8 5v14M16 5v14",
  tag: "M3.5 12.5V4.5a1 1 0 0 1 1-1h8l8 8a1.5 1.5 0 0 1 0 2l-7 7a1.5 1.5 0 0 1-2 0zM8 8h.01",
  pulse: "M3 12h4l3-7 4 14 3-7h4",
  gear: "M4 7h9M17 7h3M4 17h3M11 17h9M15 9.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM9 19.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z",
  close: "M6 6l12 12M18 6L6 18",
  basket: "M4 9h16l-1.6 9.2a1.5 1.5 0 0 1-1.5 1.3H7.1a1.5 1.5 0 0 1-1.5-1.3zM8.5 9l3-5M15.5 9l-3-5",
  mute: "M6 9.5a6 6 0 0 1 9.5-4.9M18 10c0 5 2 6.5 2 6.5H7M4 16.5s2-1.5 2-6.5M10 20h4M4 4l16 16",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM16.5 16.5L21 21",
} as const;

export function Icon({ name, className = "size-5" }: { name: keyof typeof PATHS; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" className={`shrink-0 ${className}`} aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}

const VARIANTS = {
  primary: "bg-action text-action-ink hover:opacity-90",
  soft: "bg-well text-ink hover:bg-line",
  quiet: "text-muted hover:bg-well hover:text-ink",
  danger: "text-bad hover:bg-bad-soft",
  solidDanger: "bg-bad text-tile hover:opacity-90",
};

export const btn = (variant: keyof typeof VARIANTS = "soft", extra = "") =>
  `inline-flex min-h-11 select-none items-center justify-center gap-2 whitespace-nowrap rounded-full px-5 text-sm font-medium transition duration-150 active:scale-[.96] disabled:pointer-events-none disabled:opacity-45 ${VARIANTS[variant]} ${extra}`;

export function Button({ variant, className, ...p }: React.ComponentProps<"button"> & { variant?: keyof typeof VARIANTS }) {
  return <button type="button" className={btn(variant, className)} {...p} />;
}

export function Thumb({ src, className = "size-12" }: { src?: string | null; className?: string }) {
  if (!src) return null;
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={src} alt="" width={64} height={64} loading="lazy" decoding="async" referrerPolicy="no-referrer"
      onError={(e) => { e.currentTarget.style.visibility = "hidden"; }}
      className={`${className} shrink-0 rounded-2xl bg-white object-contain p-1`} />
  );
}

export function Switch({ checked, onChange, label, hint }: { checked: boolean; onChange: (v: boolean) => void; label: string; hint?: string }) {
  return (
    <label className="flex min-h-11 items-center justify-between gap-6">
      <span>
        <span className="block font-medium">{label}</span>
        {hint && <span className="mt-0.5 block text-sm text-muted">{hint}</span>}
      </span>
      <span className="relative shrink-0">
        <input type="checkbox" role="switch" checked={checked} onChange={(e) => onChange(e.target.checked)} className="peer absolute inset-0 size-full opacity-0" />
        <span className="block h-7 w-12 rounded-full bg-line transition-colors peer-checked:bg-action peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2" />
        <span className="pointer-events-none absolute left-1 top-1 size-5 rounded-full bg-tile transition-transform duration-200 peer-checked:translate-x-5" />
      </span>
    </label>
  );
}

export const input =
  "w-full min-w-0 rounded-xl border border-line bg-well px-4 py-3 text-base text-ink placeholder:text-muted/80 transition-colors focus:border-action focus:outline-none";

export function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="block text-sm font-medium">{label}</span>
      {hint && <span className="mt-0.5 block text-sm text-muted">{hint}</span>}
      <span className="mt-2 block">{children}</span>
    </label>
  );
}

export function Chips({ items, onPick }: { items: { label: string; value: number }[]; onPick: (v: number) => void }) {
  if (!items.length) return null;
  return (
    <div className="flex flex-wrap gap-2">
      {items.map((i) => (
        <button key={i.label} type="button" onClick={() => onPick(i.value)}
          className="tnum min-h-10 rounded-full border border-line px-4 text-sm transition hover:border-action active:scale-[.96]">
          {i.label}: <b className="font-semibold">{TL(i.value)}</b>
        </button>
      ))}
    </div>
  );
}

export function OfferBadges({ o }: { o: Offer }) {
  return (
    <>
      {o.dogrulandi && <span className="text-good">mağazada doğrulandı</span>}
      {(o.kaynaklar?.length ?? 0) > 1 && <span title={o.kaynaklar!.join(", ")}>{o.kaynaklar!.length} yerde aynı fiyat</span>}
      {o.kargo === 0 && <span className="text-good">kargo bedava</span>}
      {!!o.kargo && o.kargo > 0 && <span>{TL(o.kargo)} kargo dahil</span>}
      {o.puan != null && <span>satıcı puanı {num(o.puan)}</span>}
    </>
  );
}

/** Yerel <dialog>: odak hapsi, Esc ve arka plan tarayıcıdan gelir; geçişler globals.css'te. */
export function Sheet({ title, onClose, children, lead }: { title: string; onClose: () => void; children: React.ReactNode; lead?: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const done = useRef(onClose);
  done.current = onClose;
  useEffect(() => {
    const d = ref.current!;
    if (!d.open) d.showModal();
  }, []);
  // Kapanış geçişi bitince DOM'dan çıkar
  const close = () => {
    const d = ref.current!;
    if (!d.open) return;
    d.close();
  };
  return (
    <dialog ref={ref} aria-label={title} className="sheet"
      onClose={(e) => { if (e.target === ref.current) setTimeout(() => done.current(), 300); }}
      onClick={(e) => { if (e.target === ref.current) close(); }}>
      <div className="flex max-h-[92dvh] flex-col">
        <header className="flex items-start gap-4 px-6 pb-4 pt-6 sm:px-8 sm:pt-8">
          {lead}
          <h2 className="min-w-0 flex-1 text-xl font-semibold leading-snug [overflow-wrap:anywhere]">{title}</h2>
          <button type="button" onClick={close} aria-label="Kapat" className="-mr-2 -mt-2 grid size-11 shrink-0 place-items-center rounded-full text-muted transition hover:bg-well active:scale-90">
            <Icon name="close" />
          </button>
        </header>
        <div className="overflow-y-auto overscroll-contain px-6 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:px-8 sm:pb-8">{children}</div>
      </div>
    </dialog>
  );
}
