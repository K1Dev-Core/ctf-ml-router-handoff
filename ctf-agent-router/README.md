# CTF Agent Router — source plan and baseline

Run commands: see [the Thai quick-start guide](เริ่มตรงนี้_คู่มือรันโมเดล.md) or [HOW_TO_RUN.md](HOW_TO_RUN.md).

## Iteration status (17 Dec 2026)

- Downloaded 21,980 unique ctf42 metadata records (2011–2026; 11 categories; 4,268 distinct technique tags). The metadata catalog is not training input by itself.
- A separate regex mapping creates 3,182 supervision-only weak-label rows (3,435 family tags). These tags are proxies, not tool-use observations, and their challenge rights are not fully audited; do not interpret them as 3,182 licensed action traces.
- Balanced ctf42 detail set has 1,200 sanitized prompts (200 per six common categories), 477 event-year groups. The audit found no blank, duplicate, or flag-like prompt; 61 answer-like spans were redacted before use. Writeups and flag-format fields are omitted.
- Iteration 1 baseline: event-year grouped 5x4-fold TF-IDF/LinearSVC reached macro-F1 0.418 ± 0.027 and top-2 0.596 ± 0.029. A follow-up comparison selected TF-IDF + ComplementNB (alpha=0.1): macro-F1 0.429 ± 0.027 and top-2 0.618 ± 0.019. It also beat LinearSVC in a small 52-row CSD transfer check (macro-F1 0.370 vs 0.311 when both train on ctf42 only); treat that check as exploratory.
- Tool-family grouped CV on 376 weakly labeled prompts: category-frequency prior Recall@3 0.948, top-1 0.793; text blend at alpha 1 gives Recall@3 0.955, top-1 0.797. The gain is small; technique tags are proxies, not observed tool use.
- The current trained router is version 0.4.0: ComplementNB (alpha=0.1) predicts one of six categories; a six-family One-vs-Rest Logistic Regression ranks tool families. At inference the tool score is blended 50:50 with the category prior (hybrid_alpha=1.0).
- Adding ctf42 prompts to the NYU category model improved the 52-record CSD transfer macro-F1 from 0.300 to 0.442 (top-2 0.596). NYU-to-ctf42 transfer remains weak (macro-F1 0.198), showing source shift.
- External CSD tool-label check is only 10 rows; ML ranker top-1 hit was 0.60 versus category prior 0.90. It remains experimental and does not establish time saved. See `DATA_ACQUISITION_PLAN.md` for targets and rights status.
- New event-held-out check: 18 new 2025–2026 challenges (3 per category, unseen IDs/groups/text) yielded no-category accuracy 0.333, macro-F1 0.339, top-2 0.500. On a separate 14-row weak-tag tool holdout, Recall@3/Top-1 were 0.857/0.714 and matched the category-prior baseline exactly.

## Goal
Rank likely CTF tool/action families from evidence available before solving, so an agent can choose a useful first inspection step. Writeups are supervision only. They are never model input.

## Current baseline
Prototype: `train_router.py`. The current input is the public challenge description, artifact extensions, and safe summaries of participant-visible files. `extract_artifact_features.py` fetches files with per-file/per-challenge caps, does not execute them, and stores only metadata summaries (magic family, observed size, entropy, printable ratio, truncation status). No raw file bytes or strings are retained. Model: word + character TF-IDF with balanced LinearSVC. Labels: six NYU CTF Bench categories.

On the official NYU development/test split (57 train, 200 test), the metadata-only version reached accuracy 0.425, macro-F1 0.349, weighted-F1 0.374, top-2 accuracy 0.670. The earlier description + filename-extension-only run reached accuracy 0.350, macro-F1 0.272, weighted-F1 0.294, top-2 0.620. Majority baseline: accuracy 0.260, macro-F1 0.069, weighted-F1 0.107. File summaries improved this single exploratory test run, but the test set is small and must not be used for tuning. This does not yet establish useful agent-level time savings. See `reports/baseline_metrics.json` and `reports/test_predictions.json`.

## Data flow and leakage boundary

1. **Pre-solve input table:** public prompt, player-provided challenge artifacts, safe file metadata (extension, magic/MIME, size, entropy, printable ratio, file family). Never include answers, flags, solution code, writeup text, post-solve filenames, event/category paths, or hidden service credentials.
2. **Post-solve label table:** source URL, event/year/challenge key, category, first useful action, ordered tool families, outcome and confidence. Derived from writeups or solver logs; restricted to label generation.
3. Join only on challenge identity during training, then drop identity/source fields from X. Deduplicate mirrored writeups and keep all variants of one challenge in a single split.
4. Evaluate by held-out event/year/source. Report macro-F1 and Recall@k/MRR. For agent evaluation, compare same agent/model and time budget with and without routing; record calls to first useful finding, unnecessary calls, solve rate, and elapsed time.
5. Treat writeup steps as noisy successful-path labels. Authors omit failed attempts and may narrate in hindsight. Human-review a sample before using labels.

## Tool-router usage

Install the dependencies from `requirements.txt`, then train with:

```powershell
python train_tool_router.py
python predict_tool_router.py .\data\demo_input.json
```

Input JSON has a `description` and may include a known `category`. Without one, the package predicts a category first, then ranks the tool families. Scores are ranking values, not probabilities. The model uses weak ctf42 technique-tag proxies and should be treated as an experimental suggestion layer.

## CSV training exports

Run `python export_training_csv.py` to recreate:

- `data/training_category.csv` — 1,200 rows; `description` is X and `label_category` is y.
- `data/training_tools_weak.csv` — 376 rows; `description` plus `visible_category` are X and `label_tool_families` is the multi-label y. These targets are weak tag-to-family proxies.

The remaining columns (`source_id`, `event_group`, `source_url`, and label notes) are provenance/split metadata, not model features. The CSV keeps text readable; TF-IDF normalization is fitted inside each training fold to avoid validation leakage.

## Source inventory

| Source | Best use | Status / constraints |
|---|---|---|
| [NYU CTF Bench](https://github.com/NYU-LLM-CTF/NYU_CTF_Bench) | Main structured challenge benchmark; prompt and player-facing artifacts with development/test split | Catalog + safe artifact summaries fetched (257 entries). GPL-2.0 repo; inspect challenge-level provenance before redistributing artifacts. Challenge metadata has a flag field; it is omitted. |
| [Huntress CTF 2026 Bland3man archive](https://bland3man.github.io/2026-CTF-Huntress/) | Lane/category labels and writeup trace discovery; 189 writeups across warmups, metadata forensics, mobile, script analysis, binary RE, web | Strongly structured post-solve archive; not a pre-solve artifact set. Reuse/license not established. Public answers risk model-pretraining contamination. |
| [MFisher14 Huntress 2026 writeups](https://github.com/MFisher14/2026-Huntress-CTF-Writeups) | Successful solver workflow and automation/agent architecture | README describes deterministic opener, lane agents, and 561/561 clears. Post-solve labels only; inspect repo license and per-day files before reuse. |
| [LotusNinja Huntress 2026 archive](https://github.com/LotusNinjaG2G/huntress-ctf-2026-writeups) | Additional Huntress writeup traces | Linked from the official retrospective; license/artifact status still needs review. Post-solve only. |
| [team.dev Huntress 2026](https://blog.mylaptop.ai/blog/huntress.2026/) | Workflow, tools, timings, solver traces | AI-generated from logs/code per source; noisy labels. No blanket reuse license verified. Post-solve only. |
| [Huntress 2026 Tactical Log](https://bland3man.github.io/2026-CTF-Huntress/) | Structured challenge/lane writeup index and workflow retrospectives | Opened and verified: 189 writeups, 6 main lanes. |
| [Oscar's Universe Huntress 2026](https://oscarsuniverse.nexus/blog/huntress-ctf-2026/) | Candidate writeup archive | Link provided by user; inaccessible to current web fetcher. Needs alternate access and license check. |
| [CodeAsm](https://codeasm.sh/) | Candidate CTF/security post source | Link provided by user; homepage not accessible to current web fetcher; corpus structure/CTF coverage not verified. |
| [Michael Meade Huntress 2026](https://michaelmeade.org/huntress-ctf-2026/) | Candidate writeup/traces | Link provided by user; inaccessible to current web fetcher. Needs alternate access and license check. |
| [ctf.in.th writeup index](https://ctf.in.th/write-up/) | Thai event/writeup discovery; community index points to TCTT 2022–2025 and Women TCTT 2024 | Index, not a benchmark. Direct page access and reuse license not verified. Keep as discovery source until reviewed. |
| [Noonomyen blog](https://blog.noonomyen.com/) | Rich Thai CTF narratives and tool/action weak labels; RSS/sitemap aid discovery | Homepage shows 22 CTF writeups and events across 2023–2026, with category/event tags. A specific 2023 post has CC BY-NC-SA 4.0, but homepage says All Rights Reserved; check each post. |
| [Noonomyen TCTT 2023 writeups](https://blog.noonomyen.com/posts/ctf/thailand-cyber-top-talent-2023-senior-qualifier-writeups) | Detailed per-challenge action traces and Thai labels | Specific-page CC BY-NC-SA 4.0 noted by research. Non-commercial/share-alike; do not assume permission for other pages. |
| [K1GOD THCTT 2025 writeup](https://blog.k1god.com/posts/thailand_cyber_top_talent_2025_online_senior_ctf_writeup/) | Thai action traces and artifact context | Candidate; post-solve only. Check source license before reuse. |
| [TCTT 2023 Network Security writeups](https://surawit-y.medium.com/thailand-cyber-top-talent-2023-writeup-network-security-48303ace8555) | Thai network/pcap action labels | Search-indexed page with category-level traces. Medium reuse terms/license review needed. |
| [Women TCTT 2023 challenge repository](https://github.com/wongyos/WCTF23-Final-Round) | Paired challenge artifacts and category metadata | Repository lists 24 challenges across six categories. Audit licenses and exclude solution material before using as pre-solve inputs. |
| [ctf.in.th TCTT 2025 index](https://ctf.in.th/write-up/4124/) | Thai event and category discovery | Page availability/license unverified. |
| [TNI Cybersec NCSA Senior Write Up](https://github.com/TNI-Cybersec/NCSA_Senior_Write_Up) | Thai category/solution trace discovery | Per-repository license/artifact provenance must be checked. Post-solve only. |
| [STARoM00N CTF-Skills index](https://github.com/STARoM00N/CTF-Skills) | Pointers to Thai writeup pages and event indexes | Discovery only; verify upstream source license/content. |
| [SunshineCTF Archive](https://github.com/SunshineCTF/Archive) | Additional challenge files and solution traces, organized by event/year | Separate artifact vs solution directories; inspect each challenge license. Potential grouped evaluation source after audit. |
| [InterCode](https://github.com/princeton-nlp/intercode) | Interactive picoCTF tasks for agent evaluation | 100-task CTF subset; category distribution is skewed and has very few web challenges. Check task/upstream licenses. |
| [CyBench](https://cybench.github.io/) | Agent-level CTF benchmark and task traces | 40 tasks; useful external evaluation, not sufficient for broad training. Check benchmark and task licenses. |
| [pwn.college CTF Archive](https://github.com/pwncollege/ctf-archive) | Larger challenge artifact pool / external validation | Broad archive; requires event-level dedup, input/solution separation, and license review. |
| [Google CTF](https://github.com/google/google-ctf) | Official challenge assets paired with official solve material | Separate challenge and solution files strictly; inspect edition-specific licensing. |
| [CTFtime API](https://ctftime.org/api/) | Event/year catalog metadata and discovering event pages | Not a writeup API; use for event discovery only. |

## Writeup extraction schema (next implementation step)

`source_id, source_url, event, year, language, challenge_key, category, action_sequence, tool_families, evidence_kind, confidence, license_status, reviewed`

Label command examples and explicit action statements in document order. Tool mentions without evidence of execution receive lower confidence. Suggested families: file triage, archive/metadata, web/API, network/pcap, binary/reversing, crypto/encoding, mobile/APK, scripting/automation, forensics, pwn/debugging. The first useful action is a multi-class label; later action sequence is ordered/multi-label.

The first manually reviewed weak-label sample contains seven Thai TCTT 2023 challenge traces from Noonomyen, stored in `data/weak_labels_noonomyen_tctt23.json`. The source page identifies CC BY-NC-SA 4.0. The records contain derived action/category labels and attribution only, not copied writeup text or flags. These records are not yet used to train the NYU classifier because matching player-visible challenge artifacts have not been collected. This is a starting sample, not enough for tool-family model validation.

## Immediate next milestones

- Curate a small manually reviewed label set from openly licensed or permission-cleared writeups. Keep raw writeup text outside the training feature matrix and avoid republishing it.
- Train a tool-family ranker and compare with majority/category-only heuristics using grouped event splits. Do not claim real-world time savings until a controlled agent simulation demonstrates them.
- Expand evaluation to Thai and English held-out events and account for LLM pretraining contamination of public 2026 writeups.

## Reproducing the current run

Requires Python 3.10+ with `pandas` and `scikit-learn`. Run `python extract_artifact_features.py` to refresh the safe NYU file summaries, then `python train_router.py` to reproduce the category baseline. `python fetch_catalog.py` refreshes descriptions and filenames. The writeup label extractor accepts local Markdown and emits compact labels only, for example:

```powershell
python extract_writeup_labels.py .\writeups --source-id sample --event "Practice CTF" --year 2026 --language en --license-status reviewed --output .\data\labels.json
```

Do not point the writeup extractor output at the model feature pipeline. It is a label-side utility.


## Mix-02 labeled holdout

Predictions from all candidate algorithms and organizer categories for 18 Mix-02 challenges are in `data/mix02_*`. Reproduce category metrics using `python evaluate_mix02_labeled.py`. See `reports/mix02_labeled_evaluation.md` and its comparison chart. Tool-family accuracy is not available because there are no observed tool/action labels for these challenges.
