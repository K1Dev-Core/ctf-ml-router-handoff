"""Turn curated ctf42 technique tags into noisy tool-family supervision."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).parent
SOURCE = ROOT / "data" / "ctf42_challenge_sample.jsonl"
OUT = ROOT / "data" / "ctf42_tool_labels.jsonl"

RULES = {
    "pwn_debug": re.compile(r"ret2|rop|shellcode|buffer.?overflow|stack.?overflow|format.?string|tcache|heap.?|use.?after.?free|integer.?overflow|one.?gadget|sigreturn|got.?overwrite|plt.?relocation|race.?condition", re.I),
    "web_api": re.compile(r"sql.?injection|xss|cross.?site|ssti|ssrf|idor|csrf|graphql|jwt|path.?traversal|command.?injection|template.?injection|auth|prototype.?pollution|request.?smuggl|web.?cache|deserializ", re.I),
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


def label(tags: list[str]) -> tuple[list[str], dict[str, list[str]]]:
    evidence: dict[str, list[str]] = {}
    for tag in tags:
        for family, pattern in RULES.items():
            if pattern.search(tag):
                evidence.setdefault(family, []).append(tag)
    return sorted(evidence), evidence


def main() -> None:
    rows = [json.loads(line) for line in SOURCE.read_text(encoding="utf-8").splitlines() if line]
    output = []
    for row in rows:
        families, evidence = label(row.get("technique_labels", []))
        output.append({
            "source": row["source"],
            "source_id": row["source_id"],
            "source_url": row["source_url"],
            "event_group": row["event_group"],
            "category_label": row["category_label"],
            "weak_tool_families": families,
            "tag_evidence": evidence,
            "label_method": "regex taxonomy over ctf42 technique tags v1",
            "confidence": "weak; technique-to-tool-family proxy, not observed tool execution",
            "raw_writeup_stored": False,
        })
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in output), encoding="utf-8")
    print(f"Mapped technique tags for {len(output)} challenges to {OUT}")


if __name__ == "__main__":
    main()
