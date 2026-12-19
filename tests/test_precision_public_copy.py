"""Public precision copy must not contradict the published measured artifact."""

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STALE = re.compile(
    r"(?:event |verified )?precision (?:is |remains )?(?:unmeasured|not measured yet)"
    r"|(?:original |60[- ]event |package[- ]size |precision )"
    r"(?:[\w-]+\s+){0,3}(?:sample|sheet) (?:is |remains |still )?ungraded"
    r"|package[- ]size sample still needs"
    r"|(?:sampled events await review|sampled records are waiting for manual review)"
    r"|(?:precision awaits owner review|no precision estimate is published)"
    r"|(?:finish the frozen manual grading|grade the package-size sample)"
    r"|(?:ca mẫu chờ chấm tay|hồ sơ mẫu đang chờ kiểm tra thủ công)",
    re.IGNORECASE,
)


def stale_claims(text: str) -> list[str]:
    """Find present claims, allowing explicitly conditional missing artifact descriptions."""
    paragraphs = re.split(r"\n\s*\n", text)
    result = []
    for paragraph in paragraphs:
        normalized = " ".join(paragraph.split())
        for match in STALE.finditer(normalized):
            result.append(match.group())
    return result


@pytest.mark.parametrize("claim", [
    "The original 60-event manual sheet remains ungraded.",
    "Event precision remains unmeasured.",
    "The package-size sample still needs\n the owner's manual grading.",
    "Event precision is not measured yet.",
    "60 sampled events await review.",
])
def test_stale_precision_claims_detected(claim):
    assert stale_claims(claim)


def test_published_precision_copy_is_current():
    artifact = json.loads(
        (ROOT / "apps/web/public/data/package-size-precision.json").read_text("utf-8")
    )
    if not artifact.get("scenarios"):
        return
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode("utf-8")
    violations = []
    for name in tracked.split("\0"):
        if not (
            name.endswith(".md")
            or name.startswith("apps/web/src/") and name.endswith((".json", ".ts", ".tsx"))
        ):
            continue
        path = ROOT / name
        if not path.exists():
            continue
        for claim in stale_claims(path.read_text("utf-8")):
            violations.append(f"{name}: {claim}")
    assert not violations, "\n".join(violations)
