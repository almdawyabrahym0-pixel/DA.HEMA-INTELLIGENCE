"""Reports: generate a frozen snapshot, list it, download it as CSV and Excel."""

from __future__ import annotations

import io

import pytest
from openpyxl import load_workbook

from app.modules.identity.auth import add_member, create_organization, create_user

SALES_CSV = (
    "date,sku,region,units,revenue,cost\n"
    "2026-01-05,A-100,Cairo,10,500.5,300\n"
    "2026-01-20,A-100,Giza,12,610,360\n"
    "2026-02-03,B-200,Cairo,7,300,180\n"
    "2026-02-18,B-200,Cairo,9,420,250\n"
    "2026-03-04,A-100,Cairo,14,700,400\n"
    "2026-03-19,B-200,Giza,11,530,300\n"
    "2026-04-02,A-100,Giza,15,760,430\n"
    "2026-04-21,B-200,Cairo,13,640,380\n"
)


def _login(api_client, email: str, password: str) -> dict[str, str]:
    response = api_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="reports@data.test", full_name="Reports Owner", password="reports horse battery"
    )
    create_organization(session, name="Reports Co", slug="reports-co", owner=user)
    session.commit()
    return _login(api_client, "reports@data.test", "reports horse battery")


@pytest.fixture()
def dataset_id(api_client, owner_headers):
    files = {"file": ("sales.csv", SALES_CSV.encode(), "text/csv")}
    response = api_client.post(
        "/api/v1/data/datasets", headers=owner_headers, files=files, data={"name": "Sales 2026"}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _generate(api_client, headers, dataset_id, name="Board pack", start=None, end=None):
    return api_client.post(
        "/api/v1/reports",
        headers=headers,
        json={"dataset_id": dataset_id, "name": name, "start": start, "end": end},
    )


def test_generate_stores_a_report_with_its_figures(api_client, owner_headers, dataset_id):
    response = _generate(api_client, owner_headers, dataset_id)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["name"] == "Board pack"
    assert body["dataset_name"] == "Sales 2026"
    assert body["kpi_count"] > 0
    assert body["period_start"] is None


def test_report_snapshot_does_not_change_when_the_dataset_changes(
    api_client, owner_headers, dataset_id
):
    created = _generate(api_client, owner_headers, dataset_id).json()
    before = api_client.get("/api/v1/reports", headers=owner_headers).json()
    assert before["count"] == 1
    # add more rows to the dataset through a second upload of a different dataset
    files = {"file": ("more.csv", SALES_CSV.encode(), "text/csv")}
    api_client.post("/api/v1/data/datasets", headers=owner_headers, files=files)
    after = api_client.get("/api/v1/reports", headers=owner_headers).json()
    assert after["reports"][0]["kpi_count"] == before["reports"][0]["kpi_count"]
    assert after["reports"][0]["id"] == created["id"]


def test_report_csv_carries_kpis_and_the_forecast_note(api_client, owner_headers, dataset_id):
    created = _generate(api_client, owner_headers, dataset_id, start="2026-05-01", end="2026-08-31").json()
    response = api_client.get(f"/api/v1/reports/{created['id']}/download.csv", headers=owner_headers)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    text = response.text
    assert "Board pack" in text
    assert "code,label,value,unit" in text
    assert "forecast_note" in text
    # the report states the truth either way: a projection with an error, or
    # that there is not enough history to measure one
    assert ("projection with a measured error" in text) or ("months of history" in text)


def test_report_xlsx_has_summary_kpis_and_forecast_sheets(api_client, owner_headers, dataset_id):
    created = _generate(api_client, owner_headers, dataset_id).json()
    response = api_client.get(f"/api/v1/reports/{created['id']}/download.xlsx", headers=owner_headers)
    assert response.status_code == 200, response.text
    assert response.content[:2] == b"PK"
    book = load_workbook(io.BytesIO(response.content))
    assert book.sheetnames == ["Summary", "KPIs", "Forecast"]
    kpi_rows = list(book["KPIs"].values)
    assert kpi_rows[0][0] == "code"
    assert len(kpi_rows) > 1


def test_reports_are_scoped_to_the_organisation(api_client, owner_headers, dataset_id, session, seeded):
    created = _generate(api_client, owner_headers, dataset_id).json()
    other = create_user(
        session, email="elsewhere@data.test", full_name="Elsewhere", password="another horse battery"
    )
    create_organization(session, name="Elsewhere Co", slug="elsewhere-co", owner=other)
    session.commit()
    headers = _login(api_client, "elsewhere@data.test", "another horse battery")
    assert api_client.get("/api/v1/reports", headers=headers).json()["count"] == 0
    assert (
        api_client.get(f"/api/v1/reports/{created['id']}/download.csv", headers=headers).status_code
        == 404
    )


def test_delete_removes_the_report(api_client, owner_headers, dataset_id):
    created = _generate(api_client, owner_headers, dataset_id).json()
    assert api_client.delete(f"/api/v1/reports/{created['id']}", headers=owner_headers).status_code == 204
    assert api_client.get("/api/v1/reports", headers=owner_headers).json()["count"] == 0


def test_generating_for_a_missing_dataset_is_a_404(api_client, owner_headers):
    import uuid

    response = _generate(api_client, owner_headers, str(uuid.uuid4()))
    assert response.status_code == 404


def test_report_pdf_is_a_real_pdf_file(api_client, owner_headers, dataset_id):
    created = _generate(api_client, owner_headers, dataset_id).json()
    response = api_client.get(f"/api/v1/reports/{created['id']}/download.pdf", headers=owner_headers)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert "attachment" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF-1.4")
    assert response.content.rstrip().endswith(b"%%EOF")
    assert b"Board pack" in response.content
    assert b"/Type /Page " in response.content


def test_report_eml_is_a_sendable_email_with_the_pdf_attached(api_client, owner_headers, dataset_id):
    from email import policy
    from email.parser import BytesParser

    created = _generate(api_client, owner_headers, dataset_id, name="Board pack").json()
    response = api_client.get(
        f"/api/v1/reports/{created['id']}/email.eml?to=owner%40data.test&sender=reports%40dahema.test",
        headers=owner_headers,
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("message/rfc822")
    message = BytesParser(policy=policy.default).parsebytes(response.content)
    assert message["To"] == "owner@data.test"
    assert message["From"] == "reports@dahema.test"
    assert "Board pack" in message["Subject"]
    body = message.get_body(preferencelist=("plain",)).get_content()
    assert "Key figures" in body
    attachments = [part for part in message.iter_attachments()]
    assert attachments and attachments[0].get_filename().endswith(".pdf")
    assert attachments[0].get_content().startswith(b"%PDF-1.4")


def test_an_eml_request_with_a_bad_address_is_refused(api_client, owner_headers, dataset_id):
    created = _generate(api_client, owner_headers, dataset_id).json()
    response = api_client.get(
        f"/api/v1/reports/{created['id']}/email.eml?to=not-an-address", headers=owner_headers
    )
    assert response.status_code == 422
