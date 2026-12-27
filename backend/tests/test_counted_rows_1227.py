"""The file's own totals row and its exact duplicates are not data.

On 27 December 2026 a twenty-row sales file with a totals row and two exact
duplicate rows reported revenue of 1,513 when the file holds 676.50, and the
same file showed 1,513 on the dashboard, 756.50 on the analytics page and
1,513 again in the CSV export. Every reader now goes through
``app.modules.data.exclusions``, so all of them leave out the same rows and the
export cannot disagree with the screen.
"""

from __future__ import annotations

import pytest

@pytest.fixture()
def owner(session, seeded):
    from app.modules.identity.auth import create_organization, create_user

    user = create_user(
        session, email="owner@counted.test", full_name="Counted Owner", password="correct horse battery"
    )
    create_organization(session, name="Counted Co", slug="counted-co", owner=user)
    session.commit()
    return {"email": "owner@counted.test", "password": "correct horse battery"}


@pytest.fixture()
def owner_headers(api_client, owner):
    response = api_client.post(
        "/api/v1/auth/login", json={"email": owner["email"], "password": owner["password"]}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer %s" % response.json()["access_token"]}


SALES_CSV = (
    "التاريخ,المنتج,الكمية,سعر الوحدة,الإيراد,الفرع\n"
    "2026-11-01,شاي,3,10,30,الجيزة\n"
    "2026-11-01,قهوة,2,25,50,الجيزة\n"
    "07/11/2026,شاي,5,10,50,القاهرة\n"
    "2026-11-08,سكر,4,12.5,50,القاهرة\n"
    "09/11/2026,قهوة,1,25,25,الجيزة\n"
    "2026-11-10,لبن,6,8,48,الإسكندرية\n"
    "2026-11-10,شاي,2,10,20,الإسكندرية\n"
    "2026-11-01,شاي,3,10,30,الجيزة\n"  # exact duplicate of the first row
    "12/11/2026,سكر,3,12.5,37.5,الجيزة\n"
    "2026-11-13,لبن,5,8,40,القاهرة\n"
    "2026-11-13,قهوة,,25,25,القاهرة\n"
    "2026-11-14,شاي,7,10,,الجيزة\n"
    "2026-11-14,سكر,2,12.5,25,\n"
    "15/11/2026,لبن,4,8,غير متاح,الإسكندرية\n"
    "2026-11-16,قهوة,3,25,75,الجيزة\n"
    "2026-11-16,شاي,1,10,10,القاهرة\n"
    "2026-11-08,سكر,4,12.5,50,القاهرة\n"  # exact duplicate of the fourth row
    "17/11/2026,سكر,6,12.5,75,الإسكندرية\n"
    "2026-11-18,لبن,2,8,16,الجيزة\n"
    "2026-11-18,قهوة,4,25,100,القاهرة\n"
    "الإجمالي,,67,,756.5,\n"  # the file's own totals row
)

EXPECTED_REVENUE = 676.5
EXPECTED_UNITS = 60
EXPECTED_ROWS = 18


def _upload(api_client, headers):
    files = {"file": ("sales-qa.csv", SALES_CSV.encode("utf-8"), "text/csv")}
    response = api_client.post("/api/v1/data/datasets", headers=headers, files=files)
    assert response.status_code == 201, response.text
    return response.json()


def _kpis(api_client, headers, dataset_id):
    response = api_client.get(
        "/api/v1/data/datasets/%s/analytics" % dataset_id, headers=headers
    )
    assert response.status_code == 200, response.text
    return {item["code"]: item for item in response.json()["kpis"]}, response.json()


# --------------------------------------------------------------------------
# The figures
# --------------------------------------------------------------------------


def test_a_totals_row_and_duplicates_do_not_reach_the_figures(api_client, owner_headers):
    dataset = _upload(api_client, owner_headers)
    kpis, payload = _kpis(api_client, owner_headers, dataset["id"])

    assert kpis["revenue"]["value"] == pytest.approx(EXPECTED_REVENUE)
    assert kpis["units"]["value"] == pytest.approx(EXPECTED_UNITS)
    assert kpis["rows"]["value"] == EXPECTED_ROWS

    excluded = payload["excluded"]
    assert excluded["totals_rows"] == 1
    assert excluded["duplicate_rows"] == 2
    assert excluded["rows_in_file"] == 21
    assert excluded["rows_counted"] == EXPECTED_ROWS


def test_the_dashboard_counts_the_same_rows(api_client, owner_headers):
    dataset = _upload(api_client, owner_headers)
    dashboard = api_client.get(
        "/api/v1/data/datasets/%s/dashboard" % dataset["id"], headers=owner_headers
    )
    assert dashboard.status_code == 200, dashboard.text
    body = dashboard.json()
    assert body["numeric_totals"]["الإيراد"] == pytest.approx(EXPECTED_REVENUE)
    assert body["numeric_totals"]["الكمية"] == pytest.approx(EXPECTED_UNITS)
    assert body["excluded"]["totals_rows"] == 1


def test_the_grouped_query_counts_the_same_rows(api_client, owner_headers):
    dataset = _upload(api_client, owner_headers)
    response = api_client.post(
        "/api/v1/analytics/query",
        headers=owner_headers,
        json={
            "dataset_id": dataset["id"],
            "spec": {"group_by": "المنتج", "metric": "الإيراد", "aggregation": "sum"},
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    total = sum(float(item.get("value") or 0) for item in body["results"])
    assert total == pytest.approx(EXPECTED_REVENUE)
    assert body["rows_read"] == EXPECTED_ROWS


def test_the_report_export_carries_the_same_number(api_client, owner_headers):
    dataset = _upload(api_client, owner_headers)
    created = api_client.post(
        "/api/v1/reports",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "name": "QA totals"},
    )
    assert created.status_code == 201, created.text
    report_id = created.json()["id"]
    csv_body = api_client.get(
        "/api/v1/reports/%s/download.csv" % report_id, headers=owner_headers
    ).text
    revenue_line = [line for line in csv_body.splitlines() if line.startswith("revenue,")][0]
    assert float(revenue_line.split(",")[2]) == pytest.approx(EXPECTED_REVENUE)
    assert "1513" not in csv_body and "756.5" not in csv_body


# --------------------------------------------------------------------------
# The reader is told what was left out
# --------------------------------------------------------------------------


def test_the_import_report_names_the_totals_row(api_client, owner_headers):
    dataset = _upload(api_client, owner_headers)
    codes = [issue["code"] for issue in dataset["issues"]]
    assert "totals_row" in codes
    assert codes.count("duplicate_row") == 2


def test_the_rows_endpoint_marks_the_rows_it_left_out(api_client, owner_headers):
    dataset = _upload(api_client, owner_headers)
    page = api_client.get(
        "/api/v1/data/datasets/%s/rows?limit=50" % dataset["id"], headers=owner_headers
    )
    assert page.status_code == 200, page.text
    body = page.json()
    reasons = [row.get("excluded") for row in body["rows"]]
    assert reasons.count("totals") == 1
    assert reasons.count("duplicate") == 2


# --------------------------------------------------------------------------
# Arabic column names are mapped by the engine, not left to the reader
# --------------------------------------------------------------------------


def test_arabic_columns_are_mapped_automatically(api_client, owner_headers):
    dataset = _upload(api_client, owner_headers)
    detected = dataset["detected_roles"]
    assert detected.get("revenue") == "الإيراد"
    assert detected.get("units") == "الكمية"
    assert detected.get("date") == "التاريخ"
    assert detected.get("region") == "الفرع"


def test_the_dashboard_reads_the_date_column_the_engine_reads(api_client, owner_headers):
    """A date column holding two formats is "mixed", but it is still the date."""

    dataset = _upload(api_client, owner_headers)
    body = api_client.get(
        "/api/v1/data/datasets/%s/dashboard" % dataset["id"], headers=owner_headers
    ).json()
    assert body["date_column"] == "التاريخ"
    assert body["trend"], "a file with dates must draw a monthly trend"
    assert body["trend"][0]["period"] == "2026-11"
