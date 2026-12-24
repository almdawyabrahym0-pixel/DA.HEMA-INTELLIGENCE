"""Permission catalogue and system role definitions.

System roles are shared by every tenant (``organization_id`` is NULL) and are
seeded, not edited at runtime.
"""

from __future__ import annotations

PERMISSIONS: tuple[dict[str, str], ...] = (
    {"code": "organization.read", "module": "core", "description": "View organisation settings"},
    {"code": "organization.manage", "module": "core", "description": "Change organisation settings, branches and departments"},
    {"code": "user.read", "module": "core", "description": "View users and memberships"},
    {"code": "user.manage", "module": "core", "description": "Invite, suspend and remove users"},
    {"code": "role.manage", "module": "core", "description": "Create roles and assign permissions"},
    {"code": "audit.read", "module": "core", "description": "Read the audit trail"},
    {"code": "data.import", "module": "data", "description": "Import and map datasets"},
    {"code": "analytics.read", "module": "analytics", "description": "View dashboards and KPIs"},
    {"code": "forecast.run", "module": "forecasting", "description": "Run demand forecasts"},
    {"code": "optimization.run", "module": "optimization", "description": "Run optimisation models"},
    {"code": "inventory.write", "module": "inventory", "description": "Change inventory policy and movements"},
    {"code": "procurement.write", "module": "procurement", "description": "Create purchase plans and orders"},
    {"code": "production.write", "module": "production", "description": "Change production orders and schedules"},
    {"code": "finance.read", "module": "finance", "description": "View cost, margin and cash figures"},
    {"code": "decision.read", "module": "decisions", "description": "View recommendations and decisions"},
    {"code": "decision.approve", "module": "decisions", "description": "Approve or reject a recommendation"},
)

_READ_ONLY = ("organization.read", "user.read", "analytics.read", "finance.read", "decision.read")

SYSTEM_ROLES: dict[str, dict[str, object]] = {
    "owner": {
        "name": "Organisation Owner",
        "description": "Full control of one organisation.",
        "permissions": tuple(p["code"] for p in PERMISSIONS),
    },
    "administrator": {
        "name": "Administrator",
        "description": "Manages users, roles and data, but not ownership.",
        "permissions": tuple(
            p["code"] for p in PERMISSIONS if p["code"] != "organization.manage"
        ),
    },
    "executive": {
        "name": "Executive",
        "description": "Reads everything and approves decisions.",
        "permissions": _READ_ONLY + ("audit.read", "decision.approve"),
    },
    "manager": {
        "name": "Manager",
        "description": "Runs a function: data, inventory, procurement and production.",
        "permissions": _READ_ONLY
        + ("data.import", "forecast.run", "inventory.write", "procurement.write", "production.write"),
    },
    "analyst": {
        "name": "Analyst",
        "description": "Prepares data and models, does not change operations.",
        "permissions": _READ_ONLY + ("data.import", "forecast.run", "optimization.run"),
    },
    "operational_user": {
        "name": "Operational User",
        "description": "Records operational movements.",
        "permissions": _READ_ONLY + ("inventory.write", "production.write"),
    },
    "viewer": {
        "name": "Viewer",
        "description": "Read-only access.",
        "permissions": _READ_ONLY,
    },
}
