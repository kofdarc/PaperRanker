# Contributions

The course asks for a clear record of each team member's contribution, and each member must be
able to explain and defend the submitted work. This file is the record.

## Team members

Commit counts are for `main` on GitHub as submitted (`git shortlog -sn origin/main`, last commit
07c2593, 4 December 2026). John's commits appear under three Git names (John, John Kofdarelli,
john); six of his are pull-request merges. Line counts are a rough guide only: most of the lines added under John's name are lecture text in
`course-materials/` and JSON model and result files. Counting Python only, Marc added about 11,800
lines and John about 15,500.

| Member | Areas of work | Commits on `main` |
| --- | --- | --- |
| Marc Nadim Zeenny | Built the first system (21 Oct – 5 Nov): data preparation and paper download, text extraction with OCR fallback, redaction and section splitting, the section review app, grade validation and grader-offset labels, the surface-feature baselines (ridge, boosted trees), frozen MiniLM embeddings and the blend, the first final model, format rules and the emblem check, the grading tool and its local ranking page, award check, benchmark and reliability, CPU-time measurement against the 10-second limit, the first padding test, the Gemini and local-SLM comparisons, the BEYMUN 2025 HRC scoring and its Colab study, the grade-analytics and rho-explorer notebooks, and the hosted Render demo (4 Dec). Wrote the original tests for these modules. | 33 |
| John Kofdarelli | Decision case and stakeholder framing (costs, flag thresholds, pilot plan); the two-year pooled study (22 Nov – 28 Nov): joining 2025 grades and papers, exclusions, committee-family final-test split, EDA, family-held-out evaluation, decision rules R1–R4 and the one final-test run; retraining the deployed model on both years; error analysis, padding guard and award reading list; the fine-tuned encoder (M4) with its one final-test confirmation, calibration and fallback to the ridge; FastAPI service, Dockerfile and the encoder image variant; the pre-submission checks, chair comparison, third-chair simulation, the instructor Colab notebook (a one-minute check of the results, with charts) and the standalone coursework notebook, test reorganisation, README and data packaging for the instructor. Made the 3-minute project film (linked from the README on 4 Dec, commits c25bcbf and 89e7adc). | 57 (6 are PR merges) |

## Areas of work and owners

"Owner" is whoever added most of the lines in that area's files on `main`. "Both" means each
added a substantial part, with the first-named member starting it.

| Area | Files | Owner |
| --- | --- | --- |
| Problem framing and stakeholder (chairs, secretariat), the 10-second constraint | `docs/decision_case.md`, `WORK_LOG.md` | John (decision case); Marc (10-second measurement, `scripts/time_grading.py`) |
| Data collection, joining grades to files, exclusions, the delegates' consent and the anonymised papers | `pooled_data.py`, `download_papers.py` | Both: Marc (2026 download and prepared dataset), John (2025 join, exclusions, pooled data) |
| Text extraction and section splitting | `text_pipeline.py`, `sectioning.py`, `review_app.py` | Marc |
| Exploratory data analysis | `pooled_eda.py` | John (pooled EDA); Marc (first data notebook) |
| Features, models and the family-held-out evaluation (the split, the folds, the intervals) | `pooled_eval.py`, `baselines.py`, `embeddings.py` | Both: Marc (features, baselines, embeddings), John (pooled split, folds, intervals) |
| Final test and decision rules R1 to R4 | `pooled_eval.py`, `WORK_LOG.md` (26 November 2026) | John |
| Deployed model and what its rank ranges mean | `pooled_model.py`, `final_model.py`, `models/` | John (pooled model); Marc (first final model) |
| Error analysis, padding test, fairness checks, "when not to use it" | `pooled_errors.py`, `scripts/padding_test.py` | Both: Marc (padding test), John (error analysis, padding guard) |
| Fine-tuned encoder (M4, M5, rule R9, the one final-test confirmation), its calibration, the fallback to the ridge, and the weights kept outside git | `pooled_finetune.py`, `encoder_rank.py`, `models/encoder_m4.json`, `docs/runs/2026-11-27-finetuned-encoder/` | John |
| Format rules and the emblem check | `format_rules.py`, `coat_of_arms.py` | Marc |
| Grading tool and local page | `grade.py`, `grade_app.py`, `grade_ui/` | Both: Marc built it, John added the pooled model, encoder, padding flag and award list |
| API and Docker image | `api.py`, `Dockerfile`, `requirements-api.txt` | John; Marc (Render hosted demo) |
| Tests | `tests/test_*.py` | Both: each wrote the tests for their own modules (Marc about 1,800 lines, John about 2,300) |
| Earlier 2026-only study (labels, reliability, benchmark) | `paperranker.py`, `reliability.py`, `benchmark.py`, `awards.py`, `blend.py` | Marc |
| README, technical guide, run records | `README.md`, `docs/` | Both: Marc (first README sections, technical guide), John (two-year study, run records, presentation materials) |
| Notebooks | `notebooks/` | Both: Marc (grade analytics, rho explorer, BEYMUN 2025 HRC study), John (instructor Colab notebook, coursework notebook, Drive copy notebook) |
| 3-minute project film | linked at the top of `README.md` | John (made the film and linked it on 4 December) |

## Work done together

Parts of the project that neither member did alone. The Git evidence is given where it exists.

- **The grading tool:** Marc built `grade.py`, `grade_app.py` and the page. John later added the
  pooled model, the encoder, the padding flag and the award reading list. Each of them added
  about half of the lines in `grade.py`.
- **README and documentation:** both wrote large parts. Marc wrote the first README sections and
  the technical guide; John wrote the two-year study sections and the run records.
- **Reviewing each other's work:** Marc merged John's model-alternatives branch (pull request #2,
  94be9b2). After Marc merged the hosted Render demo (cea989a), John restored the top of the README
  that the merge had changed (07c2593).
- **Tests:** each wrote the tests for their own modules, and together they make up one suite.
- **The handoff between the two studies:** John's two-year study is built on Marc's code.
  `pooled_data.py` extracts and splits papers with Marc's `text_pipeline.py` and `sectioning.py`,
  and `pooled_eval.py` takes its surface features from Marc's `baselines.py`. The grading tool
  still scores format with Marc's `format_rules.py`.

## Use of AI assistants

We used AI coding agents (Claude Code, and at times Codex) to write much of the code, run the
analyses and draft the work log. We decided what to build, set the rules each experiment had to
follow, and reviewed the agents' output before anything was kept. `WORK_LOG.md` records this entry
by entry: what we asked for, what the agents did, what we checked and what we decided.

**Decisions the team made:**

- **Extend training to a second conference year** (2025 papers joined to 2026), with a final test
  held out by committee family so that related committees never sit on both sides of the split.
- **Write the rules before running the experiment.** The decision rules for the two-year study
  (R1–R4), the fine-tuned encoder (committed in 784437f before it ran) and the third-chair
  simulation (a42fff6, "before any run") were fixed in advance, so the results could not steer them.
- **Open the final test once.** The agent was blocked from opening it, and it ran only after we
  approved it. The encoder got exactly one final-test confirmation.
- **Choose the deployed model on evidence:** first the plain ridge over the MiniLM blend, then the
  fine-tuned encoder once it passed its confirmation, with the ridge kept as a checked fallback.
- **Refuse untested weights.** The tool ranks only with the exact encoder file scored on the final
  test (SHA-256 check), because a retrained file has no test behind it and GPU training is not
  bit-for-bit reproducible.
- **Keep the tool local.** Paper text never leaves the machine in the deployed tool. Outside AI
  services (Gemini, Claude, Codex) were used only in research checks, listed in the README under
  "Privacy and limits".

**Review caught real problems.** For example, a CSV header bug in the two-year study came up in
review and was fixed. Our checks then confirmed that the results file stayed byte-identical (same
SHA-256).

Each member directed and reviewed the agent work committed under their own name: John for the
two-year study, the encoder, the API and Docker image and the pre-submission checks; Marc for the
text pipeline, the first models, the format rules, the grading tool and the Render demo.
