"""The missing-documents report: the one piece of business logic in the app."""

from app.services.missing import assess_missing

REVERSE = [
    ("pay_stub", False),
    ("bank_statement", True),
    ("photo_id", True),
    ("homeowners_insurance", True),
    ("property_tax_bill", True),
    ("counseling_certificate", True),
]


def test_no_product_cannot_be_evaluated():
    """LF-10027: a file with no product must not look like a complete file."""
    result = assess_missing(None, [], ["pay_stub"], unclassified_count=1)
    assert result["status"] == "cannot_evaluate"
    assert result["reason"] == "no_product"
    assert result["missing"] == []


def test_product_without_checklist_cannot_be_evaluated():
    result = assess_missing("heloc", [], ["pay_stub"])
    assert result["status"] == "cannot_evaluate"
    assert result["reason"] == "no_checklist"


def test_missing_required_documents_are_listed():
    present = ["pay_stub", "bank_statement", "photo_id", "homeowners_insurance"]
    result = assess_missing("reverse", REVERSE, present)
    assert result["status"] == "incomplete"
    assert result["reason"] is None
    assert result["missing"] == ["property_tax_bill", "counseling_certificate"]


def test_optional_documents_do_not_count_as_missing():
    present = [t for t, required in REVERSE if required]
    result = assess_missing("reverse", REVERSE, present)
    assert result["status"] == "complete"
    assert result["reason"] is None
    assert result["missing"] == []


def test_checklist_with_no_required_items_is_complete():
    """Configured but nothing required is a real answer, not "no checklist"."""
    result = assess_missing("reverse", [("pay_stub", False)], [])
    assert result["status"] == "complete"


def test_unclassified_documents_are_reported():
    result = assess_missing("reverse", REVERSE, ["bank_statement"], unclassified_count=2)
    assert result["unclassified_document_count"] == 2
    # The count marks the result provisional; it does not change the status.
    assert result["status"] == "incomplete"


def test_unclassified_count_is_kept_when_file_cannot_be_evaluated():
    """LF-10027: the unclassified letter is half the story, so it must survive."""
    result = assess_missing(None, [], ["pay_stub"], unclassified_count=1)
    assert result["unclassified_document_count"] == 1


def test_unclassified_count_defaults_to_zero():
    result = assess_missing("reverse", REVERSE, [])
    assert result["unclassified_document_count"] == 0


def test_documents_not_on_the_checklist_are_ignored():
    """letter_of_explanation and w2 exist on reverse files but are not on its checklist."""
    present = [t for t, required in REVERSE if required] + ["letter_of_explanation", "w2"]
    result = assess_missing("reverse", REVERSE, present)
    assert result["status"] == "complete"
    assert result["missing"] == []


def test_duplicate_documents_count_once():
    """LF-10031 has the same bank statement three times (DATA-02)."""
    present = ["bank_statement"] * 3
    result = assess_missing("reverse", REVERSE, present)
    assert result["missing"] == [
        "photo_id",
        "homeowners_insurance",
        "property_tax_bill",
        "counseling_certificate",
    ]


def test_required_flag_comes_from_the_product_checklist():
    """pay_stub is optional for reverse but required for forward."""
    forward = [
        ("pay_stub", True),
        ("w2", True),
        ("bank_statement", True),
        ("photo_id", True),
        ("homeowners_insurance", True),
    ]
    present = ["w2", "bank_statement", "photo_id", "homeowners_insurance"]
    result = assess_missing("forward", forward, present)
    assert result["status"] == "incomplete"
    assert result["missing"] == ["pay_stub"]
