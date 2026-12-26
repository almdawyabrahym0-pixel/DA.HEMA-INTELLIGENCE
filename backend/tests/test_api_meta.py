"""The versioned API and its published schema."""

from __future__ import annotations


def test_meta_endpoint_describes_what_the_product_does(client):
    """The metadata is a claim about the product, and it has to be true.

    It used to say phase 0, list only the foundation, and call analytics,
    forecasting, optimisation and decision management "planned" long after they
    worked, which is the same false statement the landing page made.
    """

    body = client.get("/api/v1/meta").json()
    assert body["phase"] >= 4
    implemented = " ".join(body["implemented"]).lower()
    for shipped in ("import", "analytics", "forecast", "optimisation", "decision", "report"):
        assert shipped in implemented, "%r is missing from what the product says it does" % shipped
    planned = " ".join(body["planned"]).lower()
    for stale in ("analytics", "forecasting", "optimisation", "decision management", "data management"):
        assert stale not in planned, "%r is listed as planned but it works" % stale
    assert body["mail"]["configured"] in (True, False)


def test_openapi_schema_lists_every_public_route(client):
    schema = client.get("/openapi.json").json()
    paths = set(schema["paths"])
    assert {"/health", "/health/ready", "/api/v1/meta", "/api/v1/identity", "/api/v1/auth/login"} <= paths


def test_login_response_schema_is_the_real_shape(client):
    schema = client.get("/openapi.json").json()
    response_schema = schema["paths"]["/api/v1/auth/login"]["post"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    name = response_schema.get("$ref", "").split("/")[-1] or response_schema.get("title", "")
    model = schema["components"]["schemas"][name]
    assert set(model["properties"]) == {"access_token", "token_type", "expires_at", "principal"}
    assert "additionalProperties" not in model


def test_audit_response_schema_is_the_real_shape(client):
    schema = client.get("/openapi.json").json()
    assert "AuditListResponse" in schema["components"]["schemas"]


def test_openapi_reports_the_product_title(client):
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "DA.HEMA Intelligence"


def test_docs_page_is_served(client):
    assert client.get("/docs").status_code == 200


def test_meta_names_the_database_in_use(client):
    body = client.get("/api/v1/meta").json()
    assert body["database"]["driver"] == "sqlite"
    assert body["database"]["path"].endswith(".db")


def test_persistence_is_answered_for_a_server_database():
    """A durable database must be able to say it is durable.

    Persistence was only computed for SQLite, so the hosted PostgreSQL
    deployment - the one that survives a deploy - reported ``persistent: null``
    and the site could not claim the thing that is true about it.
    """

    from app.api.routes.health import storage_is_persistent

    class _Url:
        def get_backend_name(self) -> str:
            return "postgresql"

    class _Engine:
        url = _Url()

    assert storage_is_persistent(_Engine()) is True


def test_meta_answers_persistence_instead_of_leaving_it_null(client):
    body = client.get("/api/v1/meta").json()
    assert body["database"]["persistent"] in (True, False), (
        "the meta endpoint must answer whether storage survives a deploy"
    )


def test_the_live_postgresql_run_is_no_longer_listed_as_planned(client):
    """It runs on PostgreSQL now, so it is not a future item any more."""

    planned = " ".join(client.get("/api/v1/meta").json()["planned"]).lower()
    assert "live postgresql run" not in planned
    assert "multi-worker deployment" in planned, "what is still missing must stay named"


def test_the_api_reference_is_not_public(api_client):
    """The Swagger page is for whoever runs the installation.

    A visitor who finds the URL is sent to sign in instead of being shown a
    wall of English documentation for an interface they cannot reach.
    """

    for path in ("/docs", "/redoc"):
        response = api_client.get(path, follow_redirects=False)
        assert response.status_code == 303, path
        assert response.headers["location"] == "/login"
