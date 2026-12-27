"""
Fiyat takibi paneli — tarayıcıdan ürün ekle/düzenle, takibi başlat/durdur, fiyatları ve kayıtları gör.

    python panel.py              -> http://127.0.0.1:8765 açılır, takip otomatik başlar
    python panel.py --port 9000  -> başka port
    python panel.py --baslatma   -> takip otomatik başlamasın

Varsayılan olarak sadece bu bilgisayardan erişilebilir (127.0.0.1). Paneldeki "Telefondan erişim"
açılırsa ev ağındaki cihazlar PIN ile girebilir. Konsolsuz çalıştırmak için panel.bat (pythonw).
"""
import argparse
import gzip
import hashlib
import ipaddress
import json
import secrets
import socket
import struct
import subprocess
import sys
import threading
import time
import webbrowser
import zlib
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import tracker as t

HTML = Path(__file__).resolve().parent / "panel.html"      # eski panel: /eski (ve yeni panel yoksa /)
WEB = Path(__file__).resolve().parent / "panel_web"        # yeni panel: web/ klasöründen derlenir
WEB_TURLERI = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
               ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
               ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png"}
COOKIE = "fp_oturum"
OTURUM_GUN = 90


class Takip:
    """Takip döngüsünü arka planda çalıştırır."""

    def __init__(self):
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.status = {"calisiyor": False}
        self.thread = None
        self.lock = threading.Lock()

    def calisiyor(self):
        return bool(self.thread and self.thread.is_alive())

    def baslat(self):
        with self.lock:
            if self.calisiyor():
                return
            self.stop.clear()
            self.wake.clear()
            self.status["son_hata"] = ""
            self.thread = threading.Thread(target=self._run, daemon=True, name="takip")
            self.thread.start()

    def _run(self):
        try:
            t.run_loop(self.stop, self.wake, self.status)
        except Exception as e:
            self.status.update(calisiyor=False, son_hata=str(e)[:200])
            t.log(f"Panel: takip başlatılamadı HATA: {e}")

    def durdur(self):
        self.stop.set()
        self.wake.set()

    def simdi(self):
        if self.calisiyor():
            self.wake.set()
        else:
            self.baslat()


TAKIP = Takip()

# ---------------------------------------------------------------- yeni sürüm: çalışan kod diskteki dosyadan eski mi?
KOD = [Path(__file__).resolve(), Path(t.__file__).resolve()]


def _kod_ozeti():
    return hashlib.sha256(b"".join(f.read_bytes() for f in KOD)).hexdigest()


ACILIS_KODU = _kod_ozeti()
_KOD_SON = {}


def guncelleme_var():
    """Panel açıldıktan sonra program dosyaları değiştiyse True (yeniden başlatılana kadar eski kod çalışır)."""
    try:
        im = [f.stat().st_mtime_ns for f in KOD]
        if _KOD_SON.get("im") != im:
            _KOD_SON.update(im=im, yeni=_kod_ozeti() != ACILIS_KODU)
        return _KOD_SON["yeni"]
    except OSError:
        return False


def kod_saglam():
    """Yeniden başlatmadan önce: yarım kalmış bir dosya paneli hiç açılmaz hale getirmesin."""
    for f in KOD:
        try:
            compile(f.read_bytes(), str(f), "exec")
        except (SyntaxError, ValueError) as e:
            raise ValueError(f"{f.name} hatalı, panel eski sürümle çalışmaya devam ediyor: {e}")


def yeni_panel(port, takip):
    """Aynı ayarlarla yeni bir panel süreci açar; o, bu süreç kapanana kadar bekler (--yeniden)."""
    exe = Path(sys.executable)
    if t.WINDOWS and exe.with_name("pythonw.exe").exists():
        exe = exe.with_name("pythonw.exe")
    cmd = [str(exe), str(KOD[0]), "--yeniden", "--tarayici-acma", "--port", str(port), "--klasor", str(t.DATA)]
    if not takip:
        cmd.append("--baslatma")
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS} if t.WINDOWS \
        else {"start_new_session": True}
    subprocess.Popen(cmd, cwd=str(KOD[0].parent), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True, **kw)


def eskiyi_bekle(port, sure=30):
    """Yeniden başlatmada eski sürecin portu ve takip kilidini bırakmasını bekler."""
    son = time.time() + sure
    while time.time() < son:
        kilit = t.TekKopya()
        if port_free(port) and kilit.al():
            kilit.birak()
            return
        time.sleep(0.3)


def history(raw, limit=1500):
    """{urun_id: [[zaman, fiyat], ...]} — saatlik en düşüğe indirilir (grafik için)."""
    out = {}
    for pid, pts in raw.items():
        hourly = {}
        for d, v in pts:
            k = d.strftime("%Y-%m-%d %H:00")
            hourly[k] = min(v, hourly.get(k, v))
        out[pid] = [[k, v] for k, v in sorted(hourly.items())][-limit:]
    return out


# ---------------------------------------------------------------- Windows açılışında otomatik başlatma
def startup_file():
    import os
    appdata = os.environ.get("APPDATA")
    if not t.WINDOWS or not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "FiyatTakibi.vbs"


def autostart_get():
    f = startup_file()
    return bool(f and f.exists())


def autostart_set(on):
    f = startup_file()
    if not f:
        raise ValueError("Otomatik başlatma sadece Windows'ta destekleniyor.")
    if not on:
        f.unlink(missing_ok=True)
        return
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe") if exe.name.lower() == "python.exe" else exe
    here = Path(__file__).resolve()
    extra = f' --klasor ""{t.DATA}""' if t.DATA != here.parent else ""
    lines = ['Set s = CreateObject("WScript.Shell")',
             f's.CurrentDirectory = "{here.parent}"',
             f's.Run """{pyw}"" ""{here}"" --tarayici-acma{extra}", 0, False']
    # VBScript ANSI okur; Türkçe karakterli yollar için Windows kod sayfasıyla yaz
    f.write_text("\n".join(lines) + "\n", encoding="mbcs", errors="replace", newline="\r\n")


def log_tail(n=60):
    if not t.LOG.exists():
        return []
    with t.LOG.open("rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - 40_000))
        lines = f.read().decode("utf-8", "replace").splitlines()[1:]
    return lines[-n:]


# ---------------------------------------------------------------- telefondan erişim (ev ağı + PIN)
class Erisim:
    """Ayarlar veri klasöründe panel_erisim.json'da durur (git'e gitmez)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.hatali = {}        # ip -> [zamanlar]
        self.port = 8765

    @property
    def dosya(self):
        return t.DATA / "panel_erisim.json"

    def oku(self):
        d = t.load_json(self.dosya, {})
        if not d.get("pin"):
            d["pin"] = f"{secrets.randbelow(10**6):06d}"
            d.setdefault("ag", False)
            d.setdefault("oturumlar", {})
            self.yaz(d)
        return d

    def yaz(self, d):
        t.save_json(self.dosya, d)

    def ag_acik(self):
        return bool(self.oku().get("ag"))

    def ag_ayarla(self, acik):
        with self.lock:
            d = self.oku()
            d["ag"] = bool(acik)
            self.yaz(d)

    def pin_yenile(self):
        """Yeni PIN üretir ve bütün telefon oturumlarını kapatır."""
        with self.lock:
            d = self.oku()
            d["pin"] = f"{secrets.randbelow(10**6):06d}"
            d["oturumlar"] = {}
            self.yaz(d)

    @staticmethod
    def _h(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def giris(self, ip, pin):
        """Doğru PIN -> yeni oturum anahtarı. Yanlışsa ValueError (hız sınırlı)."""
        now = time.time()
        with self.lock:
            son = [x for x in self.hatali.get(ip, []) if now - x < 600]
            herkes = sum(1 for v in self.hatali.values() for x in v if now - x < 3600)
            if len(son) >= 5 or herkes >= 30:
                raise ValueError("Çok fazla yanlış deneme. 10 dakika sonra tekrar dene.")
            d = self.oku()
            if not secrets.compare_digest(str(pin or "").strip(), d["pin"]):
                self.hatali[ip] = son + [now]
                raise ValueError(f"PIN yanlış. ({5 - len(son) - 1} deneme hakkın kaldı)")
            self.hatali.pop(ip, None)
            token = secrets.token_urlsafe(32)
            ot = {k: v for k, v in (d.get("oturumlar") or {}).items() if now - v < OTURUM_GUN * 86400}
            ot[self._h(token)] = now
            d["oturumlar"] = dict(sorted(ot.items(), key=lambda kv: kv[1])[-20:])
            self.yaz(d)
            return token

    def gecerli(self, token):
        if not token:
            return False
        v = (self.oku().get("oturumlar") or {}).get(self._h(token))
        return bool(v and time.time() - v < OTURUM_GUN * 86400)


ERISIM = Erisim()


def lan_ip():
    """Bu bilgisayarın ev ağındaki adresi (paket göndermez, sadece yönlendirme tablosuna bakar)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


def ozel_ip(ip):
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        if a.version == 6 and a.ipv4_mapped:
            a = a.ipv4_mapped
        return a.is_private or a.is_link_local
    except ValueError:
        return False


def _png(size):
    """Ana ekran ikonu: petrol yeşili zemin üzerinde aşağı inen fiyat çizgisi (PIL gerektirmeden)."""
    pts = [(0.18, 0.36), (0.38, 0.52), (0.52, 0.44), (0.80, 0.70)]
    pts = [(x * size, y * size) for x, y in pts]
    w = size * 0.075

    def seg_d(px, py, a, b):
        (x1, y1), (x2, y2) = a, b
        dx, dy = x2 - x1, y2 - y1
        u = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
        return ((px - x1 - u * dx) ** 2 + (py - y1 - u * dy) ** 2) ** 0.5

    tip = pts[-1]
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            r, g, b = 15, 63, 55
            d = min(seg_d(x + .5, y + .5, pts[i], pts[i + 1]) for i in range(len(pts) - 1))
            a = max(0.0, min(1.0, w / 2 - d + 0.5))
            dt = ((x + .5 - tip[0]) ** 2 + (y + .5 - tip[1]) ** 2) ** 0.5
            a = max(a, max(0.0, min(1.0, w * 1.1 - dt + 0.5)))
            r, g, b = (round(c + (255 - c) * a) for c in (r, g, b))
            row += bytes((r, g, b))
        rows.append(bytes(row))

    def chunk(k, data):
        c = k + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


_IKON = {}


def ikon(size):
    if size not in _IKON:
        _IKON[size] = _png(size)
    return _IKON[size]


MANIFEST = {
    "name": "Fiyat Takibi", "short_name": "Fiyatlar", "start_url": "/", "scope": "/",
    "display": "standalone", "background_color": "#e9efed", "theme_color": "#0f3f37",
    "icons": [{"src": "/ikon-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "/ikon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}],
}

GIRIS_HTML = """<!doctype html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Fiyat Takibi</title>
<link rel="manifest" href="/manifest.json"><link rel="apple-touch-icon" href="/ikon-180.png">
<meta name="theme-color" content="#0f3f37"><meta name="apple-mobile-web-app-capable" content="yes">
<style>body{font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#e9efed;color:#0e2a26;margin:0;
display:flex;min-height:100vh;align-items:center;justify-content:center}
form{width:min(320px,90vw);text-align:center}h1{font-size:20px}p{color:#526862;font-size:14px}
input{font-size:28px;letter-spacing:8px;text-align:center;width:100%;box-sizing:border-box;padding:12px;
border:1px solid #d3dedb;border-radius:14px}button{margin-top:12px;width:100%;padding:12px;font-size:16px;border:0;
border-radius:99px;background:#0f4a40;color:#fff}#e{color:#dc2626;min-height:20px}
@media(prefers-color-scheme:dark){body{background:#0a1311;color:#e5efec}p{color:#94aaa4}input{background:#1a2b27;color:#e5efec;border-color:#243732}}</style></head><body>
<form id="f"><h1>Fiyat Takibi</h1><p>Bilgisayardaki panelde yazan 6 haneli PIN'i gir.</p>
<input id="pin" inputmode="numeric" autocomplete="one-time-code" maxlength="6" autofocus>
<button>Giriş</button><p id="e"></p></form>
<script>document.getElementById('f').onsubmit=async e=>{e.preventDefault();
const r=await fetch('/api/giris',{method:'POST',headers:{'X-Panel':'1','Content-Type':'application/json'},
body:JSON.stringify({pin:document.getElementById('pin').value})});const j=await r.json();
if(j.tamam)location.href='/';else document.getElementById('e').textContent=j.hata||'Hata';};</script>
</body></html>"""


def telefon_bilgisi():
    d = ERISIM.oku()
    ip = lan_ip()
    return {"acik": bool(d.get("ag")), "pin": d["pin"], "oturum": len(d.get("oturumlar") or {}),
            "adres": f"http://{ip}:{ERISIM.port}/" if ip else None}


_DURUM = {"anahtar": None, "veri": None}
_DURUM_KILIT = threading.Lock()


def _dosya_izi(f):
    try:
        st = f.stat()
        return str(f), st.st_mtime_ns, st.st_size
    except OSError:
        return str(f), 0, 0


def durum():
    """Panelin 4 saniyede bir istediği veri. Geçmişten hesaplanan kısım dosyalar değişmedikçe (en çok bir dakika)
    saklanır; aynı anda gelen istekler hesabı bir kez yaptırır."""
    with _DURUM_KILIT:
        key = tuple(map(_dosya_izi, (t.CONFIG, t.STATE, t.HISTORY, t.NOTIFS))) + (int(time.time() // 60),)
        if _DURUM["anahtar"] != key:
            _DURUM.update(veri=_urun_durumu(), anahtar=key)
        veri = _DURUM["veri"]
    s = dict(TAKIP.status)
    s["calisiyor"] = TAKIP.calisiyor()
    return {**veri, "takip": s, "simdi": time.time(), "log": log_tail(),
            "guncelleme": guncelleme_var(), "otobaslat": autostart_get()}


def _urun_durumu():
    cfg = t.load_json(t.CONFIG, {})
    prods = t.products(cfg)
    state = t.load_json(t.STATE, {})
    t.migrate_state(cfg, state, prods)
    per = state.get("_urun") or {}
    raw = t.load_history(prods)
    hist = history(raw)
    magazalar, son_kayitlar = t.store_lows(prods), t.recent_records(prods)
    items = []
    for p in prods:
        st = per.get(p["id"]) or {}
        en_dusuk, en_dusuk_t = t.lowest_seen(p, raw.get(p["id"]), st.get("en_dusuk"), st.get("en_dusuk_zaman"))
        srcs = {}
        for u in p.get("linkler") or []:
            k = t.source_of(u)
            srcs[k] = srcs.get(k, 0) + 1
        items.append({
            "id": p["id"], "ad": p["ad"], "kisa_ad": p.get("kisa_ad", ""), "aktif": p.get("aktif", True),
            "not": p.get("not", ""),
            "hedef_fiyat": p.get("hedef_fiyat") or 0, "erken_uyari_fiyat": p.get("erken_uyari_fiyat") or 0,
            "min_fiyat": p.get("min_fiyat") or 0, "max_fiyat": p.get("max_fiyat") or 0,
            "zorunlu_kelimeler": p.get("zorunlu_kelimeler") or [], "haric_kelimeler": p.get("haric_kelimeler") or [],
            "yasakli_saticilar": p.get("yasakli_saticilar") or [],
            "gecmis_aktarildi": (state.get("_gecmis_aktarildi") or {}).get(p["id"]),
            "sadece_distributor": bool(t.opt(cfg, p, "sadece_distributor", False)),
            "linkler": p.get("linkler") or [], "kaynaklar": srcs,
            "son": st.get("son"), "en_dusuk": en_dusuk, "en_dusuk_zaman": en_dusuk_t,
            "satici": st.get("satici"), "link": st.get("link"), "zaman": st.get("zaman"),
            "teklifler": st.get("teklifler") or [], "teklif_sayisi": st.get("teklif_sayisi"), "renk_fiyatlari": st.get("renk_fiyatlari") or {},
            "hedef_onerileri": [] if p.get("alindi") else
            t.target_suggestions(cfg, raw.get(p["id"]) or [], st.get("son")),
            "magaza_dipleri": magazalar.get(p["id"], []), "son_kayitlar": son_kayitlar.get(p["id"], []),
            "yanlis_fiyatlar": p.get("yanlis_fiyatlar") or [],
            "riskli": st.get("riskli") or [], "gecmis": hist.get(p["id"], []),
            "analiz": st.get("analiz") or {}, "alindi": p.get("alindi"),
            "koruma_gun": t.protection_days_left(cfg, p),
            "rekor_dusus_bildirimi": bool(t.opt(cfg, p, "rekor_dusus_bildirimi", False)),
            "min_dusus_yuzde": t.opt(cfg, p, "min_dusus_yuzde", 0) or 0,
            "min_dusus_tl": t.opt(cfg, p, "min_dusus_tl", 0) or 0,
            "resim": p.get("resim") or (state.get("_resim") or {}).get(p["id"]),
            "sessiz_kadar": p.get("sessiz_kadar") if t.muted_until(p) else None,
            "bekle": None if p.get("alindi") or st.get("son") is None else
            t.wait_advice(cfg, p, raw.get(p["id"]) or [], st["son"], st.get("analiz") or {}),
        })
    saved = sum((u["alindi"] or {}).get("tasarruf", 0) for u in items if u["alindi"])
    return {"urunler": items, "aciklik": t.tracking_gaps(cfg),
            "durma_uyarisi": t.silence_hours(cfg) if (cfg.get("bildirim") or {}).get("ntfy_konu") else None,
            "toplam_tasarruf": saved,
            "kaynak_durumu": t.source_status(state),
            "silinenler": [{"id": x.get("id"), "ad": x.get("ad"), "silinme": x.get("silinme")}
                           for x in reversed(cfg.get("silinenler") or [])],
            "tel_sessiz": (cfg.get("bildirim") or {}).get("tel_sessiz_saatler", t.TEL_SESSIZ_VARSAYILAN),
            "sepetler": [t.basket_status(cfg, state, b) for b in t.baskets(cfg)],
            "olaylar": {"bildirimler": t.recent_notifications(40), "degisimler": t.price_changes(prods, raw)},
            "eski_config": cfg.get("urunler") is None}


def ilk_ekran(html):
    """Büyük kutunun ürünü ve fiyatını sayfaya yazar; yavaş telefonda da fiyat hemen görünür.
    Seçim kuralı web/components/Panel.tsx ile aynı: açık ürünlerden hedefine en yakın olan."""
    v = {"durum": "", "ad": "\u00a0", "fiyat": "\u00a0", "satici": "\u00a0"}
    try:
        per = t.load_json(t.STATE, {}).get("_urun") or {}
        en = None
        for p in t.products(t.load_json(t.CONFIG, {})):
            if p.get("alindi") or not p.get("aktif", True):
                continue
            st = per.get(p["id"]) or {}
            son, hedef = st.get("son"), p.get("hedef_fiyat") or 0
            uzak = 9 if son is None else (son - hedef) / hedef if hedef else 5
            if en is None or uzak < en[0]:
                en = (uzak, p["ad"], son, hedef, st.get("satici"))
        if en:
            _, ad, son, hedef, satici = en
            v["ad"] = ad
            if son is not None:
                v["fiyat"] = (f"{son:,.0f}" if son >= 1000 else f"{son:,.2f}".rstrip("0").rstrip(".")
                              ).translate(str.maketrans(",.", ".,"))
                v["satici"] = f"{satici}, en ucuz teklif" if satici else "\u00a0"
                v["durum"] = "hedefte" if hedef and son < hedef else ""
    except Exception as e:   # ilk ekran süsü yüzünden panel açılmazlık etmesin
        t.log(f"Panel: ilk ekran hazırlanamadı ({e})")
    for k, x in v.items():
        html = html.replace(f"[[{k}]]", escape(x))
    return html


class Handler(BaseHTTPRequestHandler):
    server_version = "FiyatPanel/1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", cache="no-store"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        gz = (len(data) > 1400 and ctype.startswith(("text/", "application/json"))
              and "gzip" in (self.headers.get("Accept-Encoding") or ""))
        if gz:
            data = gzip.compress(data, 6)
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if gz:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(data)

    def _host(self):
        h = (self.headers.get("Host") or "").strip().lower()
        if h.startswith("["):
            return h[1:h.find("]")] if "]" in h else h
        return h.rsplit(":", 1)[0] if h.count(":") == 1 else h

    def _erisim(self):
        """'yerel' (bu bilgisayar), 'ag' (ev ağındaki cihaz) ya da None (yasak).
        Host başlığı da kontrol edilir: kötü niyetli bir sitenin DNS hilesiyle (rebinding) panele
        ulaşmasını engeller."""
        ip, host = self.client_address[0], self._host()
        if ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            return "yerel" if host in ("127.0.0.1", "localhost") else None
        if not ERISIM.ag_acik() or not ozel_ip(ip):
            return None
        if host.endswith(".local") or ozel_ip(host):
            return "ag"
        return None

    def _oturum(self):
        c = SimpleCookie()
        try:
            c.load(self.headers.get("Cookie") or "")
        except Exception:
            return False
        return ERISIM.gecerli(c[COOKIE].value if COOKIE in c else None)

    def do_GET(self):
        kim = self._erisim()
        if not kim:
            return self._send(403, {"hata": "yasak"})
        path = urlparse(self.path).path
        if path == "/manifest.json":
            return self._send(200, json.dumps(MANIFEST).encode(), "application/manifest+json")
        if path in ("/ikon-180.png", "/ikon-192.png", "/ikon-512.png", "/favicon.ico"):
            hazir = WEB / path[1:]   # çizmek yavaş (512 px saniyeler sürer), derlenmiş panelde hazır gelir
            size = 32 if path == "/favicon.ico" else int(path[6:9])
            return self._send(200, hazir.read_bytes() if hazir.is_file() else ikon(size), "image/png",
                              "private, max-age=86400")
        if kim == "ag" and not self._oturum():
            if path == "/":
                return self._send(200, GIRIS_HTML.encode("utf-8"), "text/html; charset=utf-8")
            return self._send(401, {"hata": "giriş gerekli"})
        if path == "/eski" or (path == "/" and not (WEB / "index.html").exists()):
            return self._send(200, HTML.read_bytes(), "text/html; charset=utf-8")
        if path == "/" or path.startswith("/_next/"):
            return self._web(path)
        if path == "/api/yedek":
            if kim != "yerel":
                return self._send(403, {"hata": "Yedek sadece bu bilgisayardan indirilebilir."})
            return self._yedek()
        if path == "/api/gecmis.csv":
            return self._gecmis_csv(parse_qs(urlparse(self.path).query).get("id", [""])[0])
        if path == "/api/liste.json":
            ids = [x for x in parse_qs(urlparse(self.path).query).get("id", [""])[0].split(",") if x]
            body = json.dumps(t.export_products(t.load_json(t.CONFIG, {}), ids or None),
                              ensure_ascii=False, indent=2).encode("utf-8")
            return self._indir(body, "application/json; charset=utf-8",
                               time.strftime("fiyat-takibi-liste-%Y%m%d.json"))
        if path == "/api/durum":
            d = durum()
            d["uzak"] = kim == "ag"
            if kim == "yerel":
                d["telefon"] = telefon_bilgisi()
            return self._send(200, d)
        self._send(404, {"hata": "yok"})

    def _web(self, path):
        """panel_web içinden dosya sunar; klasör dışına çıkan yolları reddeder."""
        f = (WEB / (unquote(path).lstrip("/") or "index.html")).resolve()
        if not f.is_relative_to(WEB) or f.suffix not in WEB_TURLERI or not f.is_file():
            return self._send(404, {"hata": "yok"})
        if f.name == "index.html":
            return self._send(200, ilk_ekran(f.read_text(encoding="utf-8")).encode("utf-8"), WEB_TURLERI[".html"])
        # /_next/static dosyalarının adında içerik özeti var, değişince adı da değişir
        sabit = path.startswith("/_next/static/")
        return self._send(200, f.read_bytes(), WEB_TURLERI[f.suffix],
                          "private, max-age=31536000, immutable" if sabit else "no-cache")

    def _indir(self, data, ctype, name):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _gecmis_csv(self, pid):
        """Bir ürünün fiyat geçmişi: tarih;fiyat (Excel Türkçe ayarlarıyla açılsın diye ; ve virgüllü sayı)."""
        prods = [p for p in t.products(t.load_json(t.CONFIG, {})) if p["id"] == pid]
        if not prods:
            return self._send(404, {"hata": "ürün yok"})
        pts = sorted(t.load_history(prods).get(pid) or [])
        rows = ["tarih;fiyat_tl"] + [f"{d:%Y-%m-%d %H:%M};{v:.2f}".replace(".", ",") for d, v in pts]
        data = ("\ufeff" + "\r\n".join(rows) + "\r\n").encode("utf-8")
        return self._indir(data, "text/csv; charset=utf-8", f"{pid}-fiyat-gecmisi.csv")

    def _yedek(self):
        """Ayarlar + durum + fiyat geçmişi + bildirimler tek zip (PIN / oturum dosyası hariç)."""
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for f in (t.CONFIG, t.STATE, t.HISTORY, t.NOTIFS):
                if f.exists():
                    z.write(f, f.name)
        data = buf.getvalue()
        name = time.strftime("fiyat-takibi-yedek-%Y%m%d-%H%M.zip")
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    SADECE_YEREL = {"/api/kapat", "/api/yeniden_baslat", "/api/otobaslat", "/api/telefon", "/api/telefon/pin"}

    def do_POST(self):
        # Başka sitelerin bu panele istek atmasını engelle: izinli host + özel başlık
        kim = self._erisim()
        if not kim or self.headers.get("X-Panel") != "1":
            return self._send(403, {"hata": "yasak"})
        n = int(self.headers.get("Content-Length") or 0)
        if n > 100_000:
            return self._send(413, {"hata": "çok büyük"})
        try:
            d = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except ValueError:
            return self._send(400, {"hata": "geçersiz istek"})
        path = urlparse(self.path).path
        if path == "/api/giris":
            if kim == "yerel":
                return self._send(200, {"tamam": True})
            try:
                token = ERISIM.giris(self.client_address[0], d.get("pin"))
            except ValueError as e:
                t.log(f"Panel: telefondan hatalı PIN ({self.client_address[0]})")
                return self._send(403, {"hata": str(e)})
            t.log(f"Panel: telefondan giriş yapıldı ({self.client_address[0]})")
            body = json.dumps({"tamam": True}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Set-Cookie", f"{COOKIE}={token}; Path=/; Max-Age={OTURUM_GUN * 86400}; "
                                           "HttpOnly; SameSite=Strict")
            self.end_headers()
            self.wfile.write(body)
            return
        if kim == "ag":
            if not self._oturum():
                return self._send(401, {"hata": "giriş gerekli"})
            if path in self.SADECE_YEREL:
                return self._send(403, {"hata": "Bu ayar sadece bilgisayardaki panelden değiştirilebilir."})
        cfg = t.load_json(t.CONFIG, None)
        if cfg is None:
            return self._send(500, {"hata": "config.json okunamadı"})
        try:
            if path == "/api/baslat":
                TAKIP.baslat()
            elif path == "/api/durdur":
                TAKIP.durdur()
            elif path == "/api/simdi":
                TAKIP.simdi()
            elif path == "/api/test":
                t.notify(cfg, "🔔 Test bildirimi", "Fiyat paneli çalışıyor.\nBildirimler geliyor.")
            elif path == "/api/onizle":
                q = (d.get("q") or "").strip()
                if q.startswith("http") or "://" in q or q.startswith("www."):
                    if q.startswith("www."):
                        q = "https://" + q
                    return self._send(200, {"tip": "link", "urun": t.preview_link(q)})
                return self._send(200, {"tip": "arama", "sonuclar": t.search_products(q)})
            elif path == "/api/urun/ekle":
                p = t.add_product(cfg, d)
                TAKIP.simdi()
                return self._send(200, {"tamam": True, "id": p["id"]})
            elif path == "/api/urun/guncelle":
                t.update_product(cfg, d.pop("id", ""), d)
            elif path == "/api/urun/aldim":
                t.mark_bought(cfg, d.get("id", ""), d.get("fiyat"))
            elif path == "/api/sessiz_saatler":
                t.set_quiet_hours(cfg, d.get("baslangic"), d.get("bitis"))
            elif path == "/api/durma_uyarisi":
                t.set_silence_alarm(cfg, bool(d.get("acik")))
                if d.get("acik") and TAKIP.calisiyor():
                    TAKIP.simdi()
            elif path == "/api/urun/ice_aktar":
                sonuc = t.import_products(cfg, d.get("veri"))
                TAKIP.simdi()
                return self._send(200, {"tamam": True, **sonuc})
            elif path == "/api/urun/geri_yukle":
                t.restore_product(cfg, d.get("id", ""))
                TAKIP.simdi()
            elif path == "/api/urun/sessiz":
                t.mute_product(cfg, d.get("id", ""), d.get("saat", 0))
            elif path == "/api/urun/satici_yoksay":
                t.ignore_seller(cfg, d.get("id", ""), d.get("satici", ""))
            elif path == "/api/urun/yanlis_fiyat":
                t.mark_wrong_price(cfg, d.get("id", ""), d.get("satici"), d.get("fiyat"), bool(d.get("geri")))
                if TAKIP.calisiyor():
                    TAKIP.simdi()
            elif path == "/api/urun/geri_al":
                t.unmark_bought(cfg, d.get("id", ""))
            elif path == "/api/otobaslat":
                autostart_set(bool(d.get("acik")))
            elif path == "/api/urun/sil":
                t.delete_product(cfg, d.get("id", ""))
            elif path == "/api/sepet/kaydet":
                t.save_basket(cfg, d)
            elif path == "/api/sepet/sil":
                t.delete_basket(cfg, d.get("id", ""))
            elif path == "/api/telefon":
                acik = bool(d.get("acik"))
                if acik != ERISIM.ag_acik():
                    ERISIM.ag_ayarla(acik)
                    t.log("Panel: telefondan erişim " + ("açıldı" if acik else "kapatıldı"))
                    YENIDEN_BAGLA.set()   # sunucu yeni adrese bağlanarak yeniden açılır
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
            elif path == "/api/telefon/pin":
                ERISIM.pin_yenile()
                t.log("Panel: telefon PIN'i yenilendi, telefon oturumları kapatıldı")
            elif path == "/api/yeniden_baslat":
                kod_saglam()
                YENI_SUREC["takip"] = TAKIP.calisiyor()
                t.log("Panel yeniden başlatılıyor")
                TAKIP.durdur()
                threading.Thread(target=self.server.shutdown, daemon=True).start()
            elif path == "/api/kapat":
                TAKIP.durdur()
                threading.Thread(target=self.server.shutdown, daemon=True).start()
            else:
                return self._send(404, {"hata": "yok"})
        except ValueError as e:
            return self._send(400, {"hata": str(e)})
        except Exception as e:
            t.log(f"Panel HATA: {e}")
            return self._send(500, {"hata": str(e)[:200]})
        self._send(200, {"tamam": True})


YENIDEN_BAGLA = threading.Event()
YENI_SUREC = {}   # doluysa panel kapanırken yerine yenisi açılır


class Sunucu(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def sunucu(port):
    """Telefondan erişim açıksa ev ağına (0.0.0.0), değilse sadece bu bilgisayara bağlanır."""
    if ERISIM.ag_acik():
        try:
            srv = Sunucu(("0.0.0.0", port), Handler)
            t.log(f"Panel ev ağına açık: {telefon_bilgisi()['adres'] or 'ağ adresi bulunamadı'}")
            return srv
        except OSError as e:
            t.log(f"Panel ev ağına açılamadı ({e}); sadece bu bilgisayardan erişilebilir")
    for _ in range(20):   # yeniden bağlanırken eski soket kapanana kadar bekle
        try:
            return Sunucu(("127.0.0.1", port), Handler)
        except OSError:
            time.sleep(0.25)
    return Sunucu(("127.0.0.1", port), Handler)


def port_free(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def main():
    ap = argparse.ArgumentParser(description="Fiyat takibi paneli")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--baslatma", action="store_true", help="takibi otomatik başlatma")
    ap.add_argument("--tarayici-acma", action="store_true", help="tarayıcıyı otomatik açma")
    ap.add_argument("--klasor", help="config/state/log klasörü")
    ap.add_argument("--yeniden", action="store_true", help=argparse.SUPPRESS)   # panel kendini yeniden başlatırken
    args = ap.parse_args()
    if args.klasor:
        t.set_data_dir(args.klasor)
    if args.yeniden:
        eskiyi_bekle(args.port)
    url = f"http://127.0.0.1:{args.port}/"
    if not port_free(args.port):   # panel zaten açık: sadece tarayıcıyı aç
        if not args.tarayici_acma:
            webbrowser.open(url)
        return
    if not t.CONFIG.exists():
        sys.exit("config.json yok. Önce kurulum.bat'ı çalıştır (veya config.example.json'ı config.json olarak kopyala).")
    ERISIM.port = args.port
    srv = sunucu(args.port)
    t.log(f"Panel açıldı: {url}")
    if not args.baslatma:
        TAKIP.baslat()
    if not args.tarayici_acma:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        while True:
            srv.serve_forever()
            srv.server_close()
            if not YENIDEN_BAGLA.is_set():
                break
            YENIDEN_BAGLA.clear()
            srv = sunucu(args.port)
    except KeyboardInterrupt:
        pass
    finally:
        TAKIP.durdur()
        if TAKIP.thread:
            TAKIP.thread.join(timeout=5)
        t.log("Panel kapandı.")
        if YENI_SUREC:
            yeni_panel(args.port, YENI_SUREC["takip"])


if __name__ == "__main__":
    main()
