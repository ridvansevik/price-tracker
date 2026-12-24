"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { TL, day, isHit } from "@/lib/format";
import { usePanel, type Ask } from "@/lib/panel";
import type { Basket, Found, Offer, Product } from "@/lib/types";
import { PriceChart } from "./charts";
import { Button, Chips, Field, Icon, OfferBadges, Sheet, Switch, Thumb, btn, input } from "./ui";

export default function Sheets() {
  const { sheet, open, ask, setAsk, data } = usePanel();
  const close = () => open(null);
  const product = sheet && "id" in sheet ? data?.urunler.find((u) => u.id === sheet.id) : undefined;
  return (
    <>
      {sheet?.kind === "product" && product && <ProductSheet key={product.id} u={product} onClose={close} />}
      {sheet?.kind === "edit" && <EditSheet key={sheet.id ?? "yeni"} u={product} onClose={close} />}
      {sheet?.kind === "add" && <AddSheet q={sheet.q} onClose={close} />}
      {sheet?.kind === "basket" && <BasketSheet key={sheet.id ?? "yeni"} b={data?.sepetler.find((b) => b.id === sheet.id)} onClose={close} />}
      {ask && <AskSheet ask={ask} onClose={() => setAsk(null)} />}
    </>
  );
}

const Section = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <section className="mt-10"><h3 className="mb-3 font-medium">{title}</h3>{children}</section>
);

function OfferRow({ o, onIgnore }: { o: Offer; onIgnore: () => void }) {
  return (
    <li className="flex items-center gap-2 border-b border-line last:border-0">
      <a href={o.link} target="_blank" rel="noopener" className="group min-w-0 flex-1 py-3.5">
        <span className="flex items-baseline justify-between gap-4">
          <span className="min-w-0 truncate font-medium underline-offset-4 group-hover:underline">{o.satici}</span>
          <span className="tnum shrink-0 font-semibold">{TL(o.fiyat)}</span>
        </span>
        <span className="mt-0.5 flex flex-wrap gap-x-3 text-sm text-muted">
          {o.renk && o.renk !== "-" && <span>{o.renk}</span>}
          <OfferBadges o={o} />
          {o.notlar?.map((n) => <span key={n}>{n}</span>)}
        </span>
      </a>
      <button type="button" onClick={onIgnore} aria-label={`${o.satici}: yanlış fiyat ya da yok say`} title="Fiyat yanlış ya da satıcıyı yok say"
        className="-mr-3 grid size-11 shrink-0 place-items-center rounded-full text-muted transition hover:bg-bad-soft hover:text-bad active:scale-90"><Icon name="close" className="size-4" /></button>
    </li>
  );
}

type Kayit = Product["son_kayitlar"][number];

const RecordList = ({ items, onWrong }: { items: Kayit[]; onWrong: (x: Kayit) => void }) => (
  <ul>{items.map((x) => (
    <li key={x.satici + x.fiyat} className="flex items-center gap-3 border-b border-line py-1 last:border-0">
      <span className="min-w-0 flex-1 py-2"><span className="block truncate font-medium">{x.satici}</span><span className="tnum text-sm text-muted">{day(x.t)}</span></span>
      <span className="tnum font-semibold">{TL(x.fiyat)}</span>
      <button type="button" aria-label={`${x.satici} ${TL(x.fiyat)} fiyatı yanlış`} className={btn("quiet", "-mr-3 shrink-0")} onClick={() => onWrong(x)}>Yanlış</button>
    </li>
  ))}</ul>
);

function ProductSheet({ u, onClose }: { u: Product; onClose: () => void }) {
  const { act, open, setAsk } = usePanel();
  const [all, setAll] = useState(false);
  const colors = Object.entries(u.renk_fiyatlari).sort((a, b) => a[1] - b[1]);
  const best = u.teklifler[0];
  const wrong = (x: { satici: string; fiyat: number }, geri = false) =>
    act("/api/urun/yanlis_fiyat", { id: u.id, satici: x.satici, fiyat: x.fiyat, geri }, geri ? "Fiyat yeniden sayılacak" : "Fiyat artık sayılmıyor");
  const askWrong = (x: Kayit) => setAsk({
    title: "Bu fiyat yanlış mı?", body: `${x.satici} için ${TL(x.fiyat)} kayıtları geçmişten, grafikten ve yorumlardan çıkar. Geri alabilirsin.`,
    ok: "Yanlış, çıkar", run: () => wrong(x),
  });
  const ignore = (o: Offer) => setAsk({
    title: `${o.satici} teklifi sayılmasın mı?`,
    body: `Fiyat yanlışsa yalnızca ${TL(o.fiyat)} fiyatını çıkar. Satıcıya güvenmiyorsan bütün tekliflerini yok say. İkisini de geri alabilirsin.`,
    ok: "Satıcıyı yok say",
    alt: { label: "Sadece bu fiyat yanlış", run: () => wrong(o) },
    run: () => act("/api/urun/satici_yoksay", { id: u.id, satici: o.satici }, "Satıcı yok sayıldı, sonraki kontrolde uygulanır"),
  });
  return (
    <Sheet title={u.ad} onClose={onClose} lead={<Thumb src={u.resim} />}>
      <p className="text-5xl font-semibold leading-none tracking-[-.03em]">{TL(u.son)}</p>
      <p className="tnum mt-3 text-muted">
        {isHit(u) ? <mark className="rounded-md bg-tag px-2 py-0.5 font-medium text-tag-ink">Hedefin {TL(u.hedef_fiyat - u.son!)} altında</mark>
          : u.son != null && u.hedef_fiyat ? `Hedefe ${TL(u.son - u.hedef_fiyat)} kaldı` : u.hedef_fiyat ? "İlk fiyat bekleniyor" : "Hedef yok, her düşüşte haber verir"}
        {u.zaman && ` · ${day(u.zaman)}`}
      </p>
      {best && <a href={best.link} target="_blank" rel="noopener" className={btn("primary", "mt-6 w-full !whitespace-normal py-3")}>{best.satici} sayfasını aç</a>}

      <div className="mt-6 space-y-3 text-sm empty:hidden">
        {u.not && <p className="whitespace-pre-wrap rounded-2xl bg-well p-4 [overflow-wrap:anywhere]"><b className="font-medium">Notun:</b> {u.not}</p>}
        {u.analiz.sahte && <p className="rounded-2xl bg-bad-soft p-4">{u.analiz.sahte}</p>}
        {u.analiz.yorum && <p className={`rounded-2xl p-4 ${u.analiz.seviye === "iyi" ? "bg-good-soft" : "bg-well"}`}>{u.analiz.yorum}</p>}
        {u.bekle && <p className={`rounded-2xl p-4 ${u.bekle.tavsiye === "simdi" ? "bg-good-soft" : "bg-well"}`}>{u.bekle.metin}</p>}
      </div>

      <Section title="Fiyat geçmişi">
        <PriceChart points={u.gecmis} target={u.hedef_fiyat} />
        <dl className="tnum mt-5 grid grid-cols-2 gap-x-6 gap-y-4 text-sm sm:grid-cols-4">
          {([["Hedef", u.hedef_fiyat ? TL(u.hedef_fiyat) : "—"], ["Erken uyarı", u.erken_uyari_fiyat ? TL(u.erken_uyari_fiyat) : "—"],
            ["En düşük", TL(u.en_dusuk)], ["30 gün ortalaması", TL(u.analiz.ort30)]] as const).map(([k, v]) => (
            <div key={k}><dt className="text-muted">{k}</dt><dd className="mt-0.5 font-medium">{v}</dd></div>
          ))}
        </dl>
        <p className="mt-4 text-sm text-muted">
          <a href={`/api/gecmis.csv?id=${encodeURIComponent(u.id)}`} download className="underline underline-offset-4 hover:text-ink">Geçmişi CSV olarak indir</a>
          {!!u.gecmis_aktarildi?.gun && ` · ilk ${u.gecmis_aktarildi.gun} gün Cimri'den alındı`}
        </p>
      </Section>

      {colors.length > 1 && (
        <Section title="Renge göre en ucuz">
          <ul className="tnum grid gap-2 sm:grid-cols-2">{colors.map(([c, v], i) => (
            <li key={c} className={`flex justify-between gap-3 rounded-2xl px-4 py-3 text-sm ${i ? "bg-well" : "bg-good-soft"}`}><span>{c}</span><b className="font-semibold">{TL(v)}</b></li>
          ))}</ul>
        </Section>
      )}

      {!!u.teklifler.length && (
        <Section title="Teklifler">
          <ul>{(all ? u.teklifler : u.teklifler.slice(0, 4)).map((o, i) => <OfferRow key={i} o={o} onIgnore={() => ignore(o)} />)}</ul>
          {!all && u.teklifler.length > 4 && <Button className="mt-4 w-full" onClick={() => setAll(true)}>{u.teklifler.length - 4} teklif daha göster</Button>}
        </Section>
      )}

      {!!u.magaza_dipleri.length && (
        <Section title="Kim ne kadara kadar indi?">
          <p className="mb-2 text-sm text-muted">En ucuz teklifi vermiş satıcılar ve gördüğümüz en düşük fiyatları, son görüldüğü zamanla. Yanlış olanı çıkarırsan geçmişte ve yorumlarda da sayılmaz.</p>
          <RecordList items={u.magaza_dipleri} onWrong={askWrong} />
          {!!u.son_kayitlar.length && (
            <details className="mt-4">
              <summary className="min-h-11 py-2.5 text-sm text-muted">En ucuz teklifin son değişimleri</summary>
              <RecordList items={u.son_kayitlar} onWrong={askWrong} />
            </details>
          )}
        </Section>
      )}

      {!!u.yanlis_fiyatlar.length && (
        <Section title="Yanlış dediğin fiyatlar">
          <ul>{u.yanlis_fiyatlar.map((x) => (
            <li key={x.satici + x.fiyat} className="flex items-center gap-3 border-b border-line py-1 last:border-0">
              <span className="min-w-0 flex-1 truncate">{x.satici}</span><span className="tnum text-muted">{TL(x.fiyat)}</span>
              <button type="button" className={btn("quiet", "-mr-3 shrink-0")} onClick={() => wrong(x, true)}>Geri al</button>
            </li>
          ))}</ul>
        </Section>
      )}

      {!!u.riskli.length && (
        <Section title="Daha ucuz ama riskli">
          <p className="mb-2 text-sm text-muted">Bu teklifler alarmda sayılmadı.</p>
          <ul className="space-y-3 text-sm">{u.riskli.map((r, i) => (
            <li key={i}><a href={r.link} target="_blank" rel="noopener" className="font-medium underline-offset-4 hover:underline">{r.satici}, <span className="tnum">{TL(r.fiyat)}</span></a><span className="block text-muted">{r.neden}</span></li>
          ))}</ul>
        </Section>
      )}

      <Section title="Takip">
        <div className="space-y-5">
          <Switch checked={u.aktif} label="Fiyatı izle" onChange={(v) => act("/api/urun/guncelle", { id: u.id, aktif: v }, v ? "Takip açıldı" : "Takip kapatıldı")} />
          <label className="flex items-center justify-between gap-6">
            <span><span className="block font-medium">Bildirimler</span>{u.sessiz_kadar && <span className="tnum text-sm text-muted">{day(u.sessiz_kadar)} saatine kadar sessiz</span>}</span>
            <select className={`${input} !w-auto`} value={u.sessiz_kadar ? "s" : "0"}
              onChange={(e) => { const h = Number(e.target.value); act("/api/urun/sessiz", { id: u.id, saat: h }, h ? "Sessize alındı" : "Bildirimler açıldı"); }}>
              {u.sessiz_kadar && <option value="s" disabled>Sessizde</option>}
              <option value="0">Açık</option><option value="24">1 gün sessiz</option><option value="168">1 hafta sessiz</option>
            </select>
          </label>
        </div>
      </Section>

      <div className="mt-10 flex flex-wrap gap-2">
        <Button className="flex-1" disabled={u.son == null} onClick={() => setAsk({
          title: "Kaça aldın?", body: "Takip durur, 14 gün boyunca daha ucuza düşerse haber veririz.", ok: "Satın aldım", value: Math.round(u.son!),
          run: (v) => { act("/api/urun/aldim", { id: u.id, fiyat: v.replace(/\./g, "").replace(",", ".") }, "Hayırlı olsun, takip durduruldu"); open(null); },
        })}>Satın aldım</Button>
        <Button className="flex-1" onClick={() => open({ kind: "edit", id: u.id })}>Düzenle</Button>
        <Button variant="danger" onClick={() => setAsk({
          title: `${u.ad} silinsin mi?`, body: "Fiyat geçmişi kalır. Ayarlar'daki Son silinenler bölümünden geri yükleyebilirsin.", ok: "Sil", danger: true,
          run: () => { act("/api/urun/sil", { id: u.id }, "Silindi"); open(null); },
        })}>Sil</Button>
      </div>
    </Sheet>
  );
}

function AskSheet({ ask, onClose }: { ask: Ask; onClose: () => void }) {
  const [v, setV] = useState(ask.value != null ? String(ask.value) : "");
  return (
    <Sheet title={ask.title} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); onClose(); ask.run(v); }}>
        {ask.body && <p className="text-muted">{ask.body}</p>}
        {ask.value != null && <input aria-label="Fiyat (TL)" inputMode="decimal" className={`${input} tnum mt-5 !text-2xl font-semibold`} value={v} onChange={(e) => setV(e.target.value)} autoFocus />}
        {ask.alt && <Button className="mt-8 w-full" onClick={() => { onClose(); ask.alt!.run(); }}>{ask.alt.label}</Button>}
        <div className={`${ask.alt ? "mt-2" : "mt-8"} flex gap-2`}>
          <Button className="flex-1" onClick={onClose}>Vazgeç</Button>
          <button type="submit" className={btn(ask.danger ? "solidDanger" : "primary", "flex-1")}>{ask.ok}</button>
        </div>
      </form>
    </Sheet>
  );
}

const lower = (price: number, step = 1) => [5, 10, 15].map((p) => ({ label: `%${p} düşük`, value: Math.floor((price * (1 - p / 100)) / step) * step }));

function AddSheet({ q: initial, onClose }: { q?: string; onClose: () => void }) {
  const { say, refresh, open } = usePanel();
  const [q, setQ] = useState(initial ?? "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [found, setFound] = useState<Found[] | null>(null);
  const [pick, setPick] = useState<Found | null>(null);
  const [name, setName] = useState("");
  const [target, setTarget] = useState("");
  const choose = (f: Found) => { setPick(f); setName(f.ad); setTarget(""); setErr(""); };

  const search = async (text: string) => {
    if (!text.trim()) return;
    setBusy(true); setErr(""); setFound(null);
    try {
      const r = await api<{ tip: "link"; urun: Found } | { tip: "arama"; sonuclar: Found[] }>("/api/onizle", { q: text.trim() });
      if (r.tip === "link") choose(r.urun); else setFound(r.sonuclar);
    } catch (e) { setErr((e as Error).message); }
    setBusy(false);
  };
  const started = useRef(false);
  useEffect(() => {
    if (initial && !started.current) { started.current = true; search(initial); }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      await api("/api/urun/ekle", { ad: name.trim() || pick!.ad, linkler: [pick!.link], hedef_fiyat: target, fiyat_simdi: pick!.fiyat, resim: pick!.resim });
      say("Takibe alındı, ilk fiyatlar birkaç dakikaya gelir");
      onClose(); refresh();
    } catch (e) { setErr((e as Error).message); setBusy(false); }
  };

  return (
    <Sheet title={pick ? "Hedefini belirle" : "Ne takip edelim?"} onClose={onClose}>
      {pick ? (
        <form onSubmit={save} className="space-y-6">
          <div className="flex items-center gap-4">
            <Thumb src={pick.resim} className="size-16" />
            <div className="min-w-0 flex-1">
              <input aria-label="Ürün adı" className={input} value={name} onChange={(e) => setName(e.target.value)} />
              <p className="tnum mt-2 text-sm text-muted">Şu an en ucuz {TL(pick.fiyat)}, {pick.site || "Akakçe"}{(pick.teklif_sayisi ?? 0) > 1 && ` (${pick.teklif_sayisi} mağaza)`}</p>
            </div>
          </div>
          <Field label="Hangi fiyatın altına inince haber verelim?" hint="Boş bırakırsan her düşüşte haber veririz.">
            <input type="number" min="0" inputMode="numeric" className={`${input} tnum !text-2xl font-semibold`} value={target} onChange={(e) => setTarget(e.target.value)} autoFocus />
          </Field>
          <Chips items={lower(pick.fiyat)} onPick={(v) => setTarget(String(v))} />
          {err && <p role="alert" className="text-sm text-bad">{err}</p>}
          <div className="flex gap-2 pt-2">
            <Button onClick={() => { setPick(null); setErr(""); }}>Geri</Button>
            <button type="submit" disabled={busy} className={btn("primary", "flex-1")}>Takibe al</button>
          </div>
        </form>
      ) : (
        <>
          <form onSubmit={(e) => { e.preventDefault(); search(q); }} className="flex gap-2">
            <input aria-label="Ürün adı ya da linki" autoFocus autoComplete="off" placeholder="AirPods Pro 3 ya da ürün linki" className={input} value={q} onChange={(e) => setQ(e.target.value)} />
            <button type="submit" disabled={busy || !q.trim()} className={btn("primary", "!min-h-12")}>{busy ? "Aranıyor" : "Bul"}</button>
          </form>
          {err && <p role="alert" className="mt-4 text-sm text-bad">{err}</p>}
          {busy && <div className="mt-6 space-y-3" aria-hidden="true">{[0, 1, 2].map((i) => <div key={i} className="nabiz h-20 rounded-2xl bg-well" />)}</div>}
          {found && !found.length && <p className="mt-6 text-muted">Sonuç çıkmadı. Daha kısa bir ad dene ya da ürünün linkini yapıştır.</p>}
          <ul className="mt-6 space-y-2">
            {found?.map((f, i) => (
              <li key={i}>
                <button type="button" onClick={() => choose(f)} className="flex w-full items-center gap-4 rounded-2xl p-3 text-left transition hover:bg-well active:scale-[.985]">
                  <Thumb src={f.resim} className="size-14" />
                  <span className="line-clamp-2 min-w-0 flex-1 text-sm">{f.ad}</span>
                  <span className="tnum shrink-0 text-right font-semibold">{TL(f.fiyat)}<span className="block text-sm font-normal text-muted">{(f.teklif_sayisi ?? 0) > 1 ? `${f.teklif_sayisi} mağaza` : "tek mağaza"}</span></span>
                </button>
              </li>
            ))}
          </ul>
          <Button variant="quiet" className="mt-4 !px-0 underline underline-offset-4 hover:!bg-transparent" onClick={() => open({ kind: "edit", id: null })}>Linkleri kendim gireyim</Button>
        </>
      )}
    </Sheet>
  );
}

function EditSheet({ u, onClose }: { u?: Product; onClose: () => void }) {
  const { say, refresh } = usePanel();
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const target = useRef<HTMLInputElement>(null);
  const n = (v?: number) => (v ? String(v) : "");
  const submit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const d: Record<string, unknown> = Object.fromEntries(fd);
    d.sadece_distributor = fd.has("sadece_distributor");
    if (u) {
      d.id = u.id;
      d.rekor_dusus_bildirimi = fd.has("rekor_dusus_bildirimi");
      d.min_dusus_yuzde ||= 0;
      d.min_dusus_tl ||= 0;
    }
    setBusy(true); setErr("");
    try {
      await api(u ? "/api/urun/guncelle" : "/api/urun/ekle", d);
      say(u ? "Kaydedildi" : "Eklendi, ilk fiyatlar birkaç dakikaya gelir");
      onClose(); refresh();
    } catch (e) { setErr((e as Error).message); setBusy(false); }
  };
  const numeric = { type: "number", min: 0, inputMode: "decimal", className: `${input} tnum` } as const;
  const check = "flex min-h-11 items-center gap-3 [&>input]:size-5 [&>input]:shrink-0 [&>input]:accent-(--action)";
  return (
    <Sheet title={u ? "Ürünü düzenle" : "Linkle ekle"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-6">
        <Field label="Ürün adı"><input name="ad" required className={input} defaultValue={u?.ad} /></Field>
        <div className="grid gap-6 sm:grid-cols-2">
          <Field label="Hedef fiyat (TL)" hint="Altına inince acil bildirim"><input ref={target} name="hedef_fiyat" {...numeric} defaultValue={n(u?.hedef_fiyat)} /></Field>
          <Field label="Erken uyarı (TL)" hint="Yaklaşınca bir kez haber verir"><input name="erken_uyari_fiyat" {...numeric} defaultValue={n(u?.erken_uyari_fiyat)} /></Field>
        </div>
        {u && <Chips items={u.hedef_onerileri.map((o) => ({ label: o.etiket, value: o.fiyat }))} onPick={(v) => { target.current!.value = String(v); }} />}
        <Field label="Linkler" hint="Her satıra bir link: Akakçe, Epey, Cimri, Hepsiburada ya da mağaza sayfası">
          <textarea name="linkler" required rows={4} className={`${input} text-sm`} defaultValue={u?.linkler.join("\n")} />
        </Field>
        <Field label="Not" hint="Kendine hatırlatma"><textarea name="not" rows={2} maxLength={300} className={input} defaultValue={u?.not} /></Field>
        <details className="group rounded-2xl border border-line">
          <summary className="flex min-h-14 items-center justify-between px-5 font-medium">Gelişmiş ayarlar<Icon name="plus" className="size-4 transition-transform group-open:rotate-45" /></summary>
          <div className="space-y-6 px-5 pb-6 pt-2">
            <div className="grid gap-6 sm:grid-cols-2">
              <Field label="Başlıkta geçmeli" hint="Virgülle ayır, en iyisi model kodu"><input name="zorunlu_kelimeler" className={input} defaultValue={u?.zorunlu_kelimeler.join(", ")} /></Field>
              <Field label="Geçerse ele" hint="Virgülle ayır"><input name="haric_kelimeler" className={input} defaultValue={u?.haric_kelimeler.join(", ")} /></Field>
              <Field label="En düşük makul fiyat" hint="Altındaki ilanlar sayılmaz"><input name="min_fiyat" {...numeric} defaultValue={n(u?.min_fiyat)} /></Field>
              <Field label="En yüksek makul fiyat" hint="Boş bırakırsan sınır yok"><input name="max_fiyat" {...numeric} defaultValue={n(u?.max_fiyat)} /></Field>
            </div>
            <Field label="Yok sayılan satıcılar" hint="Virgülle ayır"><input name="yasakli_saticilar" className={input} defaultValue={u?.yasakli_saticilar.join(", ")} /></Field>
            <Field label="Kısa ad" hint="Bildirim ve özetlerde görünür"><input name="kisa_ad" className={input} defaultValue={u?.kisa_ad} /></Field>
            <label className={check}><input type="checkbox" name="sadece_distributor" defaultChecked={u?.sadece_distributor} />Sadece distribütör ya da Türkiye garantili</label>
            {u && (
              <>
                <label className={check}><input type="checkbox" name="rekor_dusus_bildirimi" defaultChecked={u.rekor_dusus_bildirimi} />Görülen en düşük fiyatın altına inince haber ver</label>
                <div className="grid gap-6 sm:grid-cols-2">
                  <Field label="En az yüzde kaç düşünce" hint="0: her düşüşte"><input name="min_dusus_yuzde" {...numeric} step="0.5" defaultValue={n(u.min_dusus_yuzde)} /></Field>
                  <Field label="En az kaç TL düşünce" hint="0: her düşüşte"><input name="min_dusus_tl" {...numeric} defaultValue={n(u.min_dusus_tl)} /></Field>
                </div>
              </>
            )}
          </div>
        </details>
        {err && <p role="alert" className="text-sm text-bad">{err}</p>}
        <div className="flex gap-2">
          <Button className="flex-1" onClick={onClose}>Vazgeç</Button>
          <button type="submit" disabled={busy} className={btn("primary", "flex-1")}>{u ? "Kaydet" : "Takibe al"}</button>
        </div>
      </form>
    </Sheet>
  );
}

function BasketSheet({ b, onClose }: { b?: Basket; onClose: () => void }) {
  const { data, say, refresh, act, setAsk } = usePanel();
  const [name, setName] = useState(b?.ad ?? "");
  const [target, setTarget] = useState(b?.hedef ? String(b.hedef) : "");
  const [ids, setIds] = useState(() => new Set(b?.urunler.map((x) => x.id)));
  const [err, setErr] = useState("");
  const list = data!.urunler.filter((u) => !u.alindi || ids.has(u.id));
  const chosen = list.filter((u) => ids.has(u.id) && !u.alindi);
  const sum = chosen.reduce((a, u) => a + (u.son ?? 0), 0);
  const missing = chosen.filter((u) => u.son == null).length;
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api("/api/sepet/kaydet", { id: b?.id ?? null, ad: name, urunler: [...ids], hedef: target });
      say("Sepet kaydedildi"); onClose(); refresh();
    } catch (e) { setErr((e as Error).message); }
  };
  return (
    <Sheet title={b ? b.ad : "Sepet oluştur"} onClose={onClose}>
      <form onSubmit={save} className="space-y-6">
        <p className="text-muted">Birlikte alacaklarını seç. Toplam, hedefin altına inince tek bildirim gelir.</p>
        <fieldset>
          <legend className="sr-only">Ürünler</legend>
          {list.map((u) => (
            <label key={u.id} className="flex min-h-14 items-center gap-4 border-b border-line last:border-0">
              <input type="checkbox" className="size-5 shrink-0 accent-(--action)" checked={ids.has(u.id)}
                onChange={(e) => setIds((s) => { const n = new Set(s); if (e.target.checked) n.add(u.id); else n.delete(u.id); return n; })} />
              <span className="min-w-0 flex-1 truncate">{u.ad}</span>
              <span className="tnum shrink-0 text-sm text-muted">{u.alindi ? "alındı" : TL(u.son)}</span>
            </label>
          ))}
        </fieldset>
        <p className="tnum flex items-baseline justify-between"><span className="text-muted">Şu anki toplam{!!missing && ` (${missing} ürünün fiyatı yok)`}</span><b className="text-2xl font-semibold">{sum ? TL(sum) : "—"}</b></p>
        {b?.tek_magaza && <p className="tnum rounded-2xl bg-well p-4 text-sm">Hepsi {b.tek_magaza.satici} mağazasından {TL(b.tek_magaza.toplam)}{b.tek_magaza.kargo_tasarrufu ? `, tek kargoyla ${TL(b.tek_magaza.kargo_tasarrufu)} tasarruf` : ""}.</p>}
        <Field label="Sepet adı"><input className={input} placeholder="Telefon ve aksesuarlar" value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Hedef toplam (TL)"><input type="number" min="0" inputMode="numeric" className={`${input} tnum`} value={target} onChange={(e) => setTarget(e.target.value)} /></Field>
        {!!sum && <Chips items={lower(sum, 10)} onPick={(v) => setTarget(String(v))} />}
        {err && <p role="alert" className="text-sm text-bad">{err}</p>}
        <div className="flex gap-2">
          {b && <Button variant="danger" onClick={() => setAsk({ title: `${b.ad} silinsin mi?`, body: "Ürünler takipte kalır.", ok: "Sil", danger: true, run: () => { act("/api/sepet/sil", { id: b.id }, "Sepet silindi"); onClose(); } })}>Sil</Button>}
          <button type="submit" className={btn("primary", "flex-1")}>Kaydet</button>
        </div>
      </form>
    </Sheet>
  );
}
