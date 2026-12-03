const base = new URL("../../downloads/mundial/", import.meta.url);
const capas = { T: "Comercio total", X: "Exportaciones de México", M: "Importaciones de México", B: "Saldo de México" };
const tonos = ["#d8ece5", "#a5d3c3", "#68b098", "#287961", "#104d40"];
const cifras = new Intl.NumberFormat("es-MX", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
const mes = new Intl.DateTimeFormat("es-MX", { year: "numeric", month: "long", timeZone: "UTC" });
const fecha = value => mes.format(new Date(value + "-01T00:00:00Z"));
function nodo(tag, text) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  return node;
}
async function json(url) {
  const response = await fetch(url, { cache: "no-cache" });
  if (!response.ok) throw Error(String(response.status));
  return response.json();
}
class MapaMundial extends HTMLElement {
  async connectedCallback() {
    if (this.shadowRoot) return;
    const root = this.attachShadow({ mode: "open" });
    const css = nodo("link");
    css.rel = "stylesheet";
    css.href = new URL("../css/mapa-mundial.css", import.meta.url);
    const status = nodo("p", "Cargando mapa de socios comerciales…");
    status.setAttribute("role", "status");
    root.append(css, status);
    try {
      const [geo, data, edition] = await Promise.all([
        json(new URL("../geo/mundo_110m.json", import.meta.url)),
        json(new URL("mapa.json", base)), json(new URL("edicion.json", base))
      ]);
      if (edition.periodo !== data.fin) throw Error("Ediciones distintas");
      const socios = new Map();
      for (const row of data.socios) {
        const completo = row.X != null && row.M != null;
        socios.set(row.iso, { ...row, T: completo ? row.X + row.M : null, B: completo ? row.X - row.M : null });
      }
      status.remove();
      this.render(root, socios, geo, data, edition.archivos);
    } catch {
      status.textContent = "El mapa no está disponible en este momento. ";
      const link = nodo("a", "Consultar el directorio de descargas");
      link.href = new URL("index.html#directorio", base);
      status.append(link);
    }
  }

  render(root, socios, geo, data, archivos) {
    const periodo = fecha(data.inicio) + " a " + fecha(data.fin);
    const caption = nodo("p", "Comercio de México por socio · " + periodo + " · millones de dólares");
    const controls = nodo("div");
    controls.className = "controles";
    const layer = nodo("select");
    const selector = nodo("select");
    for (const [key, label] of Object.entries(capas)) layer.add(new Option(label, key));
    selector.add(new Option("Seleccionar país o territorio", ""));
    for (const row of [...socios.values()].sort((a,b) => a.nombre.localeCompare(b.nombre,"es"))) {
      selector.add(new Option(row.nombre, row.iso));
    }
    for (const [name, input] of [["Indicador", layer], ["Socio comercial", selector]]) {
      const label = nodo("label", name);
      input.setAttribute("aria-label", name);
      label.append(input);
      controls.append(label);
    }
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns,"svg");
    svg.setAttribute("viewBox", geo.viewBox);
    svg.setAttribute("role","group");
    svg.setAttribute("aria-label","Mapa interactivo de los socios comerciales de México");
    const paths = new Map();
    const legend = nodo("p");
    const detail = nodo("section");
    detail.setAttribute("aria-live","polite");

    function select(iso) {
      selector.value = iso;
      paths.forEach((path, key) => path.classList.toggle("elegido", key === iso));
      const row = socios.get(iso);
      detail.replaceChildren();
      if (!row) {
        detail.append(nodo("p","Selecciona un socio en el mapa o en la lista para consultar sus cifras y descargas."));
        return;
      }
      const metrics = nodo("dl");
      for (const [key, label] of Object.entries(capas)) {
        const item = nodo("div");
        item.append(nodo("dt",label),nodo("dd",row[key] == null ? "Sin dato completo" : cifras.format(row[key])));
        metrics.append(item);
      }
      detail.append(nodo("h3",row.nombre),metrics);
      const downloads = nodo("div");
      downloads.className = "descargas";
      for (const [filename, label] of [["ficha.pdf","Ficha PDF"],["base.xlsx","Base Excel"],["tarjeta.png","Tarjeta PNG"]]) {
        const name = iso + "/" + filename;
        if (!Object.hasOwn(archivos,name)) continue;
        const link = nodo("a",label);
        link.href = new URL(name,base);
        downloads.append(link);
      }
      detail.append(downloads.childElementCount ? downloads : nodo("p","Este socio no cuenta con productos descargables en esta edición."));
    }

    for (const [iso, outline] of Object.entries(geo.paises)) {
      const path = document.createElementNS(ns,"path");
      path.setAttribute("d",outline);
      const country = socios.get(iso);
      const title = document.createElementNS(ns,"title");
      path.append(title);
      if (country) {
        path.setAttribute("role","button");
        path.setAttribute("tabindex","0");
        path.setAttribute("aria-label",country.nombre);
        path.onclick = () => select(iso);
        path.onkeydown = event => {
          if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(iso); }
        };
      }
      paths.set(iso,path);
      svg.append(path);
    }
    function paint() {
      const key = layer.value;
      const cuts = [100,1000,10000,100000];
      for (const [iso,path] of paths) {
        const row = socios.get(iso);
        const value = row?.[key];
        let color = "#e1e5e4";
        if (value != null) {
          const scale = key === "B" && value < 0 ? ["#f6e2e7","#e2bdc8","#ce91a3","#a85270","#742442"] : tonos;
          color = scale[cuts.filter(limit => Math.abs(value) >= limit).length];
        }
        path.setAttribute("fill",color);
        path.firstChild.textContent = [row?.nombre || (iso === "MEX" ? "México" : iso), value == null ? "Sin dato" : cifras.format(value) + " mdd"].join(" · ");
      }
      legend.textContent = (key === "B" ? "Verde: superávit o equilibrio. Vino: déficit. " : "Verde más oscuro: mayor monto. ") +
        "Rangos en millones de dólares: menos de 100, 100 a menos de 1,000, 1,000 a menos de 10,000, 10,000 a menos de 100,000 y 100,000 o más. Gris: sin dato.";
    }
    layer.onchange = paint;
    selector.onchange = () => select(selector.value);
    paint();
    select("");
    root.append(caption,controls,svg,legend,detail,nodo("small","Fuente: Banco de México, SIE, cuadros CE86 y CE85. " + geo.fuente));
  }
}
customElements.define("mapa-mundial",MapaMundial);
