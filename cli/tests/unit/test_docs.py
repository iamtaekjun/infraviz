"""Phase 1c DoD: README "known limitations" matches SPEC §14 and docs/LIMITATIONS.md."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _bullets(text: str, heading: str) -> list[str]:
    section = text.split(heading, 1)[1]
    lines = section.splitlines()[1:]
    out = []
    for line in lines:
        if line.startswith("#"):
            break
        if line.startswith("- "):
            out.append(line.strip())
    return out


def test_readme_limitations_match_spec() -> None:
    spec = _bullets((ROOT / "docs" / "SPEC.md").read_text(encoding="utf-8"), "## 14. 알려진 한계")
    readme = _bullets((ROOT / "README.ko.md").read_text(encoding="utf-8"), "## 알려진 한계")
    english = _bullets((ROOT / "README.md").read_text(encoding="utf-8"), "## Known limitations")
    assert len(english) == len(spec), "README.md must translate every SPEC §14 limitation"
    limitations = _bullets(
        (ROOT / "docs" / "LIMITATIONS.md").read_text(encoding="utf-8"), "# 알려진 한계"
    )
    assert spec and readme == spec and limitations == spec


def test_verify_status_matches_verify_md() -> None:
    """CONF-UNVERIFIED reads infraviz.verify_status; it must agree with docs/VERIFY.md."""
    import re

    from infraviz.verify_status import STATUS

    text = (ROOT / "docs" / "VERIFY.md").read_text(encoding="utf-8")
    documented = dict(re.findall(r"^## (V-\d{3}) .*?\n(?:- .*\n)*?- 상태: (\w+)", text, re.M))
    assert documented == STATUS


def test_rules_are_listed_in_spec() -> None:
    from infraviz.analyze.rules import RULES

    spec = (ROOT / "docs" / "SPEC.md").read_text(encoding="utf-8")
    for rule in RULES:
        assert f"| {rule.spec.rule_id} |" in spec, rule.spec.rule_id
