import type { NextConfig } from "next";

const dev = process.env.NODE_ENV === "development";

// Üretimde statik dosya çıkar (panel.py sunar, Node gerekmez).
// Geliştirirken /api istekleri çalışan panele yönlendirilir.
const config: NextConfig = {
  ...(dev
    ? {
        async rewrites() {
          return [{ source: "/api/:path*", destination: `${process.env.PANEL ?? "http://127.0.0.1:8765"}/api/:path*` }];
        },
      }
    : { output: "export" }),
  images: { unoptimized: true },
  poweredByHeader: false,
  experimental: { inlineCss: true },
};

export default config;
