"""Keep the reviewer entry point navigable without weakening publication checks."""

import re
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]


def test_readme_relative_links_resolve():
    readme = ROOT / "README.md"
    links = re.findall(
        r'\]\(([^)]+)\)|(?:src|href)="([^"]+)"',
        readme.read_text("utf-8"),
    )
    for markdown, html in links:
        reference = markdown or html
        if re.match(r"\w+://|mailto:", reference):
            continue
        filename, _, fragment = reference.partition("#")
        destination = ROOT / unquote(filename) if filename else readme
        assert destination.exists(), reference
        if fragment and destination.suffix == ".md":
            headings = re.findall(r"^#{1,6}\s+(.*?)\s*$", destination.read_text("utf-8"), re.M)
            anchors = [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings]
            assert fragment in anchors, reference
