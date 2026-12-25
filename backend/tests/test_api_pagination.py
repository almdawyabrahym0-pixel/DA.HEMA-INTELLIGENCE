"""Cursor paging on the list endpoints, and the promise that it is additive.

A request without a cursor must behave exactly as it did before this existed:
same rows, same shape. The cursor is extra, carried in the body where the
response was already an object and in a header where it was a bare list, so a
client written against the old API cannot notice the change.
"""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="pager@data.test", full_name="Pager", password="correct horse battery"
    )
    create_organization(session, name="Pager Co", slug="pager-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login",
        json={"email": "pager@data.test", "password": "correct horse battery"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def five_decisions(api_client, owner_headers):
    ids = []
    for index in range(5):
        response = api_client.post(
            "/api/v1/decisions",
            headers=owner_headers,
            json={
                "kind": "restock",
                "title": f"Reorder item {index}",
                "summary": f"Stock runs out in {index + 2} days.",
                "payload": {"quantity": 10 + index},
            },
        )
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])
    return ids


def test_a_request_without_a_cursor_is_unchanged(api_client, owner_headers, five_decisions):
    response = api_client.get("/api/v1/decisions?limit=50", headers=owner_headers)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    assert len(body) == 5
    # Newest first, exactly as before paging existed.
    assert [item["id"] for item in body] == list(reversed(five_decisions))


def test_decisions_page_with_a_cursor_visits_every_row_once(
    api_client, owner_headers, five_decisions
):
    seen = []
    url = "/api/v1/decisions?limit=2"
    pages = 0
    while url and pages < 10:
        response = api_client.get(url, headers=owner_headers)
        assert response.status_code == 200, response.text
        seen.extend(item["id"] for item in response.json())
        following = response.headers.get("X-Next-Cursor")
        url = f"/api/v1/decisions?limit=2&cursor={following}" if following else None
        pages += 1
    assert pages == 3
    assert len(seen) == 5
    assert len(set(seen)) == 5
    assert set(seen) == set(five_decisions)


def test_the_last_page_carries_no_cursor(api_client, owner_headers, five_decisions):
    first = api_client.get("/api/v1/decisions?limit=4", headers=owner_headers)
    cursor = first.headers.get("X-Next-Cursor")
    assert cursor
    second = api_client.get(
        f"/api/v1/decisions?limit=4&cursor={cursor}", headers=owner_headers
    )
    assert second.status_code == 200
    assert len(second.json()) == 1
    assert second.headers.get("X-Next-Cursor") is None


def test_a_made_up_cursor_is_a_client_error(api_client, owner_headers):
    response = api_client.get("/api/v1/decisions?cursor=not-a-cursor", headers=owner_headers)
    assert response.status_code == 400
    assert response.json()["error"]["message"]


def test_the_audit_list_carries_the_cursor_in_the_body(api_client, owner_headers):
    first = api_client.get("/api/v1/audit?limit=2", headers=owner_headers)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["count"] == 2
    assert "next_cursor" in body
    cursor = body["next_cursor"]
    assert cursor

    second = api_client.get(
        f"/api/v1/audit?limit=2&cursor={cursor}", headers=owner_headers
    )
    assert second.status_code == 200
    first_ids = {entry["id"] for entry in body["entries"]}
    second_ids = {entry["id"] for entry in second.json()["entries"]}
    assert first_ids.isdisjoint(second_ids)


def test_the_audit_list_without_a_cursor_is_unchanged(api_client, owner_headers):
    response = api_client.get("/api/v1/audit", headers=owner_headers)
    assert response.status_code == 200
    body = response.json()
    assert set(body) >= {"count", "entries"}
    assert isinstance(body["entries"], list)


SALES_CSV = (
    "date,sku,region,units,revenue,cost\n"
    "2026-01-05,A-100,Cairo,10,500.5,300\n"
    "2026-01-20,A-100,Giza,12,610,360\n"
    "2026-02-03,B-200,Cairo,7,300,180\n"
)


@pytest.fixture()
def dataset_id(api_client, owner_headers):
    files = {"file": ("sales.csv", SALES_CSV.encode(), "text/csv")}
    response = api_client.post(
        "/api/v1/data/datasets", headers=owner_headers, files=files, data={"name": "Pager sales"}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_reports_page_with_a_cursor_visits_every_report_once(
    api_client, owner_headers, dataset_id
):
    for index in range(5):
        created = api_client.post(
            "/api/v1/reports",
            headers=owner_headers,
            json={"dataset_id": dataset_id, "name": f"Pack {index}"},
        )
        assert created.status_code == 201, created.text

    seen, pages, url = [], 0, "/api/v1/reports?limit=2"
    while url and pages < 10:
        response = api_client.get(url, headers=owner_headers)
        assert response.status_code == 200, response.text
        body = response.json()
        seen.extend(report["id"] for report in body["reports"])
        cursor = body.get("next_cursor")
        url = f"/api/v1/reports?limit=2&cursor={cursor}" if cursor else None
        pages += 1
    assert pages == 3
    assert len(seen) == 5
    assert len(set(seen)) == 5


def test_the_report_list_without_a_cursor_is_unchanged(api_client, owner_headers, dataset_id):
    api_client.post(
        "/api/v1/reports",
        headers=owner_headers,
        json={"dataset_id": dataset_id, "name": "Only one"},
    )
    response = api_client.get("/api/v1/reports", headers=owner_headers)
    assert response.status_code == 200
    body = response.json()
    assert set(body) >= {"count", "reports"}
    assert body["count"] == 1


def test_import_runs_page_with_a_cursor(api_client, owner_headers, dataset_id):
    for _ in range(2):
        again = api_client.post(
            f"/api/v1/data/datasets/{dataset_id}/reimport",
            headers=owner_headers,
            files={"file": ("sales.csv", SALES_CSV.encode(), "text/csv")},
        )
        assert again.status_code in (200, 201), again.text

    first = api_client.get(
        f"/api/v1/data/datasets/{dataset_id}/runs?limit=2", headers=owner_headers
    )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["count"] == 2
    cursor = body.get("next_cursor")
    assert cursor, "three runs with a page size of two must offer a second page"

    second = api_client.get(
        f"/api/v1/data/datasets/{dataset_id}/runs?limit=2&cursor={cursor}",
        headers=owner_headers,
    )
    assert second.status_code == 200
    first_ids = {run["id"] for run in body["runs"]}
    second_ids = {run["id"] for run in second.json()["runs"]}
    assert first_ids.isdisjoint(second_ids)


def test_a_bad_cursor_on_reports_is_a_client_error(api_client, owner_headers):
    response = api_client.get("/api/v1/reports?cursor=nonsense", headers=owner_headers)
    assert response.status_code == 400
