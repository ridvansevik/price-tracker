"use client";

import { AnimatePresence, LazyMotion, MotionConfig, domAnimation } from "motion/react";
import * as m from "motion/react-m";
import dynamic from "next/dynamic";
import { useDeferredValue, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { SORTS, gap, span, sortProducts, type Sort } from "@/lib/format";
import { PanelProvider, usePanel } from "@/lib/panel";
import { AddTile, BasketTile, BoughtTile, HERO_PRICE, HeroTile, MovesTile, ProductTile, StatusTile, SummaryTile } from "./tiles";
import { Button, Icon, input } from "./ui";

// Açılışta gerekmeyen parçalar ayrı dosyada, ilk yükü hafif tutar
const Sheets = dynamic(() => import("./Sheets"), { ssr: false });
const ActivityView = dynamic(() => import("./Views").then((v) => v.ActivityView), { ssr: false });
const SettingsView = dynamic(() => import("./Views").then((v) => v.SettingsView), { ssr: false });

const VIEWS = [["urunler", "Ürünler", "tag"], ["hareketler", "Hareketler", "pulse"], ["ayarlar", "Ayarlar", "gear"]] as const;
type View = (typeof VIEWS)[number][0];

export function Panel() {
  return (
    <LazyMotion features={domAnimation} strict>
      <MotionConfig reducedMotion="user">
        <PanelProvider><Shell /></PanelProvider>
      </MotionConfig>
    </LazyMotion>
  );
}

function Shell() {
  const { data, open, toast, sheet, ask, offline } = usePanel();
  const [view, setView] = useState<View>("urunler");
  useEffect(() => {
    const read = () => {
      const h = location.hash.slice(1);
      setView(VIEWS.some((v) => v[0] === h) ? (h as View) : "urunler");
    };
    read();
    addEventListener("hashchange", read);
    return () => removeEventListener("hashchange", read);
  }, []);
  const go = (v: View) => { location.hash = v; scrollTo({ top: 0 }); };

  return (
    <div className="mx-auto max-w-7xl px-4 pb-32 sm:px-8 md:pb-20">
      <header className="flex items-center gap-3 pb-6 pt-7 sm:pb-10 sm:pt-10">
        <h1 className="mr-auto text-2xl font-semibold tracking-[-.02em]">Fiyat Takibi</h1>
        <nav aria-label="Bölümler" className="hidden gap-1 md:flex">
          {VIEWS.map(([id, label]) => (
            <a key={id} href={`#${id}`} aria-current={view === id ? "page" : undefined}
              className="flex min-h-11 items-center rounded-full px-5 text-sm font-medium text-muted transition-colors hover:text-ink aria-[current]:bg-tile aria-[current]:text-ink">{label}</a>
          ))}
        </nav>
        <Button variant="primary" className="!hidden md:!inline-flex" onClick={() => open({ kind: "add" })}><Icon name="plus" className="size-4" />Ürün ekle</Button>
      </header>

      <main>
        {data?.guncelleme ? <UpdateBar /> : <AutostartBar />}
        {data?.takip.son_hata && <p role="alert" className="mb-4 rounded-tile bg-bad-soft px-6 py-4 text-sm">Son hata: {data.takip.son_hata}</p>}
        {!data ? (offline ? <Offline /> : <Skeleton />) : (
          view === "urunler" ? <ProductsView onMore={() => go("hareketler")} /> : view === "hareketler" ? <ActivityView /> : <SettingsView />
        )}
      </main>

      <nav aria-label="Bölümler" className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-bg pb-[env(safe-area-inset-bottom)] md:hidden">
        <div className="mx-auto grid max-w-md grid-cols-4 items-center px-2">
          {VIEWS.map(([id, label, icon]) => (
            <a key={id} href={`#${id}`} aria-current={view === id ? "page" : undefined}
              className="flex h-16 flex-col items-center justify-center gap-1 text-xs text-muted transition active:scale-95 aria-[current]:font-medium aria-[current]:text-ink"><Icon name={icon} />{label}</a>
          ))}
          <button type="button" onClick={() => open({ kind: "add" })} aria-label="Ürün ekle" className="mx-auto grid h-12 w-16 place-items-center rounded-full bg-action text-action-ink transition active:scale-90"><Icon name="plus" /></button>
        </div>
      </nav>

      <div role="status" className="pointer-events-none fixed inset-x-4 bottom-24 z-30 flex justify-center md:bottom-8">
        <AnimatePresence>
          {toast && <m.p key={toast} initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8 }} className="rounded-full bg-ink px-5 py-3 text-center text-sm font-medium text-bg">{toast}</m.p>}
        </AnimatePresence>
      </div>
      {(sheet || ask) && <Sheets />}
    </div>
  );
}

/** Program dosyaları değişti ama panel hâlâ eski kodla çalışıyor. */
function UpdateBar() {
  const { data, say } = usePanel();
  const [busy, setBusy] = useState(false);
  const restart = async () => {
    setBusy(true);
    try { await api("/api/yeniden_baslat"); } catch (e) { setBusy(false); return say(`Olmadı: ${(e as Error).message}`); }
    for (let i = 0; i < 40; i++) {
      await new Promise((r) => setTimeout(r, 1000));
      try {
        const r = await fetch("/api/durum", { cache: "no-store" });
        if (r.ok && !(await r.json()).guncelleme) return location.reload();
      } catch { /* panel kapanıp açılıyor */ }
    }
    setBusy(false);
    say("Panel açılmadı, panel.bat dosyasına çift tıkla");
  };
  return (
    <div role="status" className="mb-4 flex flex-wrap items-center gap-x-6 gap-y-3 rounded-tile bg-tag px-6 py-4 text-tag-ink">
      <p className="min-w-0 flex-1 basis-60"><b className="font-semibold">Program güncellendi.</b> {data!.uzak ? "Yeni sürüm için bilgisayardaki panelden yeniden başlat." : "Yeni sürüm, panel yeniden başlayınca devreye girer."}</p>
      {!data!.uzak && <Button className="!bg-tag-ink !text-tag" disabled={busy} onClick={restart}>{busy ? "Başlıyor…" : "Yeniden başlat"}</Button>}
    </div>
  );
}

/** Takip sık sık kapalı kalıyor ve bilgisayarla birlikte başlamıyor. */
function AutostartBar() {
  const { data, act } = usePanel();
  const [hidden, setHidden] = useState(true);
  useEffect(() => { try { setHidden(!!localStorage.getItem("fp_otobaslat_gizle")); } catch { setHidden(false); } }, []);
  const a = data?.aciklik;
  if (hidden || !a || data!.uzak || data!.otobaslat || a.kapali_saat < 12) return null;
  const hide = () => { setHidden(true); try { localStorage.setItem("fp_otobaslat_gizle", "1"); } catch { /* özel pencere */ } };
  return (
    <div role="status" className="mb-4 flex flex-wrap items-center gap-x-6 gap-y-3 rounded-tile bg-tile px-6 py-4">
      <p className="min-w-0 flex-1 basis-60"><b className="font-semibold">Takip son {a.gun} günde toplam {span(a.kapali_saat)} kapalıydı.</b> Bilgisayar açılınca kendiliğinden başlasın mı?</p>
      <div className="flex gap-2">
        <Button variant="primary" onClick={() => act("/api/otobaslat", { acik: true }, "Takip bilgisayarla birlikte başlayacak")}>Kendiliğinden başlat</Button>
        <Button variant="quiet" onClick={hide}>Gerek yok</Button>
      </div>
    </div>
  );
}

const GRID = "grid grid-cols-1 gap-3 sm:grid-cols-2 sm:gap-4 lg:grid-cols-4";

function ProductsView({ onMore }: { onMore: () => void }) {
  const { data } = usePanel();
  const [text, setText] = useState("");
  const [sort, setSort] = useState<Sort>("hedef");
  useEffect(() => {
    try { const s = localStorage.getItem("fp_sirala"); if (s && s in SORTS) setSort(s as Sort); } catch { /* özel pencere */ }
  }, []);
  const q = useDeferredValue(text).trim().toLocaleLowerCase("tr");
  const below = useDeferredValue(true, false); // önce büyük kutu çizilsin, gerisi hemen ardından
  const live = data!.urunler.filter((u) => !u.alindi);
  const bought = data!.urunler.filter((u) => u.alindi && (!q || u.ad.toLocaleLowerCase("tr").includes(q)));

  // Büyük kutu her zaman hedefine en yakın üründür
  const hero = live.filter((u) => u.aktif).reduce<(typeof live)[number] | undefined>((a, u) => (!a || gap(u) < gap(a) ? u : a), undefined);
  const rest = sortProducts(q ? live.filter((u) => u.ad.toLocaleLowerCase("tr").includes(q)) : live.filter((u) => u !== hero), sort);
  const baskets = q ? [] : data!.sepetler;

  return (
    <>
      {!q && (
        <div className={GRID}>
          {hero ? <HeroTile u={hero} /> : <EmptyHero />}
          {below && <><StatusTile i={1} /><SummaryTile i={2} /><MovesTile i={3} onMore={onMore} /></>}
        </div>
      )}
      {below && <>
      {live.length > 3 && (
        <div className={`flex flex-wrap items-center gap-3 ${q ? "" : "mt-10"} mb-5`}>
          <label className="relative min-w-0 flex-1 basis-52 sm:max-w-xs">
            <span className="sr-only">Ürün ara</span>
            <Icon name="search" className="pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-muted" />
            <input type="search" placeholder="Ürün ara" className={`${input} !rounded-full !bg-tile !pl-11`} value={text} onChange={(e) => setText(e.target.value)} />
          </label>
          <select aria-label="Sıralama" className={`${input} !w-auto !rounded-full !bg-tile`} value={sort}
            onChange={(e) => { const s = e.target.value as Sort; setSort(s); try { localStorage.setItem("fp_sirala", s); } catch { /* özel pencere */ } }}>
            {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
      )}
      {q && !rest.length && !bought.length && <p className="py-16 text-center text-muted">&quot;{text.trim()}&quot; adında bir ürünün yok.</p>}
      <div className={`${GRID} ${live.length > 3 ? "" : "mt-3 sm:mt-4"}`}>
        {rest.map((u, i) => <ProductTile key={u.id} u={u} i={i + 4} />)}
        {baskets.map((b, i) => <BasketTile key={b.id} b={b} i={i + rest.length + 4} />)}
        {!q && !!hero && <AddTile i={rest.length + baskets.length + 4} count={rest.length + baskets.length} />}
      </div>
      {!!bought.length && (
        <section className="mt-14">
          <h2 className="mb-5 text-lg font-semibold">Aldıkların</h2>
          <div className={GRID}>{bought.map((u, i) => <BoughtTile key={u.id} u={u} i={i} />)}</div>
        </section>
      )}
      </>}
    </>
  );
}

function EmptyHero() {
  const { open } = usePanel();
  return (
    <div className="flex min-h-[26rem] flex-col items-start justify-between gap-8 rounded-tile bg-hero p-6 text-hero-ink sm:col-span-2 sm:p-8 lg:row-span-2">
      <h2 className="max-w-[14ch] text-4xl font-semibold leading-[1.1] tracking-[-.03em] sm:text-5xl">Ne almak istiyorsun?</h2>
      <div>
        <p className="max-w-[38ch] text-hero-muted">Ürünü ve aklındaki fiyatı söyle. O fiyata indiğinde telefonuna haber gelir.</p>
        <button type="button" onClick={() => open({ kind: "add" })} className="mt-6 inline-flex min-h-12 items-center gap-2 rounded-full bg-tag px-6 font-medium text-tag-ink transition active:scale-95"><Icon name="plus" className="size-4" />İlk ürünü ekle</button>
      </div>
    </div>
  );
}

function Offline() {
  return (
    <div className="rounded-tile bg-tile p-8">
      <h2 className="text-xl font-semibold">Panel kapalı</h2>
      <p className="mt-2 max-w-[50ch] text-muted">Bilgisayarda panel.bat dosyasına çift tıkla. Panel açılınca bu sayfa kendiliğinden yüklenir.</p>
    </div>
  );
}

// panel.py sayfayı gönderirken bu işaretlerin yerine büyük kutunun gerçek değerlerini yazar
// (ilk_ekran). Fiyat böylece JavaScript yüklenmeden okunur. next dev'de boş kalır.
const slot = (k: string) => (process.env.NODE_ENV === "production" ? `[[${k}]]` : "\u00a0");

/** Gerçek yerleşimle aynı boyda iskelet: veri gelince sayfa zıplamaz. */
function Skeleton() {
  return (
    <div className={GRID} aria-busy="true">
      <div data-durum={slot("durum")} suppressHydrationWarning
        className="flex min-h-[26rem] flex-col justify-between rounded-tile bg-hero p-6 text-hero-ink data-[durum=hedefte]:bg-tag data-[durum=hedefte]:text-tag-ink sm:col-span-2 sm:p-8 lg:row-span-2">
        <p suppressHydrationWarning className="text-lg font-semibold leading-snug [overflow-wrap:anywhere]">{slot("ad")}</p>
        <div className="pb-[5.6rem]">
          <p suppressHydrationWarning className={`pb-[.12em] font-semibold leading-none tracking-[-.03em] ${HERO_PRICE}`}>{slot("fiyat")}</p>
          <p suppressHydrationWarning className="mt-3 opacity-75">{slot("satici")}</p>
        </div>
      </div>
      <div className="min-h-44 rounded-tile bg-tile" />
      <div className="min-h-44 rounded-tile bg-tile" />
      <div className="min-h-44 rounded-tile bg-tile sm:col-span-2" />
    </div>
  );
}
