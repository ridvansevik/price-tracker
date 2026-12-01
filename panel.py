"""
Fiyat takibi paneli — tarayıcıdan ürün ekle/düzenle, takibi başlat/durdur, fiyatları ve kayıtları gör.

    python panel.py              -> http://127.0.0.1:8765 açılır, takip otomatik başlar
    python panel.py --port 9000  -> başka port
    python panel.py --baslatma   -> takip otomatik başlamasın

Sadece bu bilgisayardan erişilebilir (127.0.0.1). Konsolsuz çalıştırmak için panel.bat (pythonw).
"""
import argparse
import csv
import json
import socket
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import tracker as t

HTML = Path(__file__).resolve().parent / "panel.html"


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


def history(prods, limit=1500):
    """{urun_id: [[zaman, fiyat], ...]} — saatlik en düşüğe indirilir (grafik için)."""
    out = {}
    for pid, pts in t.load_history(prods).items():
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


def durum():
    cfg = t.load_json(t.CONFIG, {})
    prods = t.products(cfg)
    state = t.load_json(t.STATE, {})
    t.migrate_state(cfg, state, prods)
    per = state.get("_urun") or {}
    hist = history(prods)
    items = []
    for p in prods:
        st = per.get(p["id"]) or {}
        srcs = {}
        for u in p.get("linkler") or []:
            k = t.source_of(u)
            srcs[k] = srcs.get(k, 0) + 1
        items.append({
            "id": p["id"], "ad": p["ad"], "kisa_ad": p.get("kisa_ad", ""), "aktif": p.get("aktif", True),
            "hedef_fiyat": p.get("hedef_fiyat") or 0, "erken_uyari_fiyat": p.get("erken_uyari_fiyat") or 0,
            "min_fiyat": p.get("min_fiyat") or 0, "max_fiyat": p.get("max_fiyat") or 0,
            "zorunlu_kelimeler": p.get("zorunlu_kelimeler") or [], "haric_kelimeler": p.get("haric_kelimeler") or [],
            "sadece_distributor": bool(t.opt(cfg, p, "sadece_distributor", False)),
            "linkler": p.get("linkler") or [], "kaynaklar": srcs,
            "son": st.get("son"), "en_dusuk": st.get("en_dusuk"), "en_dusuk_zaman": st.get("en_dusuk_zaman"),
            "satici": st.get("satici"), "link": st.get("link"), "zaman": st.get("zaman"),
            "teklifler": st.get("teklifler") or [], "gecmis": hist.get(p["id"], []),
            "analiz": st.get("analiz") or {}, "alindi": p.get("alindi"),
        })
    s = dict(TAKIP.status)
    s["calisiyor"] = TAKIP.calisiyor()
    saved = sum((u["alindi"] or {}).get("tasarruf", 0) for u in items if u["alindi"])
    return {"takip": s, "simdi": time.time(), "urunler": items, "log": log_tail(),
            "otobaslat": autostart_get(), "toplam_tasarruf": saved,
            "eski_config": cfg.get("urunler") is None}


class Handler(BaseHTTPRequestHandler):
    server_version = "FiyatPanel/1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _local_host(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self._local_host():
            return self._send(403, {"hata": "yasak"})
        path = urlparse(self.path).path
        if path == "/":
            return self._send(200, HTML.read_bytes(), "text/html; charset=utf-8")
        if path == "/api/durum":
            return self._send(200, durum())
        self._send(404, {"hata": "yok"})

    def do_POST(self):
        # Başka sitelerin bu panele istek atmasını engelle: sadece yerel host + özel başlık
        if not self._local_host() or self.headers.get("X-Panel") != "1":
            return self._send(403, {"hata": "yasak"})
        n = int(self.headers.get("Content-Length") or 0)
        try:
            d = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except ValueError:
            return self._send(400, {"hata": "geçersiz istek"})
        path = urlparse(self.path).path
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
            elif path == "/api/urun/geri_al":
                t.unmark_bought(cfg, d.get("id", ""))
            elif path == "/api/otobaslat":
                autostart_set(bool(d.get("acik")))
            elif path == "/api/urun/sil":
                t.delete_product(cfg, d.get("id", ""))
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


def port_free(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def main():
    ap = argparse.ArgumentParser(description="Fiyat takibi paneli")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--baslatma", action="store_true", help="takibi otomatik başlatma")
    ap.add_argument("--tarayici-acma", action="store_true", help="tarayıcıyı otomatik açma")
    ap.add_argument("--klasor", help="config/state/log klasörü")
    args = ap.parse_args()
    if args.klasor:
        t.set_data_dir(args.klasor)
    url = f"http://127.0.0.1:{args.port}/"
    if not port_free(args.port):   # panel zaten açık: sadece tarayıcıyı aç
        if not args.tarayici_acma:
            webbrowser.open(url)
        return
    if not t.CONFIG.exists():
        sys.exit("config.json yok. Önce kurulum.bat'ı çalıştır (veya config.example.json'ı config.json olarak kopyala).")
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    t.log(f"Panel açıldı: {url}")
    if not args.baslatma:
        TAKIP.baslat()
    if not args.tarayici_acma:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        TAKIP.durdur()
        if TAKIP.thread:
            TAKIP.thread.join(timeout=5)
        t.log("Panel kapandı.")


if __name__ == "__main__":
    main()
