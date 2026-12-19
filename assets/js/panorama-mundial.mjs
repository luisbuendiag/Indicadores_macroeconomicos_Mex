import { renderMundial } from "./fichas-mundiales.mjs?v=consulta17";

const assets = new URL("../", import.meta.url);
const editionBase = new URL("../../downloads/mundial/", import.meta.url);
const historyFile = "historial.json.gz";

async function get(url) {
  const response = await fetch(url, { cache: "no-cache" });
  if (!response.ok) throw new Error(`No se pudo cargar ${url.pathname}`);
  return response;
}

async function editionBytes(edition, file) {
  const expected = edition.archivos[file];
  if (!expected) throw new Error("Esta edición aún no incluye el histórico web");
  const response = await get(new URL(file, editionBase));
  const bytes = new Uint8Array(await response.arrayBuffer());
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  const hex = Array.from(digest, byte => byte.toString(16).padStart(2, "0")).join("");
  if (hex !== expected) throw new Error("El histórico pertenece a otra edición");
  return bytes;
}

async function loadHistory(edition) {
  const bytes = await editionBytes(edition, historyFile);
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  const data = await new Response(stream).json();
  if (data.periodo_ultimo !== edition.periodo || data.unidad !== "miles de USD") {
    throw new Error("Periodo o unidad incompatibles");
  }
  return data;
}

function downloadLinks(edition, countries) {
  const links = {};
  for (const iso of Object.keys(countries)) {
    for (const [type, file] of [["pdf", "ficha.pdf"], ["xlsx", "base.xlsx"], ["png", "tarjeta.png"]]) {
      const path = `${iso}/${file}`;
      if (Object.hasOwn(edition.archivos, path)) {
        (links[iso] ??= {})[type] = new URL(path, editionBase).href;
      }
    }
  }
  return links;
}

class PanoramaMundial extends HTMLElement {
  static observedAttributes = ["socio"];

  async connectedCallback() {
    if (this.started) return;
    this.started = true;
    if (!document.querySelector("link[data-fichas-mundiales]")) {
      const css = document.createElement("link");
      css.rel = "stylesheet";
      css.href = new URL("css/fichas-mundiales.css", assets);
      css.dataset.fichasMundiales = "";
      document.head.append(css);
    }
    try {
      const [edition, geo, agreements] = await Promise.all([
        get(new URL("edicion.json", editionBase)).then(r => r.json()),
        get(new URL("geo/mundo_110m.json", assets)).then(r => r.json()),
        get(new URL("mundial/acuerdos.json", assets)).then(r => r.json()).catch(() => null),
      ]);
      const investment = edition.archivos["ied.json"]
        ? editionBytes(edition, "ied.json").then(bytes => new Response(bytes).json())
        : get(new URL("../../data/mundial_ied.json", import.meta.url)).then(r => r.json());
      let pending;
      const history = () => pending ??= loadHistory(edition).catch(error => {
        pending = null;
        throw error;
      });
      const first = async () => {
        if (/^#mundial-(?!cmp)/.test(location.hash)) return history();
        const lite = await get(new URL("../../data/socios.json",import.meta.url))
          .then(response => response.json()).catch(()=>null);
        if (lite?.origen && lite.origen === edition.archivos[historyFile] &&
            lite.periodo_ultimo === edition.periodo && lite.unidad === "miles de USD" &&
            lite.paises && Object.keys(lite.total_mexico || {}).length === 36) return lite;
        return history();
      };
      const [comercio, ied] = await Promise.all([first(), investment.catch(() => null)]);
      if (!this.isConnected) return;
      this.countries = comercio.paises;
      this.api = renderMundial(this, { comercio, ied, descargas: downloadLinks(edition, this.countries) }, geo, agreements, {
        history,
        fotosUrl: new URL("mundial/fotos/creditos.json", assets),
        onRoute: (iso,{replace=false}={}) => {
          this.country = iso;
          if (replace) {window.history.replaceState(null,"","#mundial-"+iso);return;}
          location.hash = iso ? `mundial-${iso}` : "mundial";
        }
      });
      this.syncRoute();
      window.addEventListener("hashchange", this.syncRoute);
    } catch {
      const status = document.createElement("p");
      status.textContent = "El histórico por país no está disponible. Puedes consultar el mapa y las descargas de la edición.";
      this.replaceChildren(status, document.createElement("mapa-mundial"));
      await import("./mapa-mundial.mjs");
    }
  }

  syncRoute = () => {
    const match = /^#mundial(?:-([A-Z]{3}|SIE-SE[0-9]+|cmp(?:-(?:[A-Z]{3}|SIE-SE[0-9]+)){0,4}(?:~(?:monto|saldo|peso|anual|ied)~[0-9]{4}(?:-(?:0[1-9]|1[0-2]))?)?))?$/.exec(location.hash);
    if (match) this.show(match[1]);
    else if (this.hasAttribute("socio")) this.show(this.getAttribute("socio"));
  };

  attributeChangedCallback(_name, _previous, iso) { this.show(iso); }

  show(iso) {
    if (!this.api) return;
    if (iso?.startsWith("cmp")) {
      if (this.country !== iso) this.api.compare(iso);
      this.country = iso;
      return;
    }
    const selected = iso && Object.hasOwn(this.countries, iso) ? iso : null;
    if (selected === (this.country || null)) return;
    this.country = selected;
    if (selected) this.api.open(selected);
    else this.api.close();
  }

  disconnectedCallback() {
    window.removeEventListener("hashchange", this.syncRoute);
    this.api?.destroy();
    this.api = null;
    this.country = null;
    this.started = false;
  }
}

customElements.define("panorama-mundial", PanoramaMundial);
