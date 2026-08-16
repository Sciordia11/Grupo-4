"""
CSS y JS del reporte, como funciones Python parametrizadas por la paleta.

Se mantienen aquí (en vez de archivos .css/.js sueltos) para que un único
`pip install eda_report` / carpeta copiada sea suficiente: no hay assets
estáticos que se puedan perder o quedar desincronizados del paquete.
"""

from __future__ import annotations

from eda_report.config import Palette


def build_css(pal: Palette) -> str:
    return f"""
:root {{
  --font: system-ui, -apple-system, "Segoe UI", sans-serif;
  --radius: 14px;
  --radius-sm: 8px;
  --sidebar-w: 260px;
}}

/* ---------- Tema oscuro (por defecto) ---------- */
html[data-theme="dark"] {{
  color-scheme: dark;
  --page: {pal.page_dark};
  --surface: {pal.surface_dark};
  --surface-raised: #212120;
  --ink-primary: {pal.ink_primary_dark};
  --ink-secondary: {pal.ink_secondary_dark};
  --ink-muted: {pal.ink_muted};
  --gridline: {pal.gridline_dark};
  --border: rgba(255,255,255,0.08);
  --border-strong: rgba(255,255,255,0.14);
  --accent: {pal.categorical_dark[0]};
  --accent-2: {pal.categorical_dark[6]};
  --shadow: 0 8px 28px rgba(0,0,0,0.35);
}}

/* ---------- Tema claro ---------- */
html[data-theme="light"] {{
  color-scheme: light;
  --page: {pal.page_light};
  --surface: {pal.surface_light};
  --surface-raised: #ffffff;
  --ink-primary: {pal.ink_primary_light};
  --ink-secondary: {pal.ink_secondary_light};
  --ink-muted: {pal.ink_muted};
  --gridline: {pal.gridline_light};
  --border: rgba(11,11,11,0.08);
  --border-strong: rgba(11,11,11,0.14);
  --accent: {pal.categorical_light[0]};
  --accent-2: {pal.categorical_light[6]};
  --shadow: 0 8px 28px rgba(11,11,11,0.08);
}}

* {{ box-sizing: border-box; }}
html, body {{
  margin: 0; padding: 0; background: var(--page); color: var(--ink-primary);
  font-family: var(--font); scroll-behavior: smooth;
}}
body {{ min-height: 100vh; }}

::selection {{ background: var(--accent); color: #fff; }}

::-webkit-scrollbar {{ width: 10px; height: 10px; }}
::-webkit-scrollbar-track {{ background: transparent; }}
::-webkit-scrollbar-thumb {{ background: var(--border-strong); border-radius: 8px; }}

/* ---------- Sidebar ---------- */
.sidebar {{
  position: fixed; top: 0; left: 0; bottom: 0; width: var(--sidebar-w);
  background: var(--surface); border-right: 1px solid var(--border);
  display: flex; flex-direction: column; padding: 22px 16px; z-index: 20;
  transition: background .3s ease, border-color .3s ease;
}}
.brand {{ display: flex; align-items: center; gap: 12px; padding: 4px 8px 22px; }}
.brand-mark {{
  width: 38px; height: 38px; border-radius: 10px; display: flex; align-items: center;
  justify-content: center; font-weight: 800; font-size: 13px; color: #fff;
  background: linear-gradient(135deg, {pal.categorical_dark[0]}, {pal.categorical_dark[6]});
  letter-spacing: .5px;
}}
.brand-title {{ font-weight: 700; font-size: 14.5px; }}
.brand-sub {{ font-size: 11.5px; color: var(--ink-muted); max-width: 160px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}

.nav-list {{ list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; flex: 1; }}
.nav-link {{
  display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: var(--radius-sm);
  color: var(--ink-secondary); text-decoration: none; font-size: 13.5px; font-weight: 500;
  transition: background .18s ease, color .18s ease, transform .18s ease;
}}
.nav-link:hover {{ background: var(--border); color: var(--ink-primary); transform: translateX(2px); }}
.nav-link.active {{ background: var(--accent); color: #fff; }}
.nav-icon {{ font-size: 15px; width: 18px; text-align: center; }}

.sidebar-footer {{ font-size: 11px; color: var(--ink-muted); padding: 12px 8px 0; border-top: 1px solid var(--border); line-height: 1.6; }}
.sidebar-footer .muted {{ opacity: .7; }}

/* ---------- Theme toggle ---------- */
.theme-toggle {{
  position: fixed; top: 18px; right: 22px; z-index: 30; width: 42px; height: 42px; border-radius: 50%;
  background: var(--surface); border: 1px solid var(--border-strong); color: var(--ink-primary);
  cursor: pointer; display: flex; align-items: center; justify-content: center; font-size: 16px;
  box-shadow: var(--shadow); transition: transform .25s ease, background .3s ease;
}}
.theme-toggle:hover {{ transform: scale(1.08) rotate(-8deg); }}
.theme-toggle .icon-moon {{ display: none; }}
html[data-theme="dark"] .theme-toggle .icon-sun {{ display: none; }}
html[data-theme="dark"] .theme-toggle .icon-moon {{ display: inline; }}

/* ---------- Content ---------- */
.content {{ margin-left: var(--sidebar-w); padding: 34px 40px 80px; max-width: 1360px; }}

.page-header h1 {{ font-size: 28px; margin: 6px 0 4px; letter-spacing: -0.02em; }}
.page-subtitle {{ color: var(--ink-secondary); font-size: 14.5px; margin: 0 0 10px; }}

.section {{ padding-top: 26px; scroll-margin-top: 24px; }}
.section-title {{
  font-size: 20px; font-weight: 700; margin: 0 0 18px; padding-bottom: 10px;
  border-bottom: 1px solid var(--border); letter-spacing: -0.01em;
}}

/* ---------- KPI cards ---------- */
.kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 14px; margin-bottom: 22px; }}
.kpi-card {{
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 18px; position: relative; overflow: hidden; box-shadow: var(--shadow);
  transition: transform .2s ease, box-shadow .2s ease, background .3s ease, border-color .3s ease;
}}
.kpi-card:hover {{ transform: translateY(-3px); }}
.kpi-card::before {{
  content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: var(--ink-muted);
}}
.kpi-card.severity-good::before {{ background: {pal.status_good}; }}
.kpi-card.severity-warning::before {{ background: {pal.status_warning}; }}
.kpi-card.severity-serious::before {{ background: {pal.status_serious}; }}
.kpi-card.severity-critical::before {{ background: {pal.status_critical}; }}
.kpi-card.severity-info::before {{ background: var(--accent); }}
.kpi-icon {{ font-size: 18px; opacity: .85; margin-bottom: 6px; }}
.kpi-value {{ font-size: 24px; font-weight: 800; letter-spacing: -0.02em; }}
.kpi-label {{ font-size: 12.5px; color: var(--ink-secondary); margin-top: 2px; }}
.kpi-sublabel {{ font-size: 11px; color: var(--ink-muted); margin-top: 4px; }}

/* ---------- Cards / chart containers ---------- */
.card {{
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 18px 20px; margin-bottom: 18px; box-shadow: var(--shadow);
  transition: background .3s ease, border-color .3s ease;
}}
.card h3 {{ margin: 0 0 12px; font-size: 14.5px; font-weight: 700; color: var(--ink-primary); }}
.chart-card {{ padding: 10px 14px 4px; }}

.chart-grid {{ display: grid; gap: 18px; margin-bottom: 4px; }}
.chart-grid.two-col {{ grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); }}

/* ---------- Insight panel ---------- */
.insight-panel {{
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 18px 22px; margin-bottom: 22px; box-shadow: var(--shadow);
}}
.insight-panel h3 {{ margin: 0 0 12px; font-size: 14.5px; }}
.insight-list {{ list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 9px; }}
.insight-item {{
  font-size: 13.5px; line-height: 1.5; color: var(--ink-secondary); display: flex; gap: 10px;
  padding: 8px 10px; border-radius: var(--radius-sm); border-left: 3px solid var(--ink-muted);
  background: var(--border);
}}
.insight-item.level-good {{ border-left-color: {pal.status_good}; }}
.insight-item.level-warning {{ border-left-color: {pal.status_warning}; }}
.insight-item.level-serious, .insight-item.level-critical {{ border-left-color: {pal.status_serious}; }}
.insight-item.level-info {{ border-left-color: var(--accent); }}
.insight-icon {{ flex-shrink: 0; }}

/* ---------- Contexto de dominio / bloques de análisis ---------- */
.badge {{
  display: inline-block; font-size: 10.5px; font-weight: 700; padding: 3px 9px; border-radius: 999px;
  background: var(--accent); color: #fff; margin-left: 8px; vertical-align: middle; letter-spacing: .02em;
}}
.section-intro {{ font-size: 13.5px; color: var(--ink-secondary); line-height: 1.6; margin: -6px 0 18px; max-width: 860px; }}
.group-heading {{
  font-size: 12.5px; font-weight: 700; color: var(--ink-muted); text-transform: uppercase;
  letter-spacing: .05em; margin: 26px 2px 12px;
}}
.block-question {{ font-size: 12.5px; color: var(--ink-muted); font-style: italic; margin: 0 0 10px; }}
.block-interpretation {{ font-size: 13.5px; line-height: 1.6; color: var(--ink-secondary); margin: 14px 2px 6px; }}

/* ---------- Tables ---------- */
.table-scroll {{ overflow-x: auto; }}
table {{ border-collapse: collapse; width: 100%; font-size: 12.5px; }}
table th, table td {{
  padding: 8px 12px; text-align: left; border-bottom: 1px solid var(--border); white-space: nowrap;
}}
table th {{
  color: var(--ink-muted); font-weight: 600; text-transform: uppercase; font-size: 10.5px;
  letter-spacing: .04em; position: sticky; top: 0; background: var(--surface);
}}
table tr:hover td {{ background: var(--border); }}

/* ---------- Footer ---------- */
.page-footer {{ text-align: center; color: var(--ink-muted); font-size: 12px; padding-top: 30px; }}

/* ---------- Scroll reveal ---------- */
.reveal {{ opacity: 0; transform: translateY(14px); transition: opacity .55s ease, transform .55s ease; }}
.reveal.in-view {{ opacity: 1; transform: translateY(0); }}

/* ---------- Responsive ---------- */
@media (max-width: 980px) {{
  .sidebar {{ transform: translateX(-100%); }}
  .content {{ margin-left: 0; padding: 24px 18px 60px; }}
}}
"""


def build_script(pal: Palette) -> str:
    return f"""
(function () {{
  var STORAGE_KEY = "eda-report-theme";
  var root = document.documentElement;
  var toggle = document.getElementById("theme-toggle");

  var THEME_CHROME = {{
    dark:  {{ font: "{pal.ink_secondary_dark}", grid: "{pal.gridline_dark}",
              line: "{pal.baseline_dark}", tick: "{pal.ink_muted}",
              hoverBg: "{pal.surface_dark}", hoverText: "{pal.ink_primary_dark}",
              titleColor: "{pal.ink_primary_dark}" }},
    light: {{ font: "{pal.ink_secondary_light}", grid: "{pal.gridline_light}",
              line: "{pal.baseline_light}", tick: "{pal.ink_muted}",
              hoverBg: "{pal.surface_light}", hoverText: "{pal.ink_primary_light}",
              titleColor: "{pal.ink_primary_light}" }}
  }};

  function restyleCharts(theme) {{
    var c = THEME_CHROME[theme];
    document.querySelectorAll(".js-plotly-plot").forEach(function (gd) {{
      try {{
        var update = {{
          "font.color": c.font,
          "title.font.color": c.titleColor,
          "xaxis.gridcolor": c.grid, "xaxis.linecolor": c.line, "xaxis.tickfont.color": c.tick,
          "yaxis.gridcolor": c.grid, "yaxis.linecolor": c.line, "yaxis.tickfont.color": c.tick,
          "legend.font.color": c.font,
          "hoverlabel.bgcolor": c.hoverBg, "hoverlabel.font.color": c.hoverText,
        }};
        Plotly.relayout(gd, update);
      }} catch (e) {{ /* figura sin ejes (p.ej. donut) -> ignorar */ }}
    }});
  }}

  function applyTheme(theme, animate) {{
    root.setAttribute("data-theme", theme);
    localStorage.setItem(STORAGE_KEY, theme);
    restyleCharts(theme);
  }}

  var saved = localStorage.getItem(STORAGE_KEY) ||
    (window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
  applyTheme(saved);

  toggle.addEventListener("click", function () {{
    var current = root.getAttribute("data-theme");
    applyTheme(current === "dark" ? "light" : "dark");
  }});

  // ---- Navegación lateral: resalta la sección visible ----
  var links = document.querySelectorAll(".nav-link");
  var sections = document.querySelectorAll(".section");
  var navObserver = new IntersectionObserver(function (entries) {{
    entries.forEach(function (entry) {{
      if (entry.isIntersecting) {{
        links.forEach(function (l) {{ l.classList.remove("active"); }});
        var active = document.querySelector('.nav-link[data-target="' + entry.target.id + '"]');
        if (active) active.classList.add("active");
      }}
    }});
  }}, {{ rootMargin: "-40% 0px -50% 0px", threshold: 0 }});
  sections.forEach(function (s) {{ navObserver.observe(s); }});

  // ---- Animación de aparición al hacer scroll ----
  var revealObserver = new IntersectionObserver(function (entries) {{
    entries.forEach(function (entry) {{
      if (entry.isIntersecting) {{
        entry.target.classList.add("in-view");
        revealObserver.unobserve(entry.target);
      }}
    }});
  }}, {{ threshold: 0.08 }});
  document.querySelectorAll(".reveal").forEach(function (el) {{ revealObserver.observe(el); }});

  // Redimensiona los gráficos Plotly al cambiar el tamaño de la ventana
  window.addEventListener("resize", function () {{
    document.querySelectorAll(".js-plotly-plot").forEach(function (gd) {{
      try {{ Plotly.Plots.resize(gd); }} catch (e) {{}}
    }});
  }});
}})();
"""
