"""Tests for the classification service."""

import os
import subprocess
import sys

from app.services import classifier, offline
from app.prompts import build_classification_prompt, DOC_TYPES


def test_offline_classifies_a_pay_stub_as_a_pay_stub():
    """The offline path is the default, so its answer is what users actually see."""
    doc_type, confidence = offline.classify(
        "ACME PAYROLL Pay Period 01/01 Gross 2400.00"
    )
    assert doc_type == "pay_stub"
    assert confidence == 0.77


def test_prompt_includes_the_document_content():
    prompt = build_classification_prompt("scan.pdf", "FIRST MERIDIAN BANK balance 100")
    assert "FIRST MERIDIAN BANK" in prompt
    assert "scan.pdf" in prompt


def test_all_doc_types_appear_in_the_prompt():
    """Every type the classifier may return should be described in the prompt."""
    prompt = build_classification_prompt("x.pdf", "content")
    for doc_type in DOC_TYPES:
        assert doc_type in prompt


def test_needs_review_boundary():
    """At or below the threshold goes to a person; only above it is accepted.

    Uses the configured threshold (0.75 by default and in docker-compose), so
    this also checks that the configured value can be compared with a number.
    """
    threshold = classifier.CONFIDENCE_THRESHOLD
    assert classifier.needs_review(threshold - 0.01) is True
    assert classifier.needs_review(threshold) is True
    assert classifier.needs_review(threshold + 0.01) is False


def test_confidence_threshold_is_a_number():
    from app import config

    assert isinstance(config.CONFIDENCE_THRESHOLD, float)


def test_bad_confidence_threshold_fails_at_startup():
    """A typo in the env var should stop the app, not break the first review check."""
    env = {**os.environ, "CONFIDENCE_THRESHOLD": "not-a-number"}
    result = subprocess.run(
        [sys.executable, "-c", "import app.config"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "ValueError" in result.stderr
