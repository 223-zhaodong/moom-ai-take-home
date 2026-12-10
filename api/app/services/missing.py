"""Missing-documents assessment, kept free of database access so it can be tested directly."""


def assess_missing(product, checklist_rows, present_types, unclassified_count=0):
    """Decide what a loan file is missing.

    A file that cannot be assessed (no product, or no checklist for its product)
    is reported as cannot_evaluate, never as complete.

    Args:
        product: the loan's product, or None if it has not been set.
        checklist_rows: (doc_type, required) pairs configured for that product,
            including optional ones, so "no checklist" can be told apart from
            "nothing required".
        present_types: document types already on the file.
        unclassified_count: documents on the file with no type yet. When this
            is above zero the result is provisional.

    Returns:
        dict with status (complete | incomplete | cannot_evaluate), reason
        (no_product | no_checklist | None), missing and
        unclassified_document_count.
    """
    result = {"missing": [], "unclassified_document_count": unclassified_count}

    if product is None:
        return {**result, "status": "cannot_evaluate", "reason": "no_product"}
    if not checklist_rows:
        return {**result, "status": "cannot_evaluate", "reason": "no_checklist"}

    present = set(present_types)
    missing = [t for t, required in checklist_rows if required and t not in present]
    status = "incomplete" if missing else "complete"
    return {**result, "status": status, "reason": None, "missing": missing}
