/* Botón "⬇ CSV" en cada gráfica y tabla: descarga los datos tal como se están mostrando (con los filtros actuales).
   - Gráficas uPlot: se envuelve el constructor; usa las etiquetas de las series y sus formateadores.
   - Gráficas SVG propias: la página llama registrarCSV(elemento, encabezados, filas, nombre).
   - Tablas HTML: se detectan solas.
   Cargar DESPUÉS de uPlot y ANTES de crear las gráficas. */
(function () {
  const css = `.csvbar{display:flex;justify-content:flex-end;margin:-2px 0 4px}
  .csvbtn{font:12px system-ui,sans-serif;border:1px solid var(--border,#ccc);background:var(--surface,#fff);color:var(--text-2,#555);
  border-radius:7px;padding:3px 9px;cursor:pointer}.csvbtn:hover{border-color:var(--accent,#2a78d6);color:var(--accent,#2a78d6)}`;
  const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);

  const num = v => { // "1.234,56" (es-CO) -> 1234.56 ; deja texto como está
    if (typeof v !== "string") return v;
    const s = v.trim();
    if (/^-?\d{1,3}(\.\d{3})*(,\d+)?$/.test(s) && (s.includes(",") || s.includes("."))) return +s.replace(/\./g, "").replace(",", ".");
    if (/^-?\d+,\d+$/.test(s)) return +s.replace(",", ".");
    return v;
  };
  const q = v => { if (v == null) return ""; v = num(v); const s = String(v); return /[",\n;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const slug = s => (s || "datos").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 60);
  function bajar(nombre, head, rows) {
    const csv = "﻿" + [head, ...rows].map(r => r.map(q).join(",")).join("\n");
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    a.download = slug(nombre) + ".csv"; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }
  function titulo(el) { // título de la tarjeta que contiene la gráfica
    const card = el.closest("section, .card, article, div.card"); const h = card && card.querySelector("h2, h3");
    return (h ? h.textContent : document.title).trim();
  }
  function barra(el, fn) {
    let bar = el.previousElementSibling;
    if (!bar || !bar.classList || !bar.classList.contains("csvbar")) {
      bar = document.createElement("div"); bar.className = "csvbar";
      bar.innerHTML = `<button class="csvbtn" type="button" title="Descargar los datos de esta gráfica">⬇ CSV</button>`;
      el.parentNode.insertBefore(bar, el);
    }
    bar.querySelector("button").onclick = fn;
  }
  window.registrarCSV = function (el, head, rows, nombre) {
    if (!el || !el.parentNode) return;
    barra(el, () => bajar(nombre || titulo(el), head, rows));
  };

  // --- uPlot
  if (window.uPlot) {
    const U = window.uPlot;
    const W = function (opts, data, target) {
      const u = new U(opts, data, target);
      const el = typeof target === "function" ? u.root.parentNode : target;
      if (el && el.parentNode) barra(el, () => {
        const S = u.series, head = S.map((s, k) => (typeof s.label === "string" ? s.label : k === 0 ? "x" : `serie_${k}`));
        const rows = u.data[0].map((x, i) => S.map((s, k) => {
          const raw = u.data[k][i];
          if (k === 0) return typeof s.value === "function" ? s.value(u, raw, k, i) : raw;
          if (typeof s.value === "function") { const v = s.value(u, raw, k, i); return v === "" || v === "--" ? null : v; }
          return raw;
        }));
        bajar(titulo(el), head, rows);
      });
      return u;
    };
    Object.assign(W, U); W.prototype = U.prototype;
    window.uPlot = W;
  }

  // --- tablas HTML
  function tablas() {
    document.querySelectorAll("table").forEach(t => {
      if (t.dataset.csv || !t.rows.length || t.closest(".prev, .uplot, .u-legend")) return;
      t.dataset.csv = "1";
      barra(t, () => {
        const rows = [...t.rows].map(r => [...r.cells].map(c => (c.querySelector("small") ? c.firstChild.textContent : c.textContent).trim()));
        bajar(titulo(t), rows[0], rows.slice(1));
      });
    });
  }
  new MutationObserver(tablas).observe(document.documentElement, { childList: true, subtree: true });
  addEventListener("DOMContentLoaded", tablas);
})();
