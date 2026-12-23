"""Extract noisy post-solve action labels from local Markdown writeups.

Raw writeup text is read only to produce a compact label record and is never
copied to the output. The resulting labels must not be used as model features.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


TOOLS = {
    "file_triage": ["file", "strings", "exiftool", "binwalk", "xxd", "hexdump"],
    "network_pcap": ["wireshark", "tshark", "tcpdump", "scapy", "zeek"],
    "binary_reverse": ["ghidra", "radare2", "r2", "objdump", "readelf", "ida", "cutter", "angr"],
    "pwn_debug": ["gdb", "pwndbg", "checksec", "gef", "pwntools"],
    "crypto_encoding": ["openssl", "sage", "hashcat", "john", "cyberchef", "rsatool"],
    "web_api": ["curl", "burp", "ffuf", "gobuster", "sqlmap", "httpie", "wget"],
    "mobile_apk": ["adb", "apktool", "jadx", "objection", "frida"],
    "forensics": ["volatility", "autopsy", "foremost", "scalpel", "steghide", "zsteg"],
    "scripting_automation": ["python", "python3", "bash", "pwsh", "powershell", "node"],
}
ALIASES = {tool: family for family, tools in TOOLS.items() for tool in tools}
COMMAND = re.compile(r"(?<![\w./-])(" + "|".join(sorted(map(re.escape, ALIASES), key=len, reverse=True)) + r")(?![\w.-])", re.I)
FENCE = re.compile(r"```([^\n`]*)\n(.*?)```", re.S)
INLINE = re.compile(r"`([^`\n]{1,240})`")


def classify_markdown(text: str) -> dict:
    evidence = []
    for match in FENCE.finditer(text):
        block = match.group(2)
        hits = [ALIASES[m.group(1).lower()] for m in COMMAND.finditer(block)]
        if hits:
            evidence.extend((family, "code_block", 0.9) for family in hits)
    for match in INLINE.finditer(text):
        value = match.group(1)
        hits = [ALIASES[m.group(1).lower()] for m in COMMAND.finditer(value)]
        if hits:
            evidence.extend((family, "inline_command", 0.7) for family in hits)
    if not evidence:
        # Prose mentions are weak evidence, so they are kept distinct and low confidence.
        for match in COMMAND.finditer(text):
            evidence.append((ALIASES[match.group(1).lower()], "prose_mention", 0.35))
    sequence = []
    for family, kind, confidence in evidence:
        if not sequence or sequence[-1]["family"] != family:
            sequence.append({"family": family, "evidence": kind, "confidence": confidence})
    return {
        "action_sequence": sequence,
        "tool_families": list(dict.fromkeys(item["family"] for item in sequence)),
        "first_action": sequence[0]["family"] if sequence else None,
        "label_confidence": round(sum(item["confidence"] for item in sequence) / len(sequence), 3) if sequence else 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("writeups", type=Path, help="Directory containing Markdown writeups")
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--event", default="unknown")
    parser.add_argument("--year", default="unknown")
    parser.add_argument("--language", default="unknown")
    parser.add_argument("--license-status", default="unreviewed")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    records = []
    for path in sorted(args.writeups.rglob("*.md")):
        labels = classify_markdown(path.read_text(encoding="utf-8", errors="replace"))
        records.append({
            "source_id": args.source_id,
            "source_url": "",
            "event": args.event,
            "year": args.year,
            "language": args.language,
            "challenge_key": path.stem,
            "category": "unknown",
            **labels,
            "evidence_kind": "weak_writeup_trace",
            "license_status": args.license_status,
            "reviewed": False,
        })
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(records)} compact label records to {args.output}")


if __name__ == "__main__":
    main()
