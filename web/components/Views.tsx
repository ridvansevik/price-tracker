"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { day, span } from "@/lib/format";
import { usePanel } from "@/lib/panel";
import { Move, Tile } from "./tiles";
import { Button, Switch, btn, input } from "./ui";

const DOT = { iyi: "bg-good", uyari: "bg-tag", hata: "bg-bad" };
const grid = "grid gap-3 sm:gap-4 lg:grid-cols-2";

export function ActivityView() {
  const { data } = usePanel();
  const { olaylar: ev, kaynak_durumu: k, log } = data!;
  return (
    <div className={grid}>
      <Tile className="gap-5 bg-tile sm:p-8 lg:row-span-2">
        <h2 className="text-lg font-semibold">Gönderilen bildirimler</h2>
        {ev.bildirimler.length ? (
          <ul className="max-h-[36rem] space-y-5 overflow-y-auto pr-1 text-sm" tabIndex={0} aria-label="Bildirimler">
            {ev.bildirimler.map((n, i) => (
              <li key={i}>
                <p className="tnum text-muted">{day(n.t)}</p>
                <p className="mt-0.5 font-medium">{n.link ? <a href={n.link} target="_blank" rel="noopener" className="underline-offset-4 hover:underline">{n.baslik}</a> : n.baslik}</p>
                <p className="mt-0.5 whitespace-pre-line text-muted [overflow-wrap:anywhere]">{(n.govde ?? "").split("\n").slice(0, 3).join("\n")}</p>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-muted">Bir fiyat hedefe indiğinde gönderdiğimiz bildirim burada da durur.</p>}
      </Tile>
      <Tile i={1} className="gap-5 bg-tile sm:p-8">
        <h2 className="text-lg font-semibold">Fiyat değişimleri</h2>
        {ev.degisimler.length ? <ul className="max-h-72 space-y-4 overflow-y-auto pr-1 text-sm" tabIndex={0} aria-label="Fiyat değişimleri">{ev.degisimler.map((c) => <Move key={c.t + c.urun} c={c} />)}</ul>
          : <p className="text-sm text-muted">Henüz fiyat değişmedi.</p>}
      </Tile>
      <Tile i={2} className="gap-5 bg-tile sm:p-8">
        <h2 className="text-lg font-semibold">Kaynaklar</h2>
        <ul className="space-y-4 text-sm">
          {k.kaynaklar.map((x) => (
            <li key={x.kaynak} className="tnum flex items-center gap-3">
              <span className={`size-2.5 rounded-full ${DOT[x.durum]}`} />
              <span className="flex-1 font-medium">{x.kaynak}</span>
              <span className="text-muted">{x.durum === "iyi" ? `${x.son_sayi} teklif, ${day(x.son_basari)}` : `${x.bos_tur} turdur veri yok`}</span>
            </li>
          ))}
          {!k.kaynaklar.length && <li className="text-muted">İlk kontrolden sonra görünür.</li>}
          {k.aralar.map((a) => <li key={a.site} className="text-muted">{a.site} çok istek aldı, {a.kadar} saatine kadar ara verildi.</li>)}
          {k.hatalar.slice(0, 5).map((h) => <li key={h.site} className="text-muted">{h.site} {h.tur} turdur okunamıyor.</li>)}
        </ul>
      </Tile>
      <Tile i={3} className="bg-tile sm:p-8 lg:col-span-2">
        <details>
          <summary className="-m-2 min-h-11 p-2 text-lg font-semibold">Kayıtlar <span className="text-sm font-normal text-muted">son 60 satır, açmak için dokun</span></summary>
          <pre className="mt-5 max-h-96 overflow-auto whitespace-pre-wrap text-xs leading-relaxed [overflow-wrap:anywhere]">
            {log.map((l, i) => <span key={i} className={/HATA/.test(l) ? "text-bad" : /BİLDİRİM/.test(l) ? "font-bold" : ""}>{l}{"\n"}</span>)}
          </pre>
        </details>
      </Tile>
    </div>
  );
}

export function SettingsView() {
  const { data, act, say, refresh, setAsk } = usePanel();
  const d = data!, ph = d.telefon, local = !d.uzak;
  const [q, setQ] = useState({ baslangic: d.tel_sessiz?.baslangic ?? "", bitis: d.tel_sessiz?.bitis ?? "" });
  const file = useRef<HTMLInputElement>(null);
  const mark = useRef<HTMLAnchorElement>(null);
  // React javascript: adreslerini engeller; yer imi bilerek böyle, kullanıcı çubuğa sürükler
  useEffect(() => {
    mark.current?.setAttribute("href", `javascript:(()=>{window.open('${location.origin}/?ekle='+encodeURIComponent(location.href),'fiyat_takibi')})()`);
  }, [local]);

  const saveQuiet = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api("/api/sessiz_saatler", q);
      say(q.baslangic ? `Gece sessizliği ${q.baslangic}–${q.bitis}` : "Gece sessizliği kapatıldı");
      refresh();
    } catch (e) { say(`Olmadı: ${(e as Error).message}`); }
  };
  const importList = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    try {
      const r = await api<{ eklenen: string[]; atlanan: { ad: string }[] }>("/api/urun/ice_aktar", { veri: JSON.parse(await f.text()) });
      say(`${r.eklenen.length} ürün eklendi${r.atlanan.length ? `, ${r.atlanan.length} tanesi zaten vardı` : ""}`);
      refresh();
    } catch (e) { say(e instanceof SyntaxError ? "Bu dosya bir ürün listesi değil" : `Olmadı: ${(e as Error).message}`); }
  };

  return (
    <div className={grid}>
      <Tile className="gap-6 bg-tile sm:p-8">
        <h2 className="text-lg font-semibold">Bildirimler</h2>
        <form onSubmit={saveQuiet}>
          <p className="font-medium">Gece sessizliği</p>
          <p className="mt-1 text-sm text-muted">Bu saatlerde telefon çalmaz. Hedef ve fiyat koruması bildirimleri yine çalar. Kapatmak için iki kutuyu da boşalt.</p>
          <div className="mt-4 flex items-center gap-2">
            <input aria-label="Başlangıç" placeholder="23:00" className={`${input} tnum text-center`} value={q.baslangic} onChange={(e) => setQ({ ...q, baslangic: e.target.value })} />
            <span aria-hidden="true">–</span>
            <input aria-label="Bitiş" placeholder="08:00" className={`${input} tnum text-center`} value={q.bitis} onChange={(e) => setQ({ ...q, bitis: e.target.value })} />
            <button type="submit" className={btn("soft", "!min-h-12")}>Kaydet</button>
          </div>
        </form>
        {d.durma_uyarisi != null && (
          <Switch checked={d.durma_uyarisi > 0} label="Takip durursa haber ver" hint={`Bilgisayar kapansa bile ${d.durma_uyarisi || 6} saat sonra telefonuna mesaj gelir`}
            onChange={(v) => act("/api/durma_uyarisi", { acik: v }, v ? "Takip durursa haber gelecek" : "Durma uyarısı kapatıldı")} />
        )}
        <Button className="self-start" onClick={() => act("/api/test", {}, "Test bildirimi gönderildi")}>Test bildirimi gönder</Button>
      </Tile>

      {ph && (
        <Tile i={1} className="gap-6 bg-tile sm:p-8">
          <h2 className="text-lg font-semibold">Telefon</h2>
          <Switch checked={ph.acik} label="Telefondan erişim" hint="Aynı Wi-Fi'deki cihazlar PIN ile girer"
            onChange={async (v) => {
              try { await api("/api/telefon", { acik: v }); } catch { /* sunucu yeniden bağlanırken kopabilir */ }
              say(v ? "Telefondan erişim açıldı" : "Telefondan erişim kapatıldı");
              setTimeout(refresh, 1200);
            }} />
          {ph.acik && (
            <>
              <dl className="tnum grid gap-4 rounded-2xl bg-well p-5">
                <div><dt className="text-sm text-muted">Telefonda aç</dt><dd className="select-all break-all font-medium">{ph.adres ?? "Ağ adresi bulunamadı, Wi-Fi bağlı mı?"}</dd></div>
                <div><dt className="text-sm text-muted">PIN</dt><dd className="text-3xl font-semibold tracking-[.12em]">{ph.pin}</dd></div>
              </dl>
              <p className="text-sm text-muted">Girdikten sonra tarayıcı menüsünden Ana ekrana ekle&apos;ye bas. Windows izin sorarsa Özel ağlar&apos;ı seç.{!!ph.oturum && ` ${ph.oturum} cihaz giriş yaptı.`}</p>
              <Button className="self-start" onClick={() => setAsk({ title: "PIN yenilensin mi?", body: "Giriş yapmış telefonlar yeni PIN'i girmek zorunda kalır.", ok: "Yenile", run: () => act("/api/telefon/pin", {}, "Yeni PIN hazır") })}>PIN&apos;i yenile</Button>
            </>
          )}
        </Tile>
      )}

      {local && (
        <Tile i={2} className="gap-6 bg-tile sm:p-8">
          <h2 className="text-lg font-semibold">Mağazadan tek tıkla ekle</h2>
          <p className="text-sm text-muted">Bu düğmeyi yer imleri çubuğuna sürükle. Bir ürün sayfasındayken tıklayınca panel o ürünle açılır. Çubuk görünmüyorsa Ctrl+Shift+B.</p>
          {/* eslint-disable-next-line jsx-a11y/anchor-is-valid */}
          <a ref={mark} href="#" onClick={(e) => { e.preventDefault(); say("Tıklama yerine yer imleri çubuğuna sürükle"); }} className={btn("primary", "cursor-grab self-start active:cursor-grabbing")}>Fiyatı takip et</a>
        </Tile>
      )}

      <Tile i={3} className="gap-6 bg-tile sm:p-8">
        <h2 className="text-lg font-semibold">Liste ve yedek</h2>
        <p className="text-sm text-muted">Paylaşılan listede yalnızca ürünler ve hedefler olur, alış kayıtların olmaz.</p>
        <div className="flex flex-wrap gap-2">
          <a href="/api/liste.json" download className={btn()}>Listeyi paylaş</a>
          <Button onClick={() => file.current!.click()}>Liste içe aktar</Button>
          <input ref={file} type="file" accept=".json,application/json" hidden onChange={importList} />
          {local && <a href="/api/yedek" download className={btn()}>Yedek indir</a>}
        </div>
      </Tile>

      {local && !!d.silinenler.length && (
        <Tile i={4} className="gap-4 bg-tile sm:p-8">
          <h2 className="text-lg font-semibold">Son silinenler</h2>
          <ul>{d.silinenler.map((x) => (
            <li key={x.id} className="flex items-center justify-between gap-4 border-b border-line py-2 last:border-0">
              <span className="min-w-0 truncate">{x.ad}</span>
              <Button className="shrink-0" onClick={() => act("/api/urun/geri_yukle", { id: x.id }, "Geri yüklendi")}>Geri yükle</Button>
            </li>
          ))}</ul>
        </Tile>
      )}

      {local && (
        <Tile i={5} className="gap-6 bg-tile sm:p-8">
          <h2 className="text-lg font-semibold">Bilgisayar</h2>
          <Switch checked={d.otobaslat} label="Bilgisayar açılınca başlat" hint="Panel arka planda açılır"
            onChange={(v) => act("/api/otobaslat", { acik: v }, v ? "Takip bilgisayarla birlikte başlayacak" : "Otomatik başlatma kapatıldı")} />
          {d.aciklik && (
            <div>
              <p className="font-medium">Son {d.aciklik.gun} günde takibin açık olduğu süre: %{d.aciklik.yuzde}</p>
              {d.aciklik.aralar.length > 0 && <p className="mt-1 text-sm text-muted">Kapalıyken inen fiyatlar kaçar. Kapalı kaldığı son zamanlar:</p>}
              <ul className="tnum mt-3 text-sm">{d.aciklik.aralar.map((g) => (
                <li key={g.bas} className="flex justify-between gap-4 border-b border-line py-2 last:border-0">
                  <span className="text-muted">{day(g.bas)} – {g.bit ? day(g.bit) : "şimdi"}</span><span>{span(g.saat)}</span>
                </li>
              ))}</ul>
            </div>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="danger" className="-ml-5" onClick={() => setAsk({ title: "Panel ve takip kapansın mı?", body: "Yeniden açana kadar bildirim gelmez.", ok: "Kapat", danger: true, run: () => act("/api/kapat", {}, "Kapatılıyor") })}>Paneli ve takibi kapat</Button>
            <a href="/eski" className={btn("quiet")}>Eski panel</a>
          </div>
        </Tile>
      )}
    </div>
  );
}
