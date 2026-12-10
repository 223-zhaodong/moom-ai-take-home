# Version 1 plan

All work for this version happens on a long-lived `version-1` branch cut from `main`. Each ticket gets its own branch, `fix/<ticket>` (for example `fix/api-01`), cut from `version-1`. On that branch the ticket is done test-first: a failing test, then the fix, then the full suite green (`docker compose exec api pytest`, plus `docker compose exec web npx tsc --noEmit` for web changes). The branch is then merged back into `version-1`. A ticket that depends on another one is branched only after that one has been merged, so it starts from the merged code. When every in-scope ticket below is merged and the suite is green on `version-1`, `version-1` is merged into `main`. Problems found along the way that belong to no ticket are not fixed on the ticket branch; they are recorded in NOTES.md under Findings.

## In scope

### API-01: the missing-documents report says a file is complete when it isn't

- **Problem.** LF-10027 (loan id 7) has no product, a pay stub and an unclassified letter. `GET /loans/7/missing` returns `"missing": []`, the same answer as a complete file such as LF-10028 (id 8). The page shows nothing for either.
- **Cause.**
  - `api/app/routes/loans.py:53-56` runs `WHERE product = %s` with NULL. `product = NULL` matches no rows, so nothing is required and nothing is missing. A product with no checklist rows fails the same way.
  - The response has no field that tells "cannot evaluate" apart from "nothing missing".
  - `web/src/components/DocumentList.tsx:13` shows the bar only when the list is non-empty.
  - `web/src/App.tsx:30` turns a failed request into "no data", and the previous file's report stays on screen while the next one loads.
- **Fix.**
  - The response gains `status` (`complete` | `incomplete` | `cannot_evaluate`), `reason` (`no_product` | `no_checklist` | null) and `unclassified_document_count`. `missing` stays a list, so existing callers keep working, and HTTP stays 200.
  - The logic moves into a pure function, `assess_missing` in `api/app/services/missing.py`; the route only queries.
  - The document panel always states the result, including a load error. It clears the report when the selection changes and ignores late responses.
  - Rejected: `missing: null` (breaks list callers and can't give a reason) and a 4xx (the UI would show a request failure).
- **How it is verified.**
  - Unit tests, `api/tests/test_missing.py` (11 tests, no database), on `assess_missing`:
    - no product; no checklist; incomplete; optional-only documents satisfied; a checklist with nothing required;
    - the unclassified count: reported, kept when the file can't be evaluated, defaults to 0, and doesn't change the status;
    - document types not on the checklist are ignored; duplicate documents count once; the forward checklist (where `pay_stub` is required) is used.
  - Endpoint tests, `api/tests/test_missing_endpoint.py` (6 tests). They run the real route and SQL against the seeded database through `TestClient`, because the original bug was in the SQL and unit tests can't see it. They are skipped if the database can't be reached. On freshly seeded data:
    - loan 7 is `cannot_evaluate` / `no_product` with 1 unclassified;
    - loan 1 is `incomplete`, missing `property_tax_bill` and `counseling_certificate`, in checklist order;
    - loan 2 is `incomplete`, missing `photo_id` and `homeowners_insurance`, with 1 unclassified;
    - loan 8 is `complete`;
    - an unknown loan is 404;
    - every loan keeps `loan_file_id`, `reference`, `product` and a list `missing`.
  - Test-first check: against the pre-fix route, the unit file fails to import, and 5 of the 6 endpoint tests fail (`KeyError: 'status'`). The 404 test passes, because the old route already returned 404.
  - The endpoint tests depend on seed state: running the classifier changes `doc_type`, so re-seed before running them.
  - tsc adds no new errors. The page is checked by hand.
- **Open product questions (not pinned by tests).**
  - A file with every required type plus unclassified documents is `complete` with a count above zero. Should it have its own status?
  - An empty-string product is `no_checklist`, not `no_product`.
  - A product in a different case (`"Reverse"`) is `no_checklist`, because the lookup is case-sensitive.
- **Branch.** `fix/API-01`
- **Status.** Merged into `version-1` in [PR #1](https://github.com/223-zhaodong/moom-ai-take-home/pull/1) (f4a7641). The full suite passed with 30 tests.

### TEST-01: the test suite is green and some of it is not testing anything

- **Problem.** Three of the 13 tests cannot fail:
  - `test_needs_review_is_available` (`api/tests/test_classifier.py:28-30`) only checks that the function exists. It passes against `needs_review`, which raises today.
  - `test_offline_classify_returns_a_result` (`api/tests/test_classifier.py:7-12`) only checks the result is not None.
  - `test_extraction_prompt_for_unknown_type` (`api/tests/test_extractor.py:21-23`) only checks the prompt is not None.

  The ticket's bigger point (the missing-documents endpoint has no tests) is covered by API-01.
- **Cause.**
  - The assertions check existence, not behaviour.
  - Behind the first one is a real bug: `CONFIDENCE_THRESHOLD` is read as the string `"0.75"` (`api/app/config.py:28`), and `needs_review` compares a number against it (`api/app/services/classifier.py:128`). Reproduced: `needs_review(0.5)` raises `TypeError`.
- **Fix.**
  - Replace the three tests:
    - a boundary test for `needs_review`: 0.74 and 0.75 go to review, 0.76 does not;
    - the pay stub text classifies as `pay_stub` with confidence 0.77;
    - an unknown type asks only for `summary`.
  - Fix the bug in one line: `float(...)` in `config.py`. A bad `CONFIDENCE_THRESHOLD` then fails at startup instead of at call time.
  - The on-call set, and why:
    - the missing-report states (API-01): a wrong answer there tells a loan officer a file is ready;
    - the review threshold boundary: it decides what is accepted without a person;
    - W-2 is not classified as a pay stub: this already exists, keep it;
    - model reply parsing: named here, but it lands with API-04 (now out of scope for this version), because it can only pass once that parser changes.
- **How it is verified.**
  - The boundary test fails on current code with `TypeError` and passes after the config fix.
  - The new pay stub and unknown-type tests fail against a function that returns a constant.
  - Full suite green.
- **Branch.** `fix/test-01`, cut from `version-1` after API-01 was merged (f4a7641).
- **Status.** Implemented and verified.
  - Red: the 3 threshold tests failed. The boundary test raised `TypeError`, `'0.75'` was not a float, and a bad env value did not fail at import.
  - The pay stub and unknown-type tests passed on current code, and failed against stubbed functions (a constant classifier, and a prompt that asks for every field).
  - Green: the full suite passes with 32 tests.
  - Beyond the plan, two tests were added: `test_confidence_threshold_is_a_number`, and `test_bad_confidence_threshold_fails_at_startup` (a subprocess with `CONFIDENCE_THRESHOLD=not-a-number`).
  - Merged into `version-1` in [PR #2](https://github.com/223-zhaodong/moom-ai-take-home/pull/2) (3d1184c).

## Out of scope for this version

The full investigation for each of these is in this file's git history (3d1184c).

| Ticket | Why not now | What I would do |
| --- | --- | --- |
| API-04: a fenced model reply fails to parse | Live path only, and the offline path is the default; can't be checked end to end without an API key. | One shared `parse_model_json` that strips fences and finds the first JSON object; classifier and extractor both use it; extraction failure becomes 502 instead of `{}` (`classifier.py:88-94`, `extractor.py:28-40`). |
| API-03: the retry helper does not retry | Nothing calls it, and the SDK already retries (default `max_retries` 2). Whether to wire it in is still open. | Fix the loop (`retry.py:45` re-raises on the first failure), add `retry_on`, and test with `time.sleep` patched. Then decide: wire in, or delete. |
| DATA-02: the same document is on file more than once | Doesn't affect the missing report (`DISTINCT doc_type`). Needs a product call on what counts as a duplicate. | Flag only: group by sha256 of the trimmed text within one loan, plus `GET /loans/{id}/duplicates`. No merging or hiding. A content-hash column later. |
| UI-03: the screen shows raw database values | Mostly cosmetic. Depends on decisions outside the UI (a status enum, confidence as a number), and the web typecheck is already red (NOTES 13). | `format.ts` with `statusLabel` and `confidenceLabel`, a neutral pill for unset values, and loading and error states. Fix the data at the source in a data ticket. |
