// El catálogo se genera para Pages. Las rutas canónicas siguen funcionando sin él.
const base = new URL("../../", import.meta.url);
async function catalog() {
  return fetch(new URL("downloads/SE/catalogo.json", base), {cache:"no-cache"})
    .then(r => r.ok ? r.json() : {}).then(data => data ?? {}).catch(() => ({}));
}

export async function productName(url, fallback) {
  const path = new URL(url, base).href.split(/[?#]/)[0];
  if (!path.startsWith(base.href)) return fallback;
  const key = path.slice(base.href.length);
  const name = (await catalog())[key];
  return /^SE_[A-Za-z0-9_-]+_[a-f0-9]{8}\.(xlsx|docx|pdf|csv|png)$/.test(name)
    && name.endsWith("." + key.split(".").pop()) ? name : fallback;
}

export function installNames() {
  document.addEventListener("click", async e => {
    const link = e.target.closest?.("a[href]");
    if (!link || e.defaultPrevented || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    const url = new URL(link.href);
    if (!url.href.startsWith(base.href)) return;
    const key = url.pathname.slice(base.pathname.length);
    if (!/^(downloads\/(indicadores\/|mundial\/|estados\/|enco\/|Indicadores_)|data\/csv\/)/.test(key)
        || !/\.(xlsx|docx|pdf|csv|png)$/.test(key)) return;
    e.preventDefault();
    const target = document.createElement("a");
    const fallback = link.download || key.split("/").pop();
    const name = await productName(url, "");
    // Usar la copia de la versión elegida. Si Pages cambió entre solicitudes,
    // volver al enlace original sin etiquetar los bytes con otra versión.
    let objectURL;
    if (name) {
      try {
        const response = await fetch(new URL("downloads/SE/" + name, base));
        if (response.ok) objectURL = URL.createObjectURL(await response.blob());
      } catch { /* La ruta canónica sigue disponible. */ }
    }
    target.href = objectURL || url.href;
    target.download = objectURL ? name : fallback;
    // El enlace temporal se activa fuera del documento para evitar recursión.
    target.click();
    if (objectURL) setTimeout(() => URL.revokeObjectURL(objectURL), 30000);
  });
}
