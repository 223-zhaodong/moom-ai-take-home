"""GET /loans/{id}/missing against the seeded database.

The original API-01 bug was in the route's SQL (`product = NULL` matches no
checklist rows), which the unit tests on assess_missing cannot see. These
tests run the real route and the real queries.

They need the compose `db` service with freshly seeded data, and are skipped
when the database is unreachable. Running the classifier (the classify button)
changes doc_type on seeded documents and can make them fail; re-seed first.
"""

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture(scope="module")
def client():
    try:
        db.query("SELECT 1")
    except Exception as e:  # noqa: BLE001 - any connection failure means "no DB here"
        pytest.skip(f"database not reachable: {e}")
    return TestClient(app)


def get_missing(client, loan_id):
    response = client.get(f"/loans/{loan_id}/missing")
    assert response.status_code == 200
    return response.json()


def test_file_with_no_product_cannot_be_evaluated(client):
    """LF-10027: no product, a pay stub and an unclassified letter."""
    body = get_missing(client, 7)
    assert body["reference"] == "LF-10027"
    assert body["status"] == "cannot_evaluate"
    assert body["reason"] == "no_product"
    assert body["missing"] == []
    assert body["unclassified_document_count"] == 1


def test_incomplete_file_lists_missing_in_checklist_order(client):
    body = get_missing(client, 1)
    assert body["status"] == "incomplete"
    assert body["reason"] is None
    assert body["missing"] == ["property_tax_bill", "counseling_certificate"]
    assert body["unclassified_document_count"] == 0


def test_unclassified_documents_are_counted_not_treated_as_a_type(client):
    body = get_missing(client, 2)
    assert body["status"] == "incomplete"
    assert body["missing"] == ["photo_id", "homeowners_insurance"]
    assert body["unclassified_document_count"] == 1


def test_complete_file_is_complete(client):
    """LF-10028 is the file LF-10027 used to be indistinguishable from."""
    body = get_missing(client, 8)
    assert body["status"] == "complete"
    assert body["reason"] is None
    assert body["missing"] == []


def test_unknown_loan_is_404(client):
    assert client.get("/loans/999999/missing").status_code == 404


def test_every_loan_keeps_the_existing_response_shape(client):
    """Existing callers read loan_file_id, reference, product and a list `missing`."""
    loans = client.get("/loans").json()
    assert loans
    for loan in loans:
        body = get_missing(client, loan["id"])
        assert {"loan_file_id", "reference", "product", "missing"} <= body.keys()
        assert isinstance(body["missing"], list)
        assert body["status"] in {"complete", "incomplete", "cannot_evaluate"}
