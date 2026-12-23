# Data acquisition plan and progress

## Goal (first useful release)

- Build a deduplicated source catalog of at least 10,000 CTF challenges, with URLs, event/year, category, and technique tags.
- Derive at least 3,000 action/tool-family labels only from sources whose license or permission allows this use.
- Pair at least 500 labels with pre-solve prompts and player-facing artifacts. Keep all writeup text, flags, and solve outputs in the label pipeline only.
- Evaluate on a held-out event and measure tool-routing utility in a controlled CTF agent run before claiming practical gains.

## Acquisition rules

- Writeup content is never a model input. Store raw text only where the source explicitly licenses/requires it; prefer deriving compact labels and deleting the temporary text.
- Store source URL, author, event/year, category, license evidence and retrieval date with every record. Keep challenge and writeup licenses separate.
- A public link or a repository's MIT license does not automatically license a linked third-party writeup. For unclear sources, retain only source links/metadata and do not download full text.
- Obey API request limits and use published APIs. Never fetch the ctf42 writeup endpoint without a key and reviewed terms.
- Remove answer-like strings from model input, exclude category/name/event path from X, and split by event/round or challenge family.

## Source sizing and status (17 Dec 2026)

| Source | Reported size | What it can provide | Current decision/status |
|---|---:|---|---|
| [ctf42 API](https://ctf42.online/api/) | 21,980 challenges / 505 events / 4,268 techniques | Structured challenge catalog, technique tags, handout links; detail API adds prompt | Full 21,980-row metadata catalog downloaded (2011–2026, 11 categories, 4,268 unique technique labels). 1,200 sanitized detail prompts retained (200 each in six common categories). 61 answer-like spans were redacted across acquisition; blank and duplicate prompts were dropped. No writeup bodies stored. API/docs describe free read-only use for agents; prompt text remains attributed to its challenge source. |
| CTF Search dataset | 23,940 writeups | Full text, event/task/category/URL | 94.2 MB JSON; no explicit license found. Do not import raw text. Keep as discovery/reference source until permission/license is clear. |
| Hope0351 CTF-collection | 3,499+ indexed items, ~2.5 GB full collection | Large URL/repository index | Repository MIT covers curation; sub-source content keeps its original license. Use as discovery index only. |
| CYBER_CPT (Hugging Face) | 457,942 mixed records; 2,363 tagged CTF writeups | Multilingual cybersecurity text and CTF subsets | Dataset card says CC BY 4.0 but gated. Do not accept terms or authenticate as the user. Await user-side access before download. |
| CTFW / FlowGraph | 3,204 packaged records across train/val/test; paper describes 3,154 CTFW documents | Procedural sentence/flow annotations | Downloaded 8.6 MB tar. Inspection found only placeholder text in the sentences, so it cannot provide usable action labels in this release. Kept in work cache for audit, excluded from training. |
| [CyberStudents CTF archive](https://github.com/cyberstudentsfoundation/csd-ctf) | 6 rounds, 55 challenge folders | CC BY 4.0 challenge descriptions, player files and official writeups | Cloned locally. Converted 55 leak-separated records; 40 file summaries; 33 contain at least one extracted tool-family label. Raw writeup text and flags are omitted from converted data. |
| [SunshineCTF public challenge repos](https://github.com/SunshineCTF/SunshineCTF-2025-Public) | 2019–2025; 106 retained descriptions | Each included year states MIT (unless otherwise specified); repo and commit recorded per row | Imported only player-facing `description.md`; excluded 13 already-trained source IDs, one flag-like description, unsupported categories and held-out overlaps. 67 titles were new to the ctf42 catalog; 39 existing catalog titles gained full player text. Paired grouped-CV showed little/no gain for current ComplementNB; keep as a candidate source, not current production train. 2017–2018 skipped because no clear repo license was found. |
| [CTFTiny](https://github.com/NYU-LLM-CTF/CTFTiny) | 50 benchmark challenges | GPL-2.0 repository | Audit-only: all 50 challenge descriptions matched the local NYU catalog exactly; not imported as new training rows. |
| NYU CTF Bench | 257 records (57 development + 200 test) | Player prompts, files, six category labels | Existing baseline source; keep official test out of tuning and treat previously observed test results as exploratory. |
| Noonomyen TCTT 2023 | 7 curated weak-label examples so far | Thai category/action traces | Specific page labels CC BY-NC-SA 4.0. Kept separate; no matched challenge artifacts yet. |
| ctf.in.th / CyberWriteups / CTF Pal / Thai blogs | Thousands of indexed links reported across sources | Discovery metadata and candidate URLs | No corpus-wide content license verified. Retain as link/source candidates only. |

Counts refer to different record types and must not be summed as if they were a single paired training set.

## Iteration loop

1. Acquire and audit a bounded batch. Record counts, coverage, source, license, and dedup hashes.
2. Convert to two tables: pre-solve `X` and post-solve `y`; reject any row with answer leakage or ambiguous provenance.
3. Run grouped cross-validation on development sources and record model, features, seed, and metrics each time.
4. Tune only with grouped CV. Keep a source/event-held-out set for final evaluation.
5. Compare TF-IDF/LinearSVC and simple baselines first. Add more complex models only when they improve repeated grouped CV.
6. Run same-agent A/B on authorized local challenges; measure top-k useful tool suggestion, calls to first useful result, irrelevant calls, wall time, and solve rate.

## Current scale gap

The metadata catalog goal is met: 21,980 unique rows. A separate tag-to-family regex pass finds 3,182 rows with at least one weak tool-family proxy (3,435 mapped labels across 11 families); these are not observed tool use and are excluded from claims about actual first actions. The challenge/writeup rights for those upstream records are not audited, so these rows remain discovery/supervision-only until terms are checked. The cleanly licensed local CSD archive contributes 55 challenge examples, but only 10 currently overlap the tool-family evaluation schema. The 500 paired-example goal is not yet met with reviewed, rights-cleared action labels. Next work expands pre-solve prompt pairing, then prioritizes direct action annotations from clearly licensed traces.

## Current iteration targets

- Data: retain 1,200 ctf42 pre-solve prompts (200 each for crypto, forensics, misc, pwn, reverse, web), with source IDs and event groups; exclude writeup/flag material. **Met:** zero blank, duplicate or flag-like prompts after audit.
- Category model: report repeated event-year grouped macro-F1 and top-2; target macro-F1 >= 0.40 and top-2 >= 0.60 on ctf42 development CV, without tuning on CSD. **ComplementNB met both (macro-F1 0.429 ± 0.027; top-2 0.618 ± 0.019), improving on LinearSVC (0.418 / 0.596).**
- Tool ranker: compare against category-frequency prior; grouped Recall@3 is 0.948 for the prior and 0.955 for text-only blend, while top-1 is 0.793 and 0.797. The gain is small; the 10-record CSD check does not confirm a gain. Keep as an experimental reranker only.
- Utility: do not claim time savings until a same-agent controlled CTF run measures useful-first-action rate, unnecessary calls, solve rate and elapsed time.

| NYU CTF Bench development | 57 candidate prompts (2013–2016), six classes | Candidate only; paired grouped CV changes little on current prompt domain; license conflict (repo GPL-2.0 vs paper datasheet Apache-2.0), internal experiment only pending clarification. |
