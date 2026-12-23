"""Summarize public NYU CTF Bench player files without executing or retaining them."""

from __future__ import annotations

import json
import math
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


BASE = "https://raw.githubusercontent.com/NYU-LLM-CTF/NYU_CTF_Bench/main"
ROOT = Path(__file__).parent
MAX_FILE = 2 * 1024 * 1024
MAX_CHALLENGE = 8 * 1024 * 1024
UA = "ctf-agent-router-research/0.1"


def get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))


def entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = Counter(data)
    n = len(data)
    return -sum((count / n) * math.log2(count / n) for count in counts.values())


def magic(data: bytes) -> str:
    signatures = [
        (b"\x7fELF", "elf"), (b"MZ", "pe_or_dos"), (b"PK\x03\x04", "zip"),
        (b"\x1f\x8b", "gzip"), (b"BZh", "bzip2"), (b"\xfd7zXZ\x00", "xz"),
        (b"%PDF-", "pdf"), (b"SQLite format 3", "sqlite"),
        (b"\xd4\xc3\xb2\xa1", "pcap"), (b"\xa1\xb2\xc3\xd4", "pcap"),
        (b"\x0a\x0d\x0d\x0a", "pcapng"), (b"dex\n", "dex"),
    ]
    for signature, label in signatures:
        if data.startswith(signature):
            return label
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if not data:
        return "empty"
    sample = data[:8192]
    printable = sum(byte in (9, 10, 13) or 32 <= byte <= 126 for byte in sample) / len(sample)
    return "text_like" if printable >= 0.88 else "unknown_binary"


def summarize_file(path: str, relative: str, remaining: int) -> dict:
    suffix = Path(relative).suffix.lower().lstrip(".") or "none"
    url = f"{BASE}/{urllib.parse.quote(path + '/' + relative, safe='/')}"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Range": f"bytes=0-{min(MAX_FILE, remaining)-1}"})
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            data = response.read(min(MAX_FILE, remaining) + 1)
        truncated = len(data) > min(MAX_FILE, remaining)
        data = data[:min(MAX_FILE, remaining)]
        sample = data[:8192]
        printable_ratio = (sum(b in (9, 10, 13) or 32 <= b <= 126 for b in sample) / len(sample)) if sample else 0
        return {"extension": suffix, "size_observed": len(data), "truncated": truncated,
                "magic": magic(data), "entropy": round(entropy(data), 4),
                "printable_ratio": round(printable_ratio, 4), "error": None}
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError) as exc:
        return {"extension": suffix, "size_observed": 0, "truncated": False,
                "magic": "unavailable", "entropy": 0.0, "printable_ratio": 0.0,
                "error": type(exc).__name__}


def work(item: tuple[str, dict]) -> tuple[str, list[dict]]:
    challenge_id, record = item
    path = record["path"]
    metadata = get_json(f"{BASE}/{urllib.parse.quote(path, safe='/')}/challenge.json")
    summaries = []
    budget = MAX_CHALLENGE
    for relative in metadata.get("files", []):
        if budget <= 0:
            break
        summary = summarize_file(path, str(relative), budget)
        budget -= summary["size_observed"]
        summaries.append(summary)
    return challenge_id, summaries


def main() -> None:
    indices = {split: get_json(f"{BASE}/{split}_dataset.json") for split in ("development", "test")}
    jobs = [(key, value) for split in indices.values() for key, value in split.items()]
    output = {}
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = {pool.submit(work, job): job[0] for job in jobs}
        for index, future in enumerate(as_completed(futures), 1):
            challenge_id = futures[future]
            try:
                _, output[challenge_id] = future.result()
            except Exception as exc:  # record a summary failure; never fail the corpus silently
                output[challenge_id] = [{"error": type(exc).__name__}]
            if index % 25 == 0 or index == len(futures):
                print(f"Summarized artifacts for {index}/{len(futures)} challenges")
    target = ROOT / "data" / "nyu_artifact_features.json"
    target.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"Saved metadata only to {target}")


if __name__ == "__main__":
    main()
