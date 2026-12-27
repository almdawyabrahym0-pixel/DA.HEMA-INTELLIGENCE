"""The money arithmetic, and a download named in Arabic.

Every case here is a defect found on the live site on 26 December 2026, kept as
a test so it cannot come back:

* gross profit subtracted the sum of a per-unit cost column instead of the
  quantity times that cost, and reported 2,007,942.10 of profit where the file
  says 1,076,743.41 (margin 98.06% instead of 52.58%);
* the purchase plan divided the sum of a per-unit cost column by the sum of the
  quantity, which turned a 287.51 unit cost into 12.87 and made a 559,844 plan
  look like 23,096.72, inside a 500,000 budget it actually breaks;
* a report named in Arabic answered 500 on all three downloads, because an HTTP
  header is latin-1 and the name went into it unchanged;
* a file with a quantity and a price but no revenue column could not be read at
  all, and the refusal said nothing a reader could act on.
"""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user

# quantity 10 at 300 a unit: the row costs 3,000, not 300.
PER_UNIT_CSV = (
    b"date,product,region,quantity,unit_price,unit_cost,stock,revenue\n"
    b"2026-01-05,Laptop,Cairo,10,500,300,1,5000\n"
)

# The same row with the cost already totalled: 3,000 is the whole line.
LINE_TOTAL_CSV = (
    b"date,product,region,quantity,unit_price,cost,stock,revenue\n"
    b"2026-01-05,Laptop,Cairo,10,500,3000,1,5000\n"
)

# No revenue column at all: revenue has to be computed from quantity and price.
NO_REVENUE_CSV = (
    b"date,product,region,quantity,unit_price,unit_cost,stock\n"
    b"2026-01-05,Laptop,Cairo,10,500,300,1\n"
)


@pytest.fixture()
def headers(api_client, session, seeded):
    user = create_user(
        session, email="money@data.test", full_name="Money Owner", password="correct horse battery"
    )
    create_organization(session, name="Money Co", slug="money-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "money@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def _upload(api_client, headers, content: bytes, name: str = "Sales") -> dict:
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=headers,
        files={"file": ("sales.csv", content, "text/csv")},
        data={"name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _kpi(payload: dict, code: str) -> dict:
    for item in payload["kpis"]:
        if item["code"] == code:
            return item
    raise AssertionError("no KPI called " + code)


def _plan(api_client, headers, dataset_id: str, budget: float = 500000, capacity: float = 1200) -> dict:
    response = api_client.post(
        "/api/v1/optimize",
        headers=headers,
        json={"dataset_id": dataset_id, "budget": budget, "capacity": capacity},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_gross_profit_counts_the_quantity_times_the_unit_cost(api_client, headers):
    dataset = _upload(api_client, headers, PER_UNIT_CSV)
    response = api_client.get(f"/api/v1/data/datasets/{dataset['id']}/analytics", headers=headers)
    assert response.status_code == 200, response.text
    payload = response.json()

    # 5,000 of revenue on a row that costs 10 x 300 = 3,000.
    assert _kpi(payload, "revenue")["value"] == 5000.0
    assert _kpi(payload, "gross_profit")["value"] == 2000.0
    assert _kpi(payload, "gross_margin")["value"] == 40.0
    formula = _kpi(payload, "gross_profit")["formula"]
    assert "quantity" in formula and "unit_cost" in formula
    assert "quantity" in _kpi(payload, "gross_profit")["columns_used"]


def test_a_cost_column_that_is_already_a_line_total_is_not_multiplied_again(api_client, headers):
    dataset = _upload(api_client, headers, LINE_TOTAL_CSV, "Totalled")
    response = api_client.get(f"/api/v1/data/datasets/{dataset['id']}/analytics", headers=headers)
    assert response.status_code == 200, response.text
    payload = response.json()
    # 5,000 minus the 3,000 the row says it cost, with no second multiplication.
    assert _kpi(payload, "gross_profit")["value"] == 2000.0
    assert _kpi(payload, "gross_margin")["value"] == 40.0


def test_the_plan_prices_a_unit_at_what_the_file_says(api_client, headers):
    dataset = _upload(api_client, headers, PER_UNIT_CSV)
    plan = _plan(api_client, headers, dataset["id"], budget=5000, capacity=100)

    assert plan["cost_basis"] == "per_unit"
    line = plan["allocation"][0]
    # 300 a unit, not 300/10.
    assert line["unit_cost"] == 300.0
    assert line["quantity"] == 9  # demand 10, stock 1
    assert plan["plan_spend"] == 2700.0
    assert plan["plan_margin"] == 1800.0


def test_a_line_total_cost_column_gives_the_same_unit_cost(api_client, headers):
    dataset = _upload(api_client, headers, LINE_TOTAL_CSV, "Totalled")
    plan = _plan(api_client, headers, dataset["id"], budget=5000, capacity=100)
    assert plan["cost_basis"] == "total"
    assert plan["allocation"][0]["unit_cost"] == 300.0
    assert plan["plan_spend"] == 2700.0


def test_a_budget_is_respected_once_the_unit_cost_is_real(api_client, headers):
    """With the real unit cost the plan cannot spend 23,096 on a 500,000 budget."""

    dataset = _upload(api_client, headers, PER_UNIT_CSV)
    plan = _plan(api_client, headers, dataset["id"], budget=1500, capacity=100)
    # 1,500 buys five units at 300; it does not buy nine at a made-up 30.
    assert plan["allocation"][0]["quantity"] == 5
    assert plan["plan_spend"] == 1500.0
    assert plan["plan_spend"] <= plan["budget"]


def test_revenue_can_be_computed_from_the_quantity_and_the_price(api_client, headers):
    dataset = _upload(api_client, headers, NO_REVENUE_CSV, "No revenue")
    # Since 27 Dec 2026 the import links the computed revenue itself, so a file
    # with a quantity and a price shows a revenue figure without anybody
    # pressing save mapping first.
    before = api_client.get(f"/api/v1/data/datasets/{dataset['id']}/analytics", headers=headers).json()
    assert _kpi(before, "revenue")["available"] is True
    assert dataset["column_roles"]["revenue"] == "quantity*unit_price"

    mapped = api_client.post(
        f"/api/v1/data/datasets/{dataset['id']}/mapping",
        headers=headers,
        json={"mapping": {"revenue": "quantity*unit_price"}},
    )
    assert mapped.status_code == 200, mapped.text
    assert mapped.json()["column_roles"]["revenue"] == "quantity*unit_price"

    after = api_client.get(f"/api/v1/data/datasets/{dataset['id']}/analytics", headers=headers).json()
    assert _kpi(after, "revenue")["available"] is True
    assert _kpi(after, "revenue")["value"] == 5000.0
    assert _kpi(after, "gross_profit")["value"] == 2000.0

    plan = _plan(api_client, headers, dataset["id"], budget=5000, capacity=100)
    assert plan["allocation"][0]["unit_cost"] == 300.0
    assert plan["plan_spend"] == 2700.0


def test_a_mapping_can_force_how_a_cost_column_is_read(api_client, headers):
    """A column called "cost" that really holds one unit's cost can say so."""

    dataset = _upload(api_client, headers, LINE_TOTAL_CSV, "Forced")
    mapped = api_client.post(
        f"/api/v1/data/datasets/{dataset['id']}/mapping",
        headers=headers,
        json={"mapping": {"cost": "unit:cost"}},
    )
    assert mapped.status_code == 200, mapped.text
    payload = api_client.get(
        f"/api/v1/data/datasets/{dataset['id']}/analytics", headers=headers
    ).json()
    # Read as one unit's cost: 5,000 - 10 x 3,000 is negative, and the formula says so.
    assert _kpi(payload, "gross_profit")["value"] == -25000.0
    assert "times" in _kpi(payload, "gross_profit")["formula"]


def test_a_report_named_in_arabic_downloads_in_every_format(api_client, headers):
    dataset = _upload(api_client, headers, PER_UNIT_CSV)
    created = api_client.post(
        "/api/v1/reports",
        headers=headers,
        json={"dataset_id": dataset["id"], "name": "تقرير QA - ديسمبر 2026"},
    )
    assert created.status_code == 201, created.text
    report_id = created.json()["id"]

    expected = {"csv": "text/csv", "xlsx": "application/vnd", "pdf": "application/pdf"}
    for fmt, media_type in expected.items():
        response = api_client.get(f"/api/v1/reports/{report_id}/download.{fmt}", headers=headers)
        assert response.status_code == 200, (fmt, response.text)
        assert media_type in response.headers["content-type"]
        assert response.content
        disposition = response.headers["content-disposition"]
        # The header is latin-1; the Arabic name travels percent-encoded, and an
        # ASCII fallback is there for anything that cannot read the second one.
        assert "filename*=UTF-8''" in disposition
        assert "%D8%AA%D9%82%D8%B1%D9%8A%D8%B1" in disposition  # "تقرير"
        disposition.encode("latin-1")  # a header that cannot be encoded is a 500
