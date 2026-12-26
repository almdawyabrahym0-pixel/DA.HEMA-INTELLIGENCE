"""The five findings from the second smoke test, each pinned by a test."""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="smoke@data.test", full_name="Smoke Owner", password="correct horse battery"
    )
    create_organization(session, name="Smoke Co", slug="smoke-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "smoke@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def _csv(rows, header="date,item,units,unit_price,cost"):
    return (header + "\n" + "\n".join(rows) + "\n").encode()


def _upload(api_client, headers, name, body):
    return api_client.post(
        "/api/v1/data/datasets",
        headers=headers,
        files={"file": (name + ".csv", body, "text/csv")},
        data={"name": name},
    ).json()


def test_a_cost_column_far_below_the_unit_price_is_read_per_unit(api_client, owner_headers):
    """A column called "cost" beside a unit price is the cost of one unit.

    Summing it raw reported 947,115 revenue and a 99.90% margin (smoke test,
    item 1).
    """
    rows = [f"2026-01-{day:02d},Tea,10,25,20" for day in range(1, 11)]
    dataset = _upload(api_client, owner_headers, "unitcost", _csv(rows))
    api_client.post(
        "/api/v1/data/datasets/%s/mapping" % dataset["id"],
        headers=owner_headers,
        json={"mapping": {"revenue": "units*unit_price", "units": "units", "cost": "cost", "sku": "item", "date": "date"}},
    )
    kpis = api_client.get(
        "/api/v1/data/datasets/%s/analytics" % dataset["id"], headers=owner_headers
    ).json()
    values = {kpi["code"]: kpi for kpi in kpis["kpis"]}
    assert values["revenue"]["value"] == 2500.0
    assert values["gross_profit"]["value"] == 500.0
    assert values["gross_margin"]["value"] == 20.0
    assert values["gross_margin"]["warning"] is None


def test_an_impossible_margin_carries_a_warning(api_client, owner_headers):
    """A margin nobody can believe is a reading mistake, and the card says so."""
    rows = [f"2026-01-{day:02d},Tea,10,25,0.2" for day in range(1, 11)]
    dataset = _upload(api_client, owner_headers, "tinytotal", _csv(rows))
    api_client.post(
        "/api/v1/data/datasets/%s/mapping" % dataset["id"],
        headers=owner_headers,
        json={"mapping": {"revenue": "units*unit_price", "units": "units", "cost": "total:cost", "sku": "item", "date": "date"}},
    )
    kpis = api_client.get(
        "/api/v1/data/datasets/%s/analytics" % dataset["id"], headers=owner_headers
    ).json()
    margin = {kpi["code"]: kpi for kpi in kpis["kpis"]}["gross_margin"]
    assert margin["warning"], "a 99.9% margin must be flagged"
    # The card sits on an Arabic page: the warning has to be Arabic there.
    api_client.cookies.set("dahema_lang", "ar")
    arabic = api_client.get(
        "/api/v1/data/datasets/%s/analytics" % dataset["id"], headers=owner_headers
    ).json()
    arabic_margin = {kpi["code"]: kpi for kpi in arabic["kpis"]}["gross_margin"]
    assert "التكلفة شكلها مقروءة غلط" in arabic_margin["warning"], arabic_margin["warning"]
    api_client.cookies.delete("dahema_lang")


def test_deleting_a_dataset_keeps_its_decisions_and_says_so(api_client, owner_headers):
    """The dialog must not promise to delete a decision it keeps (item 4)."""
    rows = [f"2026-{month:02d}-01,Tea,10,25,20,5" for month in range(1, 13)]
    dataset = _upload(
        api_client, owner_headers, "withdecision", _csv(rows, "date,item,units,unit_price,cost,stock")
    )
    api_client.post(
        "/api/v1/data/datasets/%s/mapping" % dataset["id"],
        headers=owner_headers,
        json={
            "mapping": {
                "revenue": "units*unit_price",
                "units": "units",
                "cost": "cost",
                "sku": "item",
                "stock": "stock",
                "date": "date",
            }
        },
    )
    plan = api_client.post(
        "/api/v1/optimize",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "budget": 5000, "capacity": 500},
    )
    assert plan.status_code == 200, plan.text
    decision = api_client.post(
        "/api/v1/decisions",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "title": "Plan", "summary": "From the plan", "payload": plan.json()},
    )
    assert decision.status_code == 201, decision.text
    impact = api_client.get(
        "/api/v1/data/datasets/%s/impact" % dataset["id"], headers=owner_headers
    ).json()
    assert impact["decisions"] == 1
    deleted = api_client.delete(
        "/api/v1/data/datasets/%s" % dataset["id"], headers=owner_headers
    )
    assert deleted.status_code in (200, 204), deleted.text
    listing = api_client.get("/api/v1/decisions", headers=owner_headers).json()
    rows = listing["decisions"] if isinstance(listing, dict) else listing
    kept = [row for row in rows if row.get("id") == decision.json()["id"]]
    assert kept, "the decision record must not disappear with the data"
    assert kept[0].get("dataset_id") in (None, "")
    from pathlib import Path

    labels = (Path(__file__).resolve().parents[1] / "app/web/assets/i18n.js").read_text(encoding="utf-8")
    assert "قرارات هتفضل موجودة بس من غير ربط بالملف:" in labels
    assert "قرارات متأثرة:" not in labels


def test_a_reorder_point_says_which_column_is_missing_in_arabic(api_client, owner_headers):
    """"This dataset has no item column" was English on an Arabic page (item 2)."""
    body = ("date,units,revenue\n" + "\n".join(f"2026-{m:02d}-01,5,100" for m in range(1, 7)) + "\n").encode()
    dataset = _upload(api_client, owner_headers, "noitem", body)
    api_client.cookies.set("dahema_lang", "ar")
    response = api_client.post(
        "/api/v1/optimize/reorder",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "lead_time_periods": 1, "service_level": 0.95},
    )
    api_client.cookies.clear()
    assert response.status_code in (400, 422), response.text
    message = response.json()["error"]["message"]
    assert "مفيهوش" in message and "item" not in message, message
    assert "no item" not in message.lower()


def test_arabic_indic_digits_keep_their_order():
    """A title with ١٢٢٧ printed as ٧٢٢١ in the PDF (item 5)."""
    from app.modules.reports.arabic import visual

    drawn = "".join("".join(glyph for glyph, _ in chunk) for _, chunk, _ in visual("تقرير ١٢٢٧"))
    # The font has no Arabic-Indic digit glyphs, so they print as digits, in
    # order, instead of "????" or a reversed number.
    assert drawn.startswith("1227"), drawn

def test_the_saved_basis_travels_with_the_column_and_is_read_back(api_client, owner_headers):
    """The grid saves "unit:cost"; the server reads it, and the grid must show
    the column (not "not mapped") when the page reloads."""
    rows = [f"2026-01-{day:02d},Tea,10,25,20" for day in range(1, 11)]
    dataset = _upload(api_client, owner_headers, "basisround", _csv(rows))
    saved = api_client.post(
        "/api/v1/data/datasets/%s/mapping" % dataset["id"],
        headers=owner_headers,
        json={"mapping": {"revenue": "units*unit_price", "units": "units", "cost": "unit:cost", "sku": "item", "date": "date"}},
    )
    assert saved.status_code in (200, 204), saved.text
    detail = api_client.get(
        "/api/v1/data/datasets/%s" % dataset["id"], headers=owner_headers
    ).json()
    assert (detail.get("column_roles") or {}).get("cost") == "unit:cost"
    kpis = api_client.get(
        "/api/v1/data/datasets/%s/analytics" % dataset["id"], headers=owner_headers
    ).json()
    margin = {kpi["code"]: kpi for kpi in kpis["kpis"]}["gross_margin"]
    assert margin["value"] == pytest.approx(20.0, abs=0.1)
    assert margin["warning"] is None
