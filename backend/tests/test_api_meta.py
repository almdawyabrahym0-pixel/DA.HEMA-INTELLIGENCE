"""The versioned API and its published schema."""

from __future__ import annotations


def test_meta_endpoint_describes_the_phase(client):
    body = client.get("/api/v1/meta").json()
    assert body["phase"] == 0
    assert "configuration" in body["implemented"]
    assert "authentication" in body["planned"]


def test_openapi_schema_lists_every_public_route(client):
    schema = client.get("/openapi.json").json()
    paths = set(schema["paths"])
    assert {"/", "/health", "/health/ready", "/api/v1/meta"} <= paths


def test_openapi_reports_the_product_title(client):
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "DA.HEMA Intelligence"


def test_docs_page_is_served(client):
    assert client.get("/docs").status_code == 200


def test_meta_names_the_database_in_use(client):
    body = client.get("/api/v1/meta").json()
    assert body["database"]["driver"] == "sqlite"
    assert body["database"]["path"].endswith(".db")
