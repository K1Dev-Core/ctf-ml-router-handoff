"""Derive explicitly weak tool-family proxies from ctf42 catalog tags.

These are separate supervision-only rows. Technique tags are not part of model
input and are not evidence that any particular tool was used.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).parent
SOURCE = ROOT / "data" / "ctf42_catalog_full.jsonl"
OUT = ROOT / "data" / "ctf42_catalog_weak_labels.jsonl"

RULES = {
    "pwn_debug": re.compile(r"ret2|rop|shellcode|buffer.?overflow|stack.?overflow|format.?string|tcache|heap.?|use.?after.?free|integer.?overflow|one.?gadget|sigreturn|got.?overwrite|race.?condition", re.I),
    "web_api": re.compile(r"sql.?injection|xss|cross.?site|ssti|ssrf|idor|csrf|graphql|jwt|path.?traversal|command.?injection|template.?injection|auth|prototype.?pollution|deserializ", re.I),
    "crypto_encoding": re.compile(r"\brsa\b|\bxor\b|cipher|crypt|encrypt|decrypt|base(16|32|58|64|85)|encoding|lattice|elliptic|\becc\b|\bdsa\b|\becdsa\b|hash|padding|known.?plaintext|substitution|frequency.?analysis|prng|lcg", re.I),
    "binary_reverse": re.compile(r"revers|custom.?vm|emulator|decompil|disassembl|obfuscat|byte.?code|firmware.?revers|binary.?patch|instruction.?set", re.I),
    "network_pcap": re.compile(r"pcap|packet|wireshark|dns.?tunnel|protocol.?analysis|tcp.?stream|network.?traffic|network.?protocol", re.I),
    "forensics": re.compile(r"forensic|steganograph|stego|metadata|file.?carv|memory.?dump|browser.?artifact|log.?analysis|disk.?image|timeline", re.I),
    "mobile_apk": re.compile(r"android|\bapk\b|mobile|ios.?app|frida|objection", re.I),
    "osint": re.compile(r"\bosint\b|geolocation|open.?source.?intelligence|social.?media.?investigat|username.?enumerat", re.I),
    "cloud_iam": re.compile(r"cloud|\baws\b|\bazure\b|\bgcp\b|iam|kubernetes|container.?escape", re.I),
    "hardware_iot": re.compile(r"hardware|jtag|\biot\b|fpga|side.?channel|firmware.?analysis", re.I),
    "file_triage": re.compile(r"file.?format|magic.?bytes|archive.?file|zip.?crack|document.?metadata|image.?metadata", re.I),
}


def main() -> None:
    output = []
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        row = json.loads(line)
        evidence = {}
        for tag in row.get("technique_labels", []):
            for family, pattern in RULES.items():
                if pattern.search(tag):
                    evidence.setdefault(family, []).append(tag)
        output.append({
            "source": row["source"], "source_id": row["source_id"],
            "source_url": row["source_url"],
            "event_group": f"ctf42:{row.get('event_slug')}:{row.get('year')}",
            "category_label": row.get("category_label"),
            "weak_tool_families": sorted(evidence), "tag_evidence": evidence,
            "label_method": "regex taxonomy over ctf42 technique tags v1",
            "confidence": "weak proxy; not observed tool execution",
            "raw_writeup_stored": False,
        })
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in output), encoding="utf-8")
    print(f"Wrote {len(output)} supervision-only weak-label rows to {OUT}")


if __name__ == "__main__":
    main()
