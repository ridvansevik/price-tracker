// next build çıktısını (out/) panel.py'nin sunduğu ../panel_web klasörüne koyar.
import { cp, rm } from "node:fs/promises";

const hedef = new URL("../../panel_web/", import.meta.url);
await rm(hedef, { recursive: true, force: true });
await cp(new URL("../out/", import.meta.url), hedef, {
  recursive: true,
  filter: (p) => !/\.txt$|404|not-found/.test(p.split(/[\\/]/).pop()),
});
console.log("panel_web güncellendi");
