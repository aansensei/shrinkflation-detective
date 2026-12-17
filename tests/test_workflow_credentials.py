"""Workflow checkout tokens must not persist in repository credentials."""

import re
from pathlib import Path


def test_workflow_checkout_credentials_do_not_persist():
    workflows = Path(__file__).resolve().parents[1] / ".github/workflows"
    for path in workflows.glob("*.yml"):
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"(?m)^( +)- uses: actions/checkout@[^\n]+\n", text):
            tail = text[match.end():]
            following = re.split(r"(?m)^" + match[1] + r"(?:- |[a-z])", tail, maxsplit=1)[0]
            assert "persist-credentials: false" in following, path.name
        assert "permissions: write-all" not in text


def test_no_workflow_uploads_blinded_review_assignments():
    workflows = Path(__file__).resolve().parents[1] / ".github/workflows"
    for path in workflows.glob("*.yml"):
        text = path.read_text(encoding="utf-8")
        assert "evaluator_manifest" not in text, path.name
        assert "matching-evaluator" not in text, path.name
        assert "blind_review_pack" not in text, path.name
