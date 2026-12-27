"""
Fiyat takipçisi — Türkiye'deki mağaza ve fiyat karşılaştırma sitelerinden çok ürünlü fiyat alarmı.

Kullanım:
    python tracker.py                         sürekli takip (config'teki aralıkla)
    python tracker.py --once                  tek kontrol yapar ve çıkar
    python tracker.py --test                  test bildirimi gönderir
    python tracker.py --liste                 takip edilen ürünleri ve son fiyatları gösterir
    python tracker.py --ekle "Ürün adı" --hedef 1500 URL [URL ...]
                                              yeni ürün ekler (Epey/Cimri/Akakçe/Hepsiburada/mağaza linkleri)
    python tracker.py --kapat ID / --ac ID    ürünün takibini durdurur / yeniden açar
    python tracker.py --donustur              eski tek-iPhone config'ini yeni "urunler" biçimine çevirir
    --klasor KLASÖR                           config/state/log dosyaları için başka klasör kullan
"""
import argparse
import base64
import csv
import json
import os
import random
import re
import subprocess
import sys
import time
import traceback
import webbrowser
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote_plus, unquote

from bs4 import BeautifulSoup
from curl_cffi import requests

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent
WINDOWS = sys.platform == "win32"


def set_data_dir(d):
    global DATA, CONFIG, STATE, HISTORY, LOG, NOTIFS
    DATA = Path(d).resolve()
    NOTIFS = DATA / "bildirimler.jsonl"
    CONFIG = DATA / "config.json"
    STATE = DATA / "state.json"
    HISTORY = DATA / "fiyat_gecmisi.csv"
    LOG = DATA / "tracker.log"


set_data_dir(os.environ.get("TRACKER_KLASOR") or ROOT)

# ---------------------------------------------------------------- eski (tek iPhone) config desteği
# Eski config'te "urunler" yoksa iPhone 17 Pro ürünleri bu tanımlardan üretilir (bkz. legacy_products).
IPHONE_EPEY = {
    "256GB": "https://www.epey.com/akilli-telefonlar/apple-iphone-17-pro.html",
    "512GB": "https://www.epey.com/akilli-telefonlar/apple-iphone-17-pro-512gb.html",
    "1TB": "https://www.epey.com/akilli-telefonlar/apple-iphone-17-pro-1tb.html",
}
IPHONE_CIMRI = [
    "https://www.cimri.com/cep-telefonlari/en-ucuz-apple-iphone-17-pro-256gb-abis-fiyatlari,2508499564",
    "https://www.cimri.com/cep-telefonlari/en-ucuz-apple-iphone-17-pro-256gb-gumus-fiyatlari,2508499565",
    "https://www.cimri.com/cep-telefonlari/en-ucuz-apple-iphone-17-pro-256gb-kozmik-turuncu-fiyatlari,2508500359",
    "https://www.cimri.com/cep-telefonlari/en-ucuz-apple-iphone-17-pro-512gb-abis-fiyatlari,2508500912",
    "https://www.cimri.com/cep-telefonlari/en-ucuz-apple-iphone-17-pro-512gb-gumus-fiyatlari,2508500913",
    "https://www.cimri.com/cep-telefonlari/en-ucuz-apple-iphone-17-pro-512gb-kozmik-turuncu-fiyatlari,2508500917",
    "https://www.cimri.com/cep-telefonlari/en-ucuz-apple-iphone-17-pro-1tb-abis-fiyatlari,2508500920",
    "https://www.cimri.com/cep-telefonlari/en-ucuz-apple-iphone-17-pro-1tb-gumus-fiyatlari,2508500921",
    "https://www.cimri.com/cep-telefonlari/en-ucuz-apple-iphone-17-pro-1tb-kozmik-turuncu-fiyatlari,2508500922",
]
IPHONE_AKAKCE = [
    "https://www.akakce.com/cep-telefonu/en-ucuz-iphone-17-pro-256-gb-abis-fiyati,1182771123.html",
    "https://www.akakce.com/cep-telefonu/en-ucuz-iphone-17-pro-256-gb-gumus-fiyati,1182771170.html",
    "https://www.akakce.com/cep-telefonu/en-ucuz-iphone-17-pro-256-gb-kozmik-turuncu-fiyati,1182771168.html",
]
IPHONE_COLORS = {"kozmik-turuncu": "Kozmik Turuncu", "turuncu": "Kozmik Turuncu", "abis": "Abis",
                 "derin mavi": "Abis", "mavi": "Abis", "lacivert": "Abis", "gumus": "Gümüş", "gümüş": "Gümüş",
                 "beyaz": "Gümüş", "silver": "Gümüş"}


def legacy_products(cfg):
    """Eski biçim (hafizalar / hedef_fiyat: {"256GB": ...}) -> ürün listesi."""
    out = []
    for h in cfg.get("hafizalar") or ["256GB"]:
        h = h.upper()
        hl = h.lower()
        out.append({
            "id": f"iphone17pro-{h.lower()}",
            "ad": f"iPhone 17 Pro {h}",
            "kisa_ad": h,
            "hedef_fiyat": (cfg.get("hedef_fiyat") or {}).get(h, 0),
            "erken_uyari_fiyat": (cfg.get("erken_uyari_fiyat") or {}).get(h, 0),
            "min_fiyat": 40000, "max_fiyat": 300000,
            "zorunlu_kelimeler": ["17 pro"],
            "haric_kelimeler": ["max"],
            "renkler": cfg.get("renkler") or [],
            "renk_esleme": IPHONE_COLORS,
            "apple_zam_alarmi": True,
            "linkler": ([IPHONE_EPEY[h]] if h in IPHONE_EPEY else [])
                       + [u for u in IPHONE_CIMRI if f"-pro-{hl}-" in u]
                       + [u for u in IPHONE_AKAKCE
                          if f"-pro-{hl.replace('gb', '-gb').replace('tb', '-tb')}-" in u],
        })
    return out


def products(cfg):
    """Config'teki ürünler (eski biçimse otomatik dönüştürülür)."""
    ps = cfg.get("urunler")
    if ps is None:
        ps = legacy_products(cfg)
    out = []
    for p in ps:
        p = dict(p)
        p.setdefault("id", slug(p.get("ad", "urun")))
        p.setdefault("ad", p["id"])
        out.append(p)
    return out


def opt(cfg, p, key, default=None):
    """Ürün ayarı varsa onu, yoksa genel ayarı döndürür."""
    if p is not None and key in p:
        return p[key]
    return cfg.get(key, default)


# ---------------------------------------------------------------- yardımcılar
if WINDOWS:
    os.system("")   # Windows konsolunda ANSI renklerini aç

C_RESET, C_DIM, C_BOLD = "\033[0m", "\033[2m", "\033[1m"
C_GREEN, C_RED, C_YELLOW, C_CYAN = "\033[92m", "\033[91m", "\033[93m", "\033[96m"
C_HIT = "\033[1;30;102m"   # yeşil zemin, siyah kalın yazı: hedefin altında

KONSOL_SADE = True   # main() config'ten günceller
DETAY_RE = re.compile(r"^(Epey |Cimri |Akakçe |Mağaza|Hepsiburada|Banka |Banka kampanyaları|Apple TR|USD/TRY|"
                      r"Stokta olmayan|Sonraki kontrol|\[)")


def log(msg, colored=None, console=None):
    """Dosyaya her şey yazılır. Konsol sade modda sadece özet, bildirim ve hatalar görünür.
    colored: konsolda gösterilecek renkli sürüm. console: konsola özel metin (False = gösterme)."""
    now = datetime.now()
    ts = f"[{now:%Y-%m-%d %H:%M:%S}]"
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{ts} {msg}\n")
    except OSError:
        pass
    if console is False or sys.stdout is None:   # panel (pythonw) altında konsol yok
        return
    if KONSOL_SADE:
        if console is None:
            if msg.startswith("BİLDİRİM"):
                console = "🔔 " + msg.split(": ", 1)[-1].split(" | ")[0]
            elif "HATA" in msg:
                console = f"{C_RED}{msg.splitlines()[0][:140]}{C_RESET}"
            elif DETAY_RE.match(msg):
                return
        print(f"{C_DIM}[{now:%H:%M}]{C_RESET} {console or colored or msg}", flush=True)
    else:
        print(f"{C_DIM}{ts}{C_RESET} {colored or msg}", flush=True)


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    for i in range(10):   # Windows: dosya o an başka işlemde açıksa (panel okuyor, antivirüs) kısa bekle
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == 9:
                raise
            time.sleep(0.2 * (i + 1))


def tl(x):
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " TL"


_TR = str.maketrans("çğıİöşüÇĞÖŞÜâ", "cgiiosucgosua")


def simple(s):
    return re.sub(r"[^a-z0-9 ]", "", (s or "").lower().translate(_TR)).strip()


def squash(s):
    return simple(s).replace(" ", "")


def slug(s):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", (s or "").lower().translate(_TR))).strip("-") or "urun"


class BotEngeli(RuntimeError):
    """Site otomatik erişimi engelledi (bot kontrolü sayfası). Aşmaya çalışılmaz; bir süre beklenir."""


BOT_RE = re.compile(r"errors/validateCaptcha|api-services-support@amazon\.com|cf-chl-|captcha-delivery\.com")


def host_of(url):
    return re.sub(r"^https?://(www\.)?", "", url).split("/")[0].lower()


def fetch(url, impersonations):
    last = None
    for imp in impersonations:
        try:
            r = requests.get(url, impersonate=imp, timeout=30,
                             headers={"Accept-Language": "tr-TR,tr;q=0.9"})
            if r.status_code == 200 and len(r.text) > 10_000:
                return r.text
            if BOT_RE.search(r.text[:20_000]):
                raise BotEngeli(f"{host_of(url)} bot kontrolü sayfası döndürdü")
            last = f"HTTP {r.status_code}"
            if r.status_code == 429:   # hız sınırı: biraz bekle
                time.sleep(random.uniform(20, 35))
                continue
        except BotEngeli:
            raise
        except Exception as e:
            last = str(e)
        time.sleep(1.5)
    raise RuntimeError(f"{url} alınamadı ({last})")


def norm_color(p, raw):
    """Ürünün renk_esleme tablosuyla rengi sadeleştirir; tablo yoksa kısa metni olduğu gibi bırakır."""
    r = (raw or "").strip().lower()
    for k, v in (p.get("renk_esleme") or {}).items():
        if k.lower() in r:
            return v
    raw = (raw or "").strip()
    return raw if 0 < len(raw) <= 30 else "-"


def title_color(p, title):
    """Renk ayrıca yazmıyorsa ilan adından bulur; yalnızca renk_esleme tablosundaki renkler, yoksa '-'."""
    c = norm_color(p, title)
    return c if c in (p.get("renk_esleme") or {}).values() else "-"


def source_of(url):
    h = host_of(url)
    if h.endswith("epey.com"):
        return "epey"
    if h.endswith("cimri.com"):
        return "cimri"
    if h.endswith("akakce.com"):
        return "akakce"
    if h.endswith("hepsiburada.com"):
        return "hepsiburada"
    return "magaza"


def links_of(p, src):
    return [u for u in p.get("linkler") or [] if source_of(u) == src]


# ---------------------------------------------------------------- kaynaklar
def scrape_epey(cfg, p):
    offers = []
    for url in links_of(p, "epey"):
        try:
            html = fetch(url, ["chrome", "safari17_0", "firefox133"])
        except Exception as e:
            log(f"Epey [{p['id']}] HATA: {e}")
            continue
        soup = BeautifulSoup(html, "html.parser")
        anchors = soup.select(".fiyatlar a.git")
        # title = "<Site> <Ürün adı> fiyatı": bütün linklerde ortak olan son kelimeler ürün adıdır
        titles = [re.sub(r"\s*fiyatı\s*$", "", a.get("title") or "").split() for a in anchors]
        common = 0
        if len(titles) >= 2:
            while all(len(t) > common for t in titles) and len({t[-1 - common] for t in titles}) == 1:
                common += 1
        n = 0
        for a, words in zip(anchors, titles):
            name_el = a.select_one(".urun_adi")
            sort_el = a.select_one(".urun_fiyat_sort")
            if not name_el or not sort_el:
                continue
            title = name_el.get_text(" ", strip=True)
            try:
                price = int(sort_el.get_text(strip=True)) / 100
            except ValueError:
                continue
            site = " ".join(words[:len(words) - common] if common < len(words) else words[:1]) or "?"
            color_el = a.select_one(".urun_adi .type")
            link = unquote(a.get("data-link") or "") or url
            color = norm_color(p, color_el.get_text() if color_el else "")
            offers.append({
                "kaynak": "Epey", "urun": p["id"], "renk": color if color != "-" else title_color(p, title),
                "fiyat": price, "satici": site, "baslik": title, "link": link,
            })
            n += 1
        log(f"Epey {p.get('kisa_ad') or p['ad']}: {n} teklif")
        time.sleep(random.uniform(1, 3))
    return offers


def cimri_history(html):
    """Cimri ürün sayfasındaki 'Fiyat Analizi' verisi -> {tarih: en düşük fiyat} (son ~90 gün, günlük)."""
    i = html.find('"priceHistoryTablePrices":')
    if i < 0:
        return {}
    try:
        arr, _ = json.JSONDecoder().raw_decode(html[html.find("[", i):])
    except ValueError:
        return {}
    out = {}
    for a in arr if isinstance(arr, list) else []:
        try:
            d = datetime.strptime(a["date"], "%d/%m/%Y").date()
            v = float(a.get("minPrice") or 0)
        except (KeyError, ValueError, TypeError):
            continue
        if v > 0:
            out[d.isoformat()] = min(v, out.get(d.isoformat(), v))
    return out


def _history_pending(state, pid):
    """Geçmiş henüz aktarılmadıysa ya da son deneme uyumsuz çıkıp bugün tekrar denenmediyse True."""
    d = (state.get("_gecmis_aktarildi") or {}).get(pid)
    return not d or (d.get("durum") == "uyumsuz" and d.get("t") != datetime.now().strftime("%Y-%m-%d"))


def scrape_cimri(cfg, p, state=None):
    offers = []
    want_hist = (state is not None and cfg.get("gecmis_ice_aktar", True)
                 and _history_pending(state, p["id"]))
    for url in links_of(p, "cimri"):
        color = norm_color(p, re.sub(r".*/en-ucuz-|-fiyatlari.*", "", url) if p.get("renk_esleme") else "")
        try:
            html = fetch(url, ["safari17_0", "firefox133", "chrome124"])
        except Exception as e:
            log(f"Cimri [{p['id']}] {color} HATA: {e}")
            continue
        if state is not None:
            m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html)
            remember_image(state, p, m.group(1) if m else None)
        if want_hist:
            tmp = state.setdefault("_cimri_gecmis", {}).setdefault(p["id"], {})
            for d, v in cimri_history(html).items():
                tmp[d] = min(v, tmp.get(d, v))
        n = 0
        for block in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
            try:
                data = json.loads(block)
            except json.JSONDecodeError:
                continue
            if not isinstance(data, dict) or data.get("@type") != "Product":
                continue
            name = data.get("name", "")
            for o in (data.get("offers") or {}).get("offers", []):
                if "InStock" not in (o.get("availability") or "InStock"):
                    continue
                if "NewCondition" not in (o.get("itemCondition") or "NewCondition"):
                    continue
                try:
                    price = float(o["price"])
                except (KeyError, ValueError, TypeError):
                    continue
                offers.append({
                    "kaynak": "Cimri", "urun": p["id"], "renk": color, "fiyat": price,
                    "satici": (o.get("seller") or {}).get("name", "?"), "baslik": name,
                    "link": o.get("url") or url,
                })
                n += 1
        log(f"Cimri {p.get('kisa_ad') or p['ad']} {color}: {n} teklif")
        time.sleep(random.uniform(1.5, 3.5))
    return offers


def campaign_note(text):
    """Akakçe'deki mağaza kampanya notundan işe yarayanı (kart puanı, kupon...) seç."""
    t = (text or "").strip()
    low = t.lower()
    if not re.search(r"\d", re.sub(r"n11|a101|\d+'?(de|da|te|ta)\b", "", low)):
        return None
    if any(w in low for w in ("kargo", "ücreti", "teslimat", "yorum")):
        return None
    if not any(w in low for w in ("puan", "indirim", "kupon", "%", " tl", "taksit", "chip", "bonus", "club", "hediye")):
        return None
    return t[:110]


def parse_shipping(el):
    """'Ücretsiz kargo' -> 0, '+ 49,90 TL kargo' -> 49.9, bilinmiyorsa None."""
    if el is None:
        return None
    t = el.get_text(" ", strip=True).lower()
    if "ücretsiz" in t or "bedava" in t:
        return 0.0
    m = re.search(r"(\d[\d.]*)(?:,(\d\d))?\s*tl", t)
    if m:
        return float(m.group(1).replace(".", "") + "." + (m.group(2) or "0"))
    return None


def akakce_rows(soup):
    """Akakçe ürün sayfasındaki stokta teklifler: [{fiyat, satici, baslik, notlar}]."""
    rows = []
    for li in soup.select("#PL > li"):
        pt, pn, v = li.select_one(".pt_v8"), li.select_one(".pn_v8"), li.select_one(".v_v8")
        if not (pt and pn and v):
            continue
        try:
            price = float(pt.get_text("", strip=True).replace("TL", "").replace(".", "").replace(",", ".").strip())
        except ValueError:
            continue
        stock = li.select_one(".stock_v8")
        if stock and "tükendi" in stock.get_text().lower():
            continue
        img = v.find("img")
        shop = (img.get("alt") if img else "") or v.get_text(" ", strip=True)
        sub = v.get_text("", strip=True)
        seller = f"{shop}/{sub.lstrip('/').strip()}" if sub.startswith("/") else shop
        note = campaign_note(li.select_one(".vds_v8").get_text(" ", strip=True) if li.select_one(".vds_v8") else "")
        rows.append({"fiyat": price, "satici": seller, "baslik": pn.get_text(" ", strip=True),
                     "notlar": [note] if note else [], "kargo": parse_shipping(li.select_one(".uk_v8"))})
    return rows


def remember_image(state, p, url):
    if url and url.startswith("http") and not p.get("resim"):
        state.setdefault("_resim", {}).setdefault(p["id"], url)


def scrape_akakce(cfg, state, prods):
    """Akakçe hız sınırı (HTTP 429) koyduğu için en fazla `akakce_min_dk` dakikada bir taranır;
    arada son başarılı sonuçlar (en fazla 60 dk eski) kullanılır. 429 gelirse tarama durur, bekleme başlar.
    Bütün ürünlerin Akakçe linkleri tek turda sırayla taranır."""
    cache = state.setdefault("_akakce_cache", {})   # url -> {"t": epoch, "urun": id, "offers": [...]}
    now = time.time()
    jobs = [(u, p) for p in prods for u in links_of(p, "akakce")]
    wanted_urls = {u for u, _ in jobs}
    for u in list(cache):
        if u not in wanted_urls or now - cache[u].get("t", 0) > 6 * 3600:
            cache.pop(u, None)
    fresh = {u: c for u, c in cache.items() if now - c.get("t", 0) < 3600}
    cached = [o for c in fresh.values() for o in c["offers"]]
    if not jobs:
        return []
    if host_paused(state, "akakce.com"):
        return cached
    if now - state.get("_akakce_son", 0) < float(cfg.get("akakce_min_dk", 10)) * 60:
        # hız sınırı yüzünden bekleme süresi: sadece hiç okunmamış (yeni eklenen) linkleri hemen oku
        jobs = [(u, p) for u, p in jobs if u not in fresh]
        if not jobs:
            return cached
    else:
        state["_akakce_son"] = now
    offers, done = [], set()
    for url, p in jobs:
        color = norm_color(p, re.sub(r".*/en-ucuz-|-fiyati.*", "", url) if p.get("renk_esleme") else "")
        cl = "" if color == "-" else f" {color}"
        try:
            soup = BeautifulSoup(fetch(url, ["chrome"]), "html.parser")
        except Exception as e:
            if "429" in str(e) or isinstance(e, BotEngeli):
                host_blocked(state, "akakce.com")   # kalanlar için önbellek kullanılır
                break
            fetch_fail(state, url, f"Akakçe {p.get('kisa_ad') or p['ad']}{cl}", e)
            offers += (fresh.get(url) or {}).get("offers", [])
            done.add(url)
            continue
        host_ok(state, "akakce.com")
        fetch_ok(state, url)
        remember_image(state, p, _page_image(soup))
        start = len(offers)
        for r in akakce_rows(soup):
            offers.append({"kaynak": "Akakçe", "urun": p["id"], "renk": color, "link": url, **r})
        log(f"Akakçe {p.get('kisa_ad') or p['ad']}{cl}: {len(offers) - start} teklif")
        cache[url] = {"t": now, "urun": p["id"], "offers": offers[start:]}
        done.add(url)
        time.sleep(random.uniform(3, 6))
    offers += [o for u, c in fresh.items() if u not in done for o in c["offers"]]
    return offers


# ---------------------------------------------------------------- bildirim
def remember_notification(title, body, url, oncelik, keep=300):
    """Panelde 'Son olaylar' için bildirimleri bildirimler.jsonl'e yazar (son `keep` tanesi tutulur)."""
    try:
        rec = json.dumps({"t": datetime.now().strftime("%Y-%m-%d %H:%M"), "baslik": title, "govde": body,
                          "link": url, "oncelik": oncelik}, ensure_ascii=False)
        with NOTIFS.open("a", encoding="utf-8") as f:
            f.write(rec + "\n")
        if NOTIFS.stat().st_size > keep * 1500:
            lines = NOTIFS.read_text(encoding="utf-8").splitlines()[-keep:]
            NOTIFS.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass


def recent_notifications(n=40):
    if not NOTIFS.exists():
        return []
    out = []
    for line in NOTIFS.read_text(encoding="utf-8").splitlines()[-n:]:
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out[::-1]


def price_changes(prods, raw, n=30, min_pct=0.5):
    """Fiyat geçmişinden son değişiklikler: [{t, urun, ad, eski, yeni}] (en yeni önce).
    Bir saatlik dalgalanmalar sayılmaz: her saatin en düşüğü karşılaştırılır."""
    names = {p["id"]: p.get("kisa_ad") or p["ad"] for p in prods}
    ev = []
    for pid, pts in raw.items():
        hourly = {}
        for d, v in pts:
            k = d.strftime("%Y-%m-%d %H:00")
            hourly[k] = min(v, hourly.get(k, v))
        prev = None
        for k, v in sorted(hourly.items()):
            if prev is not None and abs(v - prev) >= prev * min_pct / 100:
                ev.append({"t": k, "urun": pid, "ad": names.get(pid, pid), "eski": prev, "yeni": v})
            prev = v
    return sorted(ev, key=lambda e: e["t"], reverse=True)[:n]


def muted_until(p):
    """Ürün sessize alınmışsa bitiş zamanı (datetime), değilse None."""
    try:
        t = datetime.fromisoformat(p.get("sessiz_kadar") or "")
    except ValueError:
        return None
    return t if t > datetime.now() else None


def notify(cfg, title, body, url=None, oncelik=5):
    """oncelik: 1-5 (ntfy). 5 = acil (sesli alarm), 2 = sessiz özet."""
    b = cfg.get("bildirim", {})
    log(f"BİLDİRİM[{oncelik}]: {title} | {body.replace(chr(10), ' / ')}")
    remember_notification(title, body, url, oncelik)
    if b.get("windows", True) and WINDOWS:
        try:
            quiet = pc_quiet_now(b)
            windows_toast(title, body, url, loud=oncelik >= 4 and not quiet, silent=quiet)
        except Exception as e:
            log(f"Windows bildirimi HATA: {e}")
    if b.get("ntfy_konu"):
        try:
            pr = oncelik
            if oncelik < 5 and phone_quiet_now(b):   # gece: acil olmayanlar telefonu çaldırmasın
                pr = min(oncelik, 2)
            payload = {"topic": b["ntfy_konu"], "title": title, "message": body,
                       "priority": pr, "tags": ["moneybag"]}
            if url:
                payload["click"] = url
                payload["actions"] = [{"action": "view", "label": "Siteye git", "url": url}]
            r = requests.post(b.get("ntfy_sunucu") or "https://ntfy.sh/", json=payload, timeout=15)
            if r.status_code != 200:
                log(f"ntfy HATA: HTTP {r.status_code} {r.text[:200]}")
        except Exception as e:
            log(f"ntfy HATA: {e}")
    if b.get("telegram_bot_token") and b.get("telegram_chat_id"):
        try:
            text = f"*{title}*\n{body}" + (f"\n{url}" if url else "")
            requests.post(f"https://api.telegram.org/bot{b['telegram_bot_token']}/sendMessage",
                          json={"chat_id": b["telegram_chat_id"], "text": text,
                                "parse_mode": "Markdown", "disable_web_page_preview": True}, timeout=15)
        except Exception as e:
            log(f"Telegram HATA: {e}")


# ---------------------------------------------------------------- takip durursa telefona haber
# Bilgisayar kapalıyken program bildirim gönderemez. Bu yüzden çalışırken ntfy'ye ileri tarihli bir uyarı bırakılır
# ve her yarım saatte bir ertelenir. Takip durursa erteleyen kalmaz, uyarıyı ntfy kendisi gönderir.
NOBET_KIMLIK = "takip-nobeti"
NOBET_YENILE = 30 * 60
_NOBET = {"son": 0.0, "gonderim": 0.0}


def silence_hours(cfg):
    """Takip kaç saat susarsa telefona haber gitsin (0: kapalı)."""
    try:
        return min(72.0, max(0.0, float((cfg.get("bildirim") or {}).get("durma_uyarisi_saat", 6))))
    except (TypeError, ValueError):
        return 6.0


def silence_delay(b, hours, now=None):
    """Uyarının gideceği ana kadar saniye. Gece sessizliğine denk gelirse sabaha kalır (ntfy sınırı 3 gün)."""
    now = now or datetime.now()
    at = now + timedelta(hours=hours)
    for _ in range(24 * 12):
        if not phone_quiet_now(b, at):
            break
        at += timedelta(minutes=5)
    return int(min((at - now).total_seconds(), 3 * 86400 - 60))


def arm_silence_alarm(cfg, hours=None, stopped=False, timeout=15):
    """İleri tarihli 'takip durdu' uyarısını kurar; aynı kimlikle gönderilen yeni uyarı eskisinin yerine geçer."""
    b = cfg.get("bildirim") or {}
    hours = silence_hours(cfg) if hours is None else hours
    if not b.get("ntfy_konu") or hours <= 0:
        return False
    if not stopped and time.time() - _NOBET["son"] < NOBET_YENILE:
        return True
    now = datetime.now()
    title = "⏸️ Fiyat takibi hâlâ kapalı" if stopped else "⚠️ Fiyat takibi durmuş görünüyor"
    body = (f"Takibi sen durdurdun ({now:%d.%m %H:%M}). Kapalıyken indirimlerden haberin olmaz.\n" if stopped else
            f"{now:%d.%m %H:%M} sonrasında haber alınamadı. Bilgisayar ya da panel kapanmış olabilir.\n")
    body += "Devam etmek için bilgisayarda panel.bat dosyasını aç."
    try:
        # ntfy.sh neredeyse aynı anda gelen iki uyarıyı eşleştiremiyor, ikisi de kalıyor (denendi): araya zaman koy
        time.sleep(max(0.0, min(5.0, _NOBET["gonderim"] + 5 - time.time())))
        r = requests.post(_nobet_adresi(b), data=body.encode("utf-8"), timeout=timeout,
                          headers={"Title": "=?UTF-8?B?" + base64.b64encode(title.encode("utf-8")).decode() + "?=",
                                   "Delay": f"{silence_delay(b, hours, now)}s", "Priority": "4"})
        _NOBET["gonderim"] = time.time()
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        if not stopped:
            _NOBET["son"] = time.time()
        return True
    except Exception as e:
        log(f"Durma uyarısı kurulamadı HATA: {str(e)[:80]}")
        return False


def _nobet_adresi(b):
    return f"{(b.get('ntfy_sunucu') or 'https://ntfy.sh').rstrip('/')}/{b['ntfy_konu']}/{NOBET_KIMLIK}"


def cancel_silence_alarm(cfg):
    b = cfg.get("bildirim") or {}
    _NOBET["son"] = 0.0
    if b.get("ntfy_konu"):
        time.sleep(max(0.0, min(5.0, _NOBET["gonderim"] + 5 - time.time())))
        r = requests.delete(_nobet_adresi(b), timeout=15)
        if r.status_code != 200:
            raise ValueError(f"Bekleyen uyarı silinemedi (HTTP {r.status_code}), birazdan tekrar dene.")


def set_silence_alarm(cfg_raw, on):
    cfg, _ = to_new_config(cfg_raw)
    if on and not (cfg.get("bildirim") or {}).get("ntfy_konu"):
        raise ValueError("Önce telefon bildirimini kur (config.json → bildirim → ntfy_konu).")
    if not on:
        cancel_silence_alarm(cfg)
    cfg.setdefault("bildirim", {})["durma_uyarisi_saat"] = 6 if on else 0
    save_json(CONFIG, cfg)
    _NOBET["son"] = 0.0


def _xml(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;").replace("'", "&apos;"))


TEL_SESSIZ_VARSAYILAN = {"baslangic": "23:00", "bitis": "08:00"}


def phone_quiet_now(b, now=None):
    """bildirim.tel_sessiz_saatler aralığında acil olmayan bildirimler telefona sessiz gider
    (varsayılan 23:00-08:00; kapatmak için baslangic boş)."""
    return _in_hours(b.get("tel_sessiz_saatler", TEL_SESSIZ_VARSAYILAN), now)


def pc_quiet_now(b, now=None):
    """bildirim.pc_sessiz_saatler = {"baslangic": "23:00", "bitis": "09:00"} aralığında PC sessiz.
    Telefon (ntfy) bundan etkilenmez."""
    return _in_hours(b.get("pc_sessiz_saatler"), now)


def _in_hours(q, now=None):
    q = q or {}
    if not q.get("baslangic") or not q.get("bitis"):
        return False
    now = now or datetime.now()
    cur = now.hour * 60 + now.minute
    s, e = ((int(x.split(":")[0]) * 60 + int(x.split(":")[1])) for x in (q["baslangic"], q["bitis"]))
    return (s <= cur < e) if s <= e else (cur >= s or cur < e)


def windows_toast(title, body, url=None, loud=True, silent=False):
    launch = f' activationType="protocol" launch="{_xml(url)}"' if url else ""
    lines = "".join(f"<text>{_xml(l)}</text>" for l in body.split("\n")[:2])
    scen = ' scenario="reminder"' if loud else ""
    sound = "Looping.Alarm" if loud else "Default"
    audio = ('<audio silent="true"/>' if silent
             else f'<audio src="ms-winsoundevent:Notification.{sound}" loop="false"/>')
    xml = (f'<toast{scen}{launch}><visual><binding template="ToastGeneric">'
           f"<text>{_xml(title)}</text>{lines}</binding></visual>"
           + audio
           + (f'<actions><action content="Siteye git" activationType="protocol" arguments="{_xml(url)}"/>'
              f'<action content="Kapat" activationType="system" arguments="dismiss"/></actions>' if url else "")
           + "</toast>")
    ps = f"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$x = New-Object Windows.Data.Xml.Dom.XmlDocument
$x.LoadXml(@'
{xml}
'@)
$t = [Windows.UI.Notifications.ToastNotification]::new($x)
$app = '{{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}}\\WindowsPowerShell\\v1.0\\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show($t)
"""
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                   check=True, capture_output=True, timeout=30,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def open_link(url):
    try:
        if WINDOWS:
            os.startfile(url)
        else:
            webbrowser.open(url)
    except Exception as e:
        log(f"Link açılamadı: {e}")


# ---------------------------------------------------------------- filtre
def merchant(o):
    """Ürünü gerçekten satan mağaza (pazaryerindeki alt satıcı dahil)."""
    if o["kaynak"] == "Epey":
        m = re.search(r"Satıcı:\s*([^|]+)", o["baslik"])
        return (m.group(1) if m else o["satici"]).strip()
    return re.sub(r"\s*\([^)]*\)$", "", o["satici"].split("/", 1)[-1]).strip()


def is_trusted(cfg, name):
    n = squash(name)
    return any(t in n for t in (squash(x) for x in cfg.get("guvenilir_saticilar") or []) if t)


GARANTI_IFADE = ["distributor garantili", "apple turkiye garantili", "turkiye garantili"]


def warranty_ok(cfg, p, o):
    """Yasaklı satıcı / ithalatçı garantili değilse ve (gerekirse) distribütör garantiliyse True.
    satici_gercek alanını da doldurur."""
    text = simple(f"{o['baslik']} {o['satici']}")
    o["satici_gercek"] = merchant(o)
    banned = list(cfg.get("yasakli_saticilar") or []) + list(p.get("yasakli_saticilar") or [])
    if any(simple(b) in text for b in banned if simple(b)):
        return False
    if "ithalatci" in text:
        return False
    if not opt(cfg, p, "sadece_distributor", False):
        return True
    if is_trusted(cfg, o["satici_gercek"]):
        return True
    phrases = [simple(x) for x in p.get("garanti_ifadeleri") or GARANTI_IFADE]
    return bool(opt(cfg, p, "pazaryeri_distributor_kabul", True)) and any(x in text for x in phrases)


def filter_offers(cfg, p, offers):
    colors = {c.lower() for c in p.get("renkler") or []}
    bad = [w.lower() for w in list(cfg.get("haric_kelimeler") or []) + list(p.get("haric_kelimeler") or [])]
    must = [squash(w) for w in p.get("zorunlu_kelimeler") or [] if squash(w)]
    lo, hi = float(p.get("min_fiyat") or 0), float(p.get("max_fiyat") or 0) or float("inf")
    out, seen = [], set()
    for o in offers:
        if o.get("urun") != p["id"]:
            continue
        if colors and o["renk"].lower() not in colors:
            continue
        if not (lo <= o["fiyat"] <= hi):
            continue
        text = f"{o['baslik']} {o['satici']}".lower()
        if any(w in text for w in bad):
            continue
        if must:
            st = squash(o["baslik"])
            if not all(m in st for m in must):
                continue
        if not warranty_ok(cfg, p, o):
            continue
        key = (o["satici"].lower(), round(o["fiyat"]), o["renk"])
        if key in seen:
            continue
        seen.add(key)
        out.append(o)
    return out


# ---------------------------------------------------------------- doğrudan mağaza
STORE_NAMES = {"mediamarkt.com.tr": "MediaMarkt", "vatanbilgisayar.com": "Vatan", "teknosa.com": "Teknosa",
               "troyestore.com": "Troy", "a101.com.tr": "A101", "amazon.com.tr": "Amazon",
               "trendyol.com": "Trendyol", "n11.com": "n11", "pttavm.com": "PttAVM",
               "pazarama.com": "Pazarama", "apple.com": "Apple", "itopya.com": "İtopya",
               "incehesap.com": "İnceHesap", "gurgencler.com.tr": "Gürgençler"}
DIRECT_HOSTS = ("mediamarkt.com.tr", "vatanbilgisayar.com", "teknosa.com",
                "troyestore.com", "a101.com.tr", "amazon.com.tr", "trendyol.com")
MARKETPLACE_HOSTS = ("trendyol.com",)   # burada sadece güvenilir satıcıların ilanları izlenir
AMAZON_SELLER = "A3I1FSUSZBDTAB"   # Amazon'un kendi satışı
IN_STOCK = ("InStock", "LimitedAvailability", "OnlineOnly", "InStoreOnly")


def remember_store_links(cfg, p, state, offers):
    """Epey'de görülen büyük mağaza ürün sayfalarını sakla (doğrudan, gecikmesiz kontrol için)."""
    links = state.setdefault("_magaza_linkleri", {})
    hb = state.setdefault("_hb_urunler", {})
    need_dist = opt(cfg, p, "sadece_distributor", False)
    for o in offers:
        if o["kaynak"] != "Epey":
            continue
        h = host_of(o["link"])
        if h == "hepsiburada.com":
            t = simple(o["baslik"])
            if "ithalatci" in t or (need_dist and not any(x in t for x in GARANTI_IFADE + ["distributor"])):
                continue
            base = o["link"].split("?", 1)[0]
            hb.setdefault(base, {"urun": p["id"], "renk": o["renk"],
                                 "baslik": re.split(r"\s*Satıcı:", o["baslik"])[0].strip()})
            continue
        if h not in DIRECT_HOSTS or (h == "amazon.com.tr" and AMAZON_SELLER not in o["link"]):
            continue
        own = squash(merchant(o))
        if h in MARKETPLACE_HOSTS:
            if not is_trusted(cfg, merchant(o)):
                continue
        elif "Satıcı:" in o["baslik"] and own not in ("turkiyemagaza", squash(o["satici"])):
            continue   # pazaryeri alt satıcısı, mağazanın kendi satışı değil
        name = merchant(o) if h in MARKETPLACE_HOSTS else o["satici"]
        links[o["link"]] = {"urun": p["id"], "renk": o["renk"], "satici": name,
                            "pazaryeri": o["satici"] if h in MARKETPLACE_HOSTS else "",
                            "baslik": o["baslik"]}


def _json_at(html, key):
    i = html.find(key)
    if i < 0:
        return None
    try:
        return json.JSONDecoder().raw_decode(html[i + len(key):])[0]
    except ValueError:
        return None


def _val(d, *path):
    for k in path:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def parse_trendyol(cfg, html):
    ml = _json_at(html, '"merchantListing":')
    if not ml:
        return None
    v = ml.get("winnerVariant") or (ml.get("variants") or [{}])[0]
    pr = v.get("price") or {}
    selling = _val(pr, "sellingPrice", "value")
    basket = _val(pr, "discountedPrice", "value") or selling
    coupon = _val(pr, "couponApplicablePrice", "value") or basket
    plus = _val(pr, "tyPlusCouponApplicablePrice", "value") or coupon
    if not basket:
        return None
    notes, eff = [], min(x for x in (basket, coupon) if x)
    for promo in ml.get("promotions") or []:
        if promo.get("promotionDiscountType") != "Cargo" and promo.get("name"):
            notes.append(promo["name"])
    if coupon and coupon < basket:
        notes.append(f"kuponla {tl(coupon)}")
    if v.get("hasCollectable"):
        notes.append("toplanabilir kupon var!")
    if plus and plus < eff:
        if cfg.get("ucretli_uyelik_fiyatlari", False):
            eff = plus
        notes.append(f"Trendyol Plus ile {tl(plus)}")
    if selling and eff < selling:
        notes.insert(0, f"liste {tl(selling)}")
    seller = _val(ml, "merchant", "name")
    others = []
    for om in ml.get("otherMerchants") or []:
        ov = (om.get("variants") or [{}])[0]
        op = ov.get("price") or {}
        price = _val(op, "discountedPrice", "value") or _val(op, "sellingPrice", "value")
        if om.get("name") and price and ov.get("inStock", True):
            others.append({"satici": om["name"], "fiyat": float(price), "puan": _val(om, "sellerScore", "value"),
                           "kargo": 0.0 if (ov.get("freeCargo") or om.get("freeCargo")) else None})
    return {"liste": selling or basket, "efektif": eff, "stok": bool(v.get("inStock", True)), "notlar": notes,
            "satici": f"{seller} (Trendyol)" if seller else None, "satici_adi": seller,
            "puan": _val(ml, "merchant", "sellerScore", "value"),
            "kargo": 0.0 if v.get("freeCargo") else None, "diger": others}


def parse_mediamarkt(base, html):
    """Sepette / uygulama / MediaMarkt CLUB fiyatlarını bulur."""
    best, notes = base, []
    for m in re.finditer(r'"__typename":"CofrPriceFeature"', html):
        try:
            obj = json.JSONDecoder().raw_decode(html[m.start() - 1:])[0]
        except ValueError:
            continue
        if obj.get("isProductOfTypeMarketplace") or _val(obj, "price", "amount") != base:
            continue
        labels = {"promoPrice": "sepette", "promoPriceApp": "uygulamada",
                  "loyaltyPromoPrice": "CLUB üyelerine", "loyaltyPromoPriceApp": "CLUB + uygulamada"}
        for k, lbl in labels.items():
            amt = _val(obj, k, "amount")
            if amt and amt < base:
                notes.append(f"{lbl} {tl(amt)}")
                best = min(best, amt)
        strike = _val(obj, "strikePrice", "amount")
        disc = _val(obj, "price", "discount")
        if strike and strike > base and disc:
            notes.append(f"{tl(strike)} yerine, {tl(disc)} indirimli")
        break
    return best, notes


def parse_amazon_coupon(price, html):
    i = html.find('id="couponsInBuybox_feature_div"')
    if i < 0:
        return price, []
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html[i:i + 4000]))
    if "kupon" not in text.lower():
        return price, []
    m = re.search(r"(\d[\d.]*)\s*TL[^.]{0,40}kupon|kupon[^.]{0,60}?(\d[\d.]*)\s*TL", text, re.I)
    pct = re.search(r"%\s*(\d+)[^.]{0,40}kupon|kupon[^.]{0,60}?%\s*(\d+)", text, re.I)
    if m:
        amt = float((m.group(1) or m.group(2)).replace(".", ""))
        if 0 < amt < price * 0.5:
            return price - amt, [f"Amazon kuponu −{tl(amt)} (sayfada 'kupon uygula'yı işaretle)"]
    if pct:
        n = int(pct.group(1) or pct.group(2))
        if 0 < n < 50:
            return price * (1 - n / 100), [f"Amazon kuponu %{n} (sayfada 'kupon uygula'yı işaretle)"]
    return price, ["Amazon'da kupon var (tutarı okunamadı)"]


def pv_gain(cfg, price, n):
    """Faizsiz n taksitin bugünkü değer avantajı (paranı mevduatta tutsaydın kazanacağın)."""
    r = float(cfg.get("mevduat_aylik_faiz_yuzde", 3.0)) / 100
    if n <= 1 or r <= 0:
        return 0.0
    pay = price / n
    return price - sum(pay / (1 + r) ** k for k in range(1, n + 1))


def parse_installments(cfg, url, html, price):
    """Mağaza sayfasındaki taksit / alışveriş kredisi bilgisini çıkarır.
    Döner: (notlar, sifir_faiz) — sifir_faiz: [(açıklama, taksit_sayısı)]"""
    import html as _h
    t = _h.unescape(html.replace("\\u003c", "<").replace("\\u003e", ">").replace('\\"', '"'))
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t))
    notes, zero = [], []
    card_ban = bool(re.search(r"(?i)iphone modellerinde taksit(?:le satış seçeneği)? bulunmamaktadır|"
                              r"cep telefonu alımlarında kredi kartlarına taksitlendirme işlemi yapılmaz", t))
    # Alışveriş kredisi tablosu (Teknosa vb.): "VADE (AY) AYLIK FAİZ ORANI ... 3 4,19% ..."
    i = t.find("AYLIK FAİZ ORANI")
    if i >= 0:
        rows = re.findall(r"\b(\d{1,2}) (\d{1,2},\d{1,2})% ", t[i:i + 3000])
        rates = {int(n): float(r.replace(",", ".")) for n, r in rows if 1 <= int(n) <= 36}
        if rates:
            best = min(rates.values())
            if best <= 0.01:
                n = max(k for k, v in rates.items() if v <= 0.01)
                zero.append((f"0 faizli {n} ay alışveriş kredisi", n))
            else:
                notes.append(f"alışveriş kredisi aylık %{best:.2f} faiz (faizsiz değil)")
    # "N aya varan taksit imkanı ! (X TL ve üzeri): Banka, Banka" (MediaMarkt ürün açıklaması)
    for n, mn, banks in re.findall(r"(\d{1,2}) aya varan taksit imkanı ?! ?\((\d[\d.]*) TL ve üzeri\): ([^\\\"]{3,80})", t):
        n, mn = int(n), float(mn.replace(".", ""))
        if price >= mn and n > 1:
            zero.append((f"peşin fiyatına {n} aya varan taksit ({banks.strip().rstrip(',')})", n))
    # Genel ibareler: "0 faizli", "faizsiz", "vade farksız N taksit"
    for m in ([] if card_ban else re.finditer(r"(?i)(?:%0|0|sıfır) faizli[^.!]{0,60}|faizsiz[^.!]{0,60}|vade farksız (\d{1,2}) taksit[^.!]{0,60}", t)):
        ctx = t[max(0, m.start() - 150): m.end()]
        if re.search(r"(?i)iphone modellerinde taksitle satış seçeneği bulunmamaktadır|mac, ipad|watch|airpods", ctx):
            continue
        nm = re.search(r"(?i)(\d{1,2}) (?:ay|taksit)", m.group(0))
        n = int(nm.group(1)) if nm else 3
        if 1 < n <= 36:
            zero.append((m.group(0).strip()[:70], n))
    # Ürün rozeti (Vatan): ".../badge/fibabanka-ile-3taksit-....png" -> alışveriş kredisi ile N taksit
    for bank, n in re.findall(r"badge/+([a-z]+)-ile-(\d{1,2})-?taksit", html, re.I):
        zero.append((f"{bank.capitalize()} alışveriş kredisi ile {n} taksit (mağaza 'peşin fiyatına' diyor; "
                     f"ödeme adımında faiz oranını kontrol et)", int(n)))
    # Kart taksit tablosu (Vatan): toplam tutarı peşinle aynı olan çoklu taksit satırı
    for n, tot in re.findall(r"\b(\d{1,2}) Taksit\s+([\d.]+(?:,\d\d)?) TL", t):
        try:
            if int(n) > 1 and abs(float(tot.replace(".", "").replace(",", ".")) - price) < 2:
                zero.append((f"kartla vade farksız {n} taksit", int(n)))
        except ValueError:
            pass
    seen, uniq = set(), []
    for d, n in zero:
        if (d[:30], n) not in seen:
            seen.add((d[:30], n))
            uniq.append((d, n))
    for d, n in uniq[:2]:
        g = pv_gain(cfg, price, n)
        notes.append(f"{d} → faiz avantajı ≈ {tl(g)} (ödeme sayfasında doğrula)")
    return notes, uniq


def _price_num(v):
    """'119999.00', 119949 ya da '105.999,00' -> float; okunamazsa None."""
    t = str(v if v is not None else "").strip()
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t) or None
    except ValueError:
        return None


def _url_path(u):
    return re.sub(r"^https?://[^/]+", "", str(u or "")).split("?")[0].split("#")[0].rstrip("/")


# Bu alanların altındaki ürünler sayfanın kendi ürünü değildir (diğer renk/hafıza, benzer ürünler...)
LD_BASKA_URUN = ("hasVariant", "isVariantOf", "isRelatedTo", "isSimilarTo", "isAccessoryOrSparePartFor", "itemListElement")


def ld_product(url, html):
    """Sayfanın KENDİ ürününü yapılandırılmış veriden bulur: {ad, fiyat, stok, satici}.
    Sayfada başka renk ve hafızaların fiyatı da yazar; hangisi olduğu kesin değilse None döner, tahmin etmez."""
    main, variants = [], []

    def walk(n, other):
        if isinstance(n, list):
            for x in n:
                walk(x, other)
        elif isinstance(n, dict):
            typ = n.get("@type")
            typ = typ if isinstance(typ, list) else [typ]
            if n.get("offers") and {"Product", "ProductGroup", "IndividualProduct", "ProductModel"} & set(map(str, typ)):
                (variants if other else main).append(n)
            for k, v in n.items():
                if k != "offers":
                    walk(v, other or k in LD_BASKA_URUN)

    for block in re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>', html, re.S):
        try:
            walk(json.loads(block, strict=False), False)
        except ValueError:
            continue
    c = re.search(r'<link[^>]*rel="canonical"[^>]*>', html)
    c = c and re.search(r'href="([^"]+)"', c.group(0))
    paths = {x for x in (_url_path(c.group(1)) if c else "", _url_path(url)) if x}

    def offers_of(n):
        o = n["offers"]
        o = o if isinstance(o, list) else [o]
        out = []
        for x in o:
            if isinstance(x, dict):
                sub = x.get("offers")
                out += [y for y in (sub if isinstance(sub, list) else [sub]) if isinstance(y, dict)] if sub else [x]
        return out

    def is_this(n):
        return any(_url_path(u) in paths for u in [n.get("url")] + [o.get("url") for o in offers_of(n)] if u)

    if len(main) > 1:
        main = [n for n in main if is_this(n)][:1]
    pick = main or [n for n in variants if is_this(n)][:1]
    if not pick:
        return None
    rows = []
    for o in offers_of(pick[0]):
        spec = o.get("priceSpecification")
        spec = spec[0] if isinstance(spec, list) and spec else spec
        price = _price_num(o.get("price")) or _price_num(_val(spec, "price"))
        if not price and o.get("lowPrice") == o.get("highPrice"):
            price = _price_num(o.get("lowPrice"))
        if price:
            av = str(o.get("availability") or "").rsplit("/", 1)[-1]
            rows.append({"ad": str(pick[0].get("name") or ""), "fiyat": price, "stok": not av or av in IN_STOCK,
                         "satici": _val(o, "seller", "name")})
    # stoktaki en ucuz teklif; hiçbiri stokta değilse en ucuzu
    return min(rows, key=lambda x: (not x["stok"], x["fiyat"])) if rows else None


def sold_out_button(html):
    """Satın alma düğmesinin yerinde devre dışı 'Stok Tükendi' yazıyorsa True.
    Bazı mağazalar (ör. Troy) ürün tükense de yapılandırılmış veride 'stokta' yazar."""
    if re.search(r"Ürün satıştan kaldırılmıştır", html):
        return True
    if not re.search(r"T[üÜ]kendi|T[üÜ]KEND[İI]|Stokta Yok", html):
        return False
    for b in BeautifulSoup(html, "html.parser").find_all("button"):
        if not (b.has_attr("disabled") and re.search(r"t[üÜ]kendi|stokta yok", b.get_text(" ", strip=True), re.I)):
            continue
        if not any("display:none" in (x.get("style") or "").replace(" ", "") or x.has_attr("hidden")
                   for x in [b, *b.parents] if x.attrs):
            return True
    return False


def capacities(text):
    """'iPhone 17 Pro 12 GB 256 GB' -> {'256gb'}; küçük değerler RAM sayılır."""
    return {f"{n}{u.lower()}" for n, u in re.findall(r"(\d+)\s*(GB|TB)\b", text or "", re.I)
            if u.lower() == "tb" or int(n) >= 64}


def is_store_itself(host, seller):
    """Sayfadaki satıcı mağazanın kendisi mi? (MediaMarkt, Teknosa gibi mağazalar başka satıcıların ürününü de listeler.)"""
    store, s = squash(STORE_NAMES.get(host, "")), squash(seller or "")
    return not store or not s or store in s or s in store


def parse_store_page(cfg, url, html):
    """{'liste','efektif','stok','notlar', 'satici'?, 'satici_adi'?, 'ad'?} döner; fiyat bulunamazsa None."""
    if "trendyol.com" in url:
        return parse_trendyol(cfg, html)
    if "amazon.com.tr" in url:
        m = re.search(r'class="a-price-whole">([\d.]+)', html)
        av = re.search(r'id="availability"[\s\S]{0,400}?<span[^>]*>\s*([^<]+)', html)
        if not m:
            if "Satın Alma Seçeneklerini Gör" in html or (av and "mevcut değil" in av.group(1)):
                return {"liste": None, "efektif": None, "stok": False, "notlar": []}
            return None
        price = float(m.group(1).replace(".", ""))
        who = re.search(r"""id=["']sellerProfileTriggerId["'][^>]*>\s*([^<]+)""", html)
        who = who.group(1).strip() if who else ""
        own = squash(who) in ("turkiyemagaza", "amazoncomtr", "amazon") if who else AMAZON_SELLER in html
        stok = bool(av) and "stokta" in av.group(1).lower()
        eff, notes = parse_amazon_coupon(price, html)
        return {"liste": price, "efektif": eff, "stok": stok, "notlar": notes,
                "satici": "Amazon" if own else f"Amazon/{who or 'diğer satıcı'}",
                **({} if own or not who else {"satici_adi": who})}
    ld = ld_product(url, html)
    if not ld:
        if re.search(r"Gelince Haber Ver|Stokta Yok|Tükendi|Satışta Değil", html):
            return {"liste": None, "efektif": None, "stok": False, "notlar": []}
        return None
    price = ld["fiyat"]
    eff, notes = (parse_mediamarkt(price, html) if "mediamarkt.com.tr" in url else (price, []))
    r = {"liste": price, "efektif": eff, "stok": ld["stok"] and not sold_out_button(html), "notlar": notes, "ad": ld["ad"]}
    if not is_store_itself(host_of(url), ld["satici"]):
        r["satici_adi"] = ld["satici"].strip()
    return r


def host_paused(state, host):
    """Bot engeli sonrası bekleme süresi dolmadıysa True."""
    until = (state.get("_host_bekle") or {}).get(host, {}).get("kadar", 0)
    return time.time() < until


def host_blocked(state, host):
    """Engel tekrarlandıkça bekleme uzar: 30 dk → 60 → 120 → en fazla 180 dk."""
    hb = state.setdefault("_host_bekle", {})
    h = hb.setdefault(host, {"sayi": 0})
    h["sayi"] = h.get("sayi", 0) + 1
    mins = min(180, 30 * 2 ** (h["sayi"] - 1))
    h["kadar"] = time.time() + mins * 60
    log(f"Mağaza {host}: erişim sınırı/bot kontrolü — {mins} dk ara veriliyor (fiyat diğer kaynaklardan gelmeye devam eder)")


def host_ok(state, host):
    (state.get("_host_bekle") or {}).pop(host, None)


def fetch_fail(state, key, label, e, esik=3):
    """Geçici hatalar sessizce sayılır; üst üste `esik` kez olursa HATA olarak görünür."""
    f = state.setdefault("_hata_sayac", {})
    f[key] = f.get(key, 0) + 1
    if f[key] >= esik:
        log(f"{label} HATA ({f[key]}. kez üst üste): {str(e)[:80]}")
    else:
        log(f"{label}: geçici hata, sonraki turda tekrar denenecek ({str(e)[:60]})")


def fetch_ok(state, key):
    (state.get("_hata_sayac") or {}).pop(key, None)


def direct_targets(p, state):
    """Bu ürün için doğrudan okunacak mağaza sayfaları: Epey'den öğrenilenler + config'te verilenler."""
    out = {u: m for u, m in (state.get("_magaza_linkleri") or {}).items() if m.get("urun") == p["id"]}
    for u in links_of(p, "magaza"):
        h = host_of(u)
        out.setdefault(u, {"urun": p["id"], "renk": "-", "satici": STORE_NAMES.get(h, h),
                           "pazaryeri": "", "baslik": p["ad"], "elle": True})
    return out


def scrape_direct(cfg, p, state, okunan):
    """Mağaza sayfalarını doğrudan okur. okunan: sayfası okunan mağaza + renk; fiyat sitelerindeki
    aynı mağazaya ait ilan artık geçersizdir (eski fiyat ya da tükenmiş ürün olabilir)."""
    offers = []
    if not cfg.get("magaza_kontrolu", True):
        return offers
    for url, meta in direct_targets(p, state).items():
        host = host_of(url)
        if host_paused(state, host):
            continue
        try:
            html_cache = fetch(url, ["chrome", "safari17_0"])
            r = parse_store_page(cfg, url, html_cache)
        except BotEngeli:
            host_blocked(state, host)
            continue
        except Exception as e:
            fetch_fail(state, url, f"Mağaza {host}", e)
            continue
        host_ok(state, host)
        fetch_ok(state, url)
        if not r:
            log(f"Mağaza {host}: fiyat okunamadı")
            continue
        seller = meta["satici"]
        if meta.get("elle") and r.get("satici"):
            seller = r["satici"]
        title = meta["baslik"]
        want, got = capacities(title), capacities(r.get("ad"))
        if want and got and not want & got:
            log(f"Mağaza {seller}: link artık başka bir ürüne gidiyor ({r['ad'][:60]}), sayılmadı")
            continue
        renk = meta["renk"] if meta["renk"] != "-" else title_color(p, title)
        if not meta.get("pazaryeri"):
            okunan += [[squash(seller), renk], [squash(STORE_NAMES.get(host, seller)), renk]]
        name = seller + (f" ({meta['pazaryeri']})" if meta.get("pazaryeri") else "")
        alt = r.get("satici_adi")
        if alt and meta.get("pazaryeri") and squash(alt) != squash(seller):
            name = f"{alt} ({meta['pazaryeri']})"      # ör. Trendyol'da öne çıkan satıcı değişmiş
        elif alt and not meta.get("pazaryeri") and not meta.get("elle"):
            name = f"{STORE_NAMES.get(host, seller)}/{alt}"   # mağazanın sitesinde başka bir satıcı satıyor
        elif alt and "/" not in name and "(" not in name:
            name = f"{name}/{alt}"
        sd = state.setdefault("_stok_durum", {})
        was = sd.get(url)
        sd[url] = bool(r["stok"])
        if was is False and r["stok"] and r.get("efektif"):
            state.setdefault("_stoga_girdi", []).append(
                {"urun": p["id"], "satici": name, "fiyat": r["efektif"], "link": url})
        if r["stok"] and cfg.get("taksit_kontrolu", True):
            try:
                tn, tz = parse_installments(cfg, url, html_cache, r["efektif"])
            except Exception:
                tn, tz = [], []
            r["notlar"] = r["notlar"] + tn
            known = state.setdefault("_taksit_gorulen", {})
            for d, n in tz:
                key = f"{host}|{d[:40]}|{n}"
                if key not in known:
                    known[key] = datetime.now().strftime("%Y-%m-%d %H:%M")
                    if state.get("_taksit_ilk_bitti"):
                        g = pv_gain(cfg, r["efektif"], n)
                        notify(cfg, f"💳 Faizsiz taksit: {p['ad']} — {name} {n} ay",
                               f"{d}\n{tl(r['efektif'])} · {renk}\nPeşin ödemeye göre faiz avantajı ≈ {tl(g)} "
                               f"(mevduat %{cfg.get('mevduat_aylik_faiz_yuzde', 3.0)}/ay varsayımı)", url, oncelik=4)
        if not r["stok"]:
            log(f"Mağaza {name} {renk}: STOKTA YOK (diğer sitelerdeki eski ilanı da sayılmayacak)")
            continue
        if r["notlar"]:
            log(f"Mağaza {name}: {tl(r['efektif'])} — " + "; ".join(r["notlar"]))
        if r.get("satici_adi") and r.get("puan") is not None:
            remember_rating(state, "Trendyol", r["satici_adi"], r["puan"])
        offers.append({"kaynak": "Mağaza", "urun": p["id"], "renk": renk,
                       "fiyat": r["efektif"], "liste_fiyat": r["liste"], "notlar": r["notlar"],
                       "satici": name, "baslik": title, "link": url,
                       "satici_puani": r.get("puan"), "kargo": r.get("kargo")})
        for d in r.get("diger") or []:   # Trendyol'da aynı ürünü satan diğer satıcılar
            remember_rating(state, "Trendyol", d["satici"], d["puan"])
            offers.append({"kaynak": "Mağaza", "urun": p["id"], "renk": renk, "fiyat": d["fiyat"],
                           "liste_fiyat": d["fiyat"], "notlar": [], "satici": f"{d['satici']} (Trendyol)",
                           "baslik": p["ad"], "link": url.split("?", 1)[0], "satici_puani": d["puan"],
                           "kargo": d["kargo"]})
        time.sleep(random.uniform(0.8, 2))
    return offers


def parse_hepsiburada(html):
    """Hepsiburada ürün sayfası -> [{satici, fiyat, stok, puan, adet, kargo}], Premium Hepsipara yüzdesi, ürün adı."""
    m = re.search(r'<script type="mime/invalid" id="reduxStore">\s*(.*?)\s*</script>', html, re.S)
    if not m:
        return None, None, None
    try:
        pd = json.loads(m.group(1))["productState"]["product"]
    except (ValueError, KeyError):
        return None, None, None
    rows = []

    def price_of(x):
        vals = [pp.get("value") for pp in x.get("prices") or [] if pp.get("value")]
        return min(vals) if vals else None

    win = price_of(pd)
    if win and pd.get("merchantName"):
        rows.append({"satici": pd["merchantName"], "fiyat": win,
                     "stok": bool(pd.get("isInStock", (pd.get("stockInformation") or {}).get("isInStock", True))),
                     "puan": _val(pd, "merchant", "lifetimeRating"), "adet": _val(pd, "merchant", "ratingQuantity"),
                     "kargo": 0.0 if _val(pd, "shipmentInformation", "freeShipping") else None})
    for x in pd.get("listings") or []:
        pr = price_of(x)
        st = (x.get("stockInformation") or {}).get("isInStock")
        if pr and x.get("merchantName"):
            rows.append({"satici": x["merchantName"], "fiyat": pr, "stok": True if st is None else bool(st),
                         "puan": _val(x, "ratingSummary", "lifetimeRating"),
                         "adet": _val(x, "ratingSummary", "ratingQuantity"),
                         "kargo": 0.0 if x.get("freeShipping") else None})
    pm = re.search(r"%\s*(\d+)\*?\s*(?:</?\w+[^>]*>\s*)*Hepsipara", html)
    return rows, (int(pm.group(1)) if pm else None), pd.get("name")


def scrape_hepsiburada(cfg, p, state):
    """Hepsiburada ürün sayfalarını doğrudan okur (Epey'den öğrenilenler + config'te verilenler)."""
    offers = []
    if not cfg.get("hepsiburada_kontrolu", True):
        return offers
    targets = {u: m for u, m in (state.get("_hb_urunler") or {}).items() if m.get("urun") == p["id"]}
    for u in links_of(p, "hepsiburada"):
        targets.setdefault(u.split("?", 1)[0], {"urun": p["id"], "renk": "-", "baslik": "", "elle": True})
    for url, meta in targets.items():
        if host_paused(state, "hepsiburada.com"):
            break
        try:
            rows, prem, pname = parse_hepsiburada(fetch(url, ["chrome", "safari17_0"]))
        except BotEngeli:
            host_blocked(state, "hepsiburada.com")
            break
        except Exception as e:
            fetch_fail(state, url, f"Hepsiburada {p.get('kisa_ad') or p['ad']} {meta['renk']}", e)
            continue
        host_ok(state, "hepsiburada.com")
        fetch_ok(state, url)
        if rows is None:
            log(f"Hepsiburada {meta['renk']}: fiyat okunamadı")
            continue
        title = meta.get("baslik") or pname or p["ad"]
        seen = set()
        for row in rows:
            name, price = row["satici"], row["fiyat"]
            if name in seen or not row["stok"]:
                continue
            seen.add(name)
            remember_rating(state, "Hepsiburada", name, row["puan"])   # HB "ratingQuantity" güvenilir değil (9,8 puanlı satıcıda 0)
            notes = []
            if prem and cfg.get("hepsipara_ipucu", True):
                notes.append(f"Premium + Hepsipay ile %{prem}'e varan Hepsipara (~{tl(price * prem / 100)}, limit olabilir)")
            own = squash(name) == "hepsiburada"
            offers.append({"kaynak": "Mağaza", "urun": p["id"], "renk": meta["renk"],
                           "fiyat": price, "liste_fiyat": price, "notlar": notes,
                           "satici": "Hepsiburada" if own else f"Hepsiburada/{name}",
                           "baslik": f"{title} Satıcı: {name}",
                           "link": url if own else f"{url}?magaza={quote_plus(name)}",
                           "satici_puani": None if own else row["puan"],
                           "kargo": row["kargo"]})
        time.sleep(random.uniform(0.8, 2))
    return offers


# ---------------------------------------------------------------- satıcı güveni / kargo
def _seller_key(platform, name):
    return f"{squash(platform)}|{squash(name)}"


def remember_rating(state, platform, name, puan, adet=None):
    if puan is None or not name:
        return
    state.setdefault("_satici_puan", {})[_seller_key(platform, name)] = {
        "puan": float(puan), "adet": adet, "t": datetime.now().strftime("%Y-%m-%d")}


def seller_platform(o):
    """Pazaryeri adı (alt satıcı ise) — mağazanın kendi satışıysa None."""
    s = o["satici"]
    if "/" in s:
        plat = s.split("/", 1)[0]
    elif re.search(r"\(([^)]+)\)$", s):
        plat = re.search(r"\(([^)]+)\)$", s).group(1)
    elif o["kaynak"] == "Epey" and "Satıcı:" in o["baslik"]:
        plat = s
    else:
        return None
    return None if squash(plat) == squash(merchant(o)) else plat


def seller_trust(cfg, p, state, o):
    """'magaza' (mağazanın kendi satışı), 'iyi', 'bilinmiyor' ya da 'dusuk' (puanı min_satici_puani altında)."""
    plat = seller_platform(o)
    if not plat:
        return "magaza"
    name = merchant(o)
    puan, adet = o.get("satici_puani"), o.get("satici_degerlendirme")
    if puan is None:
        c = (state.get("_satici_puan") or {}).get(_seller_key(plat, name))
        if c:
            puan, adet = c["puan"], c.get("adet")
            o["satici_puani"], o["satici_degerlendirme"] = puan, adet
    if is_trusted(cfg, name):
        return "iyi"
    if puan is None:
        return "bilinmiyor"
    if puan < float(opt(cfg, p, "min_satici_puani", 8.0)):
        return "dusuk"
    return "iyi"


def apply_trust_and_shipping(cfg, p, state, offers):
    """Kargo ücreti biliniyorsa fiyata ekler; düşük puanlı satıcıları alarmdan ayırır.
    Döner: (güvenilir teklifler, riskli teklifler)."""
    keep, risky = [], []
    for o in offers:
        k = o.get("kargo")
        if k and k > 0 and opt(cfg, p, "kargo_dahil", True):
            o["fiyat_urun"] = o["fiyat"]
            o["fiyat"] = round(o["fiyat"] + k, 2)
            o.setdefault("notlar", []).append(f"+{tl(k)} kargo dahil")
        g = seller_trust(cfg, p, state, o)
        o["guven"] = g
        if g == "dusuk" and opt(cfg, p, "satici_puani_kontrolu", True):
            risky.append(o)
        else:
            keep.append(o)
    return keep, risky


def risk_reason(o):
    if o.get("guven") == "dusuk":
        return f"satıcı puanı {o['satici_puani']:.1f}".replace(".", ",")
    return ""


# ---------------------------------------------------------------- sağlık / özet
def health_check(cfg, state, counts):
    h = state.setdefault("_saglik", {})
    ks = state.setdefault("_kaynak", {})
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    for src, n in counts.items():
        k = ks.setdefault(src, {})
        k.update(son_kontrol=now, son_sayi=n)
        if n:
            k["son_basari"] = now
    for src, n in counts.items():
        key = f"{src}_bos"
        if n:
            if h.get(key, 0) >= 3:
                notify(cfg, f"✅ {src} yeniden okunuyor", "Takip normale döndü.", oncelik=3)
            h[key] = 0
        else:
            h[key] = h.get(key, 0) + 1
            if h[key] == 3:
                notify(cfg, f"⚠️ {src} okunamıyor",
                       f"{src} 3 turdur veri vermiyor (engel / site değişikliği).\n"
                       "Diğer kaynaklarla devam ediliyor; kontrol etmekte fayda var.", oncelik=4)


def source_status(state):
    """Panel için: kaynakların son okunma durumu + bot/hız sınırı nedeniyle ara verilen siteler."""
    h = state.get("_saglik") or {}
    rows = []
    for src, k in sorted((state.get("_kaynak") or {}).items()):
        bos = h.get(f"{src}_bos", 0)
        rows.append({"kaynak": src, "son_kontrol": k.get("son_kontrol"), "son_basari": k.get("son_basari"),
                     "son_sayi": k.get("son_sayi", 0), "bos_tur": bos,
                     "durum": "iyi" if not bos else ("uyari" if bos < 3 else "hata")})
    pauses = []
    for host, v in (state.get("_host_bekle") or {}).items():
        if v.get("kadar", 0) > time.time():
            pauses.append({"site": host, "kadar": datetime.fromtimestamp(v["kadar"]).strftime("%H:%M"),
                           "kez": v.get("sayi", 1)})
    fails = {}
    for key, n in (state.get("_hata_sayac") or {}).items():
        site = host_of(key) if key.startswith("http") else key
        fails[site] = max(fails.get(site, 0), n)
    return {"kaynaklar": rows, "aralar": pauses,
            "hatalar": [{"site": k, "tur": v} for k, v in sorted(fails.items(), key=lambda x: -x[1])]}


def top_lines(offers, n=3, notes=True):
    lines, seen = [], set()
    for o in sorted(offers, key=lambda x: (x["fiyat"], x["kaynak"] != "Mağaza")):
        name = o.get("satici_gercek") or o["satici"]
        k = (simple(name).split(" ")[0] if simple(name) else "", round(o["fiyat"]))
        if k in seen:
            continue
        seen.add(k)
        extra = f" [{'; '.join(o['notlar'])}]" if notes and o.get("notlar") else ""
        color = f" · {o['renk']}" if o.get("renk") and o["renk"] != "-" else ""
        lines.append(f"{tl(o['fiyat'])} · {name}{color}{extra}")
        if len(lines) == n:
            break
    return lines


def maybe_summary(cfg, state, by_product):
    now = datetime.now()
    for slot in cfg.get("ozet_saatleri") or []:
        try:
            hh, mm = map(int, slot.split(":"))
        except ValueError:
            continue
        at = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        key = f"{now:%Y-%m-%d} {slot}"
        if at <= now and (now - at).total_seconds() < 3 * 3600 and key > (state.get("_son_ozet") or ""):
            state["_son_ozet"] = key
            n = 3 if len(by_product) == 1 else 2
            parts, changed, last = [], 0, state.setdefault("_ozet_fiyat", {})
            same = "🕘 Özet: fiyatlar aynı" if last else "🕘 Fiyat özeti"
            for p, offers in by_product:
                lines = top_lines(offers, n, notes=False)
                if not lines:
                    continue
                cur = min(o["fiyat"] for o in offers)
                old, last[p["id"]] = last.get(p["id"]), cur
                d = cur - old if old else 0
                changed += abs(d) >= 1
                diff = f" ({tl(abs(d))} {'düştü ↓' if d < 0 else 'arttı ↑'})" if abs(d) >= 1 else ""
                target = float(p.get("hedef_fiyat") or 0)
                left = f"\nHedefe {tl(cur - target)} kaldı" if target and cur > target else ""
                parts.append(f"{p.get('kisa_ad') or p['ad']}{diff}\n" + "\n".join(lines) + left)
            notify(cfg, f"🕘 Özet: {changed} üründe fiyat değişti" if changed else same,
                   "\n\n".join(parts), oncelik=2)


# ---------------------------------------------------------------- state göçü
def migrate_state(cfg, state, prods):
    """Eski tek-iPhone state'ini (state["256GB"], meta["hafiza"]) ürün kimliklerine taşır."""
    if state.get("_surum", 1) >= 2:
        return
    legacy = {p["kisa_ad"]: p["id"] for p in legacy_products(cfg)} if cfg.get("urunler") is None else {}
    if cfg.get("urunler") is not None:
        # yeni config + eski state: iPhone ürünü eski kimlikle tanımlıysa yine eşle
        legacy = {p["id"].rsplit("-", 1)[-1].upper(): p["id"] for p in prods if p["id"].startswith("iphone17pro-")}
    per = state.setdefault("_urun", {})
    for h, pid in legacy.items():
        if isinstance(state.get(h), dict):
            per.setdefault(pid, state.pop(h))
    for store in ("_magaza_linkleri", "_hb_urunler"):
        for m in (state.get(store) or {}).values():
            if "hafiza" in m and "urun" not in m:
                m["urun"] = legacy.get(m.pop("hafiza"), "")
    state.pop("_akakce_cache", None)
    state.pop("_akakce_son", None)
    for m in (state.get("_magaza_linkleri") or {}).values():
        m.setdefault("urun", "")
    state["_surum"] = 2


# ---------------------------------------------------------------- ana kontrol
KAYNAK_SIRA = {"Mağaza": 0, "Epey": 1, "Cimri": 2, "Akakçe": 3}


def merge_duplicates(offers):
    """Aynı ilan birkaç fiyat sitesinden gelir; tek teklifte birleştirir, geldiği yerleri `kaynaklar`a yazar.
    Akakçe satıcı adını kısalttığı ve mağazaya doğrudan link vermediği için adın başı da kabul edilir."""
    out = []
    for o in sorted(offers, key=lambda o: KAYNAK_SIRA.get(o["kaynak"], 9)):   # doğrudan linki olan önce
        name, host = squash(merchant(o)), host_of(o["link"])
        for x in out:
            n, h = squash(merchant(x)), host_of(x["link"])
            same = n == name or (min(len(n), len(name)) >= 4 and (n.startswith(name) or name.startswith(n)))
            if (same and abs(x["fiyat"] - o["fiyat"]) <= 1 and x["renk"] == o["renk"]
                    and (h == host or "akakce.com" in (h, host)) and o["kaynak"] not in x["kaynaklar"]):
                x["kaynaklar"].append(o["kaynak"])
                x["notlar"] = list(dict.fromkeys((x.get("notlar") or []) + (o.get("notlar") or [])))
                for k in ("satici_puani", "kargo"):
                    if x.get(k) is None:
                        x[k] = o.get(k)
                if x.get("guven") == "bilinmiyor":
                    x["guven"] = o.get("guven")
                break
        else:
            o["kaynaklar"] = [o["kaynak"]]
            out.append(o)
    return out


def read_offer_page(cfg, o):
    """Teklifin kendi sayfası: 'ayni', 'yok' (tükenmiş), 'belirsiz' ya da sayfadaki daha yüksek fiyat (sayı)."""
    r = parse_store_page(cfg, o["link"], fetch(o["link"], ["chrome", "safari17_0"]))
    if not r:
        return "belirsiz"
    want, got = capacities(o["baslik"]), capacities(r.get("ad"))
    if want and got and not want & got:
        return "belirsiz"
    who, name = squash(r.get("satici_adi") or ""), squash(merchant(o))
    if who and not (who.startswith(name) or name.startswith(who)):
        return "belirsiz"   # sayfada başka bir satıcı öne çıkmış; bu ilan hakkında bir şey söylemez
    if not r["stok"]:
        return "yok"
    page, seen = r.get("efektif"), o.get("fiyat_urun", o["fiyat"])
    if not page:
        return "belirsiz"
    return page if page > seen * 1.003 else "ayni"


def verify_cheapest(cfg, state, p, offers, limit=4):
    """En ucuzdan başlayıp ilk doğrulanan teklife kadar her teklifi mağazanın kendi sayfasından kontrol eder.
    Tükenmişse atar, sayfada daha pahalıysa gerçek fiyatı yazar. Sonuç dogrulama_dk boyunca hatırlanır."""
    for o in offers:
        o["dogrulandi"] = o["kaynak"] == "Mağaza"
    if not cfg.get("fiyat_dogrulama", True):
        return offers
    cache, now = state.setdefault("_dogrulama", {}), time.time()
    ttl = float(cfg.get("dogrulama_dk", 15)) * 60
    for k in [k for k, v in cache.items() if now - v["t"] > ttl]:
        del cache[k]
    offers, tried, done = sorted(offers, key=lambda o: o["fiyat"]), 0, set()
    while True:
        o = next((x for x in offers if x["dogrulandi"] or id(x) not in done), None)
        if o is None or o["dogrulandi"]:
            break
        done.add(id(o))
        host = host_of(o["link"])
        if source_of(o["link"]) in ("epey", "cimri", "akakce") or host_paused(state, host):
            continue   # mağaza sayfasının adresi bilinmiyor ya da siteye ara verildi
        key = f"{o['link']}|{o['fiyat']:.0f}"
        if key not in cache:
            if tried >= limit:
                break
            tried += 1
            try:
                res = read_offer_page(cfg, o)
                host_ok(state, host)
            except BotEngeli:
                host_blocked(state, host)
                continue
            except Exception as e:
                log(f"Doğrulama {host}: sayfa okunamadı ({str(e)[:60]})")
                res = "belirsiz"
            cache[key] = {"sonuc": res, "t": now}
        res = cache[key]["sonuc"]
        if res == "ayni":
            o["dogrulandi"] = True
        elif res == "yok":
            log(f"[{p['id']}] {merchant(o)} {tl(o['fiyat'])}: kendi sayfasında tükenmiş, sayılmadı")
            offers = [x for x in offers if x is not o]
        elif res != "belirsiz":
            real = round(res + (o["fiyat"] - o.get("fiyat_urun", o["fiyat"])), 2)
            log(f"[{p['id']}] {merchant(o)}: {o['kaynak']} {tl(o['fiyat'])} diyor, kendi sayfasında {tl(real)}")
            o.update(fiyat=real, dogrulandi=True)
            o.pop("fiyat_urun", None)
            offers.sort(key=lambda x: x["fiyat"])
    return offers


YANLIS_GUN = 7   # yanlış işaretlenen fiyat bu kadar gün sayılmaz; sonra aynı fiyat gerçekten gelmiş olabilir


def is_wrong_price(p, seller, price, when=None):
    """Kullanıcı bu satıcının bu fiyatını panelden yanlış diye işaretledi mi?"""
    when = when or datetime.now()
    for y in p.get("yanlis_fiyatlar") or []:
        # Cimri'den alınan geçmişte satıcı yazmaz, aynı fiyat aynı ilandır
        if abs(y["fiyat"] - price) <= 1 and (seller == GECMIS_KAYNAK or squash(y["satici"]) == squash(seller)):
            if when <= datetime.strptime(y["t"], "%Y-%m-%d %H:%M") + timedelta(days=YANLIS_GUN):
                return True
    return False


def drop_wrong(p, offers):
    return [o for o in offers if not any(is_wrong_price(p, s, o["fiyat"])
                                         for s in {merchant(o), o.get("satici_gercek") or o["satici"]})]


def mark_wrong_price(cfg_raw, pid, seller, price, undo=False):
    """Bir satıcının fiyatını yanlış diye işaretler: geçmişte, grafikte ve alarmda sayılmaz. undo: geri alır.
    fiyat_gecmisi.csv'ye dokunulmaz, kayıt sadece okunurken atlanır."""
    seller, price = (seller or "").strip(), _num_or_0(price)
    if not seller or price <= 0:
        raise ValueError("Satıcı ve fiyat gerekli.")
    cfg, _ = to_new_config(cfg_raw)
    for p in cfg["urunler"]:
        if p.get("id") == pid:
            p["yanlis_fiyatlar"] = [y for y in p.get("yanlis_fiyatlar") or []
                                    if not (squash(y["satici"]) == squash(seller) and abs(y["fiyat"] - price) <= 1)]
            if not undo:
                p["yanlis_fiyatlar"].append({"satici": seller, "fiyat": price,
                                             "t": datetime.now().strftime("%Y-%m-%d %H:%M")})
            save_json(CONFIG, cfg)
            return p
    raise ValueError(f"'{pid}' bulunamadı.")


def lowest_seen(p, points, low, when):
    """Kayıtlı en düşük fiyat yanlış işaretlenen bir fiyatsa kalan geçmişten yeniden bulur."""
    if low and points and any(abs(y["fiyat"] - low) <= 1 for y in p.get("yanlis_fiyatlar") or []):
        t0, v = min(points, key=lambda x: x[1])
        return v, t0.strftime("%Y-%m-%d %H:%M")
    return low, when


def check_product(cfg, state, p, akakce, counts):
    """Bir ürünün bütün kaynaklarını okur, filtreler. Döner: geçerli teklifler."""
    epey, cimri = scrape_epey(cfg, p), scrape_cimri(cfg, p, state)
    remember_store_links(cfg, p, state, filter_offers(cfg, p, epey))
    okunan = []
    direct = scrape_direct(cfg, p, state, okunan) + scrape_hepsiburada(cfg, p, state)
    ak = [o for o in akakce if o.get("urun") == p["id"]]
    for src, lst, has in (("Epey", epey, links_of(p, "epey")), ("Cimri", cimri, links_of(p, "cimri")),
                          ("Akakçe", ak, links_of(p, "akakce"))):
        if has:
            counts[src] = counts.get(src, 0) + len(lst)
    if direct_targets(p, state) and cfg.get("magaza_kontrolu", True):
        counts["Mağazalar"] = counts.get("Mağazalar", 0) + len(direct)
    log(f"[{p['id']}] Mağazalar (doğrudan): {len(direct)} stokta teklif")
    offers = filter_offers(cfg, p, direct + epey + cimri + ak)
    offers, risky = apply_trust_and_shipping(cfg, p, state, offers)
    best_ok = min((o["fiyat"] for o in offers), default=float("inf"))
    cheaper_risky = sorted((o for o in risky if o["fiyat"] < best_ok), key=lambda o: o["fiyat"])
    state.setdefault("_riskli", {})[p["id"]] = [
        {"fiyat": o["fiyat"], "satici": o.get("satici_gercek") or o["satici"], "neden": risk_reason(o),
         "link": o["link"]} for o in cheaper_risky[:3]]
    if risky:
        log(f"[{p['id']}] {len(risky)} teklif düşük puanlı satıcıdan, alarmda sayılmadı")
    # Akakçe'deki kampanya notlarını (kart puanı vb.) aynı mağazanın diğer kaynaklardaki teklifine de ekle
    notes = {}
    for o in offers:
        if o["kaynak"] == "Akakçe" and o.get("notlar"):
            notes[(simple(o.get("satici_gercek") or o["satici"]).split(" ")[0], round(o["fiyat"]))] = o["notlar"]
    if okunan:   # mağazanın kendi sayfası okunduysa fiyat sitelerindeki aynı ilanı at: eski fiyat ya da tükenmiş olabilir
        def stale(o):
            if o["kaynak"] == "Mağaza" or seller_platform(o):   # başka sitedeki mağaza hesabı ayrı ilandır
                return False
            name = squash(o.get("satici_gercek") or o["satici"])
            renk = o["renk"] if o["renk"] != "-" else title_color(p, o["baslik"])
            return any(m[:6] and m[:6] in name and renk == c for m, c in okunan)
        dropped = [o for o in offers if stale(o)]
        offers = [o for o in offers if not stale(o)]
        if dropped:
            log(f"Kendi sayfasından okunan mağazaların fiyat sitelerindeki {len(dropped)} ilanı sayılmadı")
    for o in offers:
        for k, ns in notes.items():
            name = squash(o.get("satici_gercek") or o["satici"])
            if k[0] and k[0] in name and abs(o["fiyat"] - k[1]) <= max(300, k[1] * 0.003):
                o["notlar"] = list(dict.fromkeys((o.get("notlar") or []) + ns))
    return verify_cheapest(cfg, state, p, merge_duplicates(drop_wrong(p, offers)))


GECMIS_KAYNAK = "Cimri geçmişi"


def import_history(cfg, state, p, cur, own_points):
    """Cimri'den toplanan geçmişi, bu ürünün kendi kaydından önceki günler için fiyat_gecmisi.csv'ye ekler.
    Cimri'nin bugünkü en düşüğü bizim filtrelenmiş fiyatımızla uyuşmuyorsa (ör. garantisiz ilanlar dahil)
    eklenmez; yanlış bir geçmiş fiyat yorumlarını bozar."""
    tmp = (state.get("_cimri_gecmis") or {}).pop(p["id"], None)
    if not tmp:
        return
    done = state.setdefault("_gecmis_aktarildi", {})
    last = tmp[max(tmp)]
    if abs(last - cur) > cur * float(cfg.get("gecmis_uyum_yuzde", 3)) / 100:
        done[p["id"]] = {"durum": "uyumsuz", "t": datetime.now().strftime("%Y-%m-%d")}
        log(f"[{p['id']}] Cimri fiyat geçmişi içe aktarılmadı: Cimri'nin en düşüğü ({tl(last)}) "
            f"bizim filtrelenmiş fiyattan ({tl(cur)}) farklı")
        return
    first_own = min((t.date() for t, _ in own_points), default=datetime.now().date()).isoformat()
    rows = sorted((d, v) for d, v in tmp.items() if d < first_own)
    if rows:
        new_file = not HISTORY.exists()
        with HISTORY.open("a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            if new_file:
                w.writerow(["zaman", "urun", "en_dusuk", "renk", "satici", "kaynak", "teklif_sayisi", "link"])
            for d, v in rows:
                w.writerow([f"{d} 12:00", p["id"], f"{v:.2f}", "-", GECMIS_KAYNAK, GECMIS_KAYNAK, 0, ""])
    done[p["id"]] = {"durum": "tamam", "gun": len(rows), "t": datetime.now().strftime("%Y-%m-%d")}
    log(f"[{p['id']}] Cimri'den {len(rows)} günlük geçmiş fiyat içe aktarıldı")


_GECMIS = {"anahtar": None, "satirlar": []}


def history_rows():
    """fiyat_gecmisi.csv satırları: (zaman, ürün, fiyat, satıcı, kaynak). Dosya değişmedikçe yeniden okunmaz."""
    try:
        st = HISTORY.stat()
        key = (str(HISTORY), st.st_mtime_ns, st.st_size)
        if _GECMIS["anahtar"] == key:
            return _GECMIS["satirlar"]
        with HISTORY.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, delimiter=";"))[1:]
    except OSError:
        return []
    out = []
    for r in rows:
        try:
            out.append((datetime.strptime(r[0], "%Y-%m-%d %H:%M"), r[1], float(r[2]),
                        r[4] if len(r) > 4 else "", r[5] if len(r) > 5 else ""))
        except (ValueError, IndexError):
            pass
    _GECMIS.update(satirlar=out, anahtar=key)
    return out


def check_times():
    """Kendi kontrollerimizin zamanları (Cimri'den aktarılan geçmiş hariç), sıralı."""
    return sorted({r[0] for r in history_rows() if r[4] != GECMIS_KAYNAK})


def tracking_gaps(cfg, now=None, days=30):
    """Son `days` günde takibin açık kaldığı oran ve kapalı kaldığı aralıklar (en yeni önce)."""
    now = now or datetime.now()
    times = check_times()
    if not times:
        return None
    limit = timedelta(minutes=max(30, 3 * float(cfg.get("kontrol_araligi_dk") or 5)))
    start = max(times[0], now - timedelta(days=days))
    before = [t for t in times if t <= start][-1:]
    pts = before + [t for t in times if start < t <= now] + [now]
    gaps, closed = [], 0.0
    for a, b in zip(pts, pts[1:]):
        if b - a > limit:
            closed += (b - max(a, start)).total_seconds()
            gaps.append({"bas": a.strftime("%Y-%m-%d %H:%M"), "bit": None if b == now else b.strftime("%Y-%m-%d %H:%M"),
                         "saat": round((b - a).total_seconds() / 3600, 1)})
    total = (now - start).total_seconds()
    return {"gun": max(1, round(total / 86400)), "yuzde": round(100 * (1 - closed / total)) if total > 0 else 100,
            "kapali_saat": round(closed / 3600, 1), "aralar": sorted(gaps, key=lambda g: g["bas"], reverse=True)[:5]}


def span_text(hours):
    return f"{hours:.0f} saat" if hours < 48 else f"{hours / 24:.0f} gün"


def resumed_notice(cfg, last_check, before):
    """Uzun aradan sonraki ilk kontrol: ne kadar kapalı kaldığını ve bu arada fiyatların nereye gittiğini bildirir."""
    hours = (datetime.now() - last_check).total_seconds() / 3600 if last_check else 0
    if hours < 6:
        return
    after = load_json(STATE, {}).get("_urun") or {}
    lines = []
    for p in products(cfg):
        old, new = (before.get(p["id"]) or {}).get("son"), (after.get(p["id"]) or {}).get("son")
        if not p.get("aktif", True) or not old or not new:
            continue
        d = new - old
        lines.append(f"{p.get('kisa_ad') or p['ad']}: {tl(new)} " + (
            "(aynı)" if abs(d) < 1 else f"({tl(abs(d))} {'düştü' if d < 0 else 'arttı'})"))
    notify(cfg, f"▶️ Takip yeniden başladı, {span_text(hours)} kapalıydı",
           "\n".join(lines) or "Kontroller devam ediyor.", oncelik=3)


def _history_alias(prods):
    """Eski '256GB' satırları iPhone ürününe eşlenir."""
    return {x["id"].rsplit("-", 1)[-1].upper(): x["id"] for x in prods if x["id"].startswith("iphone17pro-")}


def load_history(prods, imported=True):
    """{urun_id: [(datetime, fiyat), ...]} zamana göre sıralı; yanlış işaretlenen fiyatlar hariç
    (imported=False: Cimri'den aktarılanlar da hariç)."""
    by_id, alias = {x["id"]: x for x in prods}, _history_alias(prods)
    out = {k: [] for k in by_id}
    for t, pid, v, seller, src in history_rows():
        pid = alias.get(pid, pid)
        if pid not in out or (not imported and src == GECMIS_KAYNAK) or is_wrong_price(by_id[pid], seller, v, t):
            continue
        out[pid].append((t, v))
    for v in out.values():
        v.sort(key=lambda x: x[0])
    return out


def recent_records(prods, n=8):
    """Geçmişe yazılmış son farklı en ucuz fiyatlar, en yeni önce: {urun_id: [{satici, fiyat, t}]}"""
    by_id, alias = {x["id"]: x for x in prods}, _history_alias(prods)
    seen = {k: {} for k in by_id}
    for t, pid, v, seller, src in reversed(history_rows()):
        pid = alias.get(pid, pid)
        if pid not in seen or len(seen[pid]) >= n or not seller or src == GECMIS_KAYNAK:
            continue
        key = (squash(seller), round(v))
        if key not in seen[pid] and not is_wrong_price(by_id[pid], seller, v, t):
            seen[pid][key] = {"satici": seller, "fiyat": v, "t": t.strftime("%Y-%m-%d %H:%M")}
    return {k: list(d.values()) for k, d in seen.items()}


def store_lows(prods, n=6):
    """En ucuz teklifi vermiş satıcılar ve gördüğümüz en düşük fiyatları:
    {urun_id: [{satici, fiyat, t (o fiyatın son görüldüğü an)}]}"""
    by_id, alias = {x["id"]: x for x in prods}, _history_alias(prods)
    best = {k: {} for k in by_id}
    for t, pid, v, seller, src in history_rows():
        pid = alias.get(pid, pid)
        if pid not in best or src == GECMIS_KAYNAK or not seller or is_wrong_price(by_id[pid], seller, v, t):
            continue
        cur = best[pid].get(squash(seller))
        if not cur or v < cur["fiyat"] or (v == cur["fiyat"] and t >= cur["t"]):
            best[pid][squash(seller)] = {"satici": seller, "fiyat": v, "t": t}
    return {k: [{**x, "t": x["t"].strftime("%Y-%m-%d %H:%M")}
                for x in sorted(d.values(), key=lambda x: x["fiyat"])[:n]] for k, d in best.items()}


def price_stats(points, cur, now=None):
    """Fiyat iyi mi? Son 30 günün günlük ortanca fiyatlarıyla karşılaştırır (tek seferlik hatalı ilanlar
    ortancayı bozmaz); sahte indirimi (önce zam, sonra "indirim") yakalar.
    Döner: {seviye: iyi|normal|kotu|yok, yorum, sahte?, min30, max30, ort30, gun}."""
    now = now or datetime.now()
    samples = {}
    for t, v in [(t, v) for t, v in points if (now - t).days < 30] + [(now, cur)]:
        samples.setdefault(t.date(), []).append(v)
    days = {d: sorted(v)[len(v) // 2] for d, v in sorted(samples.items())}
    days[now.date()] = cur   # bugünün değeri = şu anki fiyat
    res = {"seviye": "yok", "yorum": "Fiyat geçmişi birikiyor; 3 gün sonra yorum yapılır"}
    if len(days) >= 3:
        past = [v for d, v in days.items() if d != now.date()]
        mn, mx = min(days.values()), max(days.values())
        avg = sum(past) / len(past)
        res.update(min30=mn, max30=mx, ort30=round(avg, 2), gun=len(days))
        if cur <= min(past) * 0.995:
            res.update(seviye="iyi", yorum=f"Son {len(days)} günün en düşük fiyatı")
        elif cur < avg * 0.97:
            res.update(seviye="iyi", yorum=f"{len(days)} günlük ortalamanın %{(1 - cur / avg) * 100:.0f} altında")
        elif cur > avg * 1.03:
            res.update(seviye="kotu", yorum=f"{len(days)} günlük ortalamanın %{(cur / avg - 1) * 100:.0f} üstünde — acele etme")
        else:
            res.update(seviye="normal", yorum=f"Ortalama fiyat civarında ({len(days)} gün)")
        # sahte indirim: son 14 günde en az 2 gün süren zam, sonra zam öncesi fiyata (veya biraz altına) dönüş
        seq = [(d, v) for d, v in days.items() if (now.date() - d).days < 21]
        ip = max(range(len(seq)), key=lambda i: seq[i][1])
        before = seq[:ip]
        if before and (now.date() - seq[ip][0]).days <= 14:
            bd, base = min(before, key=lambda x: x[1])
            high_days = sum(1 for d, v in seq if d > bd and v >= base * 1.04)
            if seq[ip][1] >= base * 1.04 and high_days >= 2 and seq[ip][1] * 0.98 > cur >= base * 0.995:
                res["sahte"] = (f"Sahte indirim olabilir: {(now.date() - bd).days} gün önce {tl(base)} idi, "
                                f"önce {tl(seq[ip][1])} yapılıp geri indirildi")
                res.update(seviye="normal", yorum="Zamdan önceki fiyata döndü — gerçek indirim değil")
    return res


# ---------------------------------------------------------------- kampanya takvimi / "beklesem mi?"
def _nth_weekday(y, m, wd, n):
    """Ayın n. haftanın günü (wd: 0=Pazartesi ... 6=Pazar)."""
    d = date(y, m, 1)
    d += timedelta(days=(wd - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def campaign_days(cfg, year):
    """Türkiye'deki büyük indirim dönemleri: [(başlangıç, bitiş, ad)]. Kampanyalar genelde
    asıl günden önce başladığı için pencere olarak verilir. config.json → kampanya_gunleri listesindeki
    günler de eklenir (o günlerde sık kontrol de yapılır): [{"ad": "Bahar indirimi", "tarih": "2027-04-20"}],
    isteğe bağlı "once_gun" / "sonra_gun" ile pencere genişletilir."""
    black_friday = _nth_weekday(year, 11, 3, 4) + timedelta(days=1)
    ev = [(date(year, 2, 14), 7, 0, "Sevgililer Günü"),
          (_nth_weekday(year, 5, 6, 2), 7, 0, "Anneler Günü"),
          (_nth_weekday(year, 6, 6, 3), 7, 0, "Babalar Günü"),
          (date(year, 9, 1), 14, 7, "Okula dönüş"),
          (date(year, 9, 9), 1, 1, "9.9"),
          (date(year, 10, 10), 1, 1, "10.10"),
          (date(year, 11, 11), 2, 1, "11.11"),
          (black_friday, 7, 3, "Efsane Cuma / Black Friday"),
          (date(year, 12, 12), 1, 1, "12.12"),
          (date(year, 12, 31), 10, 0, "Yılbaşı")]
    for x in cfg.get("kampanya_gunleri") or []:
        try:
            d = datetime.strptime(x["tarih"], "%Y-%m-%d").date()
        except (KeyError, ValueError, TypeError):
            continue
        if d.year == year:
            ev.append((d, int(x.get("once_gun", 0)), int(x.get("sonra_gun", 0)), x.get("ad") or x["tarih"]))
    return sorted((d - timedelta(days=b), d + timedelta(days=a), n) for d, b, a, n in ev)


def wait_advice(cfg, p, points, cur, stats, now=None):
    """Kampanya takvimine ve ürünün geçmiş kampanyalardaki fiyatına bakıp öneri verir.
    Döner: {tavsiye: bekle|simdi|bilgi, metin} ya da None (hedefin altındaysa öneriye gerek yok)."""
    now = now or datetime.now()
    today = now.date()
    target = float(p.get("hedef_fiyat") or 0)
    if cur is None or (target and cur < target):
        return None
    events = campaign_days(cfg, today.year - 1) + campaign_days(cfg, today.year) + campaign_days(cfg, today.year + 1)
    horizon = int(cfg.get("bekle_ufku_gun", 21))

    # bu ürün geçmiş kampanyalarda ne kadar düştü?
    past = None
    for st, en, name in events:
        if en >= today:
            break
        base = sorted(v for t, v in points if st - timedelta(days=14) <= t.date() < st)
        low = [v for t, v in points if st <= t.date() <= en]
        if len(base) >= 3 and low:
            med = base[len(base) // 2]
            pct = (1 - min(low) / med) * 100
            past = (name, pct)
    past_note = ""
    if past:
        past_note = (f" Bu ürün geçen kampanyada ({past[0]}) %{past[1]:.0f} düşmüştü." if past[1] >= 2
                     else f" Bu ürünün fiyatı geçen kampanyada ({past[0]}) pek değişmemişti.")

    cur_ev = next(((st, en, n) for st, en, n in events if st <= today <= en), None)
    if cur_ev:
        return {"tavsiye": "simdi", "metin": f"Şu an kampanya dönemi: {cur_ev[2]} (son gün {cur_ev[1].strftime('%d.%m')})."
                f" Düşüşler genelde bu günlerde olur; bildirimleri takip et.{past_note}"}
    nxt = next(((st, en, n) for st, en, n in events if st > today), None)
    if not nxt:
        return None
    days = (nxt[0] - today).days
    if days <= horizon:
        if stats.get("seviye") == "iyi":
            return {"tavsiye": "bilgi", "metin": f"Sıradaki kampanya {days} gün sonra ({nxt[2]}), ama fiyat şu an zaten iyi."
                    f" Beklersen daha da düşebilir; bu fiyat da geri gelmeyebilir.{past_note}"}
        return {"tavsiye": "bekle", "metin": f"Sıradaki kampanya {days} gün sonra ({nxt[2]}). Kampanya günlerinde fiyatlar"
                f" genelde düşer; acil değilse bekle.{past_note}"}
    if past and past[1] >= 2:
        return {"tavsiye": "bilgi", "metin": f"Yakında büyük kampanya yok (sıradaki: {nxt[2]}, {days} gün sonra).{past_note}"}
    return {"tavsiye": "bilgi", "metin": f"Yakında büyük kampanya yok (sıradaki: {nxt[2]}, {days} gün sonra);"
            " beklemek için bilinen bir sebep yok."}


# ---------------------------------------------------------------- sepet hedefi
def baskets(cfg):
    return [b for b in cfg.get("sepetler") or [] if b.get("urunler")]


def basket_status(cfg, state, b):
    """Sepetteki ürünlerin şu anki en ucuz fiyatları, toplam ve hepsini tek mağazadan almanın maliyeti."""
    prods = {p["id"]: p for p in products(cfg)}
    per = state.get("_urun") or {}
    items, missing, total = [], [], 0.0
    for pid in b.get("urunler") or []:
        p = prods.get(pid)
        if not p:
            continue
        st = per.get(pid) or {}
        if p.get("alindi"):
            items.append({"id": pid, "ad": p["ad"], "alindi": True, "fiyat": p["alindi"]["fiyat"]})
            continue
        if st.get("son") is None:
            missing.append(p["ad"])
            items.append({"id": pid, "ad": p["ad"], "fiyat": None})
            continue
        total += st["son"]
        items.append({"id": pid, "ad": p["ad"], "fiyat": st["son"], "satici": st.get("satici"), "link": st.get("link"),
                      "teklifler": st.get("teklifler") or []})
    # tek mağaza: her üründe aynı satıcı varsa (kargo bir kez ödenir)
    live = [i for i in items if i.get("fiyat") is not None and not i.get("alindi")]
    single = None
    if len(live) >= 2 and not missing:
        shops = None
        per_item = []
        for i in live:
            m = {}
            for o in i["teklifler"]:
                k = squash(o["satici"])
                if k not in m or o["fiyat"] < m[k]["fiyat"]:
                    m[k] = o
            per_item.append(m)
            shops = set(m) if shops is None else shops & set(m)
        for k in shops or ():
            os_ = [m[k] for m in per_item]
            ks = [o.get("kargo") or 0 for o in os_ if (o.get("kargo") or 0) > 0]
            tot = sum(o["fiyat"] for o in os_) - (sum(ks) - max(ks) if ks else 0)
            if not single or tot < single["toplam"]:
                single = {"satici": os_[0]["satici"], "toplam": round(tot, 2),
                          "kargo_tasarrufu": round(sum(ks) - max(ks), 2) if ks else 0}
    hedef = float(b.get("hedef") or 0)
    return {"id": b["id"], "ad": b.get("ad") or b["id"], "aktif": b.get("aktif", True), "hedef": hedef,
            "urunler": [{k: v for k, v in i.items() if k != "teklifler"} for i in items],
            "toplam": round(total, 2), "eksik": missing, "tek_magaza": single,
            "hedefte": bool(hedef and not missing and live and total < hedef)}


def check_baskets(cfg, state):
    """Sepet toplamı hedefin altına inince tek bildirim; daha da düşerse (%1+) tekrar; hedefin üstüne çıkınca sıfırlanır."""
    mem = state.setdefault("_sepet", {})
    for b in baskets(cfg):
        if not b.get("aktif", True) or not b.get("hedef"):
            continue
        s = basket_status(cfg, state, b)
        if s["eksik"] or not any(i.get("fiyat") is not None and not i.get("alindi") for i in s["urunler"]):
            continue
        m = mem.setdefault(b["id"], {})
        m["toplam"] = s["toplam"]
        if not s["hedefte"]:
            m.pop("bildirilen", None)
            continue
        if m.get("bildirilen") and s["toplam"] >= m["bildirilen"] * 0.99:
            continue
        lines = [f"• {i['ad']}: {tl(i['fiyat'])}" + (f" — {i['satici']}" if i.get("satici") else "")
                 for i in s["urunler"] if i.get("fiyat") is not None and not i.get("alindi")]
        if s["tek_magaza"]:
            tm = s["tek_magaza"]
            lines.append(f"Hepsi tek mağazadan ({tm['satici']}): {tl(tm['toplam'])}"
                         + (f" (tek kargo, {tl(tm['kargo_tasarrufu'])} tasarruf)" if tm["kargo_tasarrufu"] else ""))
        notify(cfg, f"🛒 Sepet hedefi! {s['ad']}: {tl(s['toplam'])}",
               f"{tl(s['hedef'])} altına indi\n" + "\n".join(lines), oncelik=5)
        m["bildirilen"] = s["toplam"]


def save_basket(cfg_raw, d):
    """Sepet ekler ya da (id verilirse) günceller. d: ad, urunler [id], hedef, aktif."""
    cfg, _ = to_new_config(cfg_raw)
    ids = {p["id"] for p in cfg["urunler"]}
    items = [x for x in d.get("urunler") or [] if x in ids]
    if len(items) < 2:
        raise ValueError("Sepete en az 2 ürün seç.")
    ad = (d.get("ad") or "").strip() or "Sepet"
    lst = cfg.setdefault("sepetler", [])
    bid = d.get("id")
    b = next((x for x in lst if x.get("id") == bid), None) if bid else None
    if b is None:
        base = slug(ad) or "sepet"
        bid, n = base, 2
        while any(x.get("id") == bid for x in lst):
            bid, n = f"{base}-{n}", n + 1
        b = {"id": bid}
        lst.append(b)
    b.update(ad=ad, urunler=items, hedef=_num_or_0(d.get("hedef")), aktif=bool(d.get("aktif", True)))
    save_json(CONFIG, cfg)
    return b


def delete_basket(cfg_raw, bid):
    cfg, _ = to_new_config(cfg_raw)
    before = len(cfg.get("sepetler") or [])
    cfg["sepetler"] = [b for b in cfg.get("sepetler") or [] if b.get("id") != bid]
    if len(cfg["sepetler"]) == before:
        raise ValueError(f"'{bid}' sepeti bulunamadı.")
    save_json(CONFIG, cfg)


STOK_TEKRAR_GUN = 3


def stock_repeat(state, ev, now=None):
    """Stoğu gidip gelen ilan: son 3 günde aynı ya da daha düşük fiyatla haber verildiyse True. Yeniyse kaydeder."""
    now = now or datetime.now()
    seen = state.setdefault("_stok_bildirim", {})
    old = seen.get(ev["link"])
    if old and ev["fiyat"] > old["fiyat"] - 1 and now - datetime.fromisoformat(old["t"]) < timedelta(days=STOK_TEKRAR_GUN):
        return True
    seen[ev["link"]] = {"t": now.isoformat(timespec="seconds"), "fiyat": ev["fiyat"]}
    return False


def evaluate(cfg, state, p, offers, now, hist=None, back_in_stock=False):
    """En ucuzu bulur, geçmişe yazar, alarm bildirimlerini gönderir. Döner: (özet, renkli özet)."""
    per = state.setdefault("_urun", {})
    first_run = p["id"] not in per
    mu = muted_until(p)

    def nfy(cfg, title, body, url=None, oncelik=5):
        if mu:   # sessize alınmış: bildirim gönderme, sadece kaydet
            log(f"SESSİZ ({mu:%d.%m %H:%M}'e kadar): {title}")
            remember_notification("🔕 " + title, body, url, 1)
        else:
            notify(cfg, title, body, url, oncelik)
    o = min(offers, key=lambda x: x["fiyat"])
    label = p.get("kisa_ad") or p["ad"]

    new_file = not HISTORY.exists()
    with HISTORY.open("a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        if new_file:
            w.writerow(["zaman", "urun", "en_dusuk", "renk", "satici", "kaynak", "teklif_sayisi", "link"])
        w.writerow([now, p["id"], f"{o['fiyat']:.2f}", o["renk"], o.get("satici_gercek") or o["satici"],
                    o["kaynak"], len(offers), o["link"]])

    prev = per.get(p["id"], {})
    lowest, lowest_t = lowest_seen(p, hist, prev.get("en_dusuk"), prev.get("en_dusuk_zaman"))
    last = prev.get("son")
    target = float(p.get("hedef_fiyat") or 0)
    early = float(p.get("erken_uyari_fiyat") or 0)
    arrow = ""
    if last:
        diff = o["fiyat"] - last
        arrow = f" ({'+' if diff > 0 else ''}{tl(diff)})" if abs(diff) >= 1 else " (=)"
    seller = o.get("satici_gercek") or o["satici"]
    shop = f"{o['satici']} / {seller}" if simple(seller) not in simple(o["satici"]) else o["satici"]
    color = f" · {o['renk']}" if o["renk"] != "-" else ""
    summary = f"{label}: {tl(o['fiyat'])} · {shop}{color} [{o['kaynak']}]{arrow}"
    if target and o["fiyat"] < target:
        pc = C_HIT
    elif early and o["fiyat"] < early:
        pc = C_BOLD + C_YELLOW
    else:
        pc = C_BOLD + C_CYAN
    ac = C_DIM if arrow in ("", " (=)") else (C_GREEN if o["fiyat"] < (last or 0) else C_RED)
    summary_c = (f"{C_BOLD}{label}:{C_RESET} {pc} {tl(o['fiyat'])} {C_RESET} · {shop}{color} "
                 f"{C_DIM}[{o['kaynak']}]{C_RESET}{ac}{arrow}{C_RESET}")

    def crossed(th):
        return bool(th) and o["fiyat"] < th and (last is None or last >= th or o["fiyat"] < last)

    stats = price_stats(hist or [], o["fiyat"])
    body = "\n".join(top_lines(offers))
    adv = wait_advice(cfg, p, hist or [], o["fiyat"], stats)
    extra = "\n".join(x for x in (("⚠️ " + stats["sahte"]) if stats.get("sahte") else "",
                                   stats["yorum"] if stats["seviye"] != "yok" else "",
                                   ("📅 " + adv["metin"]) if adv and adv["tavsiye"] != "bilgi" else "") if x)
    check = ("✅ Fiyat mağazanın kendi sayfasında da böyle" if o.get("dogrulandi")
             else "⚠️ Fiyat mağazanın sayfasından doğrulanamadı, almadan önce bak")
    alarm_body = f"{check}\n{body}" + (f"\n{extra}" if extra else "")
    if last and o["fiyat"] < last - 1:
        state["_hizli_son"] = datetime.now().isoformat(timespec="seconds")   # düşüş: bir süre sık kontrol
    bought = p.get("alindi")
    if bought:
        paid = float(bought["fiyat"])
        step = float(opt(cfg, p, "fiyat_koruma_min_tl", 250))
        prot = state.setdefault("_koruma", {})
        prev_alert = prot.get(p["id"])
        if o["fiyat"] <= paid - step and (prev_alert is None or o["fiyat"] <= prev_alert - step):
            nfy(cfg, f"💸 Aldığın ürün ucuzladı: {p['ad']} {tl(o['fiyat'])}",
                   f"Sen {tl(paid)} ödedin, şimdi {tl(paid - o['fiyat'])} daha ucuz — {shop}\n"
                   "İade süresi içindeysen iade edip yeniden alabilir ya da satıcıdan fiyat farkı isteyebilirsin.\n"
                   f"{body}", o["link"], oncelik=5)
            prot[p["id"]] = o["fiyat"]
    elif crossed(target):
        nfy(cfg, f"🚨 HEDEF! {p['ad']}: {tl(o['fiyat'])}",
               f"{tl(target)} altına indi — {shop} ({o['kaynak']})\n{alarm_body}", o["link"], oncelik=5)
        if cfg.get("alarmda_linki_ac", True):
            open_link(o["link"])
    elif crossed(early) and o["fiyat"] >= target:
        nfy(cfg, f"👀 Yaklaşıyor: {p['ad']} {tl(o['fiyat'])}",
               f"{tl(early)} altına indi (hedef {tl(target)}) — {shop}\n{alarm_body}", o["link"], oncelik=4)
    elif lowest and opt(cfg, p, "rekor_dusus_bildirimi", False) and not first_run:
        drop = lowest - o["fiyat"]
        if drop > 0 and drop >= opt(cfg, p, "min_dusus_tl", 0) and drop >= lowest * opt(cfg, p, "min_dusus_yuzde", 0) / 100:
            nfy(cfg, f"📉 {p['ad']}: {tl(o['fiyat'])}",
                   f"Rekor düşüş −{tl(drop)} — {shop}\n{alarm_body}", o["link"], oncelik=4)

    # stoğa girdi: ürün tamamen tükenmişti / bir mağaza stoğa aldı (en ucuza yakınsa)
    if bought:
        pass
    elif back_in_stock and not first_run:
        nfy(cfg, f"🟢 Yeniden satışta: {p['ad']}", f"{tl(o['fiyat'])} — {shop}\n{body}", o["link"], oncelik=4)
    else:
        for ev in [e for e in state.get("_stoga_girdi") or [] if e["urun"] == p["id"]]:
            if ev["fiyat"] <= o["fiyat"] * 1.03 and not first_run and stock_repeat(state, ev):
                log(f"[{p['id']}] {ev['satici']} yine stokta ({tl(ev['fiyat'])}); yakında haber verildiği için bildirilmedi")
            elif ev["fiyat"] <= o["fiyat"] * 1.03 and not first_run:
                nfy(cfg, f"🟢 Stoğa girdi: {p['ad']} — {ev['satici']}",
                       f"{tl(ev['fiyat'])} (şu an en ucuz {tl(o['fiyat'])})", ev["link"], oncelik=4)

    per[p["id"]] = {
        "ad": p["ad"],
        "analiz": stats,
        "son": o["fiyat"],
        "en_dusuk": min(o["fiyat"], lowest) if lowest else o["fiyat"],
        "en_dusuk_zaman": now if (not lowest or o["fiyat"] < lowest) else lowest_t,
        "satici": seller, "link": o["link"], "zaman": now,
        "riskli": (state.get("_riskli") or {}).get(p["id"]) or [],
        "teklifler": [{"fiyat": x["fiyat"], "satici": x.get("satici_gercek") or x["satici"],
                       "renk": x["renk"], "kaynak": x["kaynak"], "link": x["link"],
                       "notlar": x.get("notlar") or [], "kargo": x.get("kargo"), "guven": x.get("guven"),
                       "puan": x.get("satici_puani"), "kaynaklar": x.get("kaynaklar") or [x["kaynak"]],
                       "dogrulandi": bool(x.get("dogrulandi"))}
                      for x in sorted(offers, key=lambda y: y["fiyat"])[:15]],
        "teklif_sayisi": len(offers),
        "renk_fiyatlari": {c: min(x["fiyat"] for x in offers if x["renk"] == c)
                           for c in {x["renk"] for x in offers} if c and c != "-"},
    }
    if first_run and not bought:
        nfy(cfg, f"✅ Takip başladı: {p['ad']}",
               (f"Hedef {tl(target)}\n" if target else "") + body, o["link"], oncelik=3)
    return summary, summary_c


def check_once(cfg):
    state = load_json(STATE, {})
    prods = [p for p in products(cfg) if p.get("aktif", True) or protection_days_left(cfg, p)]
    migrate_state(cfg, state, prods)
    if not prods:
        log("Takip edilecek aktif ürün yok (config.json → urunler).")
        return
    state["_stoga_girdi"] = []
    akakce = scrape_akakce(cfg, state, prods) if cfg.get("akakce", True) else []
    counts, results, back = {}, [], set()
    for p in prods:
        try:
            offers = check_product(cfg, state, p, akakce, counts)
        except Exception as e:
            log(f"[{p['id']}] HATA: {str(e)[:120]}\n" + traceback.format_exc())
            offers = []
        empty = state.setdefault("_bos_tur", {})
        if offers:
            if empty.pop(p["id"], 0) >= 2:
                back.add(p["id"])
        else:
            empty[p["id"]] = empty.get(p["id"], 0) + 1
            if empty[p["id"]] >= 3:
                log(f"HATA: {p['ad']} için {empty[p['id']]} turdur geçerli teklif bulunamadı "
                    "(linkleri / zorunlu_kelimeler / min-max fiyatı kontrol et)")
            else:
                log(f"{p['ad']}: bu turda teklif yok, sonraki turda tekrar denenecek")
        results.append((p, offers))
    health_check(cfg, state, counts)
    if not any(offers for _, offers in results):
        save_json(STATE, state)
        raise RuntimeError("hiç geçerli teklif bulunamadı (site yapısı değişmiş veya engellenmiş olabilir)")
    try:
        scan_bank_campaigns(cfg, state)
    except Exception as e:
        log(f"Banka taraması HATA: {str(e)[:80]}")

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    hist = load_history(prods)
    summary, summary_c, total = [], [], 0
    for p, offers in results:
        if not offers:
            continue
        apply_card_campaigns(cfg, offers, state.get("_oto_kampanyalar", []))
        offers = drop_wrong(p, offers) or offers   # kart puanı düşülmüş fiyat yanlış işaretlenmiş olabilir
        s, sc = evaluate(cfg, state, p, offers, now, hist.get(p["id"]), p["id"] in back)
        try:
            import_history(cfg, state, p, min(o["fiyat"] for o in offers), hist.get(p["id"]) or [])
        except Exception as e:
            log(f"[{p['id']}] geçmiş aktarımı HATA: {str(e)[:80]}")
        summary.append(s)
        summary_c.append(sc)
        total += len(offers)

    state["_konsol_ozet"] = " | ".join(re.sub(r"\s*\x1b\[2m\[[^\]]*\]\x1b\[0m", "", x) for x in summary_c)
    log(f"{total} geçerli teklif. " + " | ".join(summary),
        colored=f"{total} geçerli teklif. " + " | ".join(summary_c), console=False if KONSOL_SADE else None)
    state.pop("_stoga_girdi", None)
    state.pop("_cimri_gecmis", None)
    try:
        check_baskets(cfg, state)
    except Exception as e:
        log(f"Sepet kontrolü HATA: {str(e)[:80]}")
    maybe_summary(cfg, state, [r for r in results if r[1]])
    try:
        check_apple_fx(cfg, state, [p for p in prods if not p.get("alindi")])
    except Exception as e:
        log(f"Zam kontrolü HATA: {str(e)[:80]}")
    save_json(STATE, state)


def platform_of(o):
    """Ödemenin geçtiği site (kart kampanyaları buna göre geçerli): 'MediaMarkt (Trendyol)' -> Trendyol."""
    s = o["satici"]
    m = re.search(r"\(([^)]+)\)", s)
    if m:
        return m.group(1)
    return s.split("/", 1)[0]


def apply_card_campaigns(cfg, offers, extra=()):
    """Kartının puan/chip-para kampanyasını efektif fiyattan düş; kartın yoksa sadece not olarak yaz."""
    mine = {squash(k) for k in cfg.get("kartlarim") or []}
    today = datetime.now().strftime("%Y-%m-%d")
    for o in offers:
        plat = squash(platform_of(o))
        best_amt, best_c, hints = 0, None, []
        for c in list(cfg.get("kart_kampanyalari") or []) + list(extra):
            if c.get("bitis", "9999") < today or o["fiyat"] < c.get("min_tutar", 0):
                continue
            shop = squash(c.get("magaza", "*")) if c.get("magaza", "*") != "*" else "*"
            if shop != "*" and shop not in plat:
                continue
            card = squash(c["kart"])
            amt = float(c.get("tutar", 0))
            if card in mine:
                if amt > best_amt:
                    best_amt, best_c = amt, c
            else:
                hints.append((amt, c))
        notes = o.setdefault("notlar", [])
        if best_c:
            o["fiyat_ham"] = o["fiyat"]
            o["fiyat"] = o["fiyat"] - best_amt
            notes.append(f"{best_c['kart']} kartınla −{tl(best_amt)} puan dahil, son gün {'.'.join(reversed(best_c.get('bitis', '?').split('-')[1:]))}")
        elif hints and cfg.get("kart_ipuclari", True):
            amt, c = max(hints, key=lambda h: h[0])
            notes.append(f"{c['kart']} kartla −{tl(amt)} olurdu")


# ---------------------------------------------------------------- banka kampanyaları (otomatik)
BANK_PAGES = {
    "Maximum": ["https://www.maximum.com.tr/kampanyalar",
                "https://www.maximum.com.tr/kampanyalar/elektronik-kampanyalari"],
    "Bonus": ["https://www.bonus.com.tr/kampanyalar",
              "https://www.bonus.com.tr/kampanyalar/sektor/elektronik"],
    "World": ["https://www.worldcard.com.tr/kampanyalar"],
    "Axess": ["https://www.axess.com.tr/kampanyalar",
              "https://www.axess.com.tr/axess/kampanyalar/elektronik--iletisim"],
    "CardFinans": ["https://www.cardfinans.com.tr/kampanyalar"],
}
BANK_STORES = {"mediamarkt": "MediaMarkt", "media markt": "MediaMarkt", "teknosa": "Teknosa",
               "vatan": "Vatan", "amazon": "Amazon", "hepsiburada": "Hepsiburada", "hepsipay": "Hepsiburada",
               "trendyol": "Trendyol", "a101": "A101", "troyestore": "Troy", "troy apple": "Troy",
               "gurgencler": "Gürgençler", "gürgençler": "Gürgençler", "pazarama": "Pazarama"}
BANK_SKIP = re.compile(r"trendyol ?go|go market|yemek|milla|dolap|uber|getir|market sipari|beyaz eşya|"
                       r"kitap|kültür|seyahat|otel|akaryakıt|çekiliş|samsung|galaxy|philips|monster|prime|ulaşım|taşıma|"
                       r"market|waikiki|d&r|idefix|evidea|biletinial|google play|hava yolu|kask|tatil|kiralama|"
                       r"restoran|fatura|beymen|pati|maximil", re.I)
BANK_TOPIC = re.compile(r"telefon|iphone|apple|elektronik|"
                        + "|".join(BANK_STORES), re.I)
REWARD = r"(?:maxipuan|bonus|puan|chip-?para|worldpuan|indirim|iade|hediye)"


def _num(s):
    return float(s.replace(".", "").replace(",", "."))


def _clean_text(h):
    import html as _h
    h = re.sub(r"(?s)<(script|style|nav|header|footer).*?</\1>", " ", h)
    return _h.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)))


def parse_bank_campaign(title, text):
    """Kampanya metninden mağaza, tutar kademeleri ve bitiş tarihini çıkarır."""
    head = re.sub(r"^(Son \d+ Gün|Son Gün)\s*", "", title.split("  ")[-1].strip(), flags=re.I)
    i = text.find(head[:30]) if len(head) >= 15 else -1
    j = text.find(head[:30], i + 1) if i >= 0 else -1   # başlık genelde 2. kez metnin başında geçer
    seg = text[(j if j >= 0 else i):][:2500] if i >= 0 else ""
    seg = re.split(r"(?i)ilginizi çekebilecek|geçmiş kampanyalarımız|diğer kampanyalar|benzer kampanyalar|ilgili kampanyalar|"
                   r"tüm kampanyalar|bunlar da ilginizi", seg)[0]
    blob = f"{title} {seg}"
    low = simple(title)
    shop = next((v for k, v in BANK_STORES.items() if k in low), None)
    if not shop:
        low2 = simple(seg[:1200])
        shop = next((v for k, v in BANK_STORES.items() if k in low2), None)
    tiers = []
    for mn, amt in re.findall(r"(\d[\d.]*)\s*TL\s*ve\s*üzeri[^.!?]{0,90}?(\d[\d.]*)\s*TL", blob, re.I):
        mn, amt = _num(mn), _num(amt)
        if 100 <= amt < mn and (mn, amt) not in tiers:
            tiers.append((mn, amt))
    per = re.search(r"her\s*(\d[\d.]*)\s*TL[^.!?]{0,60}?(\d[\d.]*)\s*TL\s*" + REWARD, blob, re.I)
    if per and not tiers:
        mn, amt = _num(per.group(1)), _num(per.group(2))
        if 100 <= amt < mn:
            tiers.append((mn, amt))
    end = None
    aylar = ["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül",
             "ekim", "kasım", "aralık"]
    mm = re.search(r"\d{1,2}(?:\s*[a-zçğıöşü]+)?\s*[-–]\s*(\d{1,2})\s*(" + "|".join(aylar) + r")\s*(\d{4})", blob, re.I)
    m = re.search(r"\d{1,2}\.\d{1,2}\.\d{4}\s*[-–]\s*(\d{1,2})\.(\d{1,2})\.(\d{4})", blob)
    if m:
        end = f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    elif mm:
        end = f"{mm.group(3)}-{aylar.index(mm.group(2).lower()) + 1:02d}-{int(mm.group(1)):02d}"
    else:
        m = re.search(r"son\s*(\d+)\s*gün", blob, re.I)
        if m:
            end = (datetime.now() + timedelta(days=int(m.group(1)) - 1)).strftime("%Y-%m-%d")
    if re.search(r"(?i)kampanya bulunamadı|kampanya sona ermiştir|süresi dolmuştur", text[:3000]):
        end = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")   # bitmiş kampanya
    taksit_only = bool(re.search(r"taksit", title, re.I)) and not re.search(REWARD, title, re.I)
    return {"magaza": shop, "kademeler": tiers, "bitis": end, "sadece_taksit": taksit_only}


def scan_bank_campaigns(cfg, state, force=False):
    """Banka kampanya sayfalarını tarar; mağaza kampanyalarını bulur, yenileri bildirir.
    Bulunan tutarlar state['_oto_kampanyalar'] içine yazılır ve efektif fiyat hesabına girer."""
    if not cfg.get("banka_tarama", True):
        return
    now = datetime.now()
    last = state.get("_banka_tarama_son")
    every = float(cfg.get("banka_tarama_saat", 3)) * 3600
    if not force and last:
        try:
            if (now - datetime.fromisoformat(last)).total_seconds() < every:
                return
        except ValueError:
            pass
    state["_banka_tarama_son"] = now.isoformat(timespec="seconds")
    seen = state.setdefault("_banka_gorulen", {})
    auto, new, ok_banks = [], [], set()
    for bank, pages in BANK_PAGES.items():
        found = {}
        for page in pages:
            try:
                h = fetch(page, ["chrome", "safari17_0"])
            except Exception as e:
                log(f"Banka {bank} HATA: {str(e)[:70]}")
                continue
            ok_banks.add(bank)
            base = re.match(r"https?://[^/]+", page).group(0)
            for href, inner in re.findall(r'<a[^>]+href="([^"#]*kampanya[^"#]*)"[^>]*>(.*?)</a>', h, re.S | re.I):
                if href.rstrip("/").count("/") < 2 or href.rstrip("/").endswith("kampanyalar"):
                    continue
                t = _clean_text(inner).strip()
                alt = _clean_text(" ".join(re.findall(r'(?:alt|title)="([^"]*)"', inner)))
                title = re.sub(r"^(Son \d+ Gün|Son Gün|Yeni)\s*", "", (t or alt).strip(), flags=re.I)
                if len(title) < 15 or not BANK_TOPIC.search(f"{title} {href}") or BANK_SKIP.search(title):
                    continue
                url = href if href.startswith("http") else base + ("" if href.startswith("/") else "/") + href
                found.setdefault(url, f"{t} {title}")
        for url, title in found.items():
            info = seen.get(url)
            if not info:
                try:
                    text = _clean_text(fetch(url, ["chrome", "safari17_0"]))
                except Exception:
                    text = ""
                info = parse_bank_campaign(title, text)
                bt = re.sub(r"^(Son \d+ Gün|Son Gün)\s*", "", title).strip()
                half = len(bt) // 2
                if bt[:half].strip() and bt[half:].strip().startswith(bt[:half].strip()[:40]):
                    bt = bt[half:].strip()
                info.update({"baslik": bt[:140],
                             "ilk": now.strftime("%Y-%m-%d %H:%M")})
                seen[url] = info
                active = (info.get("bitis") or "9999") >= now.strftime("%Y-%m-%d")
                if active and not info["sadece_taksit"] and info.get("magaza") and info["kademeler"]:
                    new.append((bank, url, info))
                time.sleep(random.uniform(0.5, 1.5))
            info["son_gorulme"] = now.strftime("%Y-%m-%d")
            if info.get("sadece_taksit") or not info.get("magaza"):
                continue
            for mn, amt in info.get("kademeler") or []:
                auto.append({"kart": bank, "magaza": info["magaza"], "tutar": amt, "min_tutar": mn,
                             "bitis": info.get("bitis") or "9999-12-31", "aciklama": info["baslik"],
                             "link": url, "oto": True})
    # okunamayan bankanın eski kayıtlarını koru, okunanlarınkini yenile
    keep = [c for c in state.get("_oto_kampanyalar", []) if c["kart"] not in ok_banks]
    state["_oto_kampanyalar"] = keep + auto
    log(f"Banka kampanyaları: {len(auto)} tutarlı mağaza kampanyası, {len(new)} yeni "
        f"({', '.join(sorted(ok_banks)) or 'hiçbir banka okunamadı'})")
    first = not state.get("_banka_ilk_tarama_bitti")
    state["_banka_ilk_tarama_bitti"] = True
    if new and not first:
        lines = []
        for bank, url, info in new[:6]:
            amt = ""
            if info["kademeler"]:
                mn, a = max(info["kademeler"], key=lambda x: x[1])
                amt = f" → {tl(mn)} üzerine {tl(a)}"
            end = f" (son gün {'.'.join(reversed(info['bitis'].split('-')[1:]))})" if info.get("bitis") else ""
            lines.append(f"• {bank}: {info['baslik'][:90]}{amt}{end}")
        notify(cfg, f"💳 {len(new)} yeni kart kampanyası", "\n".join(lines), new[0][1], oncelik=3)
    elif first and auto:
        log("Banka kampanyaları ilk tarama: " + "; ".join(
            f"{c['kart']} {c['magaza']} {tl(c['min_tutar'])}+ → {tl(c['tutar'])}" for c in auto[:8]))


# ---------------------------------------------------------------- Apple zam / kur alarmı
APPLE_BUY = "https://www.apple.com/tr/shop/buy-iphone"
FX_URL = "https://api.frankfurter.app/latest?from=USD&to=TRY"


def apple_prices(html):
    """Apple Türkiye 'iPhone satın alın' sayfasındaki iPhone başlangıç fiyatları (büyükten küçüğe)."""
    ps = {float(x) for x in re.findall(r'"fullPrice":\{"priceString":"[^"]*","raw":\{"price":"([\d.]+)"', html)}
    return sorted((x for x in ps if x >= 30000), reverse=True)


def check_apple_fx(cfg, state, prods, force=False):
    """Apple Türkiye iPhone fiyatları değişirse (zam) ve dolar kuru hızlı yükselirse uyarır.
    Sadece apple_zam_alarmi: true olan bir ürün varsa çalışır."""
    watch = [p for p in prods if p.get("apple_zam_alarmi")]
    if not cfg.get("zam_alarmi", True) or not watch:
        return
    now = datetime.now()
    z = state.setdefault("_zam", {})
    every = float(cfg.get("zam_kontrol_saat", 2)) * 3600
    if not force and z.get("son"):
        try:
            if (now - datetime.fromisoformat(z["son"])).total_seconds() < every:
                return
        except ValueError:
            pass
    z["son"] = now.isoformat(timespec="seconds")
    per = state.get("_urun") or {}
    best_txt = "".join(f"\nŞu an en ucuz uygun {p['ad']}: {tl(per[p['id']]['son'])}"
                       for p in watch if (per.get(p["id"]) or {}).get("son"))
    try:
        prices = apple_prices(fetch(APPLE_BUY, ["chrome", "safari17_0"]))
    except Exception as e:
        prices = []
        log(f"Apple TR HATA: {str(e)[:70]}")
    old = z.get("apple") or []
    if prices:
        if old and len(old) == len(prices) and old != prices:
            pairs = [(a, b) for a, b in zip(old, prices) if abs(a - b) >= 1]
            ups = [x for x in pairs if x[1] > x[0]]
            lines = [f"{tl(a)} → {tl(b)} ({(b - a) / a * 100:+.1f}%)" for a, b in pairs[:5]]
            if ups:
                notify(cfg, "📈 Apple Türkiye iPhone fiyatlarına ZAM yaptı!",
                       "Mağazalar genelde birkaç gün içinde fiyatı yükseltir — eski fiyattan almak için acele et.\n"
                       + "\n".join(lines) + best_txt, APPLE_BUY, oncelik=5)
            else:
                notify(cfg, "📉 Apple Türkiye iPhone fiyatlarını indirdi", "\n".join(lines) + best_txt,
                       APPLE_BUY, oncelik=4)
            z["degisim"] = now.strftime("%Y-%m-%d %H:%M")
        elif old and len(old) != len(prices):
            log("Apple TR: model listesi değişti, fiyatlar yeniden kaydedildi")
        z["apple"] = prices
        log("Apple TR iPhone başlangıç fiyatları: " + ", ".join(tl(x) for x in prices))
    try:
        r = requests.get(FX_URL, impersonate="chrome", timeout=20)
        rate = float(r.json()["rates"]["TRY"])
    except Exception as e:
        rate = None
        log(f"Kur HATA: {str(e)[:70]}")
    if rate:
        hist = [h for h in z.get("kur", []) if (now - datetime.fromisoformat(h[0])).days < 8]
        hist.append([now.isoformat(timespec="minutes"), rate])
        z["kur"] = hist
        base = min(h[1] for h in hist)
        jump = (rate - base) / base * 100
        th = float(cfg.get("kur_alarm_yuzde", 3))
        if jump >= th and z.get("kur_uyari", 0) < rate * 0.995:
            z["kur_uyari"] = rate
            notify(cfg, f"💱 Dolar 1 haftada %{jump:.1f} yükseldi",
                   f"USD/TRY {base:.2f} → {rate:.2f}. Kur hızla yükselince Apple ve mağazalar zam yapabilir; "
                   f"beklemek pahalıya gelebilir.{best_txt}", oncelik=4)
        log(f"USD/TRY {rate:.2f} (7 gün en düşük {base:.2f}, {jump:+.1f}%)")


def next_wait(cfg, state):
    """Normalde kontrol_araligi_dk; düşüşten sonra ve gece yarısı kampanya saatlerinde daha sık."""
    base = max(2, cfg.get("kontrol_araligi_dk", 5)) * 60
    if not cfg.get("hizli_mod", True):
        return base, ""
    fast = max(1, cfg.get("hizli_aralik_dk", 2)) * 60
    now = datetime.now()
    mins = now.hour * 60 + now.minute
    if mins >= 23 * 60 + 50 or mins <= 40:
        return fast, "gece yarısı kampanya saati"
    for g in cfg.get("kampanya_gunleri") or []:
        if g.get("tarih") == f"{now:%Y-%m-%d}":
            return fast, g.get("ad") or "kampanya günü"
    last = state.get("_hizli_son")
    if last:
        try:
            if (now - datetime.fromisoformat(last)).total_seconds() < 30 * 60:
                return fast, "fiyat yeni düştü"
        except ValueError:
            pass
    return base, ""


def keep_awake(on=True):
    """Takip çalışırken Windows'un uykuya geçmesini engeller (ekran kapanabilir)."""
    if not WINDOWS:
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if on else 0))
    except Exception:
        pass


# ---------------------------------------------------------------- kolay ekleme: link önizleme ve ürün arama
def _page_title(soup):
    h1 = soup.find("h1")
    name = h1.get_text(" ", strip=True) if h1 else ""
    if not name:
        og = soup.find("meta", property="og:title")
        name = (og.get("content") if og else "") or (soup.title.get_text(strip=True) if soup.title else "")
    name = re.split(r"\s+[|–]\s+|:\s|\s+-\s+Fiyat", name)[0].strip()
    return name[:90]


def _page_image(soup):
    og = soup.find("meta", property="og:image")
    return og.get("content") if og else None


def preview_link(url):
    """Linkteki ürünün adını ve şu anki en düşük fiyatını bulur. Döner: {ad, fiyat, link, kaynak, site, resim}.
    Fiyat bulunamazsa ValueError."""
    url = url.strip()
    if not re.match(r"https?://", url):
        raise ValueError("Bu bir link değil.")
    src, host = source_of(url), host_of(url)
    try:
        html = fetch(url, ["chrome", "safari17_0"])
    except BotEngeli:
        raise ValueError(f"{host} şu an otomatik erişime izin vermiyor; birkaç dakika sonra dene ya da başka sitenin linkini yapıştır.")
    except Exception:
        raise ValueError(f"{host} sayfası açılamadı. Linki kontrol et.")
    soup = BeautifulSoup(html, "html.parser")
    name, price, count = _page_title(soup), None, 0
    if src == "akakce":
        rows = akakce_rows(soup)
        prices = [r["fiyat"] for r in rows]
        count = len(rows)
    elif src == "epey":
        prices = []
        for el in soup.select(".fiyatlar a.git .urun_fiyat_sort"):
            try:
                prices.append(int(el.get_text(strip=True)) / 100)
            except ValueError:
                pass
        count = len(prices)
    elif src == "cimri":
        prices = []
        for block in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
            try:
                data = json.loads(block)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and data.get("@type") == "Product":
                name = data.get("name") or name
                for o in (data.get("offers") or {}).get("offers", []):
                    try:
                        prices.append(float(o["price"]))
                    except (KeyError, ValueError, TypeError):
                        pass
        count = len(prices)
    elif src == "hepsiburada":
        rows, _, pname = parse_hepsiburada(html)
        prices = [r["fiyat"] for r in rows or [] if r["stok"]]
        name = pname or name
        count = len(prices)
    else:
        r = parse_store_page({}, url, html)
        prices = [r["efektif"]] if r and r.get("efektif") and r.get("stok") else []
        if r and not r.get("stok"):
            raise ValueError(f"Ürün {STORE_NAMES.get(host, host)} sitesinde şu an stokta yok. "
                             "Yine de izlemek için Akakçe linkini kullanmanı öneririm.")
        count = len(prices)
    prices = [x for x in prices if x and x > 0]
    if not prices:
        raise ValueError("Bu sayfada ürün fiyatı bulunamadı. Arama/kategori sayfası değil, ürünün kendi sayfasının linkini yapıştır.")
    price = min(prices)
    site = {"akakce": "Akakçe", "epey": "Epey", "cimri": "Cimri", "hepsiburada": "Hepsiburada"}.get(
        src, STORE_NAMES.get(host, host))
    return {"ad": name or "Ürün", "fiyat": price, "link": url, "kaynak": src, "site": site,
            "teklif_sayisi": count, "resim": _page_image(soup)}


def search_products(q, n=8):
    """Akakçe'de ürün arar (karşılaştırma sayfası olanlar). Döner: [{ad, fiyat, link, resim, teklif_sayisi}]."""
    q = (q or "").strip()
    if len(q) < 2:
        raise ValueError("Aramak için ürün adı yaz.")
    try:
        html = fetch("https://www.akakce.com/arama/?q=" + quote_plus(q), ["chrome", "safari17_0"])
    except Exception:
        raise ValueError("Akakçe şu an yanıt vermiyor (yoğunluk olabilir). Biraz sonra dene ya da ürün linkini yapıştır.")
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for li in soup.select("li[data-pr]"):
        a = li.select_one("a.iC[href]")
        pn, pt = li.select_one(".pn_v8"), li.select_one(".pt_v9, .pt_v8")
        if not (a and pn and pt):
            continue   # tek mağazalı ilanlar: karşılaştırma sayfası yok
        pm = re.search(r"(\d[\d.]*),(\d\d)", pt.get_text("", strip=True))
        if not pm:
            continue
        price = float(pm.group(1).replace(".", "") + "." + pm.group(2))
        m = re.search(r"\+(\d+)\s*F", pt.get_text(" ", strip=True))
        img = li.find("img")
        href = a["href"]
        out.append({"ad": pn.get_text(" ", strip=True), "fiyat": price,
                    "link": href if href.startswith("http") else "https://www.akakce.com" + href,
                    "resim": img.get("src") if img else None,
                    "teklif_sayisi": int(m.group(1)) + 1 if m else 1})
        if len(out) >= n * 2:
            break
    out = out[:n * 2]
    out.sort(key=lambda r: r["teklif_sayisi"] < 2)   # çok mağazalı (karşılaştırmalı) ürünler önce
    out = out[:n]
    if not out:
        raise ValueError("Akakçe'de sonuç bulunamadı. Başka bir adla dene ya da ürün linkini yapıştır.")
    return out


# ---------------------------------------------------------------- ürün yönetimi (komut satırı ve panel ortak)
LEGACY_KEYS = ("hafizalar", "renkler", "hedef_fiyat", "erken_uyari_fiyat",
               "_aciklama", "_hedef_fiyat_aciklama", "_erken_aciklama")
URUNLER_ACIKLAMA = ("Her ürün: id, ad, hedef_fiyat, erken_uyari_fiyat, linkler (Epey/Cimri/Akakçe/Hepsiburada "
                    "veya mağaza ürün sayfası), isteğe bağlı: zorunlu_kelimeler, haric_kelimeler, min_fiyat, "
                    "max_fiyat, renkler, sadece_distributor, aktif. Ekleme: python tracker.py --ekle \"Ad\" "
                    "--hedef 1500 LINK ... veya panel.bat")


def to_new_config(cfg):
    """Eski config'i "urunler" listeli yeni biçime çevirir (diğer ayarlar aynen kalır)."""
    if cfg.get("urunler") is not None:
        return cfg, False
    new = {"_urunler_aciklama": URUNLER_ACIKLAMA, "urunler": legacy_products(cfg)}
    for k, v in cfg.items():
        if k not in LEGACY_KEYS:
            new[k] = v
    return new, True


def _num_or_0(v):
    if v in (None, ""):
        return 0
    return float(str(v).replace(".", "").replace(",", ".")) if isinstance(v, str) else float(v)


def _words(v):
    if isinstance(v, str):
        v = v.split(",")
    return [w.strip() for w in v or [] if w and w.strip()]


def _link_key(u):
    return u.split("#", 1)[0].split("?", 1)[0].rstrip("/").lower().replace("://www.", "://")


def target_suggestions(cfg, points, cur):
    """Fiyat geçmişinden hedef önerileri: [{etiket, fiyat}]. Günlük ortancalar kullanılır,
    tek seferlik hatalı ilanlar öneriyi bozmasın."""
    if cur is None:
        return []
    now = datetime.now()
    days = {}
    for t, v in points:
        days.setdefault(t.date(), []).append(v)
    med = {d: sorted(v)[len(v) // 2] for d, v in days.items()}
    out = []

    def add(label, v):
        v = int(v // 10 * 10)
        if v > 0 and v < cur and all(abs(v - o["fiyat"]) > cur * 0.003 for o in out):
            out.append({"etiket": label, "fiyat": v})

    for n in (30, 90):
        vals = [v for d, v in med.items() if (now.date() - d).days < n]
        if len(vals) >= max(5, n // 6):
            add(f"{n} günün en düşüğü", min(vals))
    evs = [e for e in campaign_days(cfg, now.year - 1) + campaign_days(cfg, now.year) if e[1] < now.date()]
    for st, en, name in reversed(evs):
        vals = [v for d, v in med.items() if st <= d <= en]
        if vals:
            add(f"Son kampanyada ({name})", min(vals))
            break
    add("%5 düşük", cur * 0.95)
    return sorted(out, key=lambda o: -o["fiyat"])


def add_product(cfg_raw, d):
    """d: ad, linkler, hedef_fiyat, erken_uyari_fiyat, min_fiyat, max_fiyat, zorunlu_kelimeler,
    haric_kelimeler, sadece_distributor, kisa_ad, id. Hata varsa ValueError."""
    cfg, _ = to_new_config(cfg_raw)
    ad = (d.get("ad") or "").strip()
    if not ad:
        raise ValueError("Ürün adı boş olamaz.")
    pid = slug(d.get("id") or ad)
    if any(p.get("id") == pid for p in cfg["urunler"]):
        raise ValueError(f"'{pid}' kimlikli ürün zaten var.")
    links = d.get("linkler") or []
    if isinstance(links, str):
        links = links.split()
    links = [u.strip() for u in links if u.strip()]
    if not links:
        raise ValueError("En az bir link gerekli (Epey / Cimri / Akakçe / Hepsiburada / mağaza ürün sayfası).")
    bad = [u for u in links if not re.match(r"https?://", u)]
    if bad:
        raise ValueError(f"Link değil: {bad[0]}")
    keys = {_link_key(u) for u in links}
    for other in cfg["urunler"]:
        if any(_link_key(u) in keys for u in other.get("linkler") or []):
            raise ValueError(f"Bu ürün zaten takipte: \"{other['ad']}\". Hedefi değiştirmek için o kartta Düzenle'ye bas.")
    p = {"id": pid, "ad": ad, "aktif": True,
         "hedef_fiyat": _num_or_0(d.get("hedef_fiyat")), "erken_uyari_fiyat": _num_or_0(d.get("erken_uyari_fiyat")),
         "linkler": links, "sadece_distributor": bool(d.get("sadece_distributor"))}
    if (d.get("kisa_ad") or "").strip():
        p["kisa_ad"] = d["kisa_ad"].strip()
    if str(d.get("resim") or "").startswith("http"):
        p["resim"] = d["resim"]
    if str(d.get("not") or "").strip():
        p["not"] = str(d["not"]).strip()[:300]
    now_price = _num_or_0(d.get("fiyat_simdi"))
    if now_price:   # kolay ekleme: aksesuar/hatalı ilanları elemek için makul fiyat aralığı
        d.setdefault("min_fiyat", round(now_price * 0.5))
        d.setdefault("max_fiyat", round(now_price * 2))
        if not d.get("min_fiyat"):
            d["min_fiyat"] = round(now_price * 0.5)
        if not d.get("max_fiyat"):
            d["max_fiyat"] = round(now_price * 2)
    if not p["hedef_fiyat"]:   # hedef yoksa: her anlamlı düşüşte haber ver
        p["rekor_dusus_bildirimi"] = True
        p["min_dusus_tl"] = 0
        p["min_dusus_yuzde"] = 1
    for k in ("zorunlu_kelimeler", "haric_kelimeler"):
        if _words(d.get(k)):
            p[k] = _words(d.get(k))
    for k in ("min_fiyat", "max_fiyat"):
        if _num_or_0(d.get(k)):
            p[k] = _num_or_0(d.get(k))
    cfg["urunler"].append(p)
    save_json(CONFIG, cfg)
    return p


def update_product(cfg_raw, pid, d):
    """Sadece verilen alanları değiştirir: aktif, hedef_fiyat, erken_uyari_fiyat, ad, kisa_ad, linkler,
    min_fiyat, max_fiyat, zorunlu_kelimeler, haric_kelimeler, sadece_distributor."""
    cfg, _ = to_new_config(cfg_raw)
    for p in cfg["urunler"]:
        if p.get("id") != pid:
            continue
        for k, v in d.items():
            if k in ("hedef_fiyat", "erken_uyari_fiyat", "min_fiyat", "max_fiyat"):
                p[k] = _num_or_0(v)
            elif k in ("zorunlu_kelimeler", "haric_kelimeler", "yasakli_saticilar"):
                p[k] = _words(v)
            elif k == "linkler":
                links = v.split() if isinstance(v, str) else v
                links = [u.strip() for u in links if u.strip()]
                if not links:
                    raise ValueError("En az bir link gerekli.")
                p[k] = links
            elif k in ("aktif", "sadece_distributor", "rekor_dusus_bildirimi"):
                p[k] = bool(v)
            elif k in ("min_dusus_yuzde", "min_dusus_tl"):
                p[k] = _num_or_0(v)
            elif k in ("ad", "kisa_ad"):
                p[k] = str(v).strip()
            elif k == "not":
                p[k] = str(v or "").strip()[:300]
        save_json(CONFIG, cfg)
        return p
    raise ValueError(f"'{pid}' bulunamadı.")


def bought_record(p, price, tarih):
    """Satın alma kaydı. Takibe başlanan fiyat ilk günün ortanca fiyatıdır, en yüksek de günlük
    ortancaların en yükseği: ilk turdaki hatalı/filtresiz tek bir ilan tasarruf hesabını bozmaz."""
    pts = load_history([p], imported=False).get(p["id"]) or []
    days = {}
    for d, v in pts:
        days.setdefault(d.date(), []).append(v)
    med = [sorted(v)[len(v) // 2] for _, v in sorted(days.items())]
    first = med[0] if med else price
    top = max(med + [price])
    return {"fiyat": price, "tarih": tarih, "ilk_fiyat": first, "en_yuksek": top,
            "tasarruf": round(max(0.0, first - price), 2)}


def protection_days_left(cfg, p):
    """Satın aldıktan sonraki fiyat koruma süresinden kalan gün (yoksa / bittiyse 0)."""
    a = p.get("alindi")
    days = int(opt(cfg, p, "fiyat_koruma_gun", 14) or 0)
    if not a or days <= 0:
        return 0
    try:
        end = datetime.strptime(a["tarih"], "%Y-%m-%d").date() + timedelta(days=days)
    except (KeyError, ValueError):
        return 0
    return max(0, (end - datetime.now().date()).days)


def mark_bought(cfg_raw, pid, price):
    """Ürünü 'satın alındı' yapar: takip durur, ödenen fiyat ve tasarruf kaydedilir."""
    cfg, _ = to_new_config(cfg_raw)
    price = _num_or_0(price)
    if price <= 0:
        raise ValueError("Ödediğin fiyatı yaz.")
    for p in cfg["urunler"]:
        if p.get("id") != pid:
            continue
        p["aktif"] = False
        p["alindi"] = bought_record(p, price, datetime.now().strftime("%Y-%m-%d"))
        save_json(CONFIG, cfg)
        return p
    raise ValueError(f"'{pid}' bulunamadı.")


def ignore_seller(cfg_raw, pid, seller):
    """Bu üründe satıcının bütün tekliflerini yok say (yasakli_saticilar listesine ekler)."""
    seller = (seller or "").strip()
    if not seller:
        raise ValueError("Satıcı adı boş.")
    cfg, _ = to_new_config(cfg_raw)
    for p in cfg["urunler"]:
        if p.get("id") == pid:
            lst = p.setdefault("yasakli_saticilar", [])
            if simple(seller) not in (simple(x) for x in lst):
                lst.append(seller)
            save_json(CONFIG, cfg)
            return p
    raise ValueError(f"'{pid}' bulunamadı.")


def set_quiet_hours(cfg_raw, start, end):
    """Telefon sessiz saatlerini ayarlar; ikisi de boşsa kapatır. Biçim SS:DD."""
    cfg, _ = to_new_config(cfg_raw)
    start, end = (start or "").strip(), (end or "").strip()
    for x in (start, end):
        if x and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", x):
            raise ValueError(f"Saat SS:DD biçiminde olmalı (ör. 23:00): {x}")
    if bool(start) != bool(end):
        raise ValueError("Başlangıç ve bitiş saatinin ikisini de yaz (kapatmak için ikisini de boş bırak).")
    cfg.setdefault("bildirim", {})["tel_sessiz_saatler"] = {"baslangic": start, "bitis": end}
    save_json(CONFIG, cfg)


def mute_product(cfg_raw, pid, hours):
    """Ürünün bildirimlerini `hours` saat sustur (0 = sesi aç)."""
    cfg, _ = to_new_config(cfg_raw)
    for p in cfg["urunler"]:
        if p.get("id") == pid:
            h = float(hours or 0)
            if h > 0:
                p["sessiz_kadar"] = (datetime.now() + timedelta(hours=h)).isoformat(timespec="minutes")
            else:
                p.pop("sessiz_kadar", None)
            save_json(CONFIG, cfg)
            return p
    raise ValueError(f"'{pid}' bulunamadı.")


def unmark_bought(cfg_raw, pid):
    cfg, _ = to_new_config(cfg_raw)
    for p in cfg["urunler"]:
        if p.get("id") == pid:
            p.pop("alindi", None)
            p["aktif"] = True
            st = load_json(STATE, {})
            if (st.get("_koruma") or {}).pop(pid, None) is not None:
                save_json(STATE, st)
            save_json(CONFIG, cfg)
            return p
    raise ValueError(f"'{pid}' bulunamadı.")


PAYLASIM_ALANLARI = ("ad", "kisa_ad", "hedef_fiyat", "erken_uyari_fiyat", "min_fiyat", "max_fiyat",
                     "zorunlu_kelimeler", "haric_kelimeler", "renkler", "renk_esleme", "sadece_distributor",
                     "yasakli_saticilar", "linkler", "not")


def export_products(cfg_raw, ids=None):
    """Paylaşılabilir ürün listesi: sadece ürün tanımları (alış kaydı, sessize alma, durum yok)."""
    cfg, _ = to_new_config(cfg_raw)
    out = []
    for p in cfg["urunler"]:
        if p.get("alindi") or (ids and p.get("id") not in ids):
            continue
        out.append({k: p[k] for k in PAYLASIM_ALANLARI if p.get(k) not in (None, "", [], {})})
    return {"fiyat_takibi_listesi": 1, "urunler": out}


def import_products(cfg_raw, data):
    """export_products çıktısını ekler. Zaten takipte olan (aynı link) ürünler atlanır.
    Dönüş: {"eklenen": [ad], "atlanan": [{"ad", "neden"}]}"""
    items = data.get("urunler") if isinstance(data, dict) else data
    if not isinstance(items, list) or not items:
        raise ValueError("Dosyada ürün listesi yok. Panelden 'Listeyi paylaş' ile indirilen .json dosyasını seç.")
    added, skipped = [], []
    for it in items[:100]:
        if not isinstance(it, dict):
            continue
        d = {k: it[k] for k in PAYLASIM_ALANLARI if k in it}
        try:
            cfg_raw = load_json(CONFIG, {})
            p = add_product(cfg_raw, dict(d))
            extra = {k: d[k] for k in ("renkler", "renk_esleme") if isinstance(d.get(k), (list, dict)) and d[k]}
            if extra or "yasakli_saticilar" in d:
                cfg, _ = to_new_config(load_json(CONFIG, {}))
                for q in cfg["urunler"]:
                    if q["id"] == p["id"]:
                        q.update(extra)
                        if d.get("yasakli_saticilar"):
                            q["yasakli_saticilar"] = _words(d["yasakli_saticilar"])
                save_json(CONFIG, cfg)
            added.append(p["ad"])
        except ValueError as e:
            skipped.append({"ad": str(it.get("ad") or "?"), "neden": str(e)})
    return {"eklenen": added, "atlanan": skipped}


def delete_product(cfg_raw, pid):
    """Ürünü takipten çıkarır; ayarları 'silinenler' listesinde (son 10) saklanır, geri yüklenebilir."""
    cfg, _ = to_new_config(cfg_raw)
    gone = [p for p in cfg["urunler"] if p.get("id") == pid]
    if not gone:
        raise ValueError(f"'{pid}' bulunamadı.")
    cfg["urunler"] = [p for p in cfg["urunler"] if p.get("id") != pid]
    trash = [x for x in cfg.get("silinenler") or [] if x.get("id") != pid]
    trash.append(dict(gone[0], silinme=datetime.now().strftime("%Y-%m-%d %H:%M")))
    cfg["silinenler"] = trash[-10:]
    for b in cfg.get("sepetler") or []:
        b["urunler"] = [x for x in b.get("urunler") or [] if x != pid]
    cfg["sepetler"] = [b for b in cfg.get("sepetler") or [] if len(b["urunler"]) >= 2]
    save_json(CONFIG, cfg)
    state = load_json(STATE, {})
    (state.get("_urun") or {}).pop(pid, None)
    for store in ("_magaza_linkleri", "_hb_urunler"):
        st = state.get(store) or {}
        for u in [u for u, m in st.items() if m.get("urun") == pid]:
            st.pop(u)
    save_json(STATE, state)


def restore_product(cfg_raw, pid):
    cfg, _ = to_new_config(cfg_raw)
    trash = cfg.get("silinenler") or []
    p = next((x for x in trash if x.get("id") == pid), None)
    if not p:
        raise ValueError(f"'{pid}' silinenler arasında yok.")
    if any(x.get("id") == pid for x in cfg["urunler"]):
        raise ValueError(f"'{pid}' kimlikli ürün zaten takipte.")
    p = dict(p)
    p.pop("silinme", None)
    cfg["urunler"].append(p)
    cfg["silinenler"] = [x for x in trash if x.get("id") != pid]
    save_json(CONFIG, cfg)
    return p


def cmd_list(cfg):
    state = load_json(STATE, {})
    migrate_state(cfg, state, products(cfg))   # sadece okuma: dosyaya yazılmaz
    per = state.get("_urun") or {}
    for p in products(cfg):
        st = per.get(p["id"]) or {}
        flag = "" if p.get("aktif", True) else "  (KAPALI)"
        print(f"\n{C_BOLD}{p['ad']}{C_RESET}  [{p['id']}]{flag}")
        print(f"  hedef: {tl(float(p.get('hedef_fiyat') or 0)) if p.get('hedef_fiyat') else '-'}"
              f"   erken uyarı: {tl(float(p['erken_uyari_fiyat'])) if p.get('erken_uyari_fiyat') else '-'}")
        if st.get("son"):
            print(f"  son: {tl(st['son'])} · {st.get('satici', '')}   en düşük: {tl(st['en_dusuk'])} ({st.get('en_dusuk_zaman', '')})")
        srcs = {}
        for u in p.get("linkler") or []:
            srcs[source_of(u)] = srcs.get(source_of(u), 0) + 1
        print("  linkler: " + (", ".join(f"{k} {v}" for k, v in srcs.items()) or "YOK"))


# ---------------------------------------------------------------- sürekli takip döngüsü
class TekKopya:
    """Aynı klasörde iki takip aynı anda çalışmasın diye kilit dosyası (süreç kapanınca kilit kendiliğinden kalkar)."""

    def __init__(self):
        self.f = None

    def al(self):
        path = DATA / "tracker.lock"
        self.f = open(path, "a+")
        try:
            if WINDOWS:
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.f.close()
            self.f = None
            return False
        return True

    def birak(self):
        if not self.f:
            return
        try:
            if WINDOWS:
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            self.f.close()
        except OSError:
            pass
        self.f = None


LOG_SINIR = 5_000_000


def rotate_log():
    """tracker.log 5 MB'ı geçince tracker.log.1 olur; böylece en fazla iki dosya durur."""
    try:
        if LOG.stat().st_size > LOG_SINIR:
            os.replace(LOG, LOG.with_name(LOG.name + ".1"))
    except OSError:
        pass


def run_loop(stop=None, wake=None, status=None):
    """Sürekli takip. stop: durdurma olayı, wake: beklemeyi kesip hemen kontrol ettirme olayı,
    status: panel için durum sözlüğü (güncellenir)."""
    import threading
    global KONSOL_SADE
    stop = stop or threading.Event()
    wake = wake or threading.Event()
    status = status if status is not None else {}
    lock = TekKopya()
    if not lock.al():
        raise RuntimeError("Takip zaten başka bir pencerede/panelde çalışıyor (tracker.lock).")
    keep_awake(True)
    cfg = load_json(CONFIG, {})
    names = ", ".join(p["ad"] for p in products(cfg) if p.get("aktif", True))
    log(f"Sürekli takip başladı: {names} — bilgisayar uykuya geçmeyecek")
    status.update(calisiyor=True, hata_sayisi=0, son_hata="")
    fails = 0
    last_check = (check_times() or [None])[-1]
    before = load_json(STATE, {}).get("_urun") or {}
    try:
        while not stop.is_set():
            cfg = load_json(CONFIG, cfg)  # çalışırken config değişikliklerini al
            KONSOL_SADE = bool(cfg.get("konsol_sade", True))
            status.update(kontrol_ediliyor=True, sonraki=None, kontrol_baslangic=time.time())
            rotate_log()
            try:
                check_once(cfg)
                if not stop.is_set():
                    arm_silence_alarm(load_json(CONFIG, cfg))   # ayar tur sırasında değişmiş olabilir
                if last_check:
                    resumed_notice(cfg, last_check, before)
                    last_check = None
                if fails >= 3:
                    notify(cfg, "✅ Takip düzeldi", "Kontroller yeniden başarılı.", oncelik=3)
                fails = 0
                status["son_hata"] = ""
            except Exception as e:
                fails += 1
                status["son_hata"] = str(e)[:200]
                log(f"HATA ({fails}. üst üste):\n" + traceback.format_exc())
                if fails == 3:
                    notify(cfg, "⚠️ Fiyat takibi çalışmıyor",
                           f"3 kontroldür hata alınıyor: {str(e)[:120]}", oncelik=5)
            status.update(kontrol_ediliyor=False, son_kontrol=time.time(), hata_sayisi=fails)
            if stop.is_set():
                break
            wait, why = next_wait(cfg, load_json(STATE, {}))
            wait += random.uniform(-15, 15) if why else random.uniform(-30, 30)
            status.update(sonraki=time.time() + wait, hizli=why)
            ozet = load_json(STATE, {}).get("_konsol_ozet", "")
            nxt = f"{C_DIM}· sonraki ~{wait / 60:.0f} dk{C_RESET}" + (f" {C_YELLOW}⚡ {why}{C_RESET}" if why else "")
            log(f"Sonraki kontrol ~{wait / 60:.0f} dk sonra" + (f" (hızlı mod: {why})" if why else ""),
                colored=f"Sonraki kontrol ~{wait / 60:.0f} dk sonra"
                        + (f" {C_YELLOW}(hızlı mod: {why}){C_RESET}" if why else ""),
                console=(f"{ozet}  {nxt}" if ozet else nxt) if KONSOL_SADE else None)
            wake.wait(wait)
            wake.clear()
    finally:
        keep_awake(False)
        lock.birak()
        status.update(calisiyor=False, kontrol_ediliyor=False, sonraki=None)
        log("Takip durduruldu.")
        if stop.is_set():   # bilerek durduruldu: hemen değil, bir gün sonra hatırlat
            _NOBET["son"] = 0.0
            cfg = load_json(CONFIG, cfg)
            threading.Thread(target=arm_silence_alarm, args=(cfg,), name="nobet", daemon=False,   # panel kapanırken beklenir
                             kwargs={"hours": 24 if silence_hours(cfg) else 0, "stopped": True, "timeout": 8}).start()


def main():
    global KONSOL_SADE
    ap = argparse.ArgumentParser(description="Çok ürünlü fiyat takipçisi", allow_abbrev=False)
    ap.add_argument("--once", action="store_true", help="tek kontrol yap ve çık")
    ap.add_argument("--test", action="store_true", help="test bildirimi gönder")
    ap.add_argument("--liste", action="store_true", help="ürünleri ve son fiyatları göster")
    ap.add_argument("--ekle", metavar="AD", help="yeni ürün ekle (linkleri sona yaz)")
    ap.add_argument("--id", help="--ekle için ürün kimliği (varsayılan: addan üretilir)")
    ap.add_argument("--kisa", help="--ekle için konsolda görünecek kısa ad")
    ap.add_argument("--hedef", type=float, help="hedef fiyat (altına inince acil bildirim)")
    ap.add_argument("--erken", type=float, help="erken uyarı fiyatı")
    ap.add_argument("--min", type=float, help="bu fiyatın altındaki ilanları yok say (aksesuar/hatalı ilan)")
    ap.add_argument("--max", type=float, help="bu fiyatın üstündeki ilanları yok say")
    ap.add_argument("--kelime", action="append", help="ilan başlığında mutlaka geçmesi gereken kelime (tekrarlanabilir)")
    ap.add_argument("--haric", action="append", help="ilan başlığında geçerse elenecek kelime (tekrarlanabilir)")
    ap.add_argument("--distributor", action="store_true", help="sadece distribütör/Türkiye garantili ilanlar")
    ap.add_argument("--kapat", metavar="ID", help="ürünün takibini durdur")
    ap.add_argument("--ac", metavar="ID", help="ürünün takibini yeniden aç")
    ap.add_argument("--donustur", action="store_true", help="eski config'i yeni biçime çevir")
    ap.add_argument("--klasor", help="config/state/log klasörü")
    ap.add_argument("urls", nargs="*", help="--ekle için ürün linkleri")
    args = ap.parse_args()
    if args.klasor:
        set_data_dir(args.klasor)
    if not CONFIG.exists():
        example = ROOT / "config.example.json"
        sys.exit(f"{CONFIG} yok. Önce örneği kopyala:  copy config.example.json config.json"
                 if example.exists() else f"{CONFIG} yok.")
    cfg = load_json(CONFIG, None)
    if cfg is None:
        sys.exit(f"{CONFIG} okunamadı (JSON hatası olabilir).")
    try:
        if args.liste:
            return cmd_list(cfg)
        if args.ekle:
            p = add_product(cfg, {"ad": args.ekle, "id": args.id, "kisa_ad": args.kisa, "linkler": args.urls,
                                  "hedef_fiyat": args.hedef, "erken_uyari_fiyat": args.erken,
                                  "min_fiyat": args.min, "max_fiyat": args.max,
                                  "zorunlu_kelimeler": args.kelime, "haric_kelimeler": args.haric,
                                  "sadece_distributor": args.distributor})
            print(f"Eklendi: {p['ad']} [{p['id']}] — {len(p['linkler'])} link. Takip bir sonraki turda başlar.")
            return
        if args.kapat or args.ac:
            p = update_product(cfg, args.kapat or args.ac, {"aktif": bool(args.ac)})
            print(f"{p['ad']}: takip {'açıldı' if p['aktif'] else 'durduruldu'}.")
            return
    except ValueError as e:
        sys.exit(str(e))
    if args.donustur:
        new, changed = to_new_config(cfg)
        if changed:
            save_json(CONFIG.with_suffix(".json.eski"), cfg)
            save_json(CONFIG, new)
            print(f"Dönüştürüldü: {len(new['urunler'])} ürün. Eski dosya: {CONFIG.name}.eski")
        else:
            print("Config zaten yeni biçimde.")
        return
    if args.test:
        notify(cfg, "🔔 Test bildirimi", "Fiyat takipçisi çalışıyor.\nBildirimler geliyor.")
        return
    KONSOL_SADE = bool(cfg.get("konsol_sade", True))
    if args.once:
        check_once(cfg)
        return
    try:
        run_loop()
    except KeyboardInterrupt:
        pass
    except RuntimeError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
