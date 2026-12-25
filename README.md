<div align="center">

# 📄 PaperRanker

**Machine-assisted ranking and review of Model UN position papers**

<sub>Called PaperGrader until 4 December 2026: it ranks papers, it does not grade them. Old imports, `PAPERGRADER_*` variables and links still work.</sub>

Trained on 1,231 graded position papers from two conference years (2025 and 2026).
The grading tool and its API run locally and send nothing out. Earlier research checks did send
paper text to outside AI services; see [Privacy](#privacy-and-limits).

[For reviewers](#for-reviewers) · [How it works](#how-it-works) · [Results](#results) · [Recommendation](docs/decision_case.md) · [Responsible ML](#responsible-ml) · [When not to use it](#when-not-to-use-it) · [Quick start](#quick-start) · [API](#the-api) · [Try it without the private data](#try-it-without-the-private-data) · [Technical guide](docs/TECHNICAL.md)

</div>

## Start here

> **🎬 Watch first: [the 3-minute film](https://drive.google.com/file/d/1uU0ArItb5rnzmpb5JJ8ehetvrrf_Q59a/view)**
> (7 MB, plays in the browser): the problem, the data, the four models and the verdict. Music: "Chill lofi inspired" by omfgdude (CC0).

> **Private data:** the papers, the grades and the tested encoder weights are not linked here, because they
> include student work. The course instructor gets access from the team.
> [Check it in Google Colab](#check-it-in-google-colab) works without them by default.

> **🧪 Try it online: [papers.mun.org.lb](https://papers.mun.org.lb)** (also at
> [paperranker.onrender.com](https://paperranker.onrender.com)). Drop in one committee's position papers
> (`.docx` and/or `.pdf`, at least two) and the page ranks them with the fine-tuned encoder (M4). Nothing to
> install; the papers are deleted on the server once ranked. To try it without papers of your own, use the
> invented ones in `sample/2026/nine-seas-assembly`.

**Where do I start?** The chairs of a Model UN committee grade every position paper by hand and often
disagree; PaperRanker orders one committee's papers as a second opinion, so they know which papers to
read first and which to read again. It never sets a grade. One command, after the light install below:
`python scripts/check_sample.py`.

```bash
python -m pip install --no-deps -r requirements-api.txt   # Python 3.12; no PyTorch needed
python -m pip install httpx==0.29.0
```

**What should I try?** The synthetic committee `sample/2026/nine-seas-assembly` (ten papers).
`python scripts/check_sample.py` ranks it with the ridge through `grade.py` and through the API,
compares both with the expected result in [`docs/expected/`](docs/expected/README.md), prints the
tool's ranks beside the baseline's (rank by length, B0) and ends with `MATCH`. **The sample is
invented**: it shows that the code runs, not how well the model ranks real papers. The padding flag
fires on eight of its ten papers, because the generator reuses template sentences.

**What should I check next?**

- **A difficult case:** `python scripts/reliability_check.py` runs 44 cases through the real server
  and `grade.py` ([record](docs/runs/2026-12-02-reliability/reliability.md)). For example: a PDF with
  no text layer is listed as not graded with "probably a scan without a text layer ... Ask the
  delegate to resubmit"; a padded paper is flagged "Possible padding" but keeps the rank it gained; the
  same paper sent twice gets the same rank twice with no warning, so the chair has to notice it.
- **The evidence behind the strongest claim** (the tool orders an unseen committee better than paper
  length): development M1 − B0 +0.145 [0.106, 0.192] over 31 committee-years; final test, 9
  committee-years opened once, M3 − B0 +0.147 [0.086, 0.209], and, derived on 2 December from the
  recorded per-committee values (not a new run of the test), M1 − B0 +0.116 [0.021, 0.199] and M4 − B0
  +0.157 [0.064, 0.224]. Records: [`development_results.json`](docs/runs/2026-11-26-pooled-strategy/development_results.json),
  [`final_test_results.json`](docs/runs/2026-11-26-pooled-strategy/final_test_results.json),
  [`final_test_confirmation.json`](docs/runs/2026-11-27-finetuned-encoder/final_test_confirmation.json).
- **A result to check yourself:** `python scripts/verify_results.py` recomputes every mean and 95%
  interval of the study from the committed per-committee-year values, with the same bootstrap function
  and seed, checks the split (no committee family on both sides), the model hashes and the numbers this
  README quotes. Tolerance 0.0001 (0.00015 for paired differences), because the records store four
  decimals; the same seed draws the same resamples, so no larger allowance is needed
  ([docs/REPRODUCE.md](docs/REPRODUCE.md)).

Rubric evidence, criterion by criterion: [docs/rubric_evidence.md](docs/rubric_evidence.md).

## Reviewer's guide

Where the evidence for each course rubric criterion is. Each link goes to a section of
[docs/rubric_evidence.md](docs/rubric_evidence.md), which lists the evidence with the file and key
it comes from, and what is not shown.

| # | Criterion | Evidence | Primary record |
| --- | --- | --- | --- |
| 1 | User and problem | [section 1](docs/rubric_evidence.md#1-user-and-problem) | [decision case](docs/decision_case.md), sections 1 and 2 |
| 2 | Definition of success | [section 2](docs/rubric_evidence.md#2-definition-of-success) | [below](#definition-of-success); `WORK_LOG.md`, "Rules fixed before any modelling" |
| 3 | Current alternative | [section 3](docs/rubric_evidence.md#3-current-alternative) | [`development_results.json`](docs/runs/2026-11-26-pooled-strategy/development_results.json), [awards.md](docs/runs/2026-11-26-pooled-strategy/awards.md) |
| 4 | ML design decision | [section 4](docs/rubric_evidence.md#4-ml-design-decision) | [Run README](docs/runs/2026-11-26-pooled-strategy/README.md), [encoder run README](docs/runs/2026-11-27-finetuned-encoder/README.md) |
| 5 | Data and test validity | [section 5](docs/rubric_evidence.md#5-data-and-test-validity) | `WORK_LOG.md`, "Rules fixed before any modelling" and "Data after the rules" |
| 6 | Measured user outcome | [section 6](docs/rubric_evidence.md#6-measured-user-outcome) | [`final_test_results.json`](docs/runs/2026-11-26-pooled-strategy/final_test_results.json), [`final_test_confirmation.json`](docs/runs/2026-11-27-finetuned-encoder/final_test_confirmation.json) |
| 7 | Failure analysis | [section 7](docs/rubric_evidence.md#7-failure-analysis) | [error_analysis.md](docs/runs/2026-11-26-pooled-strategy/error_analysis.md), [padding_guard.md](docs/runs/2026-11-26-pooled-strategy/padding_guard.md) |
| 8 | Approved constraint | [section 8](docs/rubric_evidence.md#8-approved-constraint) | [stress_timing.md](docs/runs/2026-12-02-reliability/stress_timing.md), [`timing.json`](docs/runs/2026-11-26-pooled-strategy/timing.json), [`timing_with_encoder.json`](docs/runs/2026-11-27-finetuned-encoder/timing_with_encoder.json) |
| 9 | Responsible ML | [section 9](docs/rubric_evidence.md#9-responsible-ml) | [below](#responsible-ml) |
| 10 | Working application | [section 10](docs/rubric_evidence.md#10-working-application) | [`docs/expected/`](docs/expected/README.md), `scripts/check_sample.py` |
| 11 | End-to-end reliability | [section 11](docs/rubric_evidence.md#11-end-to-end-reliability) | [reliability.md](docs/runs/2026-12-02-reliability/reliability.md) |
| 12 | Recommendation and depth | [section 12](docs/rubric_evidence.md#12-recommendation-and-depth) | [decision case](docs/decision_case.md), "Recommendation" |
| 13 | Independent reproduction | [section 13](docs/rubric_evidence.md#13-independent-reproduction) | [docs/REPRODUCE.md](docs/REPRODUCE.md), `scripts/verify_results.py` |

---

## For reviewers

**The decision it supports: which papers a chair reads first.** For one committee at a time, PaperRanker
puts the papers in a reading order and marks the top 40% as an *award reading list*, the papers to read
first for awards. It gives no grade and picks no winner: the chairs still read and grade every paper, and
awards stay their decision ([decision case](docs/decision_case.md)).

### First ten minutes, on a fresh clone with no private data

**1. Check the headline numbers: no install, about a second.** Any recent Python 3 (tested with 3.12
and 3.13), standard library only:

```bash
python scripts/check_public_comparison.py
```

Each line starts `ok` or `FAIL` and says whether the value was **recomputed** (derived again from
lower-level committed records, for example a mean from per-committee values or a median from twelve
timings) or **quoted** (a recorded result read as stored and found in this README, the decision case or a
run README, which cannot catch an error inside the record itself). The last line should read
`N checks: N passed, 0 failed.`; the list after it names what cannot be checked without private data.

**2. Install the minimal pinned set: about 80 s.** Python 3.12, in a new virtual environment. The API
requirements are a complete pinned list (no PyTorch), so they go in with `--no-deps`:

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows; on Linux or macOS: source .venv/bin/activate
python -m pip install --no-deps -r requirements-api.txt
```

81 s on one Windows machine with the wheels already in pip's cache; a first download takes longer.

**3. Rank the synthetic committee: 10 to 30 s.**

```bash
python grade.py sample/2026/nine-seas-assembly
```

A fresh clone has no encoder weights (568 MB, kept out of git), so the tool falls back to the ridge and
says so. Expected start of the report:

```text
10 papers ranked within the committee by M1, the ridge on 15 surface features; the fine-tuned encoder was not used because there is no encoder weights folder at artifacts/finetune/final. The model ranks papers; it predicts no grade.
Award reading list: 4 of 10 ranked papers (the top 40%, rounded up) are marked for the chairs to read first for awards. It is a reading list, not a choice of winner: it held the best paper in 94% [84, 100] of development committee-years.
```

Then come ten entries, each with its rank, likely rank range, criterion ranks and "Format points
unavailable", four of them marked `[award reading list]`. The report ends `Padding check ran on 10
papers ...; 8 flagged.`: the synthetic papers are written from templates that repeat sentences, so the
padding flag fires on most of them. (On a machine that has the weights but only these requirements, the
reason reads "torch, transformers, sentencepiece are not installed"; with the tested weights, those
packages and protobuf, the first line names M4.) The sample papers and scores are invented: the run shows that the
tool works, not how well it ranks.

**4. Hand a damaged file to the tool.** Copy the committee into the git-ignored `artifacts/` folder,
add a Word file that is not a Word file, and grade again:

```bash
python -c "import shutil; shutil.copytree('sample/2026/nine-seas-assembly', 'artifacts/demo/committee', dirs_exist_ok=True); open('artifacts/demo/committee/damaged.docx', 'wb').write(b'not a real Word file')"
python grade.py artifacts/demo/committee
```

The ten good papers are ranked and marked exactly as before; the first line adds "1 could not be graded
and are listed at the end without a rank", the reading-list line adds that such a paper "has to be read
by the chairs anyway", and the report ends with the hand-off:

```text
Not graded (no rank):
  --  damaged  (word)
      No file could be read: The Word file is damaged and cannot be opened (BadZipFile). Ask the delegate to resubmit the paper.
```

Nothing is guessed for the damaged paper: it gets no rank, is not on the reading list, and goes back to
a person.

**The evidence against a baseline, with its uncertainty.** Final test: 271 papers in 9 committee-years
(6 families), set aside before any text was read. Spearman rank agreement inside each committee, averaged,
with 95% intervals from a bootstrap over committee families:

| Final test | Mean Spearman |
| --- | --- |
| Length only (baseline) | 0.491 [0.383, 0.582] |
| M1, ridge (the fallback) | 0.607 [0.487, 0.704] |
| M4, fine-tuned encoder (ranks when its tested weights are present) | 0.648 [0.507, 0.760] |
| M4 minus M1, paired | +0.041 [-0.012, 0.070] |

Both models beat length. M4 is ahead of M1 in 5 of the 9 committee-years, but the interval of the
difference includes zero, so "M4 is better" rests on development (+0.067 [0.021, 0.109]) and on one
training run. These committees had already been opened for M1, so the M4 check is not a pristine test.

**The award reading list: what is known and what is not.**

- *Development* (31 committee-years): M1's top 40% held the human best paper in 29 of 31 (94% [84, 100]),
  length's top 40% in 23 of 31 (74%). M4's top 40%, on its own out-of-fold scores, also 94% [84, 100].
- *Final test* (9 committee-years, M1 only): 7 of 9 held, the same as length (7 of 9); the recorded paired
  difference is 0.000 [0.000, 0.000]. Too few committees to confirm or contradict development. M4's list
  was never scored on the final test against the full-panel best paper (in the matched check below it
  held the chairs' best paper in all 6 final-test cases, 2 committee-years, too few to read).
- *Against the chairs* (16 committee-years of 2026, 473 papers, 48 matched cases): M4's top 40% held
  the other chairs' best paper in 44 of 48 cases, the same as one chair's own top 40%. One chair plus
  M4 against two chairs, judged by a third chair held in reserve: +0.006 [-0.017, 0.031], above the
  -0.05 margin; a retrospective proxy, not a trial ([chair comparison](#against-the-chairs-themselves-1-december-2026-matched-2026-panels)).
- *Chair time saved, as reported.* PaperRanker resulted in about 1,200 fewer papers read and
  more than 150 hours saved, as reported by John Kofdarelli on 25 December 2026. This is a reported
  figure: the records in this repository do not contain its calculation, and the checks below do not
  cover it.
- *Chair workload, counted in the study.* The 2026 grade log has 1,980 grade events on 703
  papers by 68 chairs, and the matched check counts readings (946 under two chairs, 473 under one chair
  plus the model). The log's timestamps are spaced a median of 5.15 minutes apart, but that is the
  spacing of logged entries, not reading time, so the study itself gives no hours. The decision case
  keeps minutes per reading as "TO MEASURE" at the next conference.
- *Speed at the proposal's 1,500-word limit* (synthetic texts, M4): 1.12 s median and 1.31 s worst per
  paper once the model is loaded, but loading takes 9.69 s, so a cold start is about 11 s, over the
  10 s target; and M4 reads only the first 1,024 tokens, about 60% of a 1,500-word paper
  ([details](docs/runs/2026-12-01-chair-comparison/README.md#speed-and-coverage-at-the-proposals-1500-word-limit)).

**A difficult case.** The 2025 General Assembly Fourth Committee is the hardest final-test committee for
length and for M4: length alone reaches 0.201, M1 0.444 and M4 0.374, the encoder's weakest result and one
of the four committees where it trails the ridge. A reading order there still needs the chairs' own judgement.

**Check the numbers yourself.**

- *Anyone, from a clone:* `python scripts/check_public_comparison.py` (step 1 above). Standard library
  only. **Recomputed:** the M4 and M1 means, their paired difference and the 5-of-9 count from the
  committed per-committee-year values; the shortlist hit rates turned back into counts (29 of 31, 7 of
  9; 44 of 48 cases against the chairs); the chair comparison's counts (473 papers, 946 and 473
  readings); every paired reading-list difference from its discordant cases (A1: 3 against 3); the
  readings of B1 under the -0.05 margin; the grade log's counts (1,980 events = 6×1 + 138×2 + 538×3 +
  21×4 chairs, 1,798 gaps = 1,980 − 182); the 1,500-word timing's median and worst case from its twelve
  timings, and that every text was cut at 1,024 tokens. **Quoted:** that this README, the decision case
  and the chair-comparison README state those results as the records hold them. It lists what it cannot
  check (the intervals, anything per paper, reading minutes). The last line ends in `0 failed` when the
  records and the documents agree.
- *Authorized reviewers holding the private files* (`artifacts/pooled/papers.jsonl`, the tested weights,
  PyTorch): `python scripts/recheck_final_comparison.py --output artifacts/recheck/final_comparison.json`
  rescores the final test on the CPU with the tool's own loader and compares every committee-year with the
  committed record. It refuses any weight file but the tested one, trains and tunes nothing, never reruns
  the one-time confirmation, writes nothing in `docs/` or `models/`, refuses to overwrite, and stores
  aggregates only.

### Check it in Google Colab

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/kofdarc/PaperRanker/blob/main/notebooks/PaperRanker_instructor_colab.ipynb)

For the course instructor, with no local install: one notebook,
[`notebooks/PaperRanker_instructor_colab.ipynb`](notebooks/PaperRanker_instructor_colab.ipynb). It opens with
the results of its last Colab run already shown, so it can be read without running anything. **Runtime →
Run all** redoes the checks on the default CPU runtime, in three depths set by two switches in its first
code cell:

| Switch | What runs | Time in Colab, 4 December 2026 | Private data |
|---|---|---|---|
| none (default) | clone at a pinned commit, a Python 3.12 environment with the tested versions, the three public checks, and the development and final-test results drawn from the committed records | 0.6 minutes (measured) | none; Drive is not mounted |
| `RANK_REAL_COMMITTEE = True` | also unzips the private archives, checks the weights' SHA-256 and ranks one real committee with `grade.py` (M4), compared with the chairs | 3 minutes (measured), plus approving Drive access | yes |
| `FULL_REPRODUCTION = True` | also reruns the development part of the two-year study and rechecks M4 on the final test with `scripts/recheck_final_comparison.py` | about 45 minutes (measured) | yes |

The default run shows that the published numbers follow from the committed records and that the code
works on the synthetic sample; the switches show the model producing those results from the real papers.
No setting runs `pooled_eval.py final` or `pooled_finetune.py confirm`.

With a switch on, the private archives come from a Google Drive folder that the team shares with the instructor directly, added to
*My Drive* (right-click → Organize → Add shortcut) so that it reads:

```text
MyDrive/PaperRanker-instructor/
    AUBMUNC-papers.zip                 the papers (Word and PDF), unzipped into data/; its older copy of the grades is replaced by original-grades/
    PaperRanker-encoder-weights.zip    the tested M4 weights and tokenizer, unzipped in the repository root
    original-grades/                   grades_raw.csv, audit.csv, grades.json: the grades the scripts read
    DATA_ACCESS.md                     what is inside (optional)
    AUBMUNC-grades-2026.csv            every chair's five marks per 2026 paper, as plain CSV (optional, for reading)
    AUBMUNC-grades-2025.csv            the published 2025 score per delegation, as plain CSV (optional, for reading)
```

In Colab the papers are processed on a Google virtual machine under the instructor's account, not locally;
the notebook's last section deletes the copies. The notebook is built by
`scripts/build_instructor_colab_notebook.py` (which writes it without outputs) and committed with the
outputs of a default Colab run, which read nothing private. Never commit a copy run with a switch on.

## The problem

At a Model UN conference, two to four chairs grade every position paper on a five-part
rubric: **introduction, national position, international action, proposed resolutions
and format**. That adds up to a lot of reading, and graders don't always agree. In the raw 2026
grade export, one paper in ten had graders 28 or more points apart (`WORK_LOG.md`, 26 November 2026,
"What was checked"); among the 602 development papers of 2026 the share is 7.5%, with a median gap of
13 points between the highest and lowest grader
([`eda.json`](docs/runs/2026-11-26-pooled-strategy/eda.json), `graders_2026`).

PaperRanker asks a narrow, testable question:

> **Can a model replace the *third* human grade on a paper, while sending the papers it
> is unsure about, or that graders disagree on, back to a person?**

That was the starting question, and it is still open. The evidence so far supports a narrower one,
which papers the chairs should read first; the matched check against the chairs
([below](#against-the-chairs-themselves-1-december-2026-matched-2026-panels)) is a retrospective proxy
for replacing a grade, not an answer, and the tool replaces none.

It never assigns an absolute grade, and it never compares papers across committees. It
ranks papers **within one committee** and raises flags for a human to check.

The evidence so far answers a narrower question: does the model order an unseen committee's papers
well enough to tell the chairs where to look first? Replacing a grader stays the question for the
next conference ([decision case](docs/decision_case.md), section 1).

### Definition of success

The tool is worth the chairs' attention only if it orders a committee better than counting words
([decision case](docs/decision_case.md), "Condition that would change the decision"). These are the
acceptance conditions as they were written before each run, and what the recorded results show.
Details and dates: [rubric evidence, section 2](docs/rubric_evidence.md#2-definition-of-success).

| Condition, fixed before the run | Recorded result | Met? |
| --- | --- | --- |
| R1: the ridge (M1) minus length (B0) has an interval entirely above zero (26 Nov) | +0.145 [0.106, 0.192], development | Yes |
| R3: a more complex arm replaces M1 only with an interval entirely above zero (26 Nov) | M2 −0.020 [-0.061, 0.025]; M3 +0.032 [0.007, 0.059] | M2 no, M3 yes |
| R8: award list = smallest share of the committee whose hit rate has a lower bound of at least 0.80 (26 Nov) | Top 40%: 0.94 [0.84, 1.00], development | Yes, at 40% |
| R9: the encoder (M4) beats M1 with an interval entirely above zero and is not easier to pad (27 Nov) | +0.067 [0.021, 0.109]; mean padding gain 5.4 against 31.2 percentile points | Yes |
| One final-test check of M4: "confirmed" if M4 − M1 is above zero, "clearly confirmed" if its interval is (28 Nov) | +0.041 [-0.012, 0.070] | Confirmed, not clearly confirmed |
| Under 10 seconds per paper on a CPU (the proposal) | 95th percentile 0.32 s (ridge), 0.75 s (encoder) | Yes |
| At the next conference: the frozen model minus length has an interval entirely above zero, or the tool is withdrawn | Not measured yet | Not known |

R2 (pool the two years) and R4 (z-score label) were design choices, not pass/fail conditions; see
[Results](#results). The rules R1 to R4 were committed together with their results; the work log is
the only record that they came first.

## What it does

| Feature | What it does |
| --- | --- |
| 🧾 **Extracts and splits papers** | Reads Word and PDF files (Word first, the PDF as a fallback), then splits each paper into the four rubric sections plus sources. A damaged file, or a PDF with no text layer (such as a scan), is reported, and the paper is graded from its other file or, if it has none, listed as not graded with a request to resubmit. |
| 🗂️ **Builds one table for two years** | Joins the 2025 and 2026 grades to their files, logs a reason for every excluded paper, and sets the final test aside before any text is read (`pooled_data.py`). |
| 📊 **Compares models fairly** | Length-only baseline, ridge on 15 surface features, and MiniLM embeddings, all scored inside unseen committee families with 95% intervals (`pooled_eval.py`). |
| 📐 **Checks format with fixed rules** | Checks fonts, margins, spacing, header fields, section placement on page 1 and the reference list against the conference guide. |
| 🏅 **Ranks a committee** | Ranks every paper with the fine-tuned text encoder (M4) when its weights are present, and with the ridge (M1) otherwise, and says which one ranked. Gives a likely rank range, lists failed format checks, and flags strict graders, graders who disagree, and model–dais disagreement. |
| 🔌 **Serves the ranking as an API** | `api.py` (FastAPI) takes one committee's files and returns the ranking as JSON. A missing or damaged model file stops it with one plain line naming the file; upload folders left by a server killed mid-request are removed at the next start (Linux and macOS). A `Dockerfile` packages it (built and smoke-tested 3 December 2026). |
| 👀 **Lets people review splits** | A local web app shows the original PDF beside the extracted sections (used for the earlier 2026-only dataset). |
| 🛡️ **Matches emblems to countries** | A local CLIP model checks that the coat of arms on a paper belongs to the country in its header (needs a reference bank that is not in the repository). |

## How it works

```mermaid
flowchart LR
    A["Grades + Word/PDF files<br/>2025 and 2026 (private)"] --> B["pooled_data.py join<br/>exclusions, final test set aside"]
    B --> C["pooled_data.py extract<br/>text and sections"]
    C --> D["pooled_eda.py<br/>development part only"]
    C --> E["pooled_eval.py<br/>B0, M1, M2, M3 on family-held-out folds"]
    E --> F["Final test<br/>opened once"]
    C --> G["pooled_model.py train<br/>M1 on all papers"]
    G --> H[("models/pooled_surface.json")]
    E --> P["pooled_errors.py<br/>error analysis"]
    C --> Q["pooled_finetune.py<br/>M4: fine-tuned encoder, one final-test check"]
    Q --> R[("artifacts/finetune/final<br/>M4 weights, not in git<br/>+ models/encoder_m4.json")]
    H --> I["grade.py<br/>read, split, format checks, rank"]
    R -. "if present and the hash matches" .-> I
    I --> J["grade_app.py<br/>local page"]
    I --> K["api.py<br/>HTTP API, Docker"]
```

The code is split by job:

1. **Data processing** (`pooled_data.py`, `text_pipeline.py`, `sectioning.py`): joins grades to
   files, extracts text in reading order, compares the Word and PDF text, and splits each paper
   into *introduction → national → international → resolutions → sources*.
2. **Model logic** (`pooled_eval.py` for the features and procedure, `pooled_model.py` to train,
   `final_model.py` to score): 15 surface features centred within the committee, the label as a
   z-score within the committee, ridge regression with the penalty chosen inside the training folds.
3. **Evaluation** (`pooled_eval.py`, `pooled_eda.py`, `pooled_errors.py`): every comparison holds
   out **whole committee families**, so the model is always scored on committees it has never seen.
4. **Serving** (`grade.py`, `grade_app.py`, `api.py`, `encoder_rank.py`): grades one committee from
   its files and reports ranks, likely rank ranges, format checks and review flags. The overall rank
   comes from the fine-tuned encoder (M4) when its tested weights are on the machine, and from the
   ridge (M1) otherwise; every output names the model that ranked and, on a fallback, why.

## Results

### Two-year study (26 November 2026)

The question: does a model trained on past committees rank the papers of an unseen committee
better than paper length alone? 1,231 papers (528 from 2025, 703 from 2026) in 40
committee-years and 29 committee families. Six families (271 papers, 9 committee-years) were set
aside as the final test before any text was read; the other 960 papers were used for development.
The decision rules were written before any modelling.

Agreement is the Spearman rank correlation inside each committee-year, averaged. Each number has
its 95% interval from a bootstrap over committee families. Quote the interval with the number.

| | Development (960 papers, 31 committee-years, 23 families) | Final test (271 papers, 9 committee-years, 6 families) |
| --- | --- | --- |
| B0, paper length only | 0.440 [0.377, 0.499] | 0.491 [0.383, 0.582] |
| M1, ridge on 15 surface features | 0.585 [0.530, 0.637] | 0.607 [0.487, 0.704] |
| M2, ridge on MiniLM embeddings and features | 0.565 [0.509, 0.622] | not run |
| M3, M1 and MiniLM averaged by rank | 0.617 [0.565, 0.668] | 0.638 [0.537, 0.727] |
| Model minus length | M1: +0.145 [0.106, 0.192] | M3: +0.147 [0.086, 0.209] |
| M3 minus M1 | +0.032 [0.007, 0.059] | +0.031 [0.003, 0.066] |
| M1 minus length, derived* | (the row above) | +0.116 [0.021, 0.199] |
| M4 (encoder) minus length, derived* | not recorded | +0.157 [0.064, 0.224] |

<p align="center"><img src="docs/images/two_year_development.png" alt="Development results: mean Spearman with 95% intervals; length only 0.44, ridge 0.59, embeddings 0.56, ridge plus embeddings 0.62, same-year 0.58, other-year 0.57, centred target 0.58" width="85%"></p>

<p align="center"><img src="docs/images/two_year_final_test.png" alt="Final test, Spearman per committee-year for length only (mean 0.49), the ridge (mean 0.61) and the fine-tuned encoder (mean 0.65); the encoder is highest in 4 of 9 committee-years, the ridge in 3 and length in 2" width="85%"></p>

On the final test the encoder (M4) is the best of the three in 4 of the 9 committee-years, the ridge (M1)
in 3 and length alone in 2 (2025 General Assembly Sixth Committee, 0.43, and 2026 International Criminal
Court, 0.65); head to head, M4 beats M1 in 5 of the 9. Both charts are drawn
from the committed records by `python scripts/build_readme_charts.py`; the instructor notebook (see
[Check it in Google Colab](#check-it-in-google-colab)) shows the same charts.

The final test was run once, with M3 trained on all 960 development papers. The script refuses a
second run.

\* Derived on 2 December 2026 by `python scripts/verify_results.py` from the per-committee-year values
already recorded (`final_test_results.json` for B0 and M1, `final_test_confirmation.json` for M4), with
the same paired family bootstrap and seed as the recorded differences. No model was run and no test
paper was read: this is a summary of the records, not a new opening of the final test. By year, M1
minus length is +0.156 [0.037, 0.235] in 2025 and +0.066 [-0.066, 0.209] in 2026 (an interval that
includes zero); M4 minus length is +0.180 [0.026, 0.264] in 2025 and +0.128 [0.002, 0.210] in 2026.
No M4 minus length interval exists for development: the encoder's development record holds no
per-committee values.

**Decision rules, applied on development:**

- **R1, is learning worth it?** Passed. M1 beats length by +0.145 [0.106, 0.192].
- **R2, pool the two years?** Yes. Pooled minus same-year-only is +0.005 [-0.012, 0.018]: no harm,
  and no clear gain.
- **R3, is more complexity worth it?** M2 failed (-0.020 [-0.061, 0.025]). M3 passed (+0.032
  [0.007, 0.059]) and was the study's chosen model. On the final test its gain over M1 held only
  just (+0.031 [0.003, 0.066]) and came entirely from the 2026 committees.
- **R4, label as z-score or centred?** No difference (-0.001 [-0.005, 0.003]), so the z-score stays.

**Across years.** M1 trained only on the other year still beats length by +0.134 [0.098, 0.176]
(0.574 against 0.580 for a same-year model). What the model learns carries from one conference
year to the next.

**What the tool uses.** Since 28 November the tool ranks with the fine-tuned encoder (M4, see
[below](#fine-tuned-text-encoder-27-and-28-november-2026-development-then-one-final-test-check))
when its weights are present, and M1 is the fallback. M3 was never used: its gain was small and
uncertain. M1 was refitted on all 1,231 papers and saved as `models/pooled_surface.json`; it gives the
criterion ranks in every case and the overall rank whenever the encoder is not used. Its accuracy is
the M1 row above; the refitted model has no test set of its own.

**Speed.** Over 819 papers in the 24 committee folders of 2026, grading with the ridge takes a median
of 0.15 s per paper, 0.32 s at the 95th percentile and 3.5 s at most, against a limit of 10 s on a CPU
(without the emblem check). Through the API it is about 0.24 s per paper, upload included; see
[The API](#the-api). With the encoder ranking, the median is 0.47 s, 0.75 s at the 95th percentile
and 3.9 s at most, plus 5.9 s to load the model once (see the encoder section below). Those real
papers are at most 949 words. At the proposal's 1,500-word limit (12 synthetic texts, M4 inference
only) a loaded model takes 1.12 s median and 1.31 s at worst, but a cold start (9.69 s to load in that
check) goes over 10 s, and only the first 1,024 tokens, about 60% of such a paper, are read
([boundary check](docs/runs/2026-12-01-chair-comparison/README.md#speed-and-coverage-at-the-proposals-1500-word-limit)).
A stress test
of the ridge path on synthetic papers grown far beyond real length (another machine,
[stress_timing.md](docs/runs/2026-12-02-reliability/stress_timing.md)) found the operating limit: Word
papers of 100,000 body words took 4.30 s per paper at the 95th percentile, and committees of up to
400 ordinary papers 0.01 s, so the limit was never crossed on those axes; PDF papers crossed it only at
100,000 body words (13.04 s), with 3.88 s at 50,000. Most of that time is the padding guard, which
compares every pair of sentences. The encoder was not
stress-tested.

**Honest limits of these results:**

- **Padding still works on the ridge.** (The encoder, now the tool's first choice, behaves differently:
  see its section below.) On the ridge (M1), 100 words of filler raise a paper by 25.5
  percentile points [24.3, 26.7] in its committee, and about 100 words of keyword stuffing by 47.3
  [46.7, 47.9]. Keyword stuffing moves 91% of the papers outside the top 3 into it. The features
  count words and keywords without reading them. A padding guard now flags such papers for review
  without changing their rank: on held-out families it flags 98.5% to 100% of papers padded with
  filler, keywords or repeated resolutions and 57% [53, 61] of papers with ten fake references,
  while flagging 9.1% [7.0, 11.6] of unmodified papers
  ([padding_guard.md](docs/runs/2026-11-26-pooled-strategy/padding_guard.md)). Those filler and
  keyword rates rest on the test text repeating a sentence: in a post-hoc test with distinct
  sentences, filler was flagged on only 31.9% [27.4, 36.2] of papers (about 19 of its 28 points
  undetected); keyword stuffing was still flagged on all.
- **The likely rank range is wide.** It holds the human place for 85% of papers [82, 88] but covers
  60% of the committee [57, 63], about 20 places in a committee of 31.
- **Awards: a reading list, not a winner.** Neither the model nor one chair alone can name the best
  paper: the model's top 3 held the human best paper in 52% of development committee-years, and one
  chair's top 3, checked against the other chairs, in 51%. What the model can do is cut the award
  reading: its top 40% of a committee held the best paper in 94% [84, 100] of development
  committee-years, against 74% for length and 92% for one chair's top 40%. The tool now marks that
  top 40% as an award reading list. The final test (9 committee-years, 7 of 9 held, the same as
  length) neither confirms nor contradicts this, and it cannot be confirmed on untouched data until
  the next conference ([awards.md](docs/runs/2026-11-26-pooled-strategy/awards.md)). Awards remain
  the chairs' decision.
- **The typical miss is 20 percentile points** in a committee (development 20.0 [18.5, 21.4], final
  test 20.1 [17.0, 24.4]). A random order misses by about 33. Long papers are ranked too high and
  short ones too low.
- **The test is small and now used.** Nine committee-years in six families give wide intervals, and
  any later change to the model has no untouched test until the next conference. The 2026 test
  committees were seen in earlier experiments that chose the 15 features.

All outputs, figures and the commands are in
[docs/runs/2026-11-26-pooled-strategy/](docs/runs/2026-11-26-pooled-strategy/README.md); the error
analysis is in [error_analysis.md](docs/runs/2026-11-26-pooled-strategy/error_analysis.md); the
reasoning and both critiques are in `WORK_LOG.md`, 26 November 2026.

### Fine-tuned text encoder (27 and 28 November 2026: development, then one final-test check)

A pretrained text encoder (`microsoft/deberta-v3-small`) was trained further on the papers and
marks (M4), and averaged by rank with the ridge (M5). Rules were fixed in advance. **Development**
used one repeat of the development folds:

- **More accurate:** mean Spearman 0.648 [0.586, 0.703] for M4 and 0.647 [0.591, 0.697] for M5,
  against 0.582 [0.526, 0.633] for the ridge on the same folds (M4 - M1 = +0.067 [0.021, 0.109]).
- **Much harder to pad:** filler now costs a paper places, and the mean gain over the eight
  manipulations falls from 31 percentile points to 5 (M4) or 19 (M5). Keyword stuffing written as
  distinct sentences still lifts M4 by 35.
- **Leans on length about half as much,** and ranks the longest third of a committee far better
  (0.53 against 0.37).
- **Fast enough:** 0.52 s per paper at the 95th percentile on the CPU, against the 10-second limit.

Both pass decision rule R9. M4 was chosen for the one final-test check (equally accurate, much
harder to pad, one model).

**Final-test check.** M4, trained on all 960 development papers, was scored once on the nine
final-test committee-years (271 papers): 0.648 [0.507, 0.760] against 0.607 [0.487, 0.704] for the
ridge, a paired difference of +0.041 [-0.012, 0.070]. Under the rules written beforehand that is
"confirmed" (above zero) but not "clearly confirmed" (the interval includes zero); M4 is ahead in 5 of
the 9 committee-years. These committees had already been opened for the ridge, so it is a check, not a
pristine test.

**Decision (28 November 2026, reversed the same day).** The tool first kept the ridge and recorded M4
as the next model to confirm. The team then asked for the tool to use the more accurate model, and the
tool was switched (the work log keeps the team's own words). **It now ranks with M4 when its weights
are present and falls back to the ridge otherwise.** The honest label: M4 is *better on the evidence so
far*: ahead in development and on the one final-test confirmation, +0.041 [-0.012, 0.070], with an
interval that includes zero; one training run.

- **For the switch:** M4 is ahead wherever it was measured (+0.067 [0.021, 0.109] in development,
  ahead in 5 of 9 final-test committee-years); filler lowers a paper's rank under M4 instead of raising
  it (mean padding gain 5.4 against 31.2 percentile points); it leans on length about half as much;
  it is fast enough on a CPU, and the fallback keeps the tool working where M4 cannot run.
- **Against it (the reasons for the first decision, which still hold):** the final-test interval
  includes zero; one training run with one seed; keywords in fresh sentences still lift a paper about
  35 percentile points, measured on development papers with the team's own attacks; the weights
  cannot be read and live outside git (568 MB), so a machine without them ranks differently.

The fallback design is in the run folder's
["Decision reversed"](docs/runs/2026-11-27-finetuned-encoder/README.md#decision-reversed-28-november-2026)
section.

What the switch means in the tool:

- **The model used is exactly the file scored on the final test** (`artifacts/finetune/final/model.safetensors`,
  SHA-256 `86f6184096a17063e5bed8146f00ccddce76ffe7884c45bc9b961561f0199ab6`). The tool checks the
  hash before using it. A retrained file has another hash and no test behind it, so the tool falls
  back to the ridge and says so.
- **Criterion ranks still come from the ridge.** M4 predicts the total only.
- **Its scores are put on the tool's point scale with one number**, fitted on development out-of-fold
  scores only: 7.11 points per within-committee standard deviation of the M4 score. Its typical
  within-committee error is 7.52 points (the ridge's on the same folds: 7.67), which sets the likely
  rank range and the model-versus-dais flag (`models/encoder_m4.json`).
- **Award reading list:** the same top 40% (rule R8's share, not re-chosen). M4's top 40% held the best
  paper in 94% [84, 100] of development committee-years, the same committee-years as the ridge on the
  same folds.
- **Padding:** filler now lowers a rank instead of raising it, but keywords written as fresh sentences
  still lift a paper about 35 percentile points (measured on development papers, with the team's own
  attacks). Delegates who know what the tool rewards can still game it.
- **CPU time with the encoder**, through the real grading path over the 819 papers of 2026: a median
  of 0.47 s per paper, 0.75 s at the 95th percentile and 3.9 s at most (the encoder's own part: 0.31,
  0.47 and 0.98 s), plus 5.9 s to load the model once, with 1.52 GB peak memory, against the 10-second
  limit ([timing_with_encoder.json](docs/runs/2026-11-27-finetuned-encoder/timing_with_encoder.json)).
- **Getting the weights:** they are not in the repository (568 MB); see [Quick start](#quick-start).

Details: [docs/runs/2026-11-27-finetuned-encoder/](docs/runs/2026-11-27-finetuned-encoder/README.md).

### Against the chairs themselves (1 December 2026, matched 2026 panels)

The two-year study compares the model with length. This check compares it with the chairs, on the
same papers, judged by the same independent chairs. Rules were written first (`WORK_LOG.md`,
1 December 2026); only saved held-out scores were used; the output holds aggregates only.

- **Matched cases.** 2026 development papers graded by exactly three chairs: 473 papers, 16
  committee-years, one panel of three chairs each, 48 cases (each chair in turn). 2025 has no
  per-grader marks and cannot be used.
- **One chair against the model, judged by the other two chairs.** Spearman: one chair 0.607 [0.559,
  0.655], M4 0.663 [0.618, 0.704], M1 0.617, length 0.481; M4 − one chair +0.055 [0.008, 0.109], with
  committee-years split 8 ahead and 8 behind. On the award reading list the two are level: each top 40%
  held the other chairs' best paper in 44 of 48 cases, and on the same cases each list caught the best
  paper 3 times when the other missed it.
- **Two chairs against one chair plus the model, judged by the third chair held in reserve** (a
  retrospective proxy, fixed in advance as the primary contrast, B1): +0.006 [-0.017, 0.031], above the
  -0.05 margin of the decision case, so "non-inferior in this retrospective proxy". With M1 in place of
  M4: -0.014 [-0.047, 0.019], only just above the margin. Adding M4 to two chairs (B2) raised agreement
  with the third (+0.041 [0.022, 0.062]) but not the reading list (-0.031 [-0.104, 0.021]).
- **Workload, measured in counts, not hours.** On those 473 papers the two-chair decision takes 946
  chair readings, the proxy 473; the award reading list is 196 papers. Across all 703 retained 2026
  papers the grade log holds 1,980 grade events by 68 chairs (538 papers with 3 chairs, 138 with 2, 21
  with 4, 6 with 1). Consecutive events by the same chair in the same committee and day are a median of
  5.15 minutes apart (10th to 90th percentile 1.23 to 33.17), but that is when marks were logged, not
  how long reading took, so minutes per reading stay unmeasured.
- **What it is not.** No chair read in the model's order or saw a model score; no reading time was
  measured; nobody approved a policy. It does not meet the Stage 1 rule, which needs the frozen model on
  an untouched conference, and the tool still replaces no grade. The final test has only 2 such
  committee-years (B1 +0.033 [0.028, 0.038]), too few to read.
- **Corrected the same day.** The first run split some exact rank ties in the assisted arms; the fix
  moved B1 from +0.005 to +0.006 and changed no reading-list result or reading.

Details: [docs/runs/2026-12-01-chair-comparison/](docs/runs/2026-12-01-chair-comparison/README.md)
(`python pooled_chair_comparison.py`, about 20 seconds, needs the private files).

### Earlier results: 2026-only study on a prepared dataset (not comparable)

> These results come from an earlier study on 692 papers and 1,965 human grades from 2026 only,
> prepared by hand (reviewed section splits, grader-corrected labels). That dataset is not in this
> repository and cannot be rebuilt from its data. The papers, labels and test design differ from
> the two-year study, so these numbers cannot be compared with the ones above.

All numbers are **committee-held-out**: the model never saw any paper from the committee
it is scored on. Agreement is measured as Spearman rank correlation within each committee.

<p align="center"><img src="docs/images/benchmark.png" alt="Bar chart: one human grader 0.607, hand-crafted model 0.626, embeddings plus hand-crafted 0.665" width="85%"></p>

When judged against the same peer graders, the model of that study ranked papers **about as
consistently as a single human grader does**. On panels with three graders, replacing one
grader with the model changed panel agreement by between −0.026 and +0.017.

<p align="center"><img src="docs/images/criteria.png" alt="Grouped bar chart of Spearman by criterion for ridge, boosted trees and reused total" width="85%"></p>

- **Resolutions** (0.68) and **total score** (0.65) were the easiest to rank; the
  **introduction** and **format** the hardest. Human graders also agree least on these
  two criteria.
- Boosted trees were no better than ridge regression, so the simpler model stayed.
- Reusing the predicted total for every criterion did nearly as well. Graders' criterion
  marks mostly follow their overall view of a paper.
- 🛡️ **Emblems:** of 2026 papers, 601 emblems matched their country and 22 were flagged.
  Four were clearly wrong.
- 🔀 **Blend:** averaging the hand-crafted and MiniLM + hand-crafted rankings reached 0.693 on the
  total. See [model alternatives](docs/model_alternatives.md).
- The [decision case](docs/decision_case.md) (costs, flag thresholds, proposed pilot) was first
  written for that study. It now rests on the two-year results; the numbers it still quotes from this
  earlier study are labelled there as not comparable.

## Responsible ML

Six risks were examined with evidence. The full table, with who could be harmed and the record behind
each line, is in [rubric evidence, section 9](docs/rubric_evidence.md#9-responsible-ml).

| Risk | Evidence | Protection | What remains |
| --- | --- | --- | --- |
| **Misuse by padding** (the most consequential) | Ridge: 100 words of filler +25.5, keyword stuffing +47.3 percentile points. Encoder: filler lowers the rank; keywords in fresh sentences +35.0 | Padding guard flags for review and never changes a rank; encoder as ranking model; no use where delegates know what the tool rewards | Guard misses 68% of non-repeating filler and 43% of fake reference lists; only the team's own attacks were tested |
| **Fairness** | Ridge: long papers ranked 11.1 points too high, short ones 8.3 too low; permanent Security Council members 7.1 too low; PDF-text papers missed by 35 (10 papers) | Read both papers before comparing long and short; a person checks PDF-text and permanent-member papers | Second-language writers and school type not examined; encoder not re-measured on subgroups |
| **Privacy** | Tool and API local, no outbound calls, uploads deleted; earlier research sent text to outside AI services | Data git-ignored; only aggregates committed; team statement on anonymisation and consent | The grading tool does not redact text itself; the API has no login |
| **Human oversight** | No grade shown by default; flags never change a rank; ungraded papers listed; each output names its model | Chairs read and grade every paper; awards stay theirs | Flag precision not measured; the likely rank range covers 60% of a committee |
| **Interpretability** | Ridge weights readable but not importances; encoder weights unreadable | Criterion ranks still from the ridge; the paper is the explanation | The encoder's overall rank has no explanation |
| **Shift across years** | Other-year ridge beats length by +0.134 [0.098, 0.176] | Centring within the committee; whole committees only; freeze before the next conference | No untouched test until the next conference |

The padding risk was tested four ways: measured on all 1,231 papers, a guard checked on held-out
families against rules fixed in advance, a post-hoc test with non-repeating text, and a second model
(the encoder). See [Privacy and limits](#privacy-and-limits) for the data handling.

## When not to use it

Mostly from the [error analysis](docs/runs/2026-11-26-pooled-strategy/error_analysis.md) of the ridge
(M1). The encoder (M4), which now ranks when its weights are present, has been checked for accuracy,
padding and length only; the other points below were measured on the ridge and have not been
re-measured for the encoder.

- **Not to pick award winners.** The ridge's top 3 held the human best paper in 52% of development
  committee-years, about as often as one chair alone (51%). Use the marked award reading list
  instead: the top 40% of the committee, which held the best paper in 94% [84, 100] of development
  committee-years for the ridge, and 94% [84, 100] for the encoder on its own out-of-fold scores. The
  final test, with nine committee-years, neither confirms nor contradicts this for the ridge
  ([awards.md](docs/runs/2026-11-26-pooled-strategy/awards.md)); it was not measured for the encoder.
  Papers that could not be graded are not on the list and must be read anyway. Awards remain the
  chairs' decision.
- **Not to read an exact rank.** The likely range covers 60% of the committee and still misses the
  human place for 15% of papers.
- **Not where delegates know what the tool rewards.** With the encoder, filler lowers a paper's rank
  instead of raising it, but about 100 words of keywords written as fresh sentences still lift a paper
  about 35 percentile points, and repeating or rewording the resolutions about 17 (development papers,
  the team's own attacks; never measured with attacks written by someone else). With the ridge
  (fallback), filler and keyword stuffing lift papers sharply. The padding guard flags the team's own
  test paddings (repeated text, stuffed keywords) but misses 68% of papers padded with 100 words of
  filler that does not repeat itself (post-hoc test) and 43% of papers with ten fake references. It
  also flags about one honest paper in eleven. A flag is a reason to read the paper, not proof, and
  the rank is never changed. The guard was built and measured on the ridge's padding, not the encoder's.
- **Not as a model anyone can read.** The ridge's 15 weights can be read; the encoder's cannot. When
  a chair needs to explain a rank, the criterion ranks (still the ridge's) and the paper itself are
  the explanation, not the encoder.
- **Not to compare a long paper with a short one without reading both.** The ridge ranks long papers
  about 11 points too high and short ones about 8 points too low on average; the encoder over-ranks
  the longest third about half as much (6.1 against 11.2 rank points in development) but still leans
  on length.
- **With care in committees with many tied scores or little spread.** Agreement falls as ties rise
  and as spread narrows; the worst committee-year scored 0.12.
- **Not without a person checking papers whose text came from a PDF**, and papers of permanent
  Security Council members, which are ranked about 7 points too low on average.
- **Never on a single paper, or on papers from different committees together.** The model only
  ranks papers against the others sent with them.
- **Not within 10 seconds per paper for extremely long PDFs.** On synthetic papers, a PDF of about
  100,000 body words took 13.04 s per paper at the 95th percentile on the test machine (the padding
  guard compares every pair of sentences); 50,000 words took 3.88 s. Real papers have at most 949 body
  words ([stress_timing.md](docs/runs/2026-12-02-reliability/stress_timing.md); ridge path only).
- **Watch for the same paper sent twice under two names.** The tool has no duplicate check: both
  copies get the same rank and nothing says they match
  ([reliability.md](docs/runs/2026-12-02-reliability/reliability.md)).

The dais remains the final grader.

## Quick start

Python 3.12 (the version tested). Create a virtual environment first.

**Fastest: the light install** (the API's pinned requirements, no PyTorch, plus `httpx` for the test
client). It is enough to run the tool with the ridge, check the sample against its expected result,
re-derive the recorded results, and run the test modules listed in
[`.github/workflows/ci.yml`](.github/workflows/ci.yml):

```bash
python -m pip install --no-deps -r requirements-api.txt
python -m pip install httpx==0.29.0
python scripts/check_sample.py      # ranks sample/2026/nine-seas-assembly, compares with docs/expected/
python scripts/verify_results.py    # recomputes the recorded means and intervals from docs/runs/
python -m unittest tests.test_api tests.test_grade tests.test_sample tests.test_verify_results tests.test_check_sample tests.test_dockerfile
```

The last line is a subset; the workflow file lists every test module that passes with this install.

**Run the whole test suite.** It needs the analysis, text and API requirements, plus `httpx`
for the API tests:

```bash
python -m pip install -r requirements-nlp.txt -r requirements-text.txt
python -m pip install --no-deps -r requirements-api.txt
python -m pip install httpx==0.29.0
python -m unittest
```

**Grade one committee** (a folder of `.docx` and/or `.pdf` files; `paper.docx` and `paper.pdf`
are one paper) with the model in the repository:

```bash
python grade.py path/to/committee_folder --output report.csv
python grade_app.py        # the same, as a local page at http://127.0.0.1:8767
```

The report's first line, the CSV's `ranked_by` and `ranked_by_note` columns and the page all say
which model ranked. **Without the encoder's weights the tool ranks with the ridge**, exactly as before,
and its first line says why (for example "there is no encoder weights folder at
artifacts/finetune/final"). `--ridge` (or `PAPERRANKER_RIDGE_ONLY=1`) forces the ridge;
`--encoder FOLDER` (or `PAPERRANKER_ENCODER`) points at another weights folder.

**Rank with the fine-tuned encoder (M4).** Three things are needed on the machine:

1. **The weights.** They are not in the repository because of their size (568 MB). Copy
   `model.safetensors` and `config.json` privately from a teammate into `artifacts/finetune/final/`.
   The tool uses the file only if its SHA-256 is
   `86f6184096a17063e5bed8146f00ccddce76ffe7884c45bc9b961561f0199ab6`, the file scored on the final
   test. Retraining with `pooled_finetune.py train-final` (GPU, about 6 minutes) gives a file with a
   different hash: it is not the tested model, and the tool falls back to the ridge unless the recorded
   hash in `models/encoder_m4.json` is deliberately updated (which would put an untested model in the
   tool).
2. **The pinned tokenizer**, `spm.model` and `tokenizer_config.json` of `microsoft/deberta-v3-small` at
   revision `a59be8a`, in `artifacts/models/models--microsoft--deberta-v3-small/snapshots/<revision>/`
   (`pooled_finetune.py download` fetches it once) or next to the weights. Their hashes are checked too.
   The folder that holds them also needs a `config.json`, which tells transformers which tokenizer to
   build. Next to the weights, the weights' own `config.json` serves. If you copy the two files into the
   snapshot folder by hand, copy the base model's `config.json` there too (`download` fetches it);
   without it the tool falls back to the ridge with "Couldn't instantiate the backend tokenizer".
3. **PyTorch, transformers, sentencepiece and protobuf** (tested: torch 2.15.0 CPU build, transformers
   5.24.1, sentencepiece 0.2.3, protobuf 7.36.2). transformers needs protobuf to read the DeBERTa-v3
   tokenizer file; the tool's start-up check looks only for the first three, so without protobuf it
   falls back to the ridge when the tokenizer fails to load, and its first line says so. (Found on
   3 December 2026 by a run in a fresh environment; the team's `.venv` had protobuf already.)
   `requirements-nlp.txt` lists sentencepiece and protobuf, and brings in PyTorch and transformers as
   dependencies of sentence-transformers, without pinning their versions or the CPU build;
   `requirements-api.txt` (and so the Docker image) has none of them. The encoder runs on the CPU; it
   is loaded once per run or per server, on the first committee.

Without the fitted format penalties (`artifacts/format/run.json`, not in the repository), format
points are left out and the failed checks are still listed. Without the emblem bank, the emblem
check is skipped. The output shows no grade. `--scale-position` (on both commands, off by default)
adds each rank placed on the usual grade scale, labelled "not a predicted grade"; it is a rescaled
rank, not a mark. The top 40% of the ranked papers are marked as the award reading list
(`award_reading_list` in the CSV and the API); see [When not to use it](#when-not-to-use-it).

**Reproduce the two-year study.** This needs the private data under `data/` (see
[Data provenance](#data-provenance-and-visibility)):

```bash
python pooled_data.py join       # grades + files, exclusions, final-test split (seed 20261126)
python pooled_data.py extract    # text and sections, one automatic pipeline for both years
python embeddings.py --input artifacts/pooled/papers.jsonl --output artifacts/pooled/minilm.npz
python pooled_eda.py             # EDA on the development part only
python pooled_eval.py development
python pooled_eval.py final --model M3   # refuses: the final test was already opened
python pooled_model.py train     # the ridge (M1) -> models/pooled_surface.json
python pooled_errors.py          # error analysis -> docs/runs/2026-11-26-pooled-strategy/
```

The full list, with timing and padding, is in the
[run README](docs/runs/2026-11-26-pooled-strategy/README.md#how-to-reproduce). Every older step
(OCR, reliability, benchmarks) is in the **[technical guide](docs/TECHNICAL.md)**.

## The API

`api.py` serves the ranking over HTTP. It holds no model logic: it saves the upload to a temporary
folder, calls `grade.assess` and returns its answer. The docs page at `/docs` lists every field.

- `GET /health`: the ranking model (`ranked_by`, and `fallback_reason` when the ridge ranks instead of
  the encoder), whether the encoder is loaded yet, the ridge model's papers and committee-years, the API
  version, and whether format points and the padding guard are available.
- `POST /rank`: one committee's papers as `.docx` and/or `.pdf` files in the form field `files`.
  Returns, for each ranked paper, its rank, its deviation from the committee average (in rubric
  points), its likely rank range, criterion ranks, failed and unchecked format checks, and review
  flags (including a "Possible padding" line from `models/padding_guard.json`; `padding_check` says
  whether the check ran, which needs at least five papers); then the papers that could not be
  graded, with the reason (a damaged file, or a PDF with no text layer, such as a scan, is listed
  there with a request to resubmit instead of being ranked as an empty paper). Fewer than two gradable papers
  gives a 422 with the reason. Other file types give 415; a file over 20 MB gives 413. Every answer
  has `ranked_by`, `fallback_reason` and the award reading list's `award_reading_hit_rate` for the
  model that ranked.

**Which model the API ranks with.** Run locally with the encoder's weights, tokenizer and PyTorch
present (see [Quick start](#quick-start)), the API ranks with the encoder, loaded on the first
request. The default Docker image is slim and ridge-only: it has no PyTorch and no weights, so it
ranks with the ridge and `/health` says why. The **encoder image** (below) ranks with M4, the model the
results are about. `PAPERRANKER_RIDGE_ONLY=1` forces the ridge locally.

**Without Docker:**

```bash
python -m pip install --no-deps -r requirements-api.txt
uvicorn api:app --host 127.0.0.1 --port 8000 --no-access-log
```

**With Docker (ridge only):**

```bash
docker build -t paperranker-api .
docker run --rm -p 127.0.0.1:8000:8000 paperranker-api
```

**With Docker and the fine-tuned encoder (M4):** the same Dockerfile with `WITH_ENCODER=1` adds
PyTorch (CPU-only build) and the pinned encoder packages: 2.24 GB instead of 757 MB (built in CI, 4 December 2026). The weights
(568 MB) are not in the image: unzip the weights archive and mount its `artifacts/` folder read-only.

```bash
docker build --build-arg WITH_ENCODER=1 -t paperranker-api:encoder .
docker run --rm -p 127.0.0.1:8000:8000 -v /path/to/unzipped/artifacts:/app/artifacts:ro paperranker-api:encoder
curl http://127.0.0.1:8000/health      # "ranked_by": "M4 fine-tuned encoder"
```

`python scripts/docker_smoke.py --build --encoder /path/to/unzipped/artifacts` builds this image,
mounts the weights and fails unless `/health` and `/rank` both say M4 ranked and every column the ridge
still gives (criterion ranks, words, format checks, flags) equals the expected file.

> The image was **built and tested on 3 December 2026** (Docker Engine 29.1.3, WSL2 Ubuntu 24.04):
> 757 MB, and `python scripts/docker_smoke.py --build` ranked the synthetic committee through the
> container exactly as `docs/expected/nine-seas-assembly_ridge.csv` says (10 papers, 0.31 s).
> [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs the same check on each push.
>
> **After a model change:** retrain (which rewrites `models/pooled_surface.json`), regenerate
> `docs/expected/` if the ranking is meant to change, then run `python scripts/docker_smoke.py --build`.
> Only the copy steps rebuild, so this takes seconds. A new Python package means adding it, pinned, to
> `requirements-api.txt`; a new model file or module means adding it to the `COPY` lines
> (`test_dockerfile.py` fails if a module that `api.py` imports is missing).

If the model file is missing or damaged, the server and `grade.py` stop with one plain line that names
the file and how to restore it, not a traceback.

**Call it:**

```bash
curl http://127.0.0.1:8000/health
curl -F "files=@committee/paper1.docx" -F "files=@committee/paper1.pdf" \
     -F "files=@committee/paper2.docx" -F "files=@committee/paper3.pdf" \
     http://127.0.0.1:8000/rank
```

On Windows PowerShell, use `curl.exe` with the same arguments.

A paper's Word and PDF files are paired by name: `name (12).docx` and `name (12).pdf` are one paper,
and so are `name (12) word.docx` and `name (12).pdf`, the naming of the conference's own exports (since
4 December 2026; on the 2026 Council of the European Union folder, 48 files give 24 papers, each with
both files). Two Word files for one paper (`name (12).docx` and `name (12) word.docx`) stop the run with
a message naming both. This applies to `grade.py`, the API and the local app alike.

**Speed through the API.** Run from a fresh environment with only `requirements-api.txt`, on two
real 2026 committees (Word and PDF for every paper, renamed to pair): 32 papers in 7.7 s and 57
papers in 13.9 s from sending to answer, about 0.24 s per paper, upload included. The ranks and
deviations were identical to calling `grade.assess` directly. One machine (12-thread desktop CPU),
two committees, no emblem check.

Uploaded files are deleted when the request ends, including when the client disconnects or the server
is stopped normally. If the server process is killed during a request, that request's files stay on
disk until the service next starts, which deletes upload folders left by stopped server processes;
this clean-up runs on Linux and macOS only, not on Windows
([reliability.md](docs/runs/2026-12-02-reliability/reliability.md)). The service logs only counts and
timings, and it makes no outbound calls. It has no login: keep it on `127.0.0.1` or behind your own access
control.

### The hosted demo

[papers.mun.org.lb](https://papers.mun.org.lb) serves the local grading page (`grade_app.py`, `grade_ui/`)
on a Render web service (Standard plan, 1 CPU and 2 GB, Frankfurt), so the encoder can be tried without
installing anything or downloading its weights. It is built from `deploy/render.Dockerfile`: the encoder
image above plus the grading page. The weights are not in the image. At start, `deploy/render_start.py`
downloads them, with the pinned tokenizer files, from a private Hugging Face model repo (a read token,
`HF_TOKEN`, is a secret on the service). `encoder_rank.py` still checks their SHA-256 against
`models/encoder_m4.json`, and on any failure the page ranks with the ridge and says why.
`deploy/render_ui.py` lets the page answer to its public host names (`PAPERRANKER_HOSTS`) instead of
`127.0.0.1` only, and rewords its "this computer" lines. Batches, the per-page token and the deletion of each
batch after ranking are `grade_app.py`'s own. Format points are left out (the fitted penalties are not
deployed). Each batch's files reach the server, so do not upload papers you may not share.

**Demo data.** The ten invented papers in [`sample/2026/nine-seas-assembly`](sample/2026/nine-seas-assembly)
can be dropped into the page. Real papers and marks are not linked here. To compare the ranking with chairs'
marks, add your own `grades.csv`, one row per chair and paper:

| Column | Meaning | Out of |
|---|---|---|
| `paper` | the paper's file name without `.docx` | |
| `grader_id` | an anonymous code for the chair, such as `G010` | |
| `crit1_intro` | introduction | 15 |
| `crit2_national` | national policy | 20 |
| `crit3_international` | international action | 20 |
| `crit4_resolutions` | proposed resolutions | 40 |
| `crit5_format` | format | 5 |

Drop the papers into the page. Adding `grades.csv` makes the page compare the chairs with the ranking: it
flags papers where the chairs' marks and the model disagree and shows how far each chair marks above or
below the others. The grades never change the ranking.

## Try it without the private data

The real papers and grades are private, so the repository ships a **synthetic sample** in
[`sample/`](sample/README.md): three invented committees ("Assembly of the Nine Seas" and two others),
each in two invented conference years, ten Word papers per committee-year, written from templates by
`scripts/make_sample.py`, with invented scores in `sample/scores.csv`. Every country, topic, source and
score is made up. **Numbers produced on the sample say nothing about the real model**; they only show
that the code runs. Install the requirements as in [Quick start](#quick-start) first.

```bash
python scripts/make_sample.py      # optional: rebuilds sample/ byte for byte (seed 490)
```

**(a) Grade a committee with the shipped model.** No format penalties or emblem bank are needed:

```bash
python grade.py sample/2026/nine-seas-assembly
```

It prints ten ranked papers with likely rank ranges, criterion ranks, failed format checks and
"Format points unavailable", and no grade. Its first line names the model that ranked: the ridge,
with the reason, unless the encoder's weights are on the machine.

**(b) Rank the same committee through the API.** Start the server in a second terminal, then send
every Word file of the committee in the field `files`:

```bash
uvicorn api:app --host 127.0.0.1 --port 8000 --no-access-log
curl http://127.0.0.1:8000/health
curl $(for f in sample/2026/nine-seas-assembly/*.docx; do printf -- '-F files=@%s ' "$f"; done) \
     http://127.0.0.1:8000/rank
```

In Windows PowerShell:
`curl.exe @(Get-ChildItem sample/2026/nine-seas-assembly/*.docx | ForEach-Object { '-F'; "files=@$($_.FullName)" }) http://127.0.0.1:8000/rank`.
The answer lists the ten papers with rank, deviation and likely rank range, and `not_graded` is empty.
`/health` gives the SHA-256 of `models/pooled_surface.json`.

**(c) Run the study's mechanics.** Build a prepared `papers.jsonl` from the sample, then run the
development evaluation on it with small settings and a scratch output folder:

```bash
python scripts/prepare_sample.py --output artifacts/sample
python pooled_eval.py development --input artifacts/sample --embeddings none \
       --output artifacts/sample/run --repeats 2 --folds 3
```

`prepare_sample.py` stands in for `pooled_data.py join` and sends every paper through the study's own
extraction (`pooled_data.extract_one`), so the records have the same fields as the real ones. It marks
every committee-year as development, because three committee families leave no room for a final test.
`--embeddings none` names a file that does not exist, so the MiniLM arms (M2, M3) are skipped and B0
and M1 run. `--folds 3` is needed because the sample has only three families (the study uses five).
The results land in `artifacts/sample/run/` (git-ignored) in the same format as
`docs/runs/2026-11-26-pooled-strategy/development_results.json`. Never point `--output` at
`docs/runs/`, and do not run `pooled_eval.py final` on the sample. It takes about ten seconds.

`python -m unittest tests.test_sample` checks that the generator is deterministic, that the committed
sample matches it, and that a sample committee is graded, ranked by the API and loaded by the study code.

## Data provenance and visibility

- **Where the data came from.** 2026: every grader's criterion marks and each paper's audit status
  from the conference app's database export, and the papers' Word and PDF files from the app's file
  storage. 2025: one published position-paper score per delegation from the conference app's
  records (no per-grader or per-criterion marks; a zero means the paper was disqualified), and the
  paper files stored by the app. Both years ran through the same conference app.
- **Private and git-ignored.** The papers and grades are student work. The files as submitted can
  carry a delegate's name, ID and country in the header. They live under `data/` and the derived
  files under `artifacts/`; both folders are ignored by Git and are not in this repository or the
  Docker image.
- **Anonymisation and consent.** The team states that the delegates' papers are anonymised and that
  the delegates signed consent to the use of their data.
- **What an outside reader can reproduce:** the unit tests (on synthetic papers), the API and the
  grading tool on their own papers or on the synthetic sample in `sample/`, the study's development
  evaluation run on that sample (see [Try it without the private data](#try-it-without-the-private-data)),
  and the trained model, which is in `models/pooled_surface.json` (numbers and feature names only, no
  text). The headline final-test means, their difference, the shortlist counts, the chair comparison's
  counts and paired reading-list differences, the grade-log counts and the 1,500-word timing summary can
  be recomputed from the committed records with `python scripts/check_public_comparison.py` (see
  [For reviewers](#for-reviewers)). The code of every step of the study can be read.
- **The synthetic sample is not data from the conference.** Its 60 papers and scores were generated
  by `scripts/make_sample.py` from invented templates; no real paper was used to write them. Results
  on it show that the code runs, not how well the model ranks real papers.
- **What an outside reader cannot reproduce:** the study's numbers, figures and the model training,
  which all need the private papers and grades. The recorded outputs are in
  `docs/runs/2026-11-26-pooled-strategy/`. The earlier 2026-only prepared dataset is not available
  at all.

## Repository map

**At a glance, by stage.** The code files stay at the top level so that `import grade` works from
the root, inside the Docker image and in the notebooks; this grouping is the separation between
data processing, model logic, evaluation and serving.

| Stage | Files |
| --- | --- |
| Data processing | `pooled_data.py`, `text_pipeline.py`, `sectioning.py`, `paperranker.py`, `download_papers.py` |
| Model logic | `pooled_eval.py` (features, ridge), `pooled_model.py`, `pooled_finetune.py`, `encoder_rank.py`, `final_model.py`, `padding_guard.py`, `format_rules.py`, `coat_of_arms.py` |
| Evaluation | `pooled_eda.py`, `pooled_errors.py`, `pooled_awards.py`, `pooled_chair_comparison.py`, `workload_cadence.py`, `scripts/verify_results.py`, `docs/runs/` |
| Serving | `grade.py`, `api.py`, `Dockerfile`, `grade_app.py`, `grade_ui/`, `models/` |
| Earlier 2026-only study and side experiments | `baselines.py`, `embeddings.py`, `blend.py`, `benchmark.py`, `reliability.py`, `error_analysis.py`, `awards.py`, `citations.py`, `slm_*.py`, `gemini_*.py`, `review_app.py`, `review_ui/` |
| Tests | `tests/` (run `python -m unittest` from the repository root) |
| Documents | `docs/` (technical guide, decision case, rubric evidence, run records, presentation, outside-review instructions `docs/GEMINI_REVIEW.md` and `docs/REVIEW_GUIDE.md`), `WORK_LOG.md`, `CONTRIBUTIONS.md` |

| Path | Purpose |
| --- | --- |
| `pooled_data.py` | Joins both years' grades to their files, logs exclusions, sets the final test aside, extracts text |
| `pooled_eda.py` | Exploratory analysis on the development part only |
| `pooled_eval.py` | Surface features, the ridge procedure, family-held-out evaluation, the one-time final test |
| `pooled_model.py` | Trains the ridge (M1 on all papers): criterion ranks, and the overall rank on a fallback |
| `pooled_errors.py` | Error analysis of the ridge (M1) |
| `pooled_finetune.py` | The fine-tuned encoder (M4): training, evaluation, the one final-test check, and `calibrate` for the tool |
| `pooled_chair_comparison.py` | One chair, two chairs and the model on matched 2026 panels, from saved held-out scores; aggregates only |
| `workload_cadence.py` | Measured 2026 grading workload from the grade log: papers, grade events, chairs, and the spacing of logged grade events (not reading time) |
| `models/` | `pooled_surface.json`, the ridge (criterion ranks, and the overall rank on a fallback); `encoder_m4.json`, the encoder's hash, calibration, typical error and award hit rate (no weights); `padding_guard.json` |
| `encoder_rank.py` | Chooses the ranking model: the encoder if its tested weights are present, else the ridge, and why |
| `grade.py`, `final_model.py` | Grades one committee; applies a saved model |
| `api.py`, `Dockerfile`, `requirements-api.txt` | HTTP API for the ranking and its container |
| `grade_app.py`, `grade_ui/` | Local ranking page for one committee's papers |
| `text_pipeline.py`, `sectioning.py` | Extraction, redaction and rubric sectioning |
| `format_rules.py`, `coat_of_arms.py` | Format rules and emblem matching |
| `review_app.py`, `review_ui/` | Local review workspace for section splits |
| `paperranker.py` | Validates grades and fits grader-corrected labels |
| `baselines.py`, `embeddings.py` | Feature extraction and the earlier committee-held-out comparisons; MiniLM embeddings |
| `reliability.py`, `benchmark.py`, `error_analysis.py`, `awards.py`, `blend.py` | Analyses of the earlier 2026-only study |
| `scripts/` | Timing, padding test, the synthetic sample (`make_sample.py`, `prepare_sample.py`), the public check of the headline comparison (`check_public_comparison.py`), the reviewers' re-check from private inputs (`recheck_final_comparison.py`), the editable PowerPoint copy of the final deck (`build_presentation_pptx.py`, from `docs/presentation/deck.json`) and one-off checks |
| `sample/` | Synthetic papers and invented scores, so the tool, the API and the study code can be run without the private data |
| `scripts/verify_results.py` | Recomputes the recorded means and intervals from the committed per-committee-year values, checks the split, the model hashes and the numbers quoted in this README ([docs/REPRODUCE.md](docs/REPRODUCE.md)) |
| `scripts/check_sample.py`, [`docs/expected/`](docs/expected/README.md) | Ranks the synthetic committee `sample/2026/nine-seas-assembly` through `grade.py` and the API and compares with the committed expected result |
| `scripts/reliability_check.py`, `scripts/stress_timing.py`, `scripts/synthetic_docs.py` | End-to-end reliability cases through the real server and `grade.py`; the stress test of the 10-second limit; the synthetic documents both use |
| `scripts/docker_smoke.py` | Builds and starts the Docker image, ranks the synthetic committee through it and compares with `docs/expected/` (not run yet) |
| [`docs/runs/2026-12-02-reliability/`](docs/runs/2026-12-02-reliability/reliability.md) | Reliability run (with the first run before its fixes) and stress test, 2 December 2026 |
| [`docs/REPRODUCE.md`](docs/REPRODUCE.md) | What can be checked from the repository alone, the full rerun, and where each headline number comes from |
| [`.github/workflows/ci.yml`](.github/workflows/ci.yml) | Tests, result verification, sample check and Docker smoke test on each push (written, not run yet) |
| [`tests/`](tests/) | Unit tests on synthetic data (`tests/test_api.py` for the API); run `python -m unittest` from the repository root |
| Automated outside checks | One-off checks of section splits and grades by outside AI services, **not part of the tool** (see [Privacy](#privacy-and-limits)) |
| [Coursework notebook](notebooks/PaperRanker_coursework.ipynb) | Colab walkthrough from document extraction and the 15 features through ridge training, held-out evaluation and ranking |
| [Grade analytics notebook](notebooks/PaperRanker_grade_analytics.ipynb) | Colab analysis of grade distributions and grader agreement |
| `docs/` | Technical guide, run records, decision case, [rubric evidence](docs/rubric_evidence.md), images |
| `WORK_LOG.md` | Every decision, result and critique, in order |
| `CONTRIBUTIONS.md` | Who did what, and the use of AI assistants |

## Privacy and limits

- **The deployed tool and the API run locally and send nothing out.** `api.py` makes no network
  calls, and uploaded files are deleted after grading (after a server is killed mid-request, at its next start, on Linux and macOS only; see [The API](#the-api)). `grade.py` and `grade_app.py` send no paper
  text anywhere. One exception to "no network at all": when the optional emblem bank is present,
  `grade.py` run from the command line may download the CLIP model weights once from Hugging Face
  if they are not cached; `grade_app.py` forbids that download.
- **Earlier research checks did send paper text to outside AI services.** Gemini received original
  PDFs and extracted sections, later redacted paragraphs (`gemini_review.py`), and the body sections
  of sampled papers (`gemini_compare.py`). The sections of 20 papers were pasted into Claude to get
  reference labels. Codex read 1,107 sampled sentences to classify them. The AI coding agents that
  wrote and ran much of the code are cloud services too, so file content they opened during
  development went to their providers. `WORK_LOG.md` and [docs/TECHNICAL.md](docs/TECHNICAL.md)
  record each case. None of these checks is part of the tool.
- The study's data pipeline (`pooled_data.py`) also removes emails, ID numbers and header lines from
  the text automatically before any model is trained. That step alone is **not a guarantee of
  complete anonymisation**; it is in addition to the anonymisation the team states above. The grading
  tool (`grade.py`) does not run this step on the papers it ranks; how much that shifts the features
  was not measured (`WORK_LOG.md`, 26 November 2026, "Tool retrained on both years", "Still open").
- The model ranks papers within a committee. It is a review aid for chairs, not a replacement for
  them, and it must not choose awards: its award reading list only tells the chairs what to read first.
- Both models can be gamed by padding (the encoder by keywords in fresh sentences, the ridge also by
  filler), so delegates must not know what the model rewards.
- The encoder's weights live outside git. A machine without them ranks with the ridge, so two
  machines can rank the same committee differently; the first line of every output says which model
  ranked.
- The private data folder is meant for the course instructor only and is not linked here. Many original
  files still carry the author's name in their document properties.
- The meaning of the 2025 score (whether it includes penalties) is not confirmed with the
  conference secretariat.

## License

PaperRanker is released under the [GNU Affero General Public License v3.0](LICENSE). You may use,
study, change and share it. If you distribute a changed version, or let people use one over a
network, you must offer them its source code under the same licence.

The project reads PDFs with [PyMuPDF](https://github.com/pymupdf/PyMuPDF), whose open-source edition
uses the same licence.

The licence does not cover:

- the fonts in `docs/presentation/builder/assets/fonts/`, which keep their own SIL Open Font License;
- the position papers and grades, which are private student work and are not in this repository;
- names and emblems that belong to conferences, universities or other organisations.

<div align="center"><sub>Built for AUBMUNC</sub></div>
