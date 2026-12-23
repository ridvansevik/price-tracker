import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import "./globals.css";

// Onest'in yalnızca Türkçe ve Batı Avrupa harflerini içeren küçültülmüş hali (OFL lisansı: fonts/Onest-OFL.txt)
const onest = localFont({ src: "../fonts/onest-tr.woff2", weight: "100 900", variable: "--font-onest", display: "swap" });

export const metadata: Metadata = {
  title: "Fiyat Takibi",
  description: "Ürünlerin fiyatını izler, hedef fiyata inince haber verir.",
  manifest: "/manifest.json",
  icons: { icon: "/favicon.ico", apple: "/ikon-180.png" },
  appleWebApp: { capable: true, title: "Fiyatlar" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#e9efed" },
    { media: "(prefers-color-scheme: dark)", color: "#0a1311" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="tr" className={onest.variable}>
      <head>
        {/* Veriyi JavaScript paketlerini beklemeden iste; lib/panel.tsx ilk yüklemede bunu kullanır */}
        <script dangerouslySetInnerHTML={{ __html: "window.__durum=fetch('/api/durum',{cache:'no-store'});window.__durum.catch(()=>{})" }} />
      </head>
      <body className="antialiased">{children}</body>
    </html>
  );
}
