# Fiyat Takibi

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Lisans: MIT](https://img.shields.io/badge/lisans-MIT-green)](LICENSE)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)
![Bildirim](https://img.shields.io/badge/bildirim-ntfy-317f6f)

![Panel ekran görüntüsü](docs/panel.png)

**Öne çıkanlar**
- 🎯 Hedef fiyata inince telefona (ntfy) ve bilgisayara anında bildirim
- 💳 Kart kampanyaları, kupon ve kargo dahil **ödeyeceğin** fiyatı hesaplar
- 🛡️ Düşük puanlı satıcıları ve şüpheli ilanları ayıklar
- 📈 Fiyat geçmişi grafiği, kampanya takvimi ve "beklemeye değer mi" tavsiyesi
- 💸 Satın aldıktan sonra 14 gün fiyat koruması takibi
- 📱 Telefondan PIN ile erişilen panel, tek tıkla ürün ekleme

Türkiye'deki mağaza ve fiyat karşılaştırma sitelerinde istediğin ürünlerin fiyatını izler.
Hedef fiyatın altına inince telefona ve bilgisayara bildirim gönderir.
Aynı anda birden fazla ürünü, her birini ayrı hedef fiyatla izler; örneğin telefon, kılıf ve ekran camı.

**Okuduğu kaynaklar:**
- Epey, Cimri, Akakçe
- Hepsiburada
- Mağazaların kendi ürün sayfaları: MediaMarkt, Vatan, Teknosa, Troy, A101, Amazon, Trendyol ve JSON-LD fiyat veren diğer siteler.

Alarm, sepette indirimi, kuponu ve kart kampanyalarını hesaba katan **ödeyeceğin fiyata** bakar.

## Kurulum

1. [Python 3.10+](https://www.python.org/downloads/) kur. Windows'ta kurarken "Add Python to PATH" seçeneğini işaretle.
2. Windows'ta `kurulum.bat` dosyasına çift tıkla. Paketler kurulur ve `config.json` oluşur.
   macOS/Linux'ta:
   ```sh
   pip install -r requirements.txt
   cp config.example.json config.json
   ```
3. `config.json` içinde `bildirim.ntfy_konu` alanını doldur (aşağıya bak) ve ürünlerini ekle.
4. Bildirimin geldiğini dene: `python tracker.py --test`
5. Takibi başlat:
   - **Panel (önerilen):** `panel.bat` dosyasına çift tıkla. Tarayıcıda http://127.0.0.1:8765 açılır ve takip başlar. macOS/Linux'ta: `python3 panel.py`
   - **Konsol:** Windows'ta `baslat.bat`, macOS/Linux'ta `sh baslat.sh`.

Panel ve konsol aynı anda çalışmaz; ikinciyi açarsan "zaten çalışıyor" uyarısı verir.

## Panel

<img src="docs/panel-mobil.png" alt="Panelin telefondaki görünümü" width="260" align="right">

Üç bölüm var:
- **Ürünler:** Hedefine en yakın ürün büyük kutuda durur, hedefe inince kutu sarıya döner. Yanında takibin durumu ve son fiyat değişimleri, altında öbür ürünler ve sepetler.
- **Hareketler:** Gönderilen bildirimler, fiyat değişimleri, kaynakların durumu ve kayıtlar.
- **Ayarlar:** Gece sessizliği, telefondan erişim, liste ve yedek, son silinenler, otomatik başlatma.

Bir ürünün adına dokununca ayrıntısı açılır: grafik, teklifler, fiyat yorumu, düzenleme, sessize alma, "Satın aldım" ve silme oradadır. Panel telefonda da rahat kullanılır, açık/koyu renkte sistem ayarına uyar.

Önceki panel duruyor: `http://127.0.0.1:8765/eski` (Ayarlar'ın altındaki "Eski panel" bağlantısı). Aşağıdaki açıklamalarda "kart" ve "sayfanın altı" eski paneldeki yerleri anlatır; aynı özellikler yeni panelde ürün ayrıntısında, Hareketler'de ya da Ayarlar'dadır.

**Mağazada doğrulandı:** En ucuz teklif bir fiyat sitesinden geldiyse program onu mağazanın kendi sayfasından da kontrol eder. Fiyat tutuyorsa teklifin altında "mağazada doğrulandı" yazar. Sayfada daha pahalıysa gerçek fiyat yazılır, tükenmişse teklif sayılmaz. Doğrulanamayan fiyat için de alarm gelir, ama bildirimde bu belirtilir. Kapatmak için `fiyat_dogrulama: false`; sonuç `dogrulama_dk` (15) dakika hatırlanır.

**Tekrarlar:** Aynı ilan Epey, Cimri ve Akakçe'den ayrı ayrı gelirse tek satırda birleşir ("3 yerde aynı fiyat").

**Yanlış fiyat:** Teklifin yanındaki çarpıya, sonra "Sadece bu fiyat yanlış"a bas. Satıcının o fiyatı geçmişte, grafikte, yorumda ve alarmda sayılmaz; 7 gün sonra aynı fiyat yeniden görülürse yine sayılır. Eski kayıtlar için "Kim ne kadara kadar indi?" bölümündeki "Yanlış" düğmesini kullan. Geçmiş dosyası değişmez, istediğinde geri alabilirsin.

**Kim ne kadara kadar indi?** En ucuz teklifi vermiş satıcıları, en düşük fiyatlarını ve o fiyatın son görüldüğü zamanı listeler.

**Güncelleme:** Program dosyaları değişince (ör. `git pull`) panelin üstünde "Program güncellendi" çıkar. "Yeniden başlat" paneli ve takibi yeni sürümle açar.

**Fiyat yorumu:** Her kartta fiyatın iyi olup olmadığı yazar, ör. "Son 12 günün en düşük fiyatı" ya da "ortalamanın %5 üstünde — acele etme". Yorum, son 30 günün günlük ortanca fiyatlarına göre yapılır; tek seferlik hatalı ilanlar yorumu bozmaz.

**Sahte indirim uyarısı:** Fiyat en az 2 gün %4'ten fazla yükseltilip sonra eski seviyesine indirildiyse kırmızı uyarı çıkar. Bu uyarı bildirime de eklenir.

**Grafik:** Küçük grafiğe tıklayınca büyük grafik açılır. 24 saat / 7 gün / 30 gün / tümü seçilebilir; üzerine gelince o anın fiyatını gösterir.

**Satın aldım:** Ödediğin fiyatı yazarsın. Ürünün normal alarmları durur ve tasarrufun, takibe başladığın günün ortanca fiyatına göre hesaplanır. Toplam tasarruf üst çubukta görünür. "Geri al" ile takibe devam edebilirsin.

**Tüm teklifler:** Kartta en ucuz 3 teklif görünür; "Diğer teklifler" açılınca en ucuz 15 teklifin kalanı listelenir.

**Renge göre en ucuz:** Ürünün birden fazla rengi varsa kartta her rengin en ucuz fiyatı ayrı bir satırda gösterilir (en ucuzu yeşil). Tüm teklifler üzerinden hesaplanır, yani renk ilk 15 teklifte olmasa da görünür.

**Bildirim eşikleri ürün bazında:** "Düzenle" penceresinden o ürüne özel en az düşüş yüzdesini / TL'yi ve "rekor düşüşte bildir" seçeneğini değiştirebilirsin. Boş bırakılanlar genel ayarı kullanır.

**Kaynak durumu:** Sayfanın altındaki "Kaynak durumu" bölümü her kaynağın (Akakçe, Cimri, Epey, mağazalar) son kontrolde kaç teklif okuduğunu, en son ne zaman başarılı olduğunu ve şu an bekletilen siteleri (hız sınırı/engel) gösterir. Bir kaynak arka arkaya boş dönerse sarı/kırmızı olur.

**Son silinenler:** Silinen ürün hemen kaybolmaz; son 10 silinen "Son silinenler" bölümünde durur ve "Geri yükle" ile ayarlarıyla birlikte geri gelir.

**Özet şeridi:** Kartların üstünde kaç ürünün takipte olduğu, kaçının hedefin altında ya da hedefe %5'ten yakın olduğu, kaçının en düşük fiyatında durduğu ve hedeflere toplam ne kadar kaldığı görünür.

**Ürün notu:** "Düzenle" penceresindeki Not alanına kendine hatırlatma yazabilirsin (ör. "2 adetli paket olsun"). Not kartta görünür.

**Fiyat geçmişini indir:** Karttaki küçük grafiğe tıklayınca açılan pencerede **⬇️ CSV** düğmesi o ürünün tüm fiyat geçmişini indirir. Dosya Excel'de Türkçe ayarlarla doğrudan açılır.

**Listeyi paylaş / içe aktar:** Sayfanın altındaki **📤 Listeyi paylaş** takip ettiğin ürünleri, linklerini ve hedeflerini bir `.json` dosyası olarak indirir. Alış kayıtların, bildirim ayarların ve fiyat geçmişin bu dosyaya girmez. Arkadaşın kendi panelinde **📥 Liste içe aktar** ile bu dosyayı seçince ürünler onun takibine eklenir; zaten takip ettiği ürünler atlanır.

**Hedef önerisi:** **Düzenle** penceresinde hedef fiyatın altında tek tıkla seçilebilen öneriler çıkar: son 30 / 90 günün en düşüğü, son kampanyadaki en düşük ve %5 düşük. Öneriler günlük ortanca fiyatlardan hesaplanır.

**Yedek:** Sayfanın altındaki **⬇️ Yedek indir** ile `config.json`, `state.json`, fiyat geçmişi ve bildirim geçmişi tek bir zip olarak iner. Telefondan erişim PIN'i yedeğe girmez. Geri yüklemek için zip'teki dosyaları program klasörüne kopyala. Yedek sadece bu bilgisayardan indirilebilir.

Aynı linki ikinci kez eklemeye çalışırsan panel hangi ürünün zaten takipte olduğunu söyler.

**Son olaylar:** Sayfanın altındaki "Son olaylar" bölümünde gönderilen son 40 bildirim ve ürünlerin fiyat değişimleri (saatlik, %0,5 ve üstü) listelenir. Telefonda kaçırdığın bildirimi buradan görürsün. Bildirimler `bildirimler.jsonl` dosyasında tutulur (git'e gitmez).

**Sessize alma:** Kartta "🔔 Bildirim açık" menüsünden ürünü 1 gün ya da 1 hafta sessize alabilirsin. Bu sürede o ürünün bildirimleri gönderilmez, sadece "Son olaylar"a 🔕 ile yazılır. Süre dolunca kendiliğinden açılır.

**Arama ve resim:** Ürün listesinin üstündeki kutuya yazınca ürünler ada göre süzülür. Kartlarda ürün resmi görünür (Akakçe / Cimri sayfasından ya da kolay eklemede seçtiğin üründen alınır).

**Sıralama:** Ürün listesinin üstündeki menüden eklenme sırası, hedefe en yakın, son 24 saatte en çok düşen ya da ada göre sıralayabilirsin. Seçim tarayıcıda hatırlanır.

**Fiyat koruması:** Aldığın ürün 14 gün daha izlenir (`fiyat_koruma_gun`). En ucuz fiyat ödediğinin en az 250 TL altına inerse (`fiyat_koruma_min_tl`) 💸 bildirimi gelir; iade süresi içindeysen iade edip yeniden alabilir ya da satıcıdan fiyat farkı isteyebilirsin. Fiyat daha da düşerse yeniden haber verir. Kalan süre ürün kartında görünür.

**Stoğa girdi bildirimi:** Tükenmiş bir ürün yeniden satışa çıkınca 🟢 bildirimi gelir. Bir mağaza ürünü en ucuz fiyata yakın bir fiyatla stoğa aldığında da aynı bildirim gelir.

**Otomatik başlatma:** Sayfanın altındaki kutucuğu işaretlersen bilgisayar açılınca panel ve takip arka planda kendiliğinden başlar. Bunun için Windows Başlangıç klasörüne `FiyatTakibi.vbs` eklenir; kutucuğu kaldırınca silinir.

**Satıcı puanı:** Trendyol ve Hepsiburada'daki satıcıların puanı okunur ve teklifin yanında ★ ile görünür. Puanı `min_satici_puani` (varsayılan 8,0 / 10) altındaki satıcılar alarmı tetiklemez ve en ucuz fiyata sayılmaz. Bu satıcılar daha ucuzsa kartta "daha ucuz ama riskli teklif" olarak, puanıyla birlikte listelenir. Trendyol'da aynı ürünü satan diğer satıcılar da teklif olarak eklenir. Kapatmak için ürüne ya da genel ayara `"satici_puani_kontrolu": false` yaz. `guvenilir_saticilar` listesindekiler puandan bağımsız kabul edilir.

**Mağaza sayfası doğrulaması:** Mağazaların kendi sayfası okunurken yalnızca o sayfadaki ürünün fiyatı alınır; diğer renk ve hafızaların fiyatı karışmaz. MediaMarkt, Teknosa gibi sitelerde ürünü başka bir satıcı satıyorsa satıcının adı yazar (ör. "Teknosa/SATICI"). Düğmesinde "Stok Tükendi" yazan ürün sayılmaz ve aynı mağazanın fiyat sitelerindeki eski ilanı da atlanır.

**Kargo dahil fiyat:** Kargo ücreti biliniyorsa (Akakçe, Trendyol, Hepsiburada) fiyata eklenir ve teklifte "+49,90 TL kargo dahil" yazar. Kargosu bedava olan teklifler "kargo bedava" etiketi alır. Kapatmak için `"kargo_dahil": false`.

**Beklesem mi?** Her kartta 📅 ile bir öneri çıkar. Öneri, Türkiye'deki büyük indirim günlerine ve ürünün geçmiş kampanyalardaki fiyatına bakar. Örnek: "Sıradaki kampanya 10 gün sonra (12.12). Kampanya günlerinde fiyatlar genelde düşer; acil değilse bekle. Bu ürün geçen kampanyada (Efsane Cuma) %6 düşmüştü."
- Hazır takvim: Sevgililer Günü, Anneler Günü, Babalar Günü, okula dönüş, 9.9, 10.10, 11.11, Efsane Cuma / Black Friday, 12.12, yılbaşı.
- `kampanya_gunleri` listesine yazdığın günler de takvime eklenir.
- Öneri 21 gün içindeki kampanyalara bakar (`bekle_ufku_gun`). Fiyat hedefin altındaysa öneri çıkmaz.
- "Bekle" önerisi erken uyarı bildirimine de eklenir.

**Sepet hedefi:** **+ Sepet oluştur** ile birlikte alacağın ürünleri seçip toplam için bir hedef koyarsın (ör. telefon + kılıf + cam). Toplam hedefin altına inince tek bir 🛒 bildirimi gelir; toplam %1'den fazla daha düşerse yeniden gelir. Ürünlerin hepsi aynı mağazada varsa kart, hepsini oradan almanın toplamını ve tek kargo tasarrufunu da gösterir. Satın aldığın ürünler toplama katılmaz.

**Geçmiş fiyatlar baştan dolu gelir:** Ürünün Cimri linki varsa, takibe başlamadan önceki ~90 günün günlük en düşük fiyatları Cimri'den bir kez alınır. Böylece grafik, fiyat yorumu ve "Beklesem mi?" önerisi ilk günden çalışır. Kartta "+59 gün Cimri geçmişi" gibi yazar.
- Cimri'nin bugünkü en düşüğü bizim filtrelenmiş fiyatımızdan %3'ten fazla farklıysa geçmiş eklenmez; bu durumda Cimri garantisiz ilanları da sayıyordur. Ertesi gün yeniden denenir.
- "Satın aldım" tasarrufu Cimri'den gelen fiyatlarla değil, takibe başladığın fiyatla hesaplanır.
- Kapatmak için `"gecmis_ice_aktar": false`.

**Satıcıyı yok say:** Tekliflerin yanındaki ✕ ile bir satıcının o üründeki teklifleri bir sonraki kontrolden itibaren sayılmaz. Yanlış ürün listeleyen ya da güvenmediğin satıcılar için. Listeyi **Düzenle → Gelişmiş ayarlar → Yok sayılan satıcılar** alanından düzenleyebilirsin.

### Telefondan erişim

Panelin altındaki **📱 Telefondan erişim** kutucuğunu işaretle:
1. Panelde bir adres (ör. `http://192.168.1.20:8765/`) ve 6 haneli PIN çıkar.
2. Bilgisayarla aynı Wi-Fi'deki telefonda bu adresi aç ve PIN'i gir. Giriş 90 gün hatırlanır.
3. Tarayıcı menüsünden **Ana ekrana ekle**'ye bas; panel uygulama gibi açılır.

Windows ilk seferde "erişime izin ver" diye sorarsa **Özel ağlar**'ı işaretleyip izin ver. Panel sadece ev ağından erişilebilir; internetten (mobil veriyle) açılmaz. 5 yanlış PIN denemesinden sonra 10 dakika beklenir. **PIN'i yenile** bütün telefonların oturumunu kapatır. Otomatik başlatma, kapatma ve telefon erişimi ayarları telefondan değiştirilemez.

Kutucuk kapalıyken panel sadece bu bilgisayardan açılır (127.0.0.1). `panel.bat` konsol penceresi açmaz. Kapatmak için paneldeki **Paneli ve takibi kapat** düğmesini kullan. Tarayıcı sekmesini kapatmak takibi durdurmaz.

## Ürün ekleme

**Panelden (en kolayı):**
1. **+ Ürün ekle**'ye bas.
2. Ürünün adını yaz (ör. "AirPods Pro 3") ya da herhangi bir sitedeki ürün sayfasının linkini yapıştır.
3. Ad yazdıysan çıkan listeden ürünü seç. Panel Akakçe'de arar ve kaç mağazanın karşılaştırıldığını gösterir.
4. Hedef fiyatı yaz ya da "%10 düşük" gibi bir öneriye tıkla. Boş bırakırsan fiyat her düştüğünde haber verilir.
5. **Takibe al**'a bas.

**Mağaza sayfasından tek tıkla:** Panelin altındaki **📌 Fiyatı takip et** düğmesini tarayıcının yer imleri çubuğuna sürükle (çubuk görünmüyorsa Ctrl+Shift+B). Bir mağazada ürün sayfasındayken bu yer imine tıklayınca panel o ürünle açılır; hedef fiyatı seçip **Takibe al**'a basarsın. Eklenti kurmak gerekmez.

Aksesuar ve hatalı ilanları elemek için makul fiyat aralığı otomatik ayarlanır. Yanlış ürünler gelirse kartta **Düzenle → Gelişmiş ayarlar**'dan düzeltebilirsin.

**Komut satırından:** Ürünün Epey, Cimri, Akakçe, Hepsiburada ya da mağaza sayfası linklerini sona yaz.
Kaynak, linkin sitesinden otomatik anlaşılır.

```sh
python tracker.py --ekle "Spigen EZ Fit ekran camı" --kisa Cam --hedef 1100 --erken 1250 --min 500 --kelime agl07928 "https://www.akakce.com/ekran-koruyucu/en-ucuz-...-agl07928-fiyati,1810519188.html"
```

| Seçenek | Anlamı |
|---|---|
| `--hedef` | Bu fiyatın altına inince acil, sesli bildirim |
| `--erken` | Bu fiyatın altına inince tek seferlik "yaklaşıyor" uyarısı |
| `--min` / `--max` | Bu aralığın dışındaki ilanları yok say (aksesuar veya hatalı ilanları eler) |
| `--kelime X` | İlan başlığında X mutlaka geçmeli; model kodu girmek en güvenlisi (tekrarlanabilir) |
| `--haric X` | Başlığında X geçen ilanı ele (ör. `--haric max`) |
| `--distributor` | Sadece distribütör / Türkiye garantili ilanlar |
| `--kisa` | Konsolda görünecek kısa ad |

**Diğer komutlar:**

| Komut | Ne yapar |
|---|---|
| `python tracker.py --liste` | Ürünleri, son ve en düşük fiyatları gösterir |
| `python tracker.py --kapat ID` / `--ac ID` | Bir ürünün takibini durdurur / yeniden açar (ör. aldıktan sonra) |
| `python tracker.py --once` | Tek kontrol yapar ve çıkar |
| `python tracker.py --donustur` | Eski tek-iPhone config'ini yeni `urunler` biçimine çevirir |

`config.json` çalışırken de değiştirilebilir; değişiklik bir sonraki turda uygulanır.

### Ürün ayarları (`config.json` → `urunler`)

```json
{
  "id": "iphone17pro-256gb",
  "ad": "iPhone 17 Pro 256GB",
  "kisa_ad": "256GB",
  "aktif": true,
  "hedef_fiyat": 100000,
  "erken_uyari_fiyat": 102000,
  "min_fiyat": 40000,
  "max_fiyat": 300000,
  "zorunlu_kelimeler": ["17 pro"],
  "haric_kelimeler": ["max"],
  "renkler": [],
  "sadece_distributor": true,
  "linkler": ["https://www.epey.com/...", "https://www.akakce.com/...", "https://www.amazon.com.tr/dp/..."]
}
```

İsteğe bağlı ürün ayarları:
- `renk_esleme`: site renk adlarını tek ada çevirir.
- `yasakli_saticilar`
- `garanti_ifadeleri`
- `apple_zam_alarmi`: Apple Türkiye fiyat listesi değişince uyarır.
- `rekor_dusus_bildirimi`
- `min_satici_puani`, `satici_puani_kontrolu`, `kargo_dahil` (yukarıdaki Panel bölümüne bak)

Bir ayar üründe yoksa config'in genel ayarı kullanılır.

## Telefona bildirim

**ntfy (en kolay):**
1. Telefona *ntfy* uygulamasını kur.
2. Tahmin edilmesi zor bir konu adına abone ol, örneğin `fiyat-x7k2q9`.
3. Aynı adı `bildirim.ntfy_konu` alanına yaz.

Konu adını kimseyle paylaşma; adı bilen herkes bildirimlerini görebilir.

**Telegram:** @BotFather ile bot oluştur. Token'ı ve kendi chat id'ni `bildirim` altına yaz.

`bildirim.pc_sessiz_saatler` aralığında (ör. 23:00–09:00) bilgisayar ses çıkarmaz.

**Telefonda gece sessizliği:** Varsayılan olarak 23:00–08:00 arası acil olmayan bildirimler (📉 düşüş, 💳 kampanya, 🟢 stok, 🕘 özet) telefona sessiz gider. 🚨 hedef alarmı ve 💸 fiyat koruması yine sesli çalar. Saatleri panelin altındaki 🌙 satırından değiştirebilir, iki kutuyu boşaltıp kapatabilirsin (`bildirim.tel_sessiz_saatler`).

**Takip durursa haber ver:** Bilgisayar kapalıyken program bildirim gönderemez. Bu yüzden çalışırken ntfy'ye ileri tarihli bir uyarı bırakır ve her yarım saatte bir erteler. Takip 6 saat susarsa (bilgisayar ya da panel kapandıysa) uyarıyı ntfy kendisi gönderir; gece sessizliğine denk gelirse sabaha kalır. Takibi panelden sen durdurduysan bir gün sonra hatırlatır. Ayarlar → Bildirimler'den kapatabilir, süreyi `bildirim.durma_uyarisi_saat` ile değiştirebilirsin (en çok 72, 0 kapatır). Sadece ntfy ile çalışır.

## Ne zaman bildirim gelir?

- 🚨 En ucuz uygun teklif hedef fiyatın altına indiğinde. Ürün sayfası tarayıcıda otomatik açılır (`alarmda_linki_ac`).
- 👀 Erken uyarı fiyatının altına inince, tek seferlik.
- 💳 Yeni banka/kart kampanyası ya da faizsiz taksit çıkınca.
- 📈 Apple Türkiye zam yapınca veya dolar 7 günde %3 yükselince. Bu sadece `apple_zam_alarmi` olan ürünler için geçerli.
- ⚠️ Bir kaynak 3 tur okunamazsa.
- 🟢 Tükenen ürün ya da ilan yeniden stoğa girince. Stoğu gidip gelen aynı ilan, fiyatı düşmedikçe 3 günde en çok bir kez bildirilir.
- ▶️ Takip 6 saatten uzun kapalı kaldıktan sonra yeniden başlayınca: ne kadar kapalıydı, bu arada fiyatlar ne oldu.
- 🕘 `ozet_saatleri` saatlerinde sessiz günlük özet: önceki özetten beri değişen fiyatlar ve hedefe kalan.

## Efektif fiyat

Alarmın baktığı fiyata şunlar dahil:
- **Trendyol:** sepette indirim ve kupon fiyatı.
- **MediaMarkt:** sepette, uygulama ve CLUB fiyatı.
- **Amazon:** kupon.
- **Kart kampanyası:** `kartlarim` listesindeki kartların puan kampanyaları fiyattan düşülür.

Kartın listede yoksa kampanya bildirimde sadece ipucu olarak yazar ("Bonus kartla −1.000 TL olurdu").

**Banka kampanyaları:** Maximum, Bonus, World, Axess ve CardFinans kampanya sayfaları 3 saatte bir otomatik taranır (`banka_tarama`). Elle eklemek için `kart_kampanyalari` listesini kullan.

## Hız sınırları ve engeller

Bir site bot kontrolü ya da hız sınırı (HTTP 429) gösterirse o siteye 30 dakika ara verilir. Engel tekrarlanırsa ara en fazla 3 saate kadar uzar. Bu sürede fiyat diğer kaynaklardan gelmeye devam eder.

Bot kontrolleri aşılmaya çalışılmaz. Akakçe en fazla `akakce_min_dk` dakikada bir taranır.

## Dosyalar

| Dosya | İçerik |
|---|---|
| `tracker.py` | Program |
| `panel.py` | Panelin sunucusu |
| `panel_web/` | Derlenmiş panel; `web/` klasöründen üretilir |
| `web/` | Panelin kaynak kodu |
| `panel.html` | Eski panel (`/eski`) |
| `config.example.json` | Örnek ayarlar |
| `config.json` | Senin ayarların; git'e gitmez |
| `state.json` | Görülen en düşük fiyatlar, öğrenilen mağaza linkleri; silinirse sıfırlanır |
| `fiyat_gecmisi.csv` | Her turdaki en düşük fiyat; Excel'de açılır |
| `tracker.log` | Ayrıntılı kayıt; 5 MB'ı geçince `tracker.log.1` olur, daha eskisi silinir |
| `panel_erisim.json` | Telefondan erişim ayarı, PIN ve giriş oturumları; git'e gitmez |

Takip çalışırken Windows uykuya geçmez; ekran kapanabilir. `baslat.bat`, program çökerse 30 saniye sonra yeniden başlatır.

## Arayüzü geliştirmek

Paneli kullanmak için Node.js gerekmez; derlenmiş hali `panel_web/` klasöründe hazır gelir. Arayüzü değiştirmek istersen kaynağı `web/` klasöründedir (Next.js, Tailwind CSS, Motion):

```
cd web
npm install
npm run dev      # geliştirme; veriyi çalışan panelden alır
npm run build    # derler ve panel_web/ klasörünü yeniler
```

Örnek veriyle, yerel panelde ölçülen Lighthouse performans skoru: mobil 91-94, masaüstü 100. Erişilebilirlik, en iyi uygulamalar ve SEO 100.

## Lisans

MIT, ayrıntılar [LICENSE](LICENSE) dosyasında.
