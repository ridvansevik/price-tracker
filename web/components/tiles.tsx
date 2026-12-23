"use client";

import { AnimatePresence } from "motion/react";
import * as m from "motion/react-m";
import { TL, ago, day, isHit, isNear, num, whole } from "@/lib/format";
import { usePanel } from "@/lib/panel";
import type { Basket, Product } from "@/lib/types";
import { Spark, Track } from "./charts";
import { Button, Icon, Thumb } from "./ui";

/** Bento kutusu: açılışta sırayla yükselir, dokununca hafifçe içeri basılır.
 *  still: iskelette zaten görünen büyük kutu yerinden oynamaz. */
export function Tile({ i = 0, className = "", press = false, still = false, children }: { i?: number; className?: string; press?: boolean; still?: boolean; children: React.ReactNode }) {
  return (
    <m.div
      initial={still ? false : { opacity: 0, y: 18 }}
      animate={{ opacity: 1, y: 0 }}
      whileTap={press ? { scale: 0.985 } : undefined}
      transition={{ type: "spring", stiffness: 260, damping: 30, delay: Math.min(i, 10) * 0.045 }}
      className={`relative flex min-w-0 flex-col rounded-tile p-6 ${className}`}
    >
      {children}
    </m.div>
  );
}

/** Fiyat değişince yeni rakam alttan kayarak gelir. */
export function Price({ value, className }: { value: number | null; className: string }) {
  return (
    <span className="relative block overflow-hidden pb-[.12em]">
      <AnimatePresence mode="popLayout" initial={false}>
        <m.span key={value ?? "yok"} initial={{ y: "70%", opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: "-70%", opacity: 0 }}
          transition={{ duration: 0.45, ease: [0.2, 0.8, 0.2, 1] }} className={`block font-semibold leading-none tracking-[-.03em] ${className}`}>
          {value == null ? "—" : <>{whole(value)}<span className="ml-[.45em] text-[.42em] font-medium tracking-normal opacity-75">TL</span></>}
        </m.span>
      </AnimatePresence>
    </span>
  );
}

const highOf = (u: Product) => u.gecmis.reduce((a, p) => Math.max(a, p[1]), u.son ?? 0);

function distance(u: Product) {
  if (u.son == null) return "İlk fiyat bekleniyor";
  if (!u.hedef_fiyat) return "Her düşüşte haber verir";
  if (isHit(u)) return `Hedefin ${TL(u.hedef_fiyat - u.son)} altında`;
  return `Hedefe ${TL(u.son - u.hedef_fiyat)} kaldı`;
}

export const HERO_PRICE = "text-[clamp(3rem,13vw,4.75rem)] lg:text-[4.75rem]";

export function HeroTile({ u }: { u: Product }) {
  const { open } = usePanel();
  const hit = isHit(u);
  const soft = hit ? "text-tag-ink/75" : "text-hero-muted";
  return (
    <Tile press still className={`min-h-[26rem] justify-between gap-8 transition-colors duration-700 sm:col-span-2 sm:p-8 lg:row-span-2 ${hit ? "bg-tag text-tag-ink" : "bg-hero text-hero-ink"}`}>
      <div className="flex items-start gap-4">
        <Thumb src={u.resim} className="size-14" />
        <div className="min-w-0 flex-1">
          <h2 className="text-lg font-semibold leading-snug [overflow-wrap:anywhere]">
            <button type="button" onClick={() => open({ kind: "product", id: u.id })} className="text-left after:absolute after:inset-0 after:rounded-tile">{u.ad}</button>
          </h2>
          <p className={`mt-1 text-sm ${soft}`}>{hit ? "Hedef fiyata indi" : "Hedefine en yakın ürün"}</p>
        </div>
      </div>
      <Spark points={u.gecmis} className="h-20 sm:h-24" />
      <div>
        <Price value={u.son} className={HERO_PRICE} />
        <p className={`mt-3 ${soft}`}>
          {u.satici ? `${u.satici}, en ucuz teklif` : "Mağazalar taranıyor"}
        </p>
        {u.son != null && !!u.hedef_fiyat && (
          <div className="mt-7">
            <Track price={u.son} target={u.hedef_fiyat} high={highOf(u)} tone={hit ? "tag" : "hero"} />
            <div className="tnum mt-3 flex flex-wrap justify-between gap-x-4 gap-y-1 text-sm">
              <span className="font-medium">{distance(u)}</span>
              <span className={soft}>Hedef {TL(u.hedef_fiyat)}</span>
            </div>
          </div>
        )}
      </div>
    </Tile>
  );
}

export function ProductTile({ u, i }: { u: Product; i: number }) {
  const { open } = usePanel();
  const hit = isHit(u), near = isNear(u);
  return (
    <Tile i={i} press className={`group gap-6 transition-colors duration-300 ${hit ? "bg-tag text-tag-ink" : "bg-tile"} ${u.aktif ? "" : "opacity-60"}`}>
      <div className="flex items-start gap-3">
        <Thumb src={u.resim} />
        <h3 className="min-w-0 flex-1 font-medium leading-snug">
          <button type="button" onClick={() => open({ kind: "product", id: u.id })} className="line-clamp-2 text-left [overflow-wrap:anywhere] after:absolute after:inset-0 after:rounded-tile">{u.ad}</button>
        </h3>
        {u.sessiz_kadar && <span title="Bildirimleri sessizde"><Icon name="mute" className="size-4 opacity-70" /><span className="sr-only">Bildirimleri sessizde</span></span>}
      </div>
      <div className="mt-auto">
        <Price value={u.son} className="text-[2rem]" />
        <p className={`tnum mt-2 text-sm ${hit ? "" : near ? "font-medium text-ink" : "text-muted"}`}>{u.aktif ? distance(u) : "Takip kapalı"}</p>
      </div>
      {u.son != null && !!u.hedef_fiyat ? <Track price={u.son} target={u.hedef_fiyat} high={highOf(u)} tone={hit ? "tag" : "tile"} /> : <div className="h-1.5" />}
    </Tile>
  );
}

export function StatusTile({ i }: { i: number }) {
  const { data, act, offline } = usePanel();
  const s = data!.takip, now = data!.simdi;
  const busy = !!s.kontrol_ediliyor;
  const title = offline ? "Panel kapalı" : busy ? "Kontrol ediliyor" : s.calisiyor ? "Takip çalışıyor" : "Takip durdu";
  const sub = offline ? "panel.bat ile yeniden aç"
    : busy ? "Mağazalar okunuyor"
    : s.calisiyor && s.sonraki ? `Sonraki kontrol ${ago(Math.max(0, s.sonraki - now))} sonra`
    : s.son_kontrol ? `Son kontrol ${ago(now - s.son_kontrol)} önce` : "Henüz kontrol yapılmadı";
  const dot = offline || s.hata_sayisi ? "bg-bad" : busy ? "nabiz bg-tag" : s.calisiyor ? "bg-good" : "bg-muted";
  return (
    <Tile i={i} className="justify-between gap-8 bg-tile">
      <div>
        <p className="flex items-center gap-2.5 font-medium"><span className={`size-2.5 rounded-full ${dot}`} />{title}</p>
        <p className="tnum mt-1.5 text-sm text-muted">{sub}</p>
      </div>
      <div className="flex gap-2">
        <Button className="flex-1" disabled={busy || offline} onClick={() => act("/api/simdi", {}, "Kontrol başladı")}>
          <Icon name="refresh" className={`size-4 ${busy ? "animate-spin" : ""}`} />Kontrol et
        </Button>
        <Button className="!px-3.5" disabled={offline} aria-label={s.calisiyor ? "Takibi durdur" : "Takibi başlat"} title={s.calisiyor ? "Takibi durdur" : "Takibi başlat"}
          onClick={() => act(s.calisiyor ? "/api/durdur" : "/api/baslat", {}, s.calisiyor ? "Takip durduruluyor" : "Takip başladı")}>
          <Icon name={s.calisiyor ? "pause" : "play"} className="size-4" />
        </Button>
      </div>
    </Tile>
  );
}

export function SummaryTile({ i }: { i: number }) {
  const { data } = usePanel();
  const live = data!.urunler.filter((u) => !u.alindi && u.aktif);
  const hit = live.filter(isHit).length, near = live.filter(isNear).length;
  const saved = data!.toplam_tasarruf;
  return (
    <Tile i={i} className="!flex-row items-center justify-start gap-6 bg-tile sm:!flex-col sm:items-start sm:justify-between">
      <p className="tnum text-5xl font-semibold leading-none tracking-[-.04em]">{live.length}</p>
      <div className="tnum space-y-1 text-sm text-muted">
        <p className="text-base font-medium text-ink">ürün takipte</p>
        <p>{hit ? `${hit} tanesi hedefin altında` : near ? `${near} tanesi hedefe çok yakın` : "Hedefe inen yok"}</p>
        {saved > 0 && <p className="text-good">Şimdiye kadar {TL(saved)} tasarruf</p>}
      </div>
    </Tile>
  );
}

export function MovesTile({ i, onMore }: { i: number; onMore: () => void }) {
  const { data } = usePanel();
  const moves = data!.olaylar.degisimler.slice(0, 3);
  return (
    <Tile i={i} className="gap-4 bg-tile sm:col-span-2">
      <div className="flex items-baseline justify-between">
        <h2 className="font-medium">Son fiyat değişimleri</h2>
        {!!moves.length && <button type="button" onClick={onMore} className="-my-3 py-3 text-sm text-muted underline-offset-4 hover:text-ink hover:underline">Hepsi</button>}
      </div>
      {moves.length ? (
        <ul className="my-auto space-y-3 text-sm">{moves.map((c) => <Move key={c.t + c.urun} c={c} />)}</ul>
      ) : <p className="my-auto text-sm text-muted">Fiyat oynadığında burada görünür.</p>}
    </Tile>
  );
}

export function Move({ c }: { c: { t: string; ad: string; eski: number; yeni: number } }) {
  const d = c.yeni - c.eski;
  return (
    <li className="tnum flex items-baseline justify-between gap-4">
      <span className="min-w-0 truncate">{c.ad} <span className="text-muted">{day(c.t)}</span></span>
      <span className="shrink-0 text-right">{TL(c.yeni)} <span className={`ml-1 font-medium ${d < 0 ? "text-good" : "text-bad"}`}>{d < 0 ? "−" : "+"}%{num(Math.round((Math.abs(d) / c.eski) * 1000) / 10)}</span></span>
    </li>
  );
}

export function BasketTile({ b, i }: { b: Basket; i: number }) {
  const { open } = usePanel();
  const hit = b.hedefte && !b.eksik.length;
  return (
    <Tile i={i} press className={`gap-6 ${hit ? "bg-tag text-tag-ink" : "bg-tile"}`}>
      <div className="flex items-start gap-3">
        <span className={`grid size-12 shrink-0 place-items-center rounded-2xl ${hit ? "bg-tag-ink/10" : "bg-well"}`}><Icon name="basket" /></span>
        <h3 className="min-w-0 flex-1 font-medium leading-snug">
          <button type="button" onClick={() => open({ kind: "basket", id: b.id })} className="line-clamp-2 text-left after:absolute after:inset-0 after:rounded-tile">{b.ad}</button>
          <span className={`block text-sm font-normal ${hit ? "" : "text-muted"}`}>{b.urunler.length} ürünlük sepet</span>
        </h3>
      </div>
      <div className="mt-auto">
        <Price value={b.toplam || null} className="text-[2rem]" />
        <p className={`tnum mt-2 text-sm ${hit ? "" : "text-muted"}`}>
          {b.eksik.length ? `Fiyat bekleniyor: ${b.eksik.join(", ")}` : hit ? `Hedefin ${TL(b.hedef - b.toplam)} altında` : b.hedef ? `Hedefe ${TL(b.toplam - b.hedef)} kaldı` : "Hedef yok"}
        </p>
      </div>
      {b.toplam && b.hedef ? <Track price={b.toplam} target={b.hedef} high={b.toplam} tone={hit ? "tag" : "tile"} /> : <div className="h-1.5" />}
    </Tile>
  );
}

const SPAN: Record<number, string> = { 1: "", 2: "sm:col-span-2 lg:col-span-2", 3: "lg:col-span-3", 4: "lg:col-span-4" };

/** Son satırda kalan boşluğu dolduran ekleme kutusu. */
export function AddTile({ i, count }: { i: number; count: number }) {
  const { open, data } = usePanel();
  const lg = 4 - (count % 4);
  const sm = 2 - (count % 2);
  const canBasket = data!.urunler.filter((u) => !u.alindi).length >= 2;
  return (
    <Tile i={i} className={`min-h-44 items-start justify-between gap-6 border-2 border-dashed border-line ${sm === 2 ? "sm:col-span-2" : ""} ${lg === 1 ? "lg:col-span-1" : SPAN[lg]}`}>
      <p className="max-w-[30ch] text-muted">Ürünün adını yaz ya da mağaza linkini yapıştır, gerisini panel izler.</p>
      <div className="flex flex-wrap gap-2">
        <Button variant="primary" onClick={() => open({ kind: "add" })}><Icon name="plus" className="size-4" />Ürün ekle</Button>
        {canBasket && <Button className="bg-tile" onClick={() => open({ kind: "basket", id: null })}>Sepet oluştur</Button>}
      </div>
    </Tile>
  );
}

export function BoughtTile({ u, i }: { u: Product; i: number }) {
  const { act, setAsk } = usePanel();
  const a = u.alindi!;
  const cheaper = !!u.koruma_gun && u.son != null && u.son < a.fiyat;
  return (
    <Tile i={i} className="gap-5 bg-tile sm:col-span-2">
      <div className="flex items-center gap-4">
        <Thumb src={u.resim} />
        <div className="min-w-0 flex-1">
          <h3 className="truncate font-medium">{u.ad}</h3>
          <p className="tnum text-sm text-muted">{a.tarih.split("-").reverse().join(".")} · {TL(a.fiyat)}{a.tasarruf > 0 && <span className="text-good"> · {TL(a.tasarruf)} tasarruf</span>}</p>
        </div>
      </div>
      {cheaper ? (
        <p className="tnum rounded-2xl bg-bad-soft p-4 text-sm">
          Şimdi {TL(u.son)}: ödediğinden {TL(a.fiyat - u.son!)} ucuz{u.satici ? ` (${u.satici})` : ""}. İade süresindeysen iade edip yeniden alabilir ya da fark isteyebilirsin.
        </p>
      ) : !!u.koruma_gun && <p className="tnum text-sm text-muted">Fiyat koruması {u.koruma_gun} gün daha sürüyor{u.son != null && `, şu an en ucuz ${TL(u.son)}`}.</p>}
      <div className="-mx-3 -mb-2 mt-auto flex flex-wrap">
        <Button variant="quiet" className="!px-3" onClick={() => act("/api/urun/geri_al", { id: u.id }, "Takip yeniden açıldı")}>Takibe geri al</Button>
        <Button variant="danger" className="!px-3" onClick={() => setAsk({ title: `${u.ad} silinsin mi?`, body: "Ayarlar'daki Son silinenler bölümünden geri yükleyebilirsin.", ok: "Sil", danger: true, run: () => act("/api/urun/sil", { id: u.id }, "Silindi") })}>Sil</Button>
      </div>
    </Tile>
  );
}
