"""Re-check the main comparison (M4 against M1 on the final test) from private local inputs, without
reopening the test or touching its one-time record.

For an authorized reviewer who holds the private files, from the repository folder:

    python scripts/recheck_final_comparison.py --output artifacts/recheck/final_comparison.json

It needs, on the reviewer's machine (none of it is in git):
  - artifacts/pooled/papers.jsonl, from `pooled_data.py join` and `pooled_data.py extract` (--papers to change);
  - artifacts/finetune/final/ with model.safetensors and config.json, the tested weights (--weights to change);
  - the pinned tokenizer (spm.model, tokenizer_config.json) beside the weights or where
    `pooled_finetune.py download` puts it; a hand-copied snapshot folder also needs the base
    model's config.json, or transformers cannot build the tokenizer;
  - PyTorch, transformers and sentencepiece (CPU builds are enough; about two minutes for 271 papers).

What it does:
  - encoder_rank.choose() must accept the weights: their SHA-256 must be the one scored on 28 November
    (final_test_confirmation.json, model_sha256) and the tokenizer files must match their hashes. Any other
    file is refused before anything is scored. Nothing is trained, tuned, calibrated or chosen.
  - It reads the final-test rows through pooled_finetune.read_final_test_for_confirmation, scores them on the
    CPU with the grading tool's own loader (encoder_rank.Ranker, which calls pooled_finetune's load_model,
    tokenize and score), and computes Spearman per committee-year with pooled_eval.group_scores and the paired
    family interval with pooled_eval.difference: the same steps as pooled_finetune.confirm. M1's values are
    read from final_test_results.json, as confirm read them.
  - It compares each committee-year with the committed value and reports the largest gap. CPU and GPU
    arithmetic differ slightly, so two nearly tied papers can swap places; --tolerance (default 0.01) allows
    for that.

What it never does:
  - It never calls pooled_finetune.confirm, so the committed final_test_confirmation.json stays the one-time
    record and confirm's refusal to run twice is untouched.
  - It writes nothing in docs/, models/, data/, artifacts/pooled/ or artifacts/finetune/, and never overwrites:
    --output must be a new file elsewhere (artifacts/ is git-ignored, so artifacts/recheck/ is a good place).
  - Its output holds aggregates only, like the committed files: no paper IDs, no per-paper scores.

Exit code 0 when every committee-year is within the tolerance, 1 otherwise.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIRMATION = Path("docs/runs/2026-11-27-finetuned-encoder/final_test_confirmation.json")
M1_FINAL = Path("docs/runs/2026-11-26-pooled-strategy/final_test_results.json")
PROTECTED = ("docs", "models", "data", "artifacts/pooled", "artifacts/finetune")


def safe_output(output, root=ROOT):
    """The output path, resolved, if it is a new file outside the protected folders; otherwise stop."""
    path = Path(output).resolve()
    if path.exists():
        raise SystemExit(f"{output} already exists. This script never overwrites; choose a new path.")
    for name in PROTECTED:
        folder = (Path(root) / name).resolve()
        if path == folder or folder in path.parents:
            raise SystemExit(f"{output} is inside {name}/, which this script must not write to. "
                             "Use a new file under artifacts/recheck/ instead.")
    return path


def recheck(papers, weights, output, tolerance):
    import numpy as np
    from encoder_rank import choose
    from pooled_eval import difference, group_scores, summarise
    from pooled_finetune import body_text, read_final_test_for_confirmation

    committed = json.loads(CONFIRMATION.read_text(encoding="utf-8"))
    m1_report = json.loads(M1_FINAL.read_text(encoding="utf-8"))
    ranker = choose(folder=weights)
    if not ranker.uses_encoder:
        raise SystemExit(f"Nothing scored: the tested model cannot be used here, because {ranker.reason}.")
    if ranker.spec["weights_sha256"] != committed["model_sha256"]:
        raise SystemExit("models/encoder_m4.json and the committed confirmation name different weights; stopping.")

    records = read_final_test_for_confirmation(papers)
    data = dict(label=np.array([r["label"] for r in records], dtype=float),
                group=np.array([r["committee_year"] for r in records]),
                family=np.array([r["family"] for r in records]))
    groups = sorted(set(data["group"]))
    committed_m4, m1 = committed["per_committee_year"]["M4"], m1_report["per_committee_year"]["M1"]
    if groups != sorted(committed_m4) or len(records) != committed["test_papers"]:
        raise SystemExit("These final-test papers do not match the committed committee-years or paper count; "
                         "stopping before any score is computed.")

    scorer = ranker._load("cpu")  # the grading tool's loader, on the CPU whatever this machine has
    values = np.asarray(scorer([body_text(r["sections"]) for r in records]), dtype=float)
    if values.shape != (len(records),) or not np.isfinite(values).all():
        raise SystemExit("The encoder did not return one finite score per final-test paper.")

    m4 = group_scores(data["label"], values, data["group"])
    gaps = {g: round(float(m4[g]) - committed_m4[g], 4) for g in groups}
    largest = max(abs(gap) for gap in gaps.values())
    report = dict(
        purpose="independent re-check of the committed final-test comparison; not a second test, chooses nothing",
        committed_record=CONFIRMATION.as_posix(), weights_sha256=ranker.spec["weights_sha256"], device=ranker.device,
        test_papers=len(records), committee_years=len(groups), families=len(set(data["family"])),
        intervals="95% bootstrap over committee families (2,000 resamples, seed 20261126), as pooled_eval",
        recomputed=dict(M4=summarise(data, m4, groups), differences={"M4 - M1": difference(data, m4, m1, groups)},
                        m4_ahead_of_m1=int(sum(m4[g] > m1[g] for g in groups))),
        committed=dict(M4=committed["spearman"]["M4"], differences=committed["differences"]),
        per_committee_year=dict(recomputed_M4={g: round(float(m4[g]), 4) for g in groups},
                                committed_M4=committed_m4, gap=gaps, M1_read_from=M1_FINAL.as_posix()),
        largest_gap=largest, tolerance=tolerance, matches=largest <= tolerance)
    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "x", encoding="utf-8") as handle:  # "x" fails rather than overwrite
        json.dump(report, handle, indent=2)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", required=True, help="a new JSON file, e.g. artifacts/recheck/final_comparison.json")
    parser.add_argument("--papers", default="artifacts/pooled/papers.jsonl")
    parser.add_argument("--weights", default="artifacts/finetune/final")
    parser.add_argument("--tolerance", type=float, default=0.01,
                        help="largest allowed gap per committee-year (default 0.01)")
    args = parser.parse_args(argv)
    output = safe_output(args.output)
    papers, weights = Path(args.papers).resolve(), Path(args.weights).resolve()
    os.chdir(ROOT)  # the project's modules use paths relative to the repository folder
    sys.path.insert(0, str(ROOT))
    report = recheck(papers, weights, output, args.tolerance)
    mine, theirs = report["recomputed"]["differences"]["M4 - M1"]["all"], report["committed"]["differences"]["M4 - M1"]["all"]
    print(f"M4 - M1 recomputed {mine['mean']:+.4f} [{mine['low']:.4f}, {mine['high']:.4f}], "
          f"committed {theirs['mean']:+.4f} [{theirs['low']:.4f}, {theirs['high']:.4f}]")
    print(f"Largest per-committee-year gap {report['largest_gap']:.4f} (tolerance {args.tolerance}): "
          f"{'matches' if report['matches'] else 'DOES NOT MATCH'}. Written to {output}")
    return 0 if report["matches"] else 1


if __name__ == "__main__":
    sys.exit(main())
