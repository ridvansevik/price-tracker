"use client";

import { createContext, startTransition, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api";
import type { Durum } from "./types";

declare global {
  interface Window { __durum?: Promise<Response> }
}

export type SheetState =
  | { kind: "product"; id: string }
  | { kind: "edit"; id: string | null }
  | { kind: "add"; q?: string }
  | { kind: "basket"; id: string | null };

export interface Ask {
  title: string;
  body?: string;
  ok: string;
  danger?: boolean;
  /** Verilirse sayı sorulur (ör. kaça aldın?) */
  value?: number;
  run: (value: string) => void;
  /** İkinci seçenek (ör. satıcı yerine yalnızca bu fiyat) */
  alt?: { label: string; run: () => void };
}

interface Ctx {
  data: Durum | null;
  offline: boolean;
  toast: string;
  say: (msg: string) => void;
  refresh: () => Promise<void>;
  act: (path: string, body?: unknown, ok?: string) => Promise<void>;
  sheet: SheetState | null;
  open: (s: SheetState | null) => void;
  ask: Ask | null;
  setAsk: (a: Ask | null) => void;
}

const PanelContext = createContext<Ctx | null>(null);
export const usePanel = () => useContext(PanelContext)!;

export function PanelProvider({ children }: { children: React.ReactNode }) {
  const [data, setData] = useState<Durum | null>(null);
  const [offline, setOffline] = useState(false);
  const [toast, setToast] = useState("");
  const [sheet, open] = useState<SheetState | null>(null);
  const [ask, setAsk] = useState<Ask | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  const say = useCallback((msg: string) => {
    setToast(msg);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setToast(""), 3000);
  }, []);

  const busy = useRef(false);
  const refresh = useCallback(async () => {
    busy.current = true;
    try {
      const early = window.__durum;
      window.__durum = undefined;
      const r = await (early ?? fetch("/api/durum", { cache: "no-store" }));
      if (r.status === 401) return location.reload(); // telefon oturumu bitti -> giriş sayfası
      if (!r.ok) throw new Error();
      const d = await r.json();
      startTransition(() => { setData(d); setOffline(false); });
    } catch {
      setOffline(true);
    } finally {
      busy.current = false;
    }
  }, []);

  const act = useCallback(
    async (path: string, body?: unknown, ok?: string) => {
      try {
        await api(path, body);
        if (ok) say(ok);
      } catch (e) {
        say(`Olmadı: ${(e as Error).message}`);
      }
      await refresh();
    },
    [refresh, say],
  );

  useEffect(() => {
    refresh();
    const tick = () => document.visibilityState === "visible" && !busy.current && refresh();
    const h = setInterval(tick, 4000);
    document.addEventListener("visibilitychange", tick);
    return () => {
      clearInterval(h);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [refresh]);

  // Yer imi düğmesi: mağaza sayfasından /?ekle=<link> ile gelir
  useEffect(() => {
    const q = new URLSearchParams(location.search).get("ekle");
    if (!q) return;
    history.replaceState(null, "", "/");
    open({ kind: "add", q });
  }, []);

  const value = useMemo(
    () => ({ data, offline, toast, say, refresh, act, sheet, open, ask, setAsk }),
    [data, offline, toast, say, refresh, act, sheet, ask],
  );
  return <PanelContext.Provider value={value}>{children}</PanelContext.Provider>;
}
