"""The unused legacy macro view must not remove shared UI evidence."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "apps/web/src"


def test_unused_macro_view_and_exclusive_copy_are_absent():
    assert not (ROOT / "components/MacroHealthView.tsx").exists()
    for locale in ("en", "vi"):
        messages = json.loads((ROOT / f"i18n/{locale}.json").read_text("utf-8"))
        assert {key for key in messages if key.startswith("macro.")} == {"macro.sampleBadge"}
        assert "nav.nextStepAria" not in messages
        assert "play.ctaMethod" not in messages
        assert "nav.breadcrumbAria" in messages
        assert "nav.story" in messages
        assert "sampleBanner.collapsedLabel" in messages
    assert (ROOT / "app/(en)/macro-health/page.tsx").exists()
    assert (ROOT / "app/vi/macro-health/page.tsx").exists()
