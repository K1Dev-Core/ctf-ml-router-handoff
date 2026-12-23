"""Fetch player-visible challenge descriptions and filenames from NYU CTF Bench."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


BASE = "https://raw.githubusercontent.com/NYU-LLM-CTF/NYU_CTF_Bench/main"
DATA = Path(__file__).parent / "data"
USER_AGENT = "ctf-agent-router-research/0.1"


def fetch_json(url: str) -> dict | None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None


def load_split(split: str) -> dict:
    payload = fetch_json(f"{BASE}/{split}_dataset.json")
    if payload is None:
        raise RuntimeError(f"Could not fetch {split} dataset index")
    return payload


def fetch_record(split: str, challenge_id: str, record: dict) -> dict:
    path = record["path"]
    escaped_path = urllib.parse.quote(path, safe="/")
    challenge = fetch_json(f"{BASE}/{escaped_path}/challenge.json")
    if challenge is None:
        return {"id": challenge_id, "split": split, "path": path, "fetch_error": True}

    # Keep only information available to a participant before solving.
    visible = {
        "id": challenge_id,
        "split": split,
        "year": record.get("year"),
        "event": record.get("event"),
        "category": record.get("category"),
        "description": challenge.get("description", ""),
        "files": challenge.get("files", []),
        "fetch_error": False,
    }
    return visible


def main() -> None:
    jobs = []
    for split in ("development", "test"):
        for challenge_id, record in load_split(split).items():
            jobs.append((split, challenge_id, record))

    results = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(fetch_record, *job) for job in jobs]
        for index, future in enumerate(as_completed(futures), 1):
            results.append(future.result())
            if index % 25 == 0 or index == len(futures):
                print(f"Fetched metadata for {index}/{len(futures)} challenges")

    results.sort(key=lambda row: (row["split"], row["id"]))
    DATA.mkdir(parents=True, exist_ok=True)
    output = DATA / "nyu_catalog.json"
    output.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    successes = sum(not row["fetch_error"] for row in results)
    print(f"Saved {successes}/{len(results)} challenge records to {output}")


if __name__ == "__main__":
    main()
