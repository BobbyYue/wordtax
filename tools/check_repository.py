#!/usr/bin/env python3
"""Verify WordTax repository consistency, progressive-disclosure budget, links, and public privacy boundaries."""
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

PRIVACY_PATTERNS = {
    "internal_url": re.compile(
        r"https?://[^\s<>\"']*(?:bytedance\.(?:[a-z0-9-]+\.)?larkoffice\.com|tiktok-row\.net|bytetech\.info|bytedance\.net|byted\.org|aeolus-sg)",
        re.I,
    ),
    "personal_path": re.compile(r"/Users/(?!\[|\{|<|\.\.\.|\*|\^|username|yourname)[A-Za-z0-9_.-]+/"),
    "internal_business_entity": re.compile(
        r"(?:\bVOODOO\b|\bOneAsk\b|\bserved_dollar_cost\b|\b4\.546M\b|\b717\.0K\b|\b6468921495\b|IAA\s*大盘|\bbytedance\b|\b(?:ehzy|gml4|wm66|clki|bryt|kc8dw|pllj|c6r7|EH4fdp27SoCgXGxqyhZmDvQbyTc)\b)",
        re.I,
    ),
    "github_token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{25,}|github_pat_[A-Za-z0-9_]{30,})\b"),
    "provider_key": re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}\b"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}

REQUIRED_FILES = [
    "VERSION",
    "LICENSE",
    "README.md",
    "README.en.md",
    "CHANGELOG.md",
    "SKILL.md",
    ".gitignore",
    ".github/workflows/tests.yml",
    "config/scoring.json",
    "config/lenses.json",
    "config/probes.json",
    "config/profiles.json",
    "examples/README.md",
    "examples/zh-warehouse-decision/draft-diagnosis.html",
    "examples/zh-warehouse-decision/revision-comparison.html",
    "examples/zh-pretty-slop-trap/diagnosis-report.html",
    "examples/en-cache-postmortem/diagnosis-report.html",
    "appendix/README.md",
    "appendix/archive/wordtax_math_principles.html",
    "appendix/archive/wordtax_orthogonality_collinearity_textbook.html",
]


def check_versions(errors):
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    scoring_cfg = json.loads((ROOT / "config/scoring.json").read_text(encoding="utf-8"))
    if scoring_cfg.get("v2_version") != version:
        errors.append(f"VERSION ({version}) != config/scoring.json v2_version ({scoring_cfg.get('v2_version')})")
    skill_txt = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    if f"v{version}" not in skill_txt:
        errors.append(f"SKILL.md does not mention current version v{version}")
    if len(skill_txt) > 4500:
        errors.append(f"SKILL.md exceeds progressive-disclosure budget: {len(skill_txt)} > 4500 chars")
    readme_txt = (ROOT / "README.md").read_text(encoding="utf-8")
    if "appendix/archive/" in readme_txt or "appendix/reports/" in readme_txt:
        errors.append("README.md front page must not link deep archived HTML textbooks directly; route through appendix/README.md")


def check_markdown_links(errors):
    md_files = [
        ROOT / "README.md",
        ROOT / "README.en.md",
        ROOT / "CHANGELOG.md",
        ROOT / "SKILL.md",
        ROOT / "examples/README.md",
        ROOT / "appendix/README.md",
        ROOT / "evals/README.md",
        *sorted((ROOT / "references").rglob("*.md")),
    ]
    link_re = re.compile(r"\[([^\]]+)\]\(([^)#]+)(?:#[^)]+)?\)")
    for md in md_files:
        if not md.exists():
            continue
        # strip fenced code blocks before scanning links
        txt = re.sub(r"```.*?```", "", md.read_text(encoding="utf-8"), flags=re.S)
        for m in link_re.finditer(txt):
            href = m.group(2).strip()
            if not href or href.startswith(("http://", "https://", "mailto:")):
                continue
            target = (md.parent / href).resolve()
            if not target.exists():
                errors.append(f"Broken relative link in {md.relative_to(ROOT)}: {href}")


def check_privacy_and_junk(errors):
    self_rel = Path(__file__).resolve().relative_to(ROOT)
    scanned = 0
    for p in sorted(ROOT.rglob("*")):
        if any(part in {".git", "__pycache__", ".venv", "node_modules"} for part in p.parts):
            continue
        if p.is_dir():
            continue
        rel = p.relative_to(ROOT)
        if p.name in {".DS_Store", ".env"} or p.suffix in {".pyc", ".pyo"}:
            errors.append(f"Disallowed local artifact present: {rel}")
            continue
        if rel == self_rel:
            continue
        scanned += 1
        raw = p.read_bytes()
        if b"\0" in raw:
            continue
        text = raw.decode("utf-8", errors="replace")
        for kind, pat in PRIVACY_PATTERNS.items():
            match = pat.search(text)
            if match:
                line = text.count("\n", 0, match.start()) + 1
                errors.append(f"Privacy/boundary hit [{kind}] in {rel}:L{line}")
    return scanned


def main():
    errors = []
    for req in REQUIRED_FILES:
        if not (ROOT / req).exists():
            errors.append(f"Missing required repository file: {req}")

    if not errors:
        check_versions(errors)
        check_markdown_links(errors)

    scanned = check_privacy_and_junk(errors)

    # Verify benchmark controls and historical replay
    for subcmd in ("controls", "historical"):
        res = subprocess.run(
            [sys.executable, "-B", str(ROOT / "evals/benchmark.py"), subcmd],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            errors.append(f"evals/benchmark.py {subcmd} failed: {res.stderr or res.stdout}")

    if errors:
        print(json.dumps({"passed": False, "scanned_files": scanned, "error_count": len(errors), "errors": errors[:40]}, ensure_ascii=False, indent=2))
        raise SystemExit(1)

    print(json.dumps({"passed": True, "version": (ROOT / "VERSION").read_text(encoding="utf-8").strip(), "scanned_files": scanned}, ensure_ascii=False))


if __name__ == "__main__":
    main()
