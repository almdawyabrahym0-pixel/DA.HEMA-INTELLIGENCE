"""JSON files import as tables, next to CSV and XLSX.

The rules the other formats follow hold here too: the file is read as data
only, the size and row count are bounded, and a field that a record leaves out
is counted as missing rather than shifting the row.
"""

from __future__ import annotations

import json

import pytest

from app.modules.data.profiling import MAX_ROWS, ProfileError, read_table


def test_an_array_of_records_becomes_a_table():
    table = read_table(
        "sales.json",
        json.dumps(
            [
                {"date": "2026-01-01", "item": "A", "units": 3},
                {"date": "2026-01-02", "item": "B", "units": 5},
            ]
        ).encode("utf-8"),
    )
    assert table.headers == ["date", "item", "units"]
    assert table.rows == [["2026-01-01", "A", "3"], ["2026-01-02", "B", "5"]]


def test_a_missing_field_is_missing_not_shifted():
    table = read_table(
        "partial.json",
        json.dumps([{"a": 1, "b": 2}, {"a": 3}]).encode("utf-8"),
    )
    assert table.headers == ["a", "b"]
    assert table.rows == [["1", "2"], ["3", ""]]


def test_an_object_holding_the_records_is_accepted():
    for key in ("rows", "data", "records", "items", "results"):
        table = read_table("wrapped.json", json.dumps({key: [{"n": "x"}]}).encode("utf-8"))
        assert table.headers == ["n"], key


def test_a_single_object_is_one_row():
    table = read_table("one.json", b'{"n": "x", "v": 2}')
    assert table.rows == [["x", "2"]]


def test_a_nested_value_is_kept_as_text_not_dropped():
    table = read_table("nested.json", b'[{"id": 1, "meta": {"region": "EG"}}]')
    assert table.rows == [["1", '{"region":"EG"}']]


def test_nulls_and_booleans_become_text():
    table = read_table("types.json", b'[{"a": null, "b": true, "c": 1.5}]')
    assert table.rows == [["", "true", "1.5"]]


@pytest.mark.parametrize(
    "payload,code",
    [
        (b"not json at all", "invalid_json"),
        (b"[]", "empty_file"),
        (b"[1, 2, 3]", "json_not_records"),
        (b'"a string"', "json_not_records"),
    ],
)
def test_a_file_that_is_not_records_is_refused_with_a_reason(payload, code):
    with pytest.raises(ProfileError) as caught:
        read_table("bad.json", payload)
    assert caught.value.code == code


def test_the_row_limit_is_enforced():
    payload = json.dumps([{"a": 1}] * (MAX_ROWS + 1)).encode("utf-8")
    with pytest.raises(ProfileError) as caught:
        read_table("huge.json", payload)
    assert caught.value.code == "too_many_rows"


def test_a_sheet_name_is_refused_for_json():
    with pytest.raises(ProfileError) as caught:
        read_table("x.json", b'[{"a": 1}]', sheet_name="Sheet1")
    assert caught.value.code == "sheet_not_supported"


@pytest.fixture()
def owner_headers(api_client, session, seeded):
    from app.modules.identity.auth import create_organization, create_user

    user = create_user(
        session, email="json@data.test", full_name="JSON Owner", password="correct horse battery"
    )
    create_organization(session, name="JSON Co", slug="json-co", owner=user)
    session.commit()
    response = api_client.post(
        "/api/v1/auth/login", json={"email": "json@data.test", "password": "correct horse battery"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_a_json_file_imports_through_the_api(api_client, owner_headers):
    payload = json.dumps(
        [
            {"date": "2026-01-01", "item": "A", "units": 3, "revenue": 30},
            {"date": "2026-01-02", "item": "B", "units": 5, "revenue": 50},
        ]
    ).encode("utf-8")
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("sales.json", payload, "application/json")},
        data={"name": "JSON import"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["rows"] == 2
    assert body["columns"] == 4
    types = {column["name"]: column["detected_type"] for column in body["column_profiles"]}
    assert types["units"] == "integer"
    assert types["date"] == "date"


def test_a_broken_json_file_is_refused_with_the_reason(api_client, owner_headers):
    response = api_client.post(
        "/api/v1/data/datasets",
        headers=owner_headers,
        files={"file": ("broken.json", b"{not json", "application/json")},
    )
    assert response.status_code == 422
    assert "not valid JSON" in response.text
