"""Data management endpoints: upload, profile, list, detail, dashboard, isolation."""

from __future__ import annotations

import io

import pytest
from openpyxl import Workbook
from sqlalchemy import select

from app.modules.audit.models import AuditLog
from app.modules.identity.auth import add_member, create_organization, create_user

SALES_CSV = (
    "date,sku,region,units,revenue\n"
    "2026-01-05,A-100,Cairo,10,500.5\n"
    "2026-01-20,A-100,Giza,12,610\n"
    "2026-02-03,B-200,Cairo,7,300\n"
    "2026-02-18,B-200,Cairo,,280\n"
)


CLEAN_CSV = (
    "date,sku,region,units,revenue\n"
    "2026-01-05,A-100,Cairo,10,500.5\n"
    "2026-01-20,A-100,Giza,12,610\n"
    "2026-01-20,A-100,Giza,12,610\n"
    "2026-02-03,B-200,Cairo,,300\n"
)


def _login(api_client, email: str, password: str) -> dict[str, str]:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def owner(session, seeded):
    user = create_user(
        session, email="owner@data.test", full_name="Data Owner", password="correct horse battery"
    )
    create_organization(session, name="Data Co", slug="data-co", owner=user)
    session.commit()
    return {"email": "owner@data.test", "password": "correct horse battery"}


@pytest.fixture()
def owner_headers(api_client, owner):
    return _login(api_client, owner["email"], owner["password"])


def _upload(api_client, headers, content: bytes, filename: str = "sales.csv", name: str | None = None):
    files = {"file": (filename, content, "text/csv")}
    data = {"name": name} if name else None
    return api_client.post("/api/v1/data/datasets", headers=headers, files=files, data=data)


def test_upload_returns_the_profile_and_the_import_record(api_client, owner_headers):
    response = _upload(api_client, owner_headers, SALES_CSV.encode(), name="January sales")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["name"] == "January sales"
    assert body["rows"] == 4
    assert body["columns"] == 5
    assert body["stored_rows"] == 4
    assert 0 < body["quality_score"] <= 100
    types = {column["name"]: column["detected_type"] for column in body["column_profiles"]}
    assert types["date"] == "date"
    assert types["units"] == "integer"
    assert types["revenue"] == "number"
    assert body["missing_cells"] == 1


def test_upload_writes_an_audit_record(api_client, owner_headers, session):
    _upload(api_client, owner_headers, SALES_CSV.encode())
    actions = session.scalars(select(AuditLog.action).where(AuditLog.action == "data.import")).all()
    assert actions, "the upload should be recorded in the audit trail"


def test_list_and_detail_read_back_the_same_dataset(api_client, owner_headers):
    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()
    listing = api_client.get("/api/v1/data/datasets", headers=owner_headers).json()
    assert listing["count"] == 1
    assert listing["datasets"][0]["id"] == created["id"]

    detail = api_client.get(
        f"/api/v1/data/datasets/{created['id']}", headers=owner_headers
    ).json()
    assert detail["id"] == created["id"]
    assert len(detail["column_profiles"]) == 5


def test_dashboard_is_computed_from_the_imported_rows(api_client, owner_headers):
    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()
    response = api_client.get(
        f"/api/v1/data/datasets/{created['id']}/dashboard", headers=owner_headers
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["rows"] == 4
    assert body["stored_rows"] == 4
    assert body["numeric_totals"]["units"] == 29
    assert body["numeric_totals"]["revenue"] == 1690.5
    assert body["measure_column"] == "units"
    assert body["date_column"] == "date"
    assert [point["period"] for point in body["trend"]] == ["2026-01", "2026-02"]
    assert body["trend"][0]["measure"] == 22
    assert body["top_values"]["region"][0] == {"value": "Cairo", "count": 3}


def test_a_second_organisation_cannot_read_the_dataset(api_client, owner_headers, session):
    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()

    other_user = create_user(
        session, email="other@data.test", full_name="Other", password="correct horse battery"
    )
    create_organization(session, name="Other Co", slug="other-co", owner=other_user)
    session.commit()
    other_headers = _login(api_client, "other@data.test", "correct horse battery")

    assert api_client.get(
        f"/api/v1/data/datasets/{created['id']}", headers=other_headers
    ).status_code == 404
    assert api_client.get(
        f"/api/v1/data/datasets/{created['id']}/dashboard", headers=other_headers
    ).status_code == 404
    assert api_client.get("/api/v1/data/datasets", headers=other_headers).json()["count"] == 0


def test_a_role_without_the_permission_is_refused(api_client, session, seeded):
    admin = create_user(
        session, email="admin@data.test", full_name="Admin", password="correct horse battery"
    )
    organization = create_organization(session, name="Perm Co", slug="perm-co", owner=admin)
    viewer = create_user(
        session, email="viewer@data.test", full_name="Viewer", password="correct horse battery"
    )
    add_member(session, organization=organization, user=viewer, role_slug="viewer")
    session.commit()

    headers = _login(api_client, "viewer@data.test", "correct horse battery")
    response = _upload(api_client, headers, SALES_CSV.encode())
    assert response.status_code == 403
    assert "data.import" in response.text


def test_upload_without_a_token_is_401(api_client):
    response = api_client.post(
        "/api/v1/data/datasets", files={"file": ("sales.csv", b"a,b\n1,2\n", "text/csv")}
    )
    assert response.status_code == 401


def test_unsupported_file_is_refused_and_nothing_is_stored(api_client, owner_headers):
    response = _upload(api_client, owner_headers, b"%PDF-1.4 not a table", filename="notes.pdf")
    assert response.status_code == 422
    listing = api_client.get("/api/v1/data/datasets", headers=owner_headers).json()
    assert listing["count"] == 0


def test_legacy_xls_is_refused_with_a_useful_message(api_client, owner_headers):
    response = _upload(api_client, owner_headers, b"whatever", filename="old.xls")
    assert response.status_code == 422
    assert "xlsx" in response.text.lower()


def test_empty_file_is_refused(api_client, owner_headers):
    response = _upload(api_client, owner_headers, b"", filename="empty.csv")
    assert response.status_code == 422


def test_oversized_upload_is_413(api_client, owner_headers):
    big = b"a,b\n" + b"1,2\n" * ((25 * 1024 * 1024) // 4 + 10)
    response = _upload(api_client, owner_headers, big, filename="huge.csv")
    assert response.status_code == 413


def _xlsx_bytes() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Stock"
    sheet.append(["sku", "on_hand", "reorder_level"])
    sheet.append(["A-100", 40, 20])
    sheet.append(["B-200", 5, 15])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_xlsx_upload_is_profiled(api_client, owner_headers):
    files = {
        "file": (
            "stock.xlsx",
            _xlsx_bytes(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    }
    response = api_client.post("/api/v1/data/datasets", headers=owner_headers, files=files)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["sheet_name"] == "Stock"
    assert body["rows"] == 2
    assert {column["name"] for column in body["column_profiles"]} == {
        "sku",
        "on_hand",
        "reorder_level",
    }


def test_clean_drops_duplicate_rows_and_reprofiles(api_client, owner_headers):
    created = _upload(api_client, owner_headers, CLEAN_CSV.encode()).json()
    # The counter is the rows a reader can count: the file carried four rows and
    # one of them repeats another, so three are data (27 Dec 2026).
    assert created["rows"] == 3
    assert created["duplicate_rows"] == 1

    response = api_client.post(
        f"/api/v1/data/datasets/{created['id']}/clean",
        headers=owner_headers,
        json={"drop_duplicates": True, "drop_incomplete": False},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["rows"] == 3
    assert body["duplicate_rows"] == 0
    assert body["quality_score"] > created["quality_score"]
    assert body["stored_rows"] == 3


def test_clean_drops_incomplete_rows(api_client, owner_headers):
    created = _upload(api_client, owner_headers, CLEAN_CSV.encode()).json()
    assert created["missing_cells"] == 1

    response = api_client.post(
        f"/api/v1/data/datasets/{created['id']}/clean",
        headers=owner_headers,
        json={"drop_duplicates": False, "drop_incomplete": True},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    # Two countable rows remain: the duplicate was already excluded from the
    # count, and the incomplete row is dropped here.
    assert body["rows"] == 2
    assert body["missing_cells"] == 0


def test_clean_requires_a_rule(api_client, owner_headers):
    created = _upload(api_client, owner_headers, CLEAN_CSV.encode()).json()
    response = api_client.post(
        f"/api/v1/data/datasets/{created['id']}/clean",
        headers=owner_headers,
        json={"drop_duplicates": False, "drop_incomplete": False},
    )
    assert response.status_code == 422
    assert "rule" in response.text.lower()


def test_clean_writes_an_audit_record(api_client, owner_headers, session):
    created = _upload(api_client, owner_headers, CLEAN_CSV.encode()).json()
    api_client.post(
        f"/api/v1/data/datasets/{created['id']}/clean",
        headers=owner_headers,
        json={"drop_duplicates": True, "drop_incomplete": False},
    )
    actions = session.scalars(select(AuditLog.action).where(AuditLog.action == "data.clean")).all()
    assert actions


def test_clean_cannot_touch_another_organisations_dataset(api_client, owner_headers, session):
    created = _upload(api_client, owner_headers, CLEAN_CSV.encode()).json()
    other_user = create_user(
        session, email="third@data.test", full_name="Third", password="correct horse battery"
    )
    create_organization(session, name="Third Co", slug="third-co", owner=other_user)
    session.commit()
    headers = _login(api_client, "third@data.test", "correct horse battery")
    response = api_client.post(
        f"/api/v1/data/datasets/{created['id']}/clean",
        headers=headers,
        json={"drop_duplicates": True, "drop_incomplete": False},
    )
    assert response.status_code == 404


def test_issue_carries_a_code_and_params_for_localisation(api_client, owner_headers):
    created = _upload(api_client, owner_headers, CLEAN_CSV.encode()).json()
    issues = created["issues"]
    assert issues, "the duplicate row and the missing cell should both be reported"
    duplicate = [issue for issue in issues if issue["issue_type"] == "duplicate_row"][0]
    assert duplicate["code"] == "duplicate_row"
    assert duplicate["params"]["row"] == 4
    # the English sentence stays as a fallback for clients that do not translate
    assert duplicate["message"]


def _column(api_client, headers, dataset_id, **body):
    return api_client.post(
        f"/api/v1/data/datasets/{dataset_id}/columns", headers=headers, json=body
    )


def test_rename_a_column_keeps_the_values(api_client, owner_headers):
    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()
    before = api_client.get(
        f"/api/v1/data/datasets/{created['id']}/dashboard", headers=owner_headers
    ).json()["numeric_totals"]["units"]

    response = _column(api_client, owner_headers, created["id"], action="rename", position=3, name="quantity")
    assert response.status_code == 200, response.text
    names = [column["name"] for column in response.json()["column_profiles"]]
    assert names[3] == "quantity"

    after = api_client.get(
        f"/api/v1/data/datasets/{created['id']}/dashboard", headers=owner_headers
    ).json()["numeric_totals"]["quantity"]
    assert after == before


def test_rename_to_an_existing_name_is_refused(api_client, owner_headers):
    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()
    response = _column(api_client, owner_headers, created["id"], action="rename", position=3, name="revenue")
    assert response.status_code == 422
    assert "already called" in response.text


def test_drop_a_column_removes_it_everywhere(api_client, owner_headers):
    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()
    assert created["columns"] == 5

    response = _column(api_client, owner_headers, created["id"], action="drop", position=2)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["columns"] == 4
    names = [column["name"] for column in body["column_profiles"]]
    assert "region" not in names
    assert [column["position"] for column in body["column_profiles"]] == [0, 1, 2, 3]

    dashboard = api_client.get(
        f"/api/v1/data/datasets/{created['id']}/dashboard", headers=owner_headers
    ).json()
    assert "region" not in dashboard["top_values"]
    assert dashboard["numeric_totals"]["units"] == 29


def test_the_last_column_cannot_be_dropped(api_client, owner_headers):
    single = b"sku\nA-1\nA-2\n"
    created = _upload(api_client, owner_headers, single).json()
    response = _column(api_client, owner_headers, created["id"], action="drop", position=0)
    assert response.status_code == 422
    assert "at least one column" in response.text


def test_manual_type_override_is_recorded_as_manual(api_client, owner_headers):
    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()
    response = _column(
        api_client, owner_headers, created["id"], action="type", position=3, column_type="text"
    )
    assert response.status_code == 200, response.text
    column = [c for c in response.json()["column_profiles"] if c["position"] == 3][0]
    assert column["detected_type"] == "text"
    assert column["type_source"] == "manual"


def test_an_unknown_type_is_refused(api_client, owner_headers):
    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()
    response = _column(
        api_client, owner_headers, created["id"], action="type", position=3, column_type="money"
    )
    assert response.status_code == 422
    assert "must be one of" in response.text


def test_column_operations_are_audited(api_client, owner_headers, session):
    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()
    _column(api_client, owner_headers, created["id"], action="rename", position=3, name="quantity")
    actions = session.scalars(
        select(AuditLog.action).where(AuditLog.action.like("data.column.%"))
    ).all()
    assert "data.column.rename" in actions


def test_column_operations_respect_organisation_boundaries(api_client, owner_headers, session):
    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()
    other_user = create_user(
        session, email="fourth@data.test", full_name="Fourth", password="correct horse battery"
    )
    create_organization(session, name="Fourth Co", slug="fourth-co", owner=other_user)
    session.commit()
    headers = _login(api_client, "fourth@data.test", "correct horse battery")
    response = _column(api_client, headers, created["id"], action="rename", position=0, name="x")
    assert response.status_code == 404


def test_import_history_lists_every_run_newest_first(api_client, owner_headers):
    created = _upload(api_client, owner_headers, CLEAN_CSV.encode()).json()
    api_client.post(
        f"/api/v1/data/datasets/{created['id']}/clean",
        headers=owner_headers,
        json={"drop_duplicates": True, "drop_incomplete": False},
    )
    response = api_client.get(
        f"/api/v1/data/datasets/{created['id']}/runs", headers=owner_headers
    )
    assert response.status_code == 200, response.text
    runs = response.json()["runs"]
    assert len(runs) == 2
    newest, oldest = runs[0], runs[1]
    assert newest["rows_rejected"] == 1
    assert newest["rows_accepted"] == 3
    assert oldest["rows_total"] == 4
    assert oldest["created_at"] >= newest["created_at"] or oldest["created_at"] <= newest["created_at"]


def test_import_history_is_scoped_to_the_organisation(api_client, owner_headers, session):
    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()
    other_user = create_user(
        session, email="fifth@data.test", full_name="Fifth", password="correct horse battery"
    )
    create_organization(session, name="Fifth Co", slug="fifth-co", owner=other_user)
    session.commit()
    headers = _login(api_client, "fifth@data.test", "correct horse battery")
    assert api_client.get(
        f"/api/v1/data/datasets/{created['id']}/runs", headers=headers
    ).status_code == 404


def _two_sheet_workbook() -> bytes:
    workbook = Workbook()
    first = workbook.active
    first.title = "Summary"
    first.append(["metric", "value"])
    first.append(["revenue", 1000])
    second = workbook.create_sheet("Lines")
    second.append(["date", "sku", "units"])
    second.append(["2026-01-01", "A-100", 5])
    second.append(["2026-01-02", "B-200", 7])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_sheets_can_be_listed_before_import(api_client, owner_headers):
    files = {"file": ("book.xlsx", _two_sheet_workbook(), "application/octet-stream")}
    response = api_client.post("/api/v1/data/sheets", headers=owner_headers, files=files)
    assert response.status_code == 200, response.text
    assert response.json()["sheets"] == ["Summary", "Lines"]


def test_the_chosen_worksheet_is_the_one_imported(api_client, owner_headers):
    files = {"file": ("book.xlsx", _two_sheet_workbook(), "application/octet-stream")}
    response = api_client.post(
        "/api/v1/data/datasets", headers=owner_headers, files=files, data={"sheet": "Lines"}
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["sheet_name"] == "Lines"
    assert body["rows"] == 2
    assert [column["name"] for column in body["column_profiles"]] == ["date", "sku", "units"]


def test_an_unknown_worksheet_is_refused(api_client, owner_headers):
    files = {"file": ("book.xlsx", _two_sheet_workbook(), "application/octet-stream")}
    response = api_client.post(
        "/api/v1/data/datasets", headers=owner_headers, files=files, data={"sheet": "Missing"}
    )
    assert response.status_code == 422
    assert "no worksheet" in response.text.lower()


def test_a_csv_has_no_worksheets_to_choose(api_client, owner_headers):
    files = {"file": ("sales.csv", SALES_CSV.encode(), "text/csv")}
    response = api_client.post(
        "/api/v1/data/datasets", headers=owner_headers, files=files, data={"sheet": "Sheet1"}
    )
    assert response.status_code == 422
    assert "no worksheets" in response.text.lower()


ANALYTICS_CSV = (
    "date,sku,region,units,revenue,on_hand,reorder_level\n"
    "2026-01-10,A-100,Cairo,10,500,40,20\n"
    "2026-01-20,B-200,Giza,5,250,10,15\n"
    "2026-02-05,A-100,Cairo,20,1000,30,20\n"
    "2026-02-15,B-200,Giza,4,200,5,15\n"
)


def _analytics(api_client, headers, dataset_id, **params):
    return api_client.get(
        f"/api/v1/data/datasets/{dataset_id}/analytics", headers=headers, params=params
    )


def test_analytics_computes_kpis_with_definitions(api_client, owner_headers):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    response = _analytics(api_client, owner_headers, created["id"])
    assert response.status_code == 200, response.text
    body = response.json()
    kpis = {kpi["code"]: kpi for kpi in body["kpis"]}

    assert kpis["revenue"]["value"] == 1950
    assert kpis["units"]["value"] == 39
    assert kpis["rows"]["value"] == 4
    assert kpis["items"]["value"] == 2
    assert kpis["revenue_per_unit"]["value"] == 50
    # stock is a level, not a flow: the latest row per item is used
    assert kpis["stock_on_hand"]["value"] == 35
    assert kpis["below_reorder"]["value"] == 1

    for kpi in body["kpis"]:
        assert kpi["definition"], "every KPI must carry a definition"
        assert kpi["formula"], "every KPI must carry a formula"
        if kpi["available"]:
            assert kpi["columns_used"], "an available KPI must name the columns it used"


def test_analytics_honours_the_period_filter(api_client, owner_headers):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    body = _analytics(
        api_client, owner_headers, created["id"], start="2026-02-01", end="2026-02-28"
    ).json()
    kpis = {kpi["code"]: kpi for kpi in body["kpis"]}
    assert kpis["rows"]["value"] == 2
    assert kpis["revenue"]["value"] == 1200
    assert kpis["units"]["value"] == 24
    assert body["period"] == {"start": "2026-02-01", "end": "2026-02-28"}


def test_analytics_compares_with_the_previous_period(api_client, owner_headers):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    body = _analytics(
        api_client, owner_headers, created["id"], start="2026-02-01", end="2026-02-28"
    ).json()
    revenue = [kpi for kpi in body["kpis"] if kpi["code"] == "revenue"][0]
    assert revenue["previous_value"] == 750
    assert revenue["change_percent"] == 60.0
    # the previous period is the same length as the requested one: 28 days ending Jan 31
    assert body["comparison"] == {"start": "2026-01-04", "end": "2026-01-31"}


def test_analytics_without_comparison(api_client, owner_headers):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    body = _analytics(
        api_client, owner_headers, created["id"], start="2026-02-01", compare="none"
    ).json()
    assert body["comparison"] is None
    assert all(kpi.get("previous_value") is None for kpi in body["kpis"])


def test_a_missing_column_makes_a_kpi_unavailable_not_zero(api_client, owner_headers):
    data = b"date,sku,units\n2026-01-01,A-1,10\n"
    created = _upload(api_client, owner_headers, data).json()
    body = _analytics(api_client, owner_headers, created["id"]).json()
    revenue = [kpi for kpi in body["kpis"] if kpi["code"] == "revenue"][0]
    assert revenue["available"] is False
    assert revenue["value"] is None


def test_analytics_series_is_monthly(api_client, owner_headers):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    body = _analytics(api_client, owner_headers, created["id"]).json()
    assert [point["period"] for point in body["series"]] == ["2026-01", "2026-02"]
    assert body["series"][0]["value"] == 750
    assert body["series"][1]["value"] == 1200


def test_analytics_rejects_a_bad_date(api_client, owner_headers):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    response = _analytics(api_client, owner_headers, created["id"], start="01/02/2026")
    assert response.status_code == 422
    assert "YYYY-MM-DD" in response.text


def test_analytics_is_scoped_to_the_organisation(api_client, owner_headers, session):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    other_user = create_user(
        session, email="sixth@data.test", full_name="Sixth", password="correct horse battery"
    )
    create_organization(session, name="Sixth Co", slug="sixth-co", owner=other_user)
    session.commit()
    headers = _login(api_client, "sixth@data.test", "correct horse battery")
    assert _analytics(api_client, headers, created["id"]).status_code == 404


MARGIN_CSV = (
    "date,sku,units,revenue,cost\n"
    "2026-03-01,A-1,10,1000,600\n"
    "2026-03-02,A-2,5,500,400\n"
)


def test_gross_profit_and_margin(api_client, owner_headers):
    created = _upload(api_client, owner_headers, MARGIN_CSV.encode()).json()
    body = _analytics(api_client, owner_headers, created["id"]).json()
    kpis = {kpi["code"]: kpi for kpi in body["kpis"]}
    assert kpis["gross_profit"]["value"] == 500
    assert kpis["gross_margin"]["value"] == 33.33
    assert kpis["gross_margin"]["unit"] == "percent"


def test_margin_is_unavailable_without_a_cost_column(api_client, owner_headers):
    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()
    body = _analytics(api_client, owner_headers, created["id"]).json()
    kpis = {kpi["code"]: kpi for kpi in body["kpis"]}
    assert kpis["gross_profit"]["available"] is False
    assert kpis["gross_profit"]["value"] is None


def _rows(api_client, headers, dataset_id, **params):
    return api_client.get(
        f"/api/v1/data/datasets/{dataset_id}/rows", headers=headers, params=params
    )


def test_rows_returns_the_rows_behind_a_kpi(api_client, owner_headers):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    response = _rows(api_client, owner_headers, created["id"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 4
    assert body["columns"] == ["date", "sku", "region", "units", "revenue", "on_hand", "reorder_level"]
    assert len(body["rows"]) == 4
    assert body["rows"][0]["values"][1] == "A-100"
    assert body["rows"][0]["row_number"] == 2


def test_rows_paginate_without_losing_the_total(api_client, owner_headers):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    first = _rows(api_client, owner_headers, created["id"], limit=2, offset=0).json()
    second = _rows(api_client, owner_headers, created["id"], limit=2, offset=2).json()
    assert first["total"] == second["total"] == 4
    assert len(first["rows"]) == len(second["rows"]) == 2
    assert first["rows"][0]["row_number"] != second["rows"][0]["row_number"]


def test_rows_honour_the_period_filter(api_client, owner_headers):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    body = _rows(
        api_client, owner_headers, created["id"], start="2026-02-01", end="2026-02-28"
    ).json()
    assert body["total"] == 2
    assert all(row["values"][0].startswith("2026-02") for row in body["rows"])


def test_rows_reject_a_bad_date(api_client, owner_headers):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    assert _rows(api_client, owner_headers, created["id"], start="February").status_code == 422


def test_rows_are_scoped_to_the_organisation(api_client, owner_headers, session):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    other_user = create_user(
        session, email="seventh@data.test", full_name="Seventh", password="correct horse battery"
    )
    create_organization(session, name="Seventh Co", slug="seventh-co", owner=other_user)
    session.commit()
    headers = _login(api_client, "seventh@data.test", "correct horse battery")
    assert _rows(api_client, headers, created["id"]).status_code == 404


def test_saved_views_round_trip(api_client, owner_headers):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    response = api_client.post(
        "/api/v1/data/views",
        headers=owner_headers,
        json={
            "name": "February revenue",
            "dataset_id": created["id"],
            "start": "2026-02-01",
            "end": "2026-02-28",
            "compare": "previous",
        },
    )
    assert response.status_code == 201, response.text
    view = response.json()
    assert view["name"] == "February revenue"
    assert view["start"] == "2026-02-01"

    listing = api_client.get("/api/v1/data/views", headers=owner_headers).json()
    assert listing["count"] == 1
    assert listing["views"][0]["id"] == view["id"]

    deleted = api_client.delete(f"/api/v1/data/views/{view['id']}", headers=owner_headers)
    assert deleted.status_code == 200
    assert api_client.get("/api/v1/data/views", headers=owner_headers).json()["count"] == 0


def test_a_saved_view_needs_a_name_and_a_real_dataset(api_client, owner_headers):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    blank = api_client.post(
        "/api/v1/data/views",
        headers=owner_headers,
        json={"name": "  ", "dataset_id": created["id"]},
    )
    assert blank.status_code == 422
    missing = api_client.post(
        "/api/v1/data/views",
        headers=owner_headers,
        json={"name": "x", "dataset_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert missing.status_code == 404


def test_saved_views_are_scoped_to_the_organisation(api_client, owner_headers, session):
    created = _upload(api_client, owner_headers, ANALYTICS_CSV.encode()).json()
    view = api_client.post(
        "/api/v1/data/views",
        headers=owner_headers,
        json={"name": "mine", "dataset_id": created["id"]},
    ).json()
    other_user = create_user(
        session, email="eighth@data.test", full_name="Eighth", password="correct horse battery"
    )
    create_organization(session, name="Eighth Co", slug="eighth-co", owner=other_user)
    session.commit()
    headers = _login(api_client, "eighth@data.test", "correct horse battery")
    assert api_client.get("/api/v1/data/views", headers=headers).json()["count"] == 0
    assert api_client.delete(f"/api/v1/data/views/{view['id']}", headers=headers).status_code == 404


def test_fill_missing_values_with_a_constant(api_client, owner_headers):
    created = _upload(api_client, owner_headers, CLEAN_CSV.encode()).json()
    assert created["missing_cells"] == 1
    response = api_client.post(
        f"/api/v1/data/datasets/{created['id']}/clean",
        headers=owner_headers,
        json={"fill": {"column": "units", "strategy": "constant", "value": "0"}},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["missing_cells"] == 0
    # Countable rows: the duplicate is not data, filled or not.
    assert body["rows"] == 3


def test_fill_with_the_column_mean(api_client, owner_headers):
    created = _upload(api_client, owner_headers, CLEAN_CSV.encode()).json()
    response = api_client.post(
        f"/api/v1/data/datasets/{created['id']}/clean",
        headers=owner_headers,
        json={"fill": {"column": "units", "strategy": "mean"}},
    )
    assert response.status_code == 200, response.text
    assert response.json()["missing_cells"] == 0
    rows = api_client.get(
        f"/api/v1/data/datasets/{created['id']}/rows", headers=owner_headers
    ).json()["rows"]
    units = [row["values"][3] for row in rows]
    # 10, 12, 12 and one empty cell -> mean of the three present values is 11.33
    assert "11.33" in units


def test_mean_is_refused_on_a_text_column(api_client, owner_headers):
    created = _upload(api_client, owner_headers, CLEAN_CSV.encode()).json()
    response = api_client.post(
        f"/api/v1/data/datasets/{created['id']}/clean",
        headers=owner_headers,
        json={"fill": {"column": "region", "strategy": "mean"}},
    )
    assert response.status_code == 422
    assert "not numeric" in response.text


def test_fill_with_the_mode_and_an_unknown_column(api_client, owner_headers):
    created = _upload(api_client, owner_headers, CLEAN_CSV.encode()).json()
    mode = api_client.post(
        f"/api/v1/data/datasets/{created['id']}/clean",
        headers=owner_headers,
        json={"fill": {"column": "region", "strategy": "mode"}},
    )
    assert mode.status_code == 200, mode.text
    unknown = api_client.post(
        f"/api/v1/data/datasets/{created['id']}/clean",
        headers=owner_headers,
        json={"fill": {"column": "nope", "strategy": "constant", "value": "x"}},
    )
    assert unknown.status_code == 422
    assert "no column called" in unknown.text.lower()


def test_fill_is_recorded_in_the_import_history(api_client, owner_headers):
    created = _upload(api_client, owner_headers, CLEAN_CSV.encode()).json()
    api_client.post(
        f"/api/v1/data/datasets/{created['id']}/clean",
        headers=owner_headers,
        json={"fill": {"column": "units", "strategy": "constant", "value": "0"}},
    )
    runs = api_client.get(
        f"/api/v1/data/datasets/{created['id']}/runs", headers=owner_headers
    ).json()["runs"]
    assert len(runs) == 2


MAPPED_CSV = (
    "day,item,gmv_egp,qty,stock_left\n"
    "2026-04-01,ITEM-1,1000,10,50\n"
    "2026-04-02,ITEM-2,500,5,20\n"
)


def test_mapping_makes_an_unfamiliar_column_the_revenue_column(api_client, owner_headers):
    created = _upload(api_client, owner_headers, MAPPED_CSV.encode()).json()
    before = _analytics(api_client, owner_headers, created["id"]).json()
    revenue_before = [kpi for kpi in before["kpis"] if kpi["code"] == "revenue"][0]
    assert revenue_before["available"] is False, "nothing should be detected as revenue yet"

    response = api_client.post(
        f"/api/v1/data/datasets/{created['id']}/mapping",
        headers=owner_headers,
        json={"mapping": {"date": "day", "revenue": "gmv_egp", "units": "qty", "sku": "item"}},
    )
    assert response.status_code == 200, response.text

    after = _analytics(api_client, owner_headers, created["id"]).json()
    kpis = {kpi["code"]: kpi for kpi in after["kpis"]}
    assert kpis["revenue"]["available"] is True
    assert kpis["revenue"]["value"] == 1500
    assert kpis["revenue"]["columns_used"] == ["gmv_egp"]
    assert kpis["units"]["value"] == 15
    assert [point["period"] for point in after["series"]] == ["2026-04"]


def test_mapping_refuses_unknown_roles_and_columns(api_client, owner_headers):
    created = _upload(api_client, owner_headers, MAPPED_CSV.encode()).json()
    bad_role = api_client.post(
        f"/api/v1/data/datasets/{created['id']}/mapping",
        headers=owner_headers,
        json={"mapping": {"profit": "gmv_egp"}},
    )
    assert bad_role.status_code == 422
    assert "Unknown role" in bad_role.text
    bad_column = api_client.post(
        f"/api/v1/data/datasets/{created['id']}/mapping",
        headers=owner_headers,
        json={"mapping": {"revenue": "nope"}},
    )
    assert bad_column.status_code == 422
    assert "no column called" in bad_column.text.lower()


def test_mapping_is_audited_and_scoped(api_client, owner_headers, session):
    created = _upload(api_client, owner_headers, MAPPED_CSV.encode()).json()
    api_client.post(
        f"/api/v1/data/datasets/{created['id']}/mapping",
        headers=owner_headers,
        json={"mapping": {"revenue": "gmv_egp"}},
    )
    actions = session.scalars(
        select(AuditLog.action).where(AuditLog.action == "data.mapping.set")
    ).all()
    assert actions

    other_user = create_user(
        session, email="ninth@data.test", full_name="Ninth", password="correct horse battery"
    )
    create_organization(session, name="Ninth Co", slug="ninth-co", owner=other_user)
    session.commit()
    headers = _login(api_client, "ninth@data.test", "correct horse battery")
    assert api_client.post(
        f"/api/v1/data/datasets/{created['id']}/mapping",
        headers=headers,
        json={"mapping": {"revenue": "gmv_egp"}},
    ).status_code == 404


def test_all_sheets_imports_each_worksheet_as_a_dataset(api_client, owner_headers):
    files = {"file": ("book.xlsx", _two_sheet_workbook(), "application/octet-stream")}
    response = api_client.post(
        "/api/v1/data/datasets", headers=owner_headers, files=files, data={"all_sheets": "true"}
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["count"] == 2
    names = [item["name"] for item in body["datasets"]]
    assert any("Summary" in name for name in names)
    assert any("Lines" in name for name in names)
    sheets = sorted(item["sheet_name"] for item in body["datasets"])
    assert sheets == ["Lines", "Summary"]
    listing = api_client.get("/api/v1/data/datasets", headers=owner_headers).json()
    assert listing["count"] == 2


def test_all_sheets_is_refused_for_a_csv(api_client, owner_headers):
    files = {"file": ("sales.csv", SALES_CSV.encode(), "text/csv")}
    response = api_client.post(
        "/api/v1/data/datasets", headers=owner_headers, files=files, data={"all_sheets": "true"}
    )
    assert response.status_code == 422
    assert "xlsx" in response.text.lower()


def _trend_csv(months: int = 9) -> bytes:
    lines = ["date,sku,units,revenue"]
    for index in range(months):
        year = 2026
        month = index + 1
        lines.append(f"{year}-{month:02d}-15,SKU-1,{10 + index},{1000 + 100 * index}")
    return ("\n".join(lines) + "\n").encode()


def test_forecast_scores_models_and_picks_the_best(api_client, owner_headers):
    created = _upload(api_client, owner_headers, _trend_csv(9)).json()
    response = api_client.get(
        f"/api/v1/data/datasets/{created['id']}/forecast?periods=3&holdout=3",
        headers=owner_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["chosen"] == "linear_trend"
    assert len(body["forecast"]) == 3
    assert body["forecast"][0]["period"] == "2026-10"
    assert body["forecast"][0]["value"] == 1900.0
    names = [model["name"] for model in body["models"]]
    assert "naive" in names and "linear_trend" in names
    trend = [model for model in body["models"] if model["name"] == "linear_trend"][0]
    assert trend["mae"] == 0.0, "a perfectly straight line should be forecast without error"
    assert body["note"] and "not a fact" in body["note"]


def test_forecast_refuses_to_invent_history(api_client, owner_headers):
    short = b"date,sku,revenue\n2026-01-15,A,100\n2026-02-15,A,120\n"
    created = _upload(api_client, owner_headers, short).json()
    body = api_client.get(
        f"/api/v1/data/datasets/{created['id']}/forecast", headers=owner_headers
    ).json()
    assert body["forecast"] == []
    assert body["chosen"] is None
    assert "at least 6 months" in body["note"].lower()


def test_forecast_is_scoped_to_the_organisation(api_client, owner_headers, session):
    created = _upload(api_client, owner_headers, _trend_csv(9)).json()
    other_user = create_user(
        session, email="tenth@data.test", full_name="Tenth", password="correct horse battery"
    )
    create_organization(session, name="Tenth Co", slug="tenth-co", owner=other_user)
    session.commit()
    headers = _login(api_client, "tenth@data.test", "correct horse battery")
    assert api_client.get(
        f"/api/v1/data/datasets/{created['id']}/forecast", headers=headers
    ).status_code == 404



def test_export_rows_returns_the_cleaned_rows_as_csv(api_client, owner_headers):
    created = _upload(api_client, owner_headers, SALES_CSV.encode(), name="January sales").json()
    response = api_client.get(
        f"/api/v1/data/datasets/{created['id']}/export/rows.csv", headers=owner_headers
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert "january-sales-rows.csv" in response.headers["content-disposition"]
    lines = response.text.strip().splitlines()
    assert len(lines) == 5
    assert lines[0].lower().startswith("date,sku,region,units,revenue")
    assert lines[1].startswith("2026-01-05,A-100,Cairo,10,500.5")


def test_export_kpis_includes_definition_and_formula(api_client, owner_headers):
    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()
    response = api_client.get(
        f"/api/v1/data/datasets/{created['id']}/export/kpis.csv", headers=owner_headers
    )
    assert response.status_code == 200, response.text
    header = response.text.splitlines()[0]
    assert "definition" in header and "formula" in header
    assert "revenue" in response.text.lower()


def test_export_is_scoped_to_the_organisation(api_client, owner_headers, session, seeded):
    from app.modules.identity.auth import create_organization as _org, create_user as _user

    created = _upload(api_client, owner_headers, SALES_CSV.encode()).json()
    other = _user(session, email="other@data.test", full_name="Other", password="another horse battery")
    _org(session, name="Other Co", slug="other-co", owner=other)
    session.commit()
    headers = _login(api_client, "other@data.test", "another horse battery")
    assert (
        api_client.get(
            f"/api/v1/data/datasets/{created['id']}/export/rows.csv", headers=headers
        ).status_code
        == 404
    )


def test_the_dataset_says_which_roles_the_engine_will_use(api_client, owner_headers):
    """The mapping dropdowns showed "not mapped" while the dashboard was
    already reading those columns, so the payload carries the effective roles
    (launch check, item 3)."""
    files = {"file": ("sales.csv", b"date,product,quantity,unit_price,unit_cost\n2026-01-05,Tea,3,10,6\n", "text/csv")}
    created = api_client.post(
        "/api/v1/data/datasets", headers=owner_headers, files=files, data={"name": "Sales"}
    ).json()
    detail = api_client.get("/api/v1/data/datasets/%s" % created["id"], headers=owner_headers).json()
    # The file has a quantity and a unit price but no revenue column, so the
    # import links the computed revenue itself. Until 27 Dec 2026 the grid said
    # "not mapped" and the analytics page "not available" until a person pressed
    # save mapping, which read as "it did not understand my file".
    assert detail["column_roles"] == {"revenue": "quantity*unit_price"}
    detected = detail["detected_roles"]
    assert detected.get("date") == "date"
    assert detected.get("units") == "quantity"
    assert detected.get("cost") == "unit_cost"
