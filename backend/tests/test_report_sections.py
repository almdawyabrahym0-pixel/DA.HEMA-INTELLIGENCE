"""A report can be asked for a part of itself.

The point of a section choice is a report someone can hand to a person who does
not want the rest: the figures without the forecast, the forecast without the
quality summary. The header - dataset, source file, period, when it was made -
is always written, because a page of numbers with no provenance is not a report.
"""

from __future__ import annotations

import io

import pytest

from app.modules.identity.auth import create_organization, create_user

SALES = (
    "date,region,revenue,units\n"
    "2026-01-01,Cairo,1200,12\n"
    "2026-02-01,Cairo,1500,15\n"
    "2026-03-01,Giza,1800,18\n"
    "2026-04-01,Giza,1600,16\n"
    "2026-05-01,Cairo,2100,21\n"
    "2026-06-01,Cairo,2400,24\n"
)


@pytest.fixture()
def owner(api_client, session, seeded):
    user = create_user(
        session, email="reporter@acme.test", full_name="Reporter", password="correct horse battery"
    )
    create_organization(session, name="Report Co", slug="report-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login",
        json={"email": "reporter@acme.test", "password": "correct horse battery"},
    )
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def dataset_id(api_client, owner):
    upload = api_client.post(
        "/api/v1/data/datasets",
        headers=owner,
        files={"file": ("sales.csv", SALES.encode(), "text/csv")},
        data={"name": "Section sales"},
    )
    assert upload.status_code == 201, upload.text
    return upload.json()["id"]


def _report(api_client, owner, dataset_id, sections=None):
    body = {"name": "Sections", "dataset_id": dataset_id}
    if sections is not None:
        body["sections"] = sections
    response = api_client.post("/api/v1/reports", headers=owner, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_all_sections_are_written_when_none_are_named(api_client, owner, dataset_id):
    body = _report(api_client, owner, dataset_id)
    assert body["sections"] == ["kpis", "forecast", "quality"]


def test_the_csv_leaves_out_the_sections_that_were_not_asked_for(api_client, owner, dataset_id):
    body = _report(api_client, owner, dataset_id, sections=["kpis"])
    csv_text = api_client.get(
        f"/api/v1/reports/{body['id']}/download.csv", headers=owner
    ).content.decode()

    assert "code,label,value" in csv_text
    assert "forecast_model" not in csv_text
    assert "Quality score" not in csv_text
    # The header is always there.
    assert "Dataset" in csv_text and "Generated at" in csv_text


def test_the_workbook_has_only_the_sheets_that_were_asked_for(api_client, owner, dataset_id):
    from openpyxl import load_workbook

    body = _report(api_client, owner, dataset_id, sections=["forecast"])
    content = api_client.get(f"/api/v1/reports/{body['id']}/download.xlsx", headers=owner).content
    book = load_workbook(io.BytesIO(content))
    assert "Summary" in book.sheetnames
    assert "KPIs" in book.sheetnames
    assert "Forecast" in book.sheetnames
    # The KPI sheet exists but carries no figures.
    assert book["KPIs"].max_row == 1
    assert book["Forecast"].max_row > 1


def test_the_pdf_is_still_a_pdf_and_smaller_without_the_sections(api_client, owner, dataset_id):
    full = _report(api_client, owner, dataset_id)
    narrow = _report(api_client, owner, dataset_id, sections=["kpis"])

    full_pdf = api_client.get(f"/api/v1/reports/{full['id']}/download.pdf", headers=owner).content
    narrow_pdf = api_client.get(f"/api/v1/reports/{narrow['id']}/download.pdf", headers=owner).content
    assert full_pdf[:4] == b"%PDF"
    assert narrow_pdf[:4] == b"%PDF"
    assert len(narrow_pdf) < len(full_pdf)


def test_an_unknown_section_is_refused_with_the_list(api_client, owner, dataset_id):
    response = api_client.post(
        "/api/v1/reports",
        headers=owner,
        json={"name": "Bad", "dataset_id": dataset_id, "sections": ["charts"]},
    )
    assert response.status_code == 400
    assert "kpis" in response.json()["error"]["message"]


def test_a_report_with_no_sections_is_refused(api_client, owner, dataset_id):
    response = api_client.post(
        "/api/v1/reports",
        headers=owner,
        json={"name": "Empty", "dataset_id": dataset_id, "sections": []},
    )
    assert response.status_code == 400
