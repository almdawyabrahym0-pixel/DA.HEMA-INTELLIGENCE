"""The query builder: grouped aggregations, filters and saved queries.

The rules these tests hold: an aggregation over no rows reports nothing rather
than zero, a column that does not exist is refused rather than ignored, and a
saved query keeps the meaning it was saved with.
"""

from __future__ import annotations

import pytest

from app.modules.identity.auth import create_organization, create_user

CSV = (
    b"date,item,region,units,revenue\n"
    b"2026-01-01,A,North,3,30\n"
    b"2026-01-02,B,North,5,50\n"
    b"2026-01-03,C,South,2,20\n"
    b"2026-01-04,A,South,,10\n"
)


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    user = create_user(
        session, email="builder@data.test", full_name="Builder", password="correct horse battery"
    )
    create_organization(session, name="Builder Co", slug="builder-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "builder@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def dataset(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("sales.csv", CSV, "text/csv")},
        data={"name": "Sales"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _run(api_client, headers, dataset_id, **spec):
    return api_client.post(
        "/api/v1/analytics/query",
        headers=headers,
        json={"dataset_id": dataset_id, "spec": spec},
    )


def test_a_sum_grouped_by_a_column(api_client, owner_headers, dataset):
    response = _run(api_client, owner_headers, dataset["id"], group_by="region", metric="revenue", aggregation="sum")
    assert response.status_code == 200, response.text
    body = response.json()
    groups = {item["group"]: item["value"] for item in body["results"]}
    assert groups == {"North": 80.0, "South": 30.0}
    assert body["rows_read"] == 4
    assert body["rows_matched"] == 4
    assert body["query"]["aggregation"] == "sum"


def test_a_total_with_no_grouping(api_client, owner_headers, dataset):
    body = _run(api_client, owner_headers, dataset["id"], metric="units", aggregation="sum").json()
    assert body["results"][0]["group"] == "All rows"
    assert body["results"][0]["value"] == 10.0


def test_count_counts_rows_not_values(api_client, owner_headers, dataset):
    body = _run(api_client, owner_headers, dataset["id"], group_by="region", aggregation="count").json()
    groups = {item["group"]: item["value"] for item in body["results"]}
    assert groups == {"North": 2.0, "South": 2.0}


def test_a_group_with_no_numbers_reports_nothing_not_zero(api_client, owner_headers, dataset):
    response = _run(api_client, owner_headers, dataset["id"], group_by="item", metric="units", aggregation="sum")
    groups = {item["group"]: item["value"] for item in response.json()["results"]}
    # item A has one row with units 3 and one with an empty units cell
    assert groups["A"] == 3.0
    assert groups["B"] == 5.0


def test_a_filter_narrows_the_rows_and_says_so(api_client, owner_headers, dataset):
    body = _run(
        api_client,
        owner_headers,
        dataset["id"],
        group_by="region",
        metric="revenue",
        aggregation="sum",
        filters=[{"column": "region", "operator": "equals", "value": "North"}],
    ).json()
    assert body["rows_matched"] == 2
    assert body["rows_read"] == 4
    assert [item["group"] for item in body["results"]] == ["North"]


def test_two_filters_all_have_to_match(api_client, owner_headers, dataset):
    """Every filter narrows the same set of rows, not one of them."""

    one = _run(
        api_client,
        owner_headers,
        dataset["id"],
        group_by="region",
        metric="revenue",
        aggregation="sum",
        filters=[{"column": "region", "operator": "not_equals", "value": "North"}],
    ).json()
    both = _run(
        api_client,
        owner_headers,
        dataset["id"],
        group_by="region",
        metric="revenue",
        aggregation="sum",
        filters=[
            {"column": "region", "operator": "not_equals", "value": "North"},
            {"column": "units", "operator": "greater_than", "value": "1"},
        ],
    ).json()
    assert one["rows_matched"] == 2
    assert both["rows_matched"] == 1
    assert len(both["query"]["filters"]) == 2


def test_a_numeric_filter_works(api_client, owner_headers, dataset):
    body = _run(
        api_client,
        owner_headers,
        dataset["id"],
        group_by="item",
        metric="revenue",
        aggregation="sum",
        filters=[{"column": "units", "operator": "greater_than", "value": "2"}],
    ).json()
    assert {item["group"] for item in body["results"]} == {"A", "B"}


def test_an_unknown_column_is_refused(api_client, owner_headers, dataset):
    response = _run(api_client, owner_headers, dataset["id"], group_by="nope", metric="revenue")
    assert response.status_code == 422
    assert "nope" in response.text


def test_an_unknown_aggregation_is_refused(api_client, owner_headers, dataset):
    response = _run(api_client, owner_headers, dataset["id"], metric="revenue", aggregation="median")
    assert response.status_code == 422


def test_a_saved_query_can_be_listed_and_run_again(api_client, owner_headers, dataset):
    saved = api_client.post(
        "/api/v1/analytics/queries",
        headers=owner_headers,
        json={
            "dataset_id": dataset["id"],
            "name": "Revenue by region",
            "spec": {"group_by": "region", "metric": "revenue", "aggregation": "sum"},
        },
    )
    assert saved.status_code == 201, saved.text
    query_id = saved.json()["id"]

    listed = api_client.get("/api/v1/analytics/queries", headers=owner_headers).json()
    assert listed["count"] == 1
    assert listed["queries"][0]["name"] == "Revenue by region"

    rerun = api_client.post("/api/v1/analytics/queries/%s/run" % query_id, headers=owner_headers)
    assert rerun.status_code == 200, rerun.text
    assert rerun.json()["saved_query"]["name"] == "Revenue by region"


def test_saving_a_query_with_a_column_that_does_not_exist_is_refused(api_client, owner_headers, dataset):
    response = api_client.post(
        "/api/v1/analytics/queries",
        headers=owner_headers,
        json={
            "dataset_id": dataset["id"],
            "name": "Bad query",
            "spec": {"group_by": "ghost", "metric": "revenue", "aggregation": "sum"},
        },
    )
    assert response.status_code == 422


def test_a_saved_query_can_be_deleted(api_client, owner_headers, dataset):
    query_id = api_client.post(
        "/api/v1/analytics/queries",
        headers=owner_headers,
        json={
            "dataset_id": dataset["id"],
            "name": "Revenue by region",
            "spec": {"group_by": "region", "metric": "revenue", "aggregation": "sum"},
        },
    ).json()["id"]
    assert api_client.delete("/api/v1/analytics/queries/%s" % query_id, headers=owner_headers).status_code == 204
    assert api_client.get("/api/v1/analytics/queries", headers=owner_headers).json()["count"] == 0


def test_a_second_grouping_produces_a_heatmap_matrix(api_client, owner_headers, dataset):
    body = _run(
        api_client,
        owner_headers,
        dataset["id"],
        group_by="region",
        group_by_2="item",
        metric="revenue",
        aggregation="sum",
    ).json()
    heatmap = body["heatmap"]
    assert heatmap is not None
    assert set(heatmap["rows"]) == {"North", "South"}
    assert set(heatmap["columns"]) == {"A", "B", "C"}
    north = heatmap["rows"].index("North")
    a = heatmap["columns"].index("A")
    assert heatmap["cells"][north][a] == 30.0
    south = heatmap["rows"].index("South")
    c = heatmap["columns"].index("C")
    assert heatmap["cells"][south][c] == 20.0


def test_a_heatmap_cell_with_no_numbers_is_empty_not_zero(api_client, owner_headers, dataset):
    body = _run(
        api_client,
        owner_headers,
        dataset["id"],
        group_by="region",
        group_by_2="item",
        metric="units",
        aggregation="sum",
    ).json()
    heatmap = body["heatmap"]
    south = heatmap["rows"].index("South")
    a = heatmap["columns"].index("A")
    # item A in the South has an empty units cell
    assert heatmap["cells"][south][a] is None


def test_an_unknown_second_grouping_column_is_refused(api_client, owner_headers, dataset):
    response = _run(api_client, owner_headers, dataset["id"], group_by="region", group_by_2="ghost")
    assert response.status_code == 422


def test_no_second_grouping_means_no_heatmap(api_client, owner_headers, dataset):
    body = _run(api_client, owner_headers, dataset["id"], group_by="region", metric="revenue").json()
    assert body["heatmap"] is None


def test_a_scatter_returns_one_point_per_row_with_both_numbers(api_client, owner_headers, dataset):
    response = api_client.post(
        "/api/v1/analytics/scatter",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "x_column": "units", "y_column": "revenue"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["points_total"] == 3
    assert body["skipped_rows"] == 1, "the row with an empty units cell must not be drawn at zero"
    assert {"x": 3.0, "y": 30.0} in body["points"]


def test_a_scatter_of_a_missing_column_is_refused(api_client, owner_headers, dataset):
    response = api_client.post(
        "/api/v1/analytics/scatter",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "x_column": "ghost", "y_column": "revenue"},
    )
    assert response.status_code == 422


def test_a_scatter_is_limited_and_says_how_many_it_drew(api_client, owner_headers, dataset):
    body = api_client.post(
        "/api/v1/analytics/scatter",
        headers=owner_headers,
        json={"dataset_id": dataset["id"], "x_column": "units", "y_column": "revenue", "limit": 1},
    ).json()
    assert body["points_drawn"] == 1
    assert body["points_total"] == 3
