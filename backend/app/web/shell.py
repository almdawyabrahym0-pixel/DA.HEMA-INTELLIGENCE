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
TOPLINE_PLACEHOLDER = "<!--SHELL_TOPLINE-->"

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
    ("guide", "/guide", "nav.guide", "User guide"),
)

# Sections inside the overview page, shown under the module links on that page
# only. Forecasts and Decisions used to be sections of the overview page and now
# have pages of their own, so the two entries that pointed at them are gone: the
# anchors had no target and the links did nothing (BUG-QA-001).
OVERVIEW_SECTIONS: tuple[tuple[str, str, str], ...] = (
    ("#analytics", "app.nav.analytics", "Analytics"),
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
    # The section links are in-page anchors, so they only mean anything on the
    # page that carries those sections. On every other page they did nothing
    # when clicked (BUG-QA-001).
    sections = ""
    if active == "overview":
        sections = (
            '    <nav class="nav-sections">\n'
            f"{section_links()}\n"
            "    </nav>\n"
        )
    return (
        '<aside class="sidebar" id="sidebar">\n'
        '    <button class="btn btn-ghost drawer-close" id="drawer-close" type="button" '
        'data-i18n="app.close">Close</button>\n'
        '    <a class="brand" href="/"><span class="dot"></span> DA.HEMA</a>\n'
        '    <nav class="nav-modules">\n'
        f"{module_links(active)}\n"
        "    </nav>\n"
        + sections +
        '    <p class="sidebar-tagline" data-i18n="app.tagline">'
        "Turn business data into smarter decisions.</p>\n"
        "  </aside>"
    )


def module_label(active: str) -> str:
    """The English label of the current page, for the breadcrumb."""
    for key, _href, _i18n, label in MODULES:
        if key == active:
            return label
    return "Overview"


def module_i18n(active: str) -> str:
    """The dictionary key of the current page's name.

    The breadcrumb used to print an English word inside an Arabic page
    ("/ Overview"). It now carries the same key the sidebar uses, so the page
    name follows the language like everything else (review item 8).
    """
    for key, _href, i18n, _label in MODULES:
        if key == active:
            return i18n
    return "app.nav.overview"


def topline(active: str) -> str:
    """The bar above the content: breadcrumb, identity, language, sign out."""
    return (
        '<div class="topline">\n'
        '      <button class="btn btn-ghost menu-toggle" id="menu-toggle" type="button" '
        'aria-expanded="false" aria-controls="sidebar" data-i18n="app.menu">Menu</button>\n'
        '      <nav class="crumbs" aria-label="Breadcrumb">\n'
        '        <a href="/app">DA.HEMA</a>\n'
        '        <span class="crumb-sep">/</span>\n'
        f'        <span class="crumb-now" data-i18n="{escape(module_i18n(active))}">{escape(module_label(active))}</span>\n'
        "      </nav>\n"
        '      <div class="who">\n'
        '        <span id="who-email" dir="ltr">-</span>\n'
        '        <span class="pill" id="who-role">-</span>\n'
        '        <button class="btn btn-ghost" id="lang" type="button" style="padding:7px 13px">العربية</button>\n'
        '        <button class="btn btn-ghost" id="signout" type="button" style="padding:7px 13px" '
        'data-i18n="app.signout">Sign out</button>\n'
        "      </div>\n"
        "    </div>"
    )


def render(page: str, active: str) -> HTMLResponse:
    """Serve one page inside the one shell every signed-in page uses.

    Pages written before the shell was unified carry ``<!--SHELL_NAV-->`` where a
    horizontal navigation used to be. That placeholder now means "this page is
    part of the signed-in shell": it is removed, the page body is wrapped in the
    sidebar layout, and the same top bar the overview page has is put above it,
    so every page gets the same navigation, breadcrumb and identity block
    without any page's own markup being rewritten.
    """

    path = WEB_DIR / page
    markup = path.read_text(encoding="utf-8")

    # A page carrying both placeholders used to render the navigation twice.
    if NAV_PLACEHOLDER in markup and SIDEBAR_PLACEHOLDER in markup:
        markup = markup.replace(SIDEBAR_PLACEHOLDER, "")

    if NAV_PLACEHOLDER in markup:
        markup = markup.replace(NAV_PLACEHOLDER, "")
        markup = markup.replace(
            "<body>",
            "<body>\n<div class=\"shell\">\n" + sidebar(active) + '\n<div class="main">\n' + topline(active),
            1,
        )
        markup = markup.replace(
            "</body>",
            '</div>\n</div>\n<script src="/assets/shell.js"></script>\n</body>',
            1,
        )

    if SIDEBAR_PLACEHOLDER in markup:
        markup = markup.replace(SIDEBAR_PLACEHOLDER, sidebar(active))

    if TOPLINE_PLACEHOLDER in markup:
        markup = markup.replace(TOPLINE_PLACEHOLDER, topline(active))

    # A page carries the asset versions it was built with, so a cached copy of
    # it can keep a browser on old JavaScript after a deploy. The pages are
    # per-session HTML; nothing may cache them.
    return HTMLResponse(markup, headers={"Cache-Control": "no-store"})
