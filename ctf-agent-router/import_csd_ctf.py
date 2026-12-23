"""Convert CC BY 4.0 CyberStudents CTF archive into leak-separated records."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent
SOURCE = ROOT / "source_cache" / "csd-ctf"
sys.path.insert(0, str(ROOT))
from extract_artifact_features import entropy, magic  # noqa: E402
from extract_writeup_labels import classify_markdown  # noqa: E402

SOURCE_URL = "https://github.com/cyberstudentsfoundation/csd-ctf"
SOURCE_FILE_URL = "https://github.com/cyberstudentsfoundation/csd-ctf/blob/main/"
MAX_ARTIFACT_BYTES = 1024 * 1024


def safe_artifact_metadata(path: Path) -> dict:
    ext = path.suffix.lower().lstrip(".") or "none"
    try:
        size = path.stat().st_size
        with path.open("rb") as stream:
            data = stream.read(MAX_ARTIFACT_BYTES + 1)
        truncated = len(data) > MAX_ARTIFACT_BYTES
        data = data[:MAX_ARTIFACT_BYTES]
        sample = data[:8192]
        ratio = (sum(b in (9, 10, 13) or 32 <= b <= 126 for b in sample) / len(sample)) if sample else 0
        return {"extension": ext, "magic": magic(data), "size_observed": len(data),
                "size_bucket": "large" if size > 65536 else "small",
                "entropy": round(entropy(data), 4), "printable_ratio": round(ratio, 4),
                "truncated": truncated, "error": None}
    except OSError as exc:
        return {"extension": ext, "magic": "unavailable", "size_observed": 0,
                "size_bucket": "unknown", "entropy": 0.0, "printable_ratio": 0.0,
                "truncated": False, "error": type(exc).__name__}


def sections(text: str) -> tuple[str, str]:
    pre, marker, post = text.partition("## Write-up")
    prompt = []
    for line in pre.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if re.match(r"[-*]\s*(Published|Category|Points|Author):", stripped, re.I):
            continue
        if re.match(r"##\s+(Attachments|Hint)", stripped, re.I):
            break
        if stripped.startswith("#"):
            continue
        if stripped.startswith(("Description:", "Tip:")):
            stripped = stripped.partition(":")[2].strip()
        prompt.append(stripped)
    return "\n".join(prompt), post if marker else ""


def category_value(text: str) -> str:
    match = re.search(r"^-\s*Category:\s*(.+?)\s*$", text, re.M | re.I)
    return match.group(1).strip() if match else "unknown"


def attachments(text: str) -> list[str]:
    match = re.search(r"## Attachments(.*?)(?=\n## |\Z)", text, re.S | re.I)
    if not match:
        return []
    return re.findall(r"\[[^\]]+\]\(([^)]+)\)", match.group(1))


def main() -> None:
    records = []
    for path in sorted((SOURCE / "rounds").glob("*/**/challenge.md")):
        raw = path.read_text(encoding="utf-8", errors="replace")
        prompt, writeup = sections(raw)
        if not prompt:
            continue
        prompt = re.sub(r"(?i)\b[a-z0-9_-]{2,20}\s*\{[^}\r\n]*\}", "[FLAG_FORMAT]", prompt)
        files = []
        summaries = []
        for rel in attachments(raw):
            # Resolve and constrain all paths to the already-cloned source tree.
            local = (path.parent / rel).resolve()
            if not local.is_relative_to(SOURCE.resolve()) or not local.is_file():
                continue
            files.append(Path(rel).suffix.lower().lstrip(".") or "none")
            summaries.append(safe_artifact_metadata(local))
        labels = classify_markdown(writeup)
        round_number = path.parts[-3]
        source_rel = path.relative_to(SOURCE).as_posix()
        record = {
            "source_id": "cyberstudents-csd-ctf",
            "source_url": SOURCE_FILE_URL + source_rel.replace(" ", "%20"),
            "license": "CC-BY-4.0",
            "event_group": f"CSD-CTF-round-{round_number}",
            "challenge_key_hash": __import__("hashlib").sha256(f"CSD-{round_number}-{path.parent.name}".encode()).hexdigest()[:16],
            "category_label": category_value(raw),
            "pre_solve_text": prompt,
            "file_extensions": files,
            "artifact_features": summaries,
            "tool_labels": labels["tool_families"],
            "action_sequence": labels["action_sequence"],
            "first_action": labels["first_action"],
            "label_confidence": labels["label_confidence"],
            "label_kind": "weak_label_from_official_writeup",
            "raw_writeup_stored": False,
            "flags_stored": False,
        }
        records.append(record)
    out = ROOT / "data" / "csd_ctf_examples.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    print(f"Converted {len(records)} challenges; saved pre-solve inputs + compact labels to {out}")


if __name__ == "__main__":
    main()
