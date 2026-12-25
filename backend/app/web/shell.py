"""One navigation component for every page.

The links live in one list, so a module is added once and appears everywhere
with the current page marked active. Each page carries a placeholder comment -
``<!--SHELL_NAV-->`` for the top navigation, ``<!--SHELL_SIDEBAR-->`` for the
overview page's sidebar - and the route fills it in when the page is served.

The rendered HTML is plain markup with ``data-i18n`` attributes, so the
existing language switch keeps translating it without knowing about this file.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

from fastapi.responses import HTMLResponse

WEB_DIR = Path(__file__).resolve().parent

NAV_PLACEHOLDER = "<!--SHELL_NAV-->"
SIDEBAR_PLACEHOLDER = "<!--SHELL_SIDEBAR-->"

# key, href, i18n key, English label
MODULES: tuple[tuple[str, str, str, str], ...] = (
    ("overview", "/app", "app.nav.overview", "Overview"),
    ("executive", "/executive", "exec.title", "Executive dashboard"),
    ("analytics", "/analytics", "builder.title", "Analytics"),
    ("planning", "/planning", "plan.title", "Planning"),
    ("reports", "/reports", "reports.title", "Reports"),
    ("quality", "/quality", "quality.title", "Data quality"),
    ("sources", "/sources", "sources.title", "Data sources"),
    ("sync", "/sync", "sync.title", "Scheduled sync"),
    ("decisions", "/decisions", "decisions.title", "Decisions"),
    ("alerts", "/alerts", "alerts.title", "Alerts"),
    ("members", "/members", "members.title", "Members"),
    ("integrations", "/integrations", "integrations.title", "Integrations"),
    ("settings", "/settings", "settings.title", "Settings"),
    ("documentation", "/docs", "nav.docs", "Documentation"),
)

# Sections inside the overview page, shown under the module links.
OVERVIEW_SECTIONS: tuple[tuple[str, str, str], ...] = (
    ("#analytics", "app.nav.analytics", "Analytics"),
    ("#forecasts", "app.nav.forecasts", "Forecasts"),
    ("#decisions", "app.nav.decisions", "Decisions"),
    ("#audit", "app.nav.audit", "Audit trail"),
)


def module_links(active: str) -> str:
    """The module links, with the current one marked active."""
    rows = []
    for key, href, i18n, label in MODULES:
        marker = ' class="active"' if key == active else ""
        rows.append(
            '      <a href="%s"%s data-i18n="%s">%s</a>'
            % (escape(href), marker, escape(i18n), escape(label))
        )
    return "\n".join(rows)


def section_links() -> str:
    rows = []
    for href, i18n, label in OVERVIEW_SECTIONS:
        rows.append(
            '      <a href="%s" data-i18n="%s">%s</a>' % (escape(href), escape(i18n), escape(label))
        )
    return "\n".join(rows)


def topbar(active: str) -> str:
    return (
        '<header class="topbar">\n'
        '  <div class="wrap topbar-inner">\n'
        '    <a class="brand" href="/app"><span class="dot"></span> DA.HEMA Intelligence</a>\n'
        '    <nav class="nav">\n'
        f"{module_links(active)}\n"
        "    </nav>\n"
        '    <div class="topbar-user">\n'
        '      <span id="who" class="muted"></span>\n'
        '      <button class="btn btn-ghost" id="lang" type="button">العربية</button>\n'
        "    </div>\n"
        "  </div>\n"
        "</header>"
    )


def sidebar(active: str) -> str:
    return (
        '<aside class="sidebar">\n'
        '    <a class="brand" href="/"><span class="dot"></span> DA.HEMA</a>\n'
        '    <nav class="nav-modules">\n'
        f"{module_links(active)}\n"
        "    </nav>\n"
        '    <nav class="nav-sections">\n'
        f"{section_links()}\n"
        "    </nav>\n"
        '    <p class="sidebar-tagline" data-i18n="app.tagline">'
        "Turn business data into smarter decisions.</p>\n"
        "  </aside>"
    )


def render(page: str, active: str) -> HTMLResponse:
    """Serve one page with the shared navigation filled in."""
    path = WEB_DIR / page
    markup = path.read_text(encoding="utf-8")
    if NAV_PLACEHOLDER in markup:
        markup = markup.replace(NAV_PLACEHOLDER, topbar(active))
    if SIDEBAR_PLACEHOLDER in markup:
        markup = markup.replace(SIDEBAR_PLACEHOLDER, sidebar(active))
    return HTMLResponse(markup)
