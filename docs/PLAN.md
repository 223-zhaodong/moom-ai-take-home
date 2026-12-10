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
- **Status.** Implemented and verified: the full suite passes with 30 tests. Waiting to be merged into `version-1`.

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
    - model reply parsing: named here, but it lands with API-04, because it can only pass once that parser changes.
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
  - Waiting to be merged into `version-1`.

### API-04: classification fails when the model wraps its JSON in a code fence

- **Problem.** On the live model path, a reply wrapped in a code fence, or with a sentence before the JSON, fails to parse. The document stays unclassified and `POST /documents/{id}/classify` returns 502. Extraction has the same problem, but it fails silently: it returns 200 with `{}`, which looks like "no fields found".
- **Cause.**
  - `api/app/services/classifier.py:88-94` runs `json.loads` on the whole reply.
  - `api/app/services/extractor.py:28-40` has a second parser that returns `{}` on any failure.
  - `api/tests/test_extractor.py:11-12` locks that silent failure in as correct.
  - Reproduced in-process: a fenced reply makes `json.loads` raise `JSONDecodeError`, and the extractor parser returns `{}`.
  - The difference between the two parsers does not look deliberate: they do the same job with opposite failure behaviour.
- **Fix.**
  - One shared `parse_model_json` in `api/app/utils/model_json.py`, also importable from `extractor`. It strips fences with or without a language tag, scans for the first JSON object with `json.JSONDecoder().raw_decode`, and raises `ValueError` if there is none.
  - The classifier returns None on that error, as it does today, so the response is still 502. It also rejects a `doc_type` that is not in `DOC_TYPES` and a confidence outside 0-1.
  - The extraction route returns 502 "extraction failed" instead of `{}`.
  - The offline path is unchanged.
  - Considered:
    - stripping fences in the classifier only (smaller, but the two parsers stay inconsistent);
    - forcing JSON output with tool use (sturdier, but it can't be verified without a key).
- **How it is verified.** A parametrised test over realistic replies: bare JSON; a fence with and without a language tag; a preamble plus a fence; trailing explanation; no JSON; a top-level array; an empty string. The new cases fail against today's parser. The old garbage test is rewritten to expect `ValueError`, a deliberate behaviour change that the commit message will say. Full suite green. No API key is needed.
- **Branch.** `fix/api-04`
- **Status.** Investigated; not started.

### API-03: the retry helper does not retry

- **Problem.** `with_retry` is documented as 3 attempts with 1s/2s/4s waits. It actually makes one call, sleeps 1s, and re-raises. Nothing calls it.
- **Cause.**
  - `api/app/utils/retry.py:45`: `raise` is inside the `except` block, so line 47 can never run.
  - Even with that moved, the loop would sleep after the last attempt too.
  - Reproduced with `time.sleep` patched: a function that always fails is called once, the sleeps are `[1.0]`, and the first error is raised.
  - `classifier.py:78-82` and `extractor.py:79-83` call the SDK directly. The SDK already retries transient errors (anthropic 0.40.0, default `max_retries` 2).
- **Fix.**
  - Rewrite the loop: re-raise on the last attempt, sleep only between attempts (1s, 2s for 3 attempts), and add `retry_on` so non-retryable errors are raised at once.
  - Leave it unwired, and document that the SDK covers retries today. Wiring it in, with `max_retries=0` on the client and only transient SDK errors in `retry_on`, gives one testable policy but drops the SDK's `retry-after` handling; nested, the two would make up to 9 calls. Deleting it is the third option.
- **How it is verified.** `api/tests/test_retry.py` with `time.sleep` patched to record calls:
  - success after two failures: 3 calls, waits of 1s and 2s;
  - every attempt fails: the last error is raised, after 3 calls and waits of 1s and 2s;
  - first call succeeds: no sleep;
  - a non-retryable error: raised after 1 call.

  The first two fail on current code.
- **Branch.** `fix/api-03`
- **Status.** Investigated; not started. The wire-in decision is open.

### DATA-02: the same document is on file more than once

- **Problem.** LF-10031 (loan 11) has the same bank statement three times: docs 37, 38 and 39 (`upload.pdf`, `upload (1).pdf`, `upload (2).pdf`). LF-10021 (loan 1) has the same statement under two unrelated names six days apart: docs 2 and 5 (`scan_0002.pdf`, `first_meridian_july.pdf`).
- **Cause.**
  - Nothing deduplicates on upload or in storage. The `document` table has no content hash and no unique constraint (`db/01_schema.sql:16-25`).
  - The missing report is not affected, because it uses `DISTINCT doc_type`. Duplicates do inflate document counts, review work and extracted fields.
- **What counts as a duplicate (assumptions).**
  - It must be the same loan file. The same content on two different files may be a misfiled upload or fraud; that goes to a person, never merged automatically.
  - The extracted text must match exactly after trimming whitespace. LF-10025 docs 17 and 18 have the same employer, person and amounts but different pay dates (08/07 and 07/24): two real pay stubs. Fuzzy matching would merge them and lose a pay period.
  - The seed has no binaries, so the hash is over text. A real system would also hash the file bytes, and would send near-duplicates (the same page scanned twice) to a person.
- **Fix.**
  - A pure function, `find_duplicate_groups`, groups `(id, content)` by sha256 of the trimmed text and returns only groups of two or more, oldest id first.
  - `GET /loans/{id}/duplicates` returns the groups (ids and filenames).
  - Flag only: no hiding, merging or refusing.
    - Hiding hides evidence.
    - Merging loses upload history, and must pick which copy's extractions to keep (on LF-10021 only doc 2 has any).
    - Refusing the upload can block a legitimate resubmission.
  - No schema change. Later: a content-hash column set at upload, and a warning at upload time.
- **How it is verified.**
  - Unit tests:
    - three identical documents make one group;
    - the same text under different filenames makes one group;
    - pay stubs that differ only by date make no group;
    - a single document makes no group.
  - On seed data: loan 11 has one group of 3, loan 1 one group of 2, and loan 5 none.
- **Branch.** `fix/data-02`
- **Status.** Investigated; not started.

### UI-03: the screen shows raw database values

- **Problem.**
  - Status shows `pending`, `Pending`, `PENDING`, `in_review`, `In Review`, `complete` and `Complete`, confirmed via `/loans`.
  - Confidence shows both `0.94` and `88%`.
  - A NULL product and a NULL status show red `unset` and `null` pills that look like errors.
  - There are no loading states, and errors are printed as `String(e)`.
- **Cause.**
  - `web/src/components/LoanList.tsx:34-35` renders status and product as they come.
  - `web/src/components/DocumentList.tsx:37,39` renders the unclassified pill in red and confidence as it comes.
  - `web/src/styles.css:37`: `.pill.none` is red.
  - `web/src/App.tsx:23-31,55`: no loading state, errors shown as `String(e)`, and a failed detail request shows as "Select a loan file.".
  - The data comes from several writers; `db/02_seed.sql` explains the status drift, and `confidence` is a TEXT column.
- **Fix.**
  - `web/src/lib/format.ts`:
    - `statusLabel` normalises case, spaces and underscores, then maps to a label. Unknown values show as they are; empty shows "No status".
    - `confidenceLabel` turns "0.94" and "88%" into a percentage, and empty or unreadable values into "—".
  - A neutral `.pill.muted` for "Not set", "No status" and "unclassified". These are to-do states, not errors.
  - Per-request loading states, and readable per-request error messages; the raw error goes to the console.
  - Considered: cleaning values up in the API (changes the contract and overlaps the data ticket) and fixing the data (the database is not to be changed).
- **What the front end cannot fix, and what it needs.**
  - An agreed status enum, a cleanup of the existing values, and validation on write.
  - Confidence stored as a number. Only the writer knows whether `88%` means 0.88 and what an empty value means. The classifier still writes it with `str(...)` (`classifier.py:64`).
  - A defined meaning for a NULL product (the same question as API-01's `no_product`).
- **How it is verified.**
  - The web side has no test runner, and tsc already fails on main (NOTES finding 13), so tsc can only show that nothing new broke.
  - Check by eye:
    - every status spelling;
    - LF-10027 (no product);
    - LF-10026 and LF-10029 (no status);
    - `88%` and `95%` (LF-10022, LF-10030);
    - the error messages with the api container stopped.
- **Branch.** `fix/ui-03`, cut after `fix/api-01` is merged. Both change `DocumentList.tsx` and `App.tsx`.
- **Status.** Investigated; not started.

## Out of scope for this version

| Ticket | Why not now | What I would do |
| --- | --- | --- |
| | | |
