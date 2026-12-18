// El catálogo se genera para Pages. Las rutas canónicas siguen funcionando sin él.
const base = new URL("../../", import.meta.url);
let request;
async function catalog() {
  if (!request) request = fetch(new URL("downloads/SE/catalogo.json", base), {cache:"no-cache"})
    .then(r => r.ok ? r.json() : {}).catch(() => ({}));
  return request;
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
    target.href = url.href;
    target.download = await productName(url, link.download || key.split("/").pop());
    // El enlace temporal se activa fuera del documento para evitar recursión.
    target.click();
  });
}
