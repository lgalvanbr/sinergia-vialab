/* Barra de navegación común a todas las páginas del proyecto (se inserta al inicio del <body>). */
(function () {
  const LINKS = [
    ["/", "Inicio"],
    ["/hub/", "Hub 1 · Conteo y video"],
    ["/lineas/", "Líneas A/B · Doble validación"],
    ["/hub2/", "Hub 2.0 · Flota y emisiones"],
    ["/paradas/", "Paradas de buses"],
    ["/sentidos/", "Sentidos y carriles"],
    ["/buses/", "Buses · librea y modelo"],
    ["/modelos/", "Comparar detectores"],
    ["/datos/", "Datos y descargas"],
    ["/descargas/", "Descargas CSV"],
    ["/patrones/", "Patrones y dispersión"],
    ["/metodologia/", "Metodología"],
    ["/hub/revision.html", "Revisión casos borde"],
    ["/hub/revision_pares.html", "Revisión pares A–B"],
    ["/hub/revision_detecciones.html", "Revisión detecciones"],
  ];
  const here = location.pathname.replace(/index\.html$/, "");
  const css = `
  .gnav { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 4px; padding: 8px 20px;
    background: var(--surface, #fcfcfb); border-bottom: 1px solid var(--border, #e2e1dc);
    font: 13px/1.3 system-ui, -apple-system, "Segoe UI", sans-serif; }
  .gnav .brand { font-weight: 700; margin-right: 10px; color: var(--text, #0b0b0b); text-decoration: none; }
  .gnav a.l { color: var(--text-2, #52514e); text-decoration: none; padding: 5px 10px; border-radius: 999px; }
  .gnav a.l:hover { background: var(--surface-2, rgba(127,127,127,.12)); color: var(--text, #0b0b0b); }
  .gnav a.l[aria-current="page"] { background: var(--accent, #2a78d6); color: #fff; }
  .gnav .day { margin-left: auto; color: var(--muted, #8a8984); font-size: 12px; }
  @media (max-width: 700px) { .gnav { padding: 8px 12px; } .gnav .day { display: none; } }`;
  const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);
  const nav = document.createElement("nav"); nav.className = "gnav"; nav.setAttribute("aria-label", "Secciones del proyecto");
  nav.innerHTML = `<a class="brand" href="/">Tráfico y emisiones</a>` +
    LINKS.slice(1).map(([h, t]) => `<a class="l" href="${h}"${here === h ? ' aria-current="page"' : ""}>${t}</a>`).join("") +
    `<span class="day">Bogotá · 2023-09-08 · 07:40–10:00</span>`;
  const put = () => document.body.insertBefore(nav, document.body.firstChild);
  document.body ? put() : addEventListener("DOMContentLoaded", put);
})();
