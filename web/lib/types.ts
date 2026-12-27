export type Point = [string, number];

export interface Offer {
  fiyat: number;
  satici: string;
  link: string;
  renk?: string;
  notlar?: string[];
  kargo?: number | null;
  puan?: number | null;
  kaynaklar?: string[];
  dogrulandi?: boolean;
}

export interface Product {
  id: string;
  ad: string;
  kisa_ad: string;
  aktif: boolean;
  not: string;
  hedef_fiyat: number;
  erken_uyari_fiyat: number;
  min_fiyat: number;
  max_fiyat: number;
  zorunlu_kelimeler: string[];
  haric_kelimeler: string[];
  yasakli_saticilar: string[];
  gecmis_aktarildi?: { gun?: number } | null;
  sadece_distributor: boolean;
  linkler: string[];
  kaynaklar: Record<string, number>;
  son: number | null;
  en_dusuk: number | null;
  en_dusuk_zaman?: string | null;
  satici?: string | null;
  link?: string | null;
  zaman?: string | null;
  teklifler: Offer[];
  teklif_sayisi?: number | null;
  renk_fiyatlari: Record<string, number>;
  hedef_onerileri: { etiket: string; fiyat: number }[];
  magaza_dipleri: { satici: string; fiyat: number; t: string }[];
  son_kayitlar: { satici: string; fiyat: number; t: string }[];
  yanlis_fiyatlar: { satici: string; fiyat: number; t: string }[];
  riskli: { fiyat: number; satici: string; link: string; neden: string }[];
  gecmis: Point[];
  analiz: { yorum?: string; seviye?: string; sahte?: string; ort30?: number };
  alindi?: { tarih: string; fiyat: number; tasarruf: number; ilk_fiyat: number; en_yuksek: number } | null;
  koruma_gun?: number | null;
  rekor_dusus_bildirimi: boolean;
  min_dusus_yuzde: number;
  min_dusus_tl: number;
  resim?: string | null;
  sessiz_kadar?: string | null;
  bekle?: { tavsiye: string; metin: string } | null;
}

export interface Basket {
  id: string;
  ad: string;
  hedef: number;
  toplam: number;
  hedefte: boolean;
  eksik: string[];
  urunler: { id: string; ad: string; fiyat: number | null; alindi?: boolean; satici?: string | null }[];
  tek_magaza?: { satici: string; toplam: number; kargo_tasarrufu?: number } | null;
}

export interface Durum {
  takip: {
    calisiyor: boolean;
    kontrol_ediliyor?: boolean;
    hata_sayisi?: number;
    son_hata?: string;
    son_kontrol?: number;
    sonraki?: number;
    hizli?: string;
  };
  simdi: number;
  urunler: Product[];
  log: string[];
  otobaslat: boolean;
  guncelleme?: boolean;
  aciklik?: { gun: number; yuzde: number; kapali_saat: number; aralar: { bas: string; bit: string | null; saat: number }[] } | null;
  /** Takip kaç saat susarsa telefona haber gider; 0 kapalı, null telefon bildirimi kurulu değil */
  durma_uyarisi?: number | null;
  toplam_tasarruf: number;
  kaynak_durumu: {
    kaynaklar: { kaynak: string; son_basari?: string; son_sayi: number; bos_tur: number; durum: "iyi" | "uyari" | "hata" }[];
    aralar: { site: string; kadar: string }[];
    hatalar: { site: string; tur: number }[];
  };
  silinenler: { id: string; ad: string; silinme?: string }[];
  tel_sessiz?: { baslangic?: string; bitis?: string };
  sepetler: Basket[];
  olaylar: {
    bildirimler: { t: string; baslik: string; govde?: string; link?: string }[];
    degisimler: { t: string; urun: string; ad: string; eski: number; yeni: number }[];
  };
  uzak?: boolean;
  telefon?: { acik: boolean; pin: string; oturum: number; adres: string | null };
}

export interface Found {
  ad: string;
  link: string;
  fiyat: number;
  resim?: string | null;
  site?: string;
  teklif_sayisi?: number;
}
