"""Routes for loan files and the missing-document report."""

from fastapi import APIRouter, HTTPException

from app import db
from app.services.missing import assess_missing

router = APIRouter(prefix="/loans", tags=["loans"])


@router.get("")
def list_loans():
    """List every loan file with a count of its documents."""
    return db.query(
        """SELECT lf.id, lf.reference, lf.borrower_name, lf.product,
                  lf.status, lf.opened_at,
                  count(d.id) AS document_count
             FROM loan_file lf
             LEFT JOIN document d ON d.loan_file_id = lf.id
            GROUP BY lf.id
            ORDER BY lf.opened_at DESC"""
    )


@router.get("/{loan_id}")
def get_loan(loan_id: int):
    """Return one loan file with its documents."""
    rows = db.query("SELECT * FROM loan_file WHERE id = %s", (loan_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="loan file not found")

    loan = rows[0]
    loan["documents"] = db.query(
        """SELECT id, filename, doc_type, confidence, uploaded_at
             FROM document WHERE loan_file_id = %s ORDER BY uploaded_at""",
        (loan_id,),
    )
    return loan


@router.get("/{loan_id}/missing")
def missing_documents(loan_id: int):
    """Report which required documents this loan file is still missing.

    Compares the document types present on the file against the checklist for
    the file's product. status says whether the file could be assessed at all:
    a file with no product, or a product with no checklist, is cannot_evaluate,
    not complete. See app.services.missing.
    """
    rows = db.query("SELECT * FROM loan_file WHERE id = %s", (loan_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="loan file not found")

    loan = rows[0]

    # All rows, optional ones too, so "no checklist" differs from "nothing required".
    checklist = db.query(
        "SELECT doc_type, required FROM checklist_item WHERE product = %s ORDER BY id",
        (loan["product"],),
    )
    present = db.query(
        """SELECT DISTINCT doc_type FROM document
            WHERE loan_file_id = %s AND doc_type IS NOT NULL""",
        (loan_id,),
    )
    unclassified = db.query(
        """SELECT count(*) AS n FROM document
            WHERE loan_file_id = %s AND doc_type IS NULL""",
        (loan_id,),
    )[0]["n"]

    result = assess_missing(
        loan["product"],
        [(r["doc_type"], r["required"]) for r in checklist],
        [r["doc_type"] for r in present],
        unclassified,
    )
    return {
        "loan_file_id": loan_id,
        "reference": loan["reference"],
        "product": loan["product"],
        **result,
    }
