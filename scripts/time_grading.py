"""Time each grade.py stage per paper on this CPU, plus MiniLM section embeddings for the blend.

Stage 0 of docs/decision_case.md requires under 10 seconds per paper of up to 1,500 words at the
95th percentile. Papers are read from data/word and data/pdfs. A second check repeats each paper's
sections to about 1,500 body words and times the stages that depend on text length. Model loading
is reported separately, because grade.py and grade_app.py load once per run, not once per paper.

  python scripts/time_grading.py [--threads 1] [--sample 100]
  python scripts/time_grading.py --committees data/2026-papers-by-committee --summary out.json \
      [--padding-guard models/padding_guard.json] [--encoder [FOLDER]]

--encoder adds the fine-tuned encoder (M4) as grade.py runs it: chosen by encoder_rank.choose (hash check
included), loaded once, then each paper's body text tokenized and scored on the CPU, timed per paper.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("HF_HUB_OFFLINE", "1")

import numpy as np
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", type=int, default=os.cpu_count())
    parser.add_argument("--sample", type=int, default=100)
    parser.add_argument("--seed", type=int, default=20261103)
    parser.add_argument("--output", help="Optional CSV of per-paper stage times (paper IDs and word counts only)")
    parser.add_argument("--committees", help="Time every paper in these committee folders instead "
                                             "(e.g. data/2026-papers-by-committee), scoring each committee whole")
    parser.add_argument("--model", default="models/pooled_surface.json", help="Model for --committees")
    parser.add_argument("--summary", help="With --committees: aggregate JSON (no paper names or IDs)")
    parser.add_argument("--padding-guard", help="With --committees: also time the padding guard (models/padding_guard.json), "
                                                "once per committee and shared per paper, as grade.py runs it")
    parser.add_argument("--encoder", nargs="?", const="default",
                        help="With --committees: also time the fine-tuned encoder's ranking, per paper, as grade.py "
                             "runs it (optional weights folder; default as in grade.py)")
    args = parser.parse_args()
    if args.committees:
        return time_committees(args)

    import psutil
    import torch
    from threadpoolctl import threadpool_limits
    torch.set_num_threads(args.threads)
    threadpool_limits(limits=args.threads)
    from sentence_transformers import SentenceTransformer

    from baselines import SECTION_NAMES
    from coat_of_arms import load_bank, review_new
    from embeddings import MODEL, REVISION, token_chunks
    from final_model import score
    from format_rules import paper_checks
    from grade import clip_model, load_inputs, read_paper
    from text_pipeline import quality_flags, split_sections, words

    records = [json.loads(line) for line in open("artifacts/dataset/candidates.jsonl", encoding="utf-8")]
    by_id = {r["paper_id"]: r for r in records}
    body_words = {pid: len(words(" ".join(r["sections"].get(s, "") for s in SECTION_NAMES))) for pid, r in by_id.items()}
    ids = sorted(body_words)
    longest = sorted(ids, key=body_words.get)[-10:]
    papers = list(dict.fromkeys(list(np.random.default_rng(args.seed).choice(ids, args.sample, replace=False)) + longest))

    loads = {}
    start = time.perf_counter()
    model, _, _ = load_inputs("artifacts/model/handcrafted.json", "artifacts/format/run.json",
                              "artifacts/baselines/minilm/summary.csv")
    loads["ridge model"] = time.perf_counter() - start
    start = time.perf_counter()
    clip, bank = clip_model("artifacts/models"), load_bank("artifacts/format/emblem_bank.npz")
    loads["CLIP and emblem bank"] = time.perf_counter() - start
    start = time.perf_counter()
    encoder = SentenceTransformer(MODEL, revision=REVISION, cache_folder="artifacts/models", device="cpu",
                                  local_files_only=True).eval()
    loads["MiniLM"] = time.perf_counter() - start
    limit = encoder.max_seq_length - encoder.tokenizer.num_special_tokens_to_add() - 8

    def embed(sections):
        texts = [chunk for s in SECTION_NAMES for chunk, _ in token_chunks(sections.get(s, ""), encoder.tokenizer, limit)]
        return encoder.encode(texts, batch_size=32, convert_to_numpy=True, normalize_embeddings=True)

    process, peak, rows = psutil.Process(), 0, []
    # The first paper is timed twice and its first pass dropped, so one-off warm-up is not counted.
    for index, pid in enumerate([papers[0]] + papers):
        files = {"word": Path(f"data/word/{pid}.docx"), "pdf": Path(f"data/pdfs/{pid}.pdf")}
        row, clock = dict(paper=pid, words=body_words[pid]), time.perf_counter()
        text, word, _ = read_paper(files)
        row["read"], clock = time.perf_counter() - clock, time.perf_counter()
        sections = split_sections(text)[0]
        quality_flags(text)
        row["split"], clock = time.perf_counter() - clock, time.perf_counter()
        check = paper_checks(word, files["pdf"], sections)
        row["format"], clock = time.perf_counter() - clock, time.perf_counter()
        if check.get("top_right_image_box"):
            review_new(files["pdf"], check["top_right_image_box"], bank, clip)
        row["emblem"], clock = time.perf_counter() - clock, time.perf_counter()
        embed(sections)
        row["minilm"] = time.perf_counter() - clock
        peak = max(peak, process.memory_info().rss)
        if index:
            rows.append(row)
    frame = pd.DataFrame(rows)
    clock = time.perf_counter()
    score(model, [dict(paper_id=p, committee="batch", sections=by_id[p]["sections"]) for p in papers])
    frame["score"] = (time.perf_counter() - clock) / len(papers)
    frame["deployed"] = frame[["read", "split", "format", "emblem", "score"]].sum(axis=1)
    frame["blend"] = frame["deployed"] + frame["minilm"]

    long_times = []
    for pid in ids[:40:2]:
        sections = by_id[pid]["sections"]
        repeat = max(1, round(1500 / max(body_words[pid], 1)))
        padded = {s: " ".join([sections.get(s, "")] * repeat) for s in SECTION_NAMES}
        clock = time.perf_counter()
        split_sections("\n\n".join(padded[s] for s in SECTION_NAMES))
        embed(padded)
        long_times.append((sum(len(words(v)) for v in padded.values()), time.perf_counter() - clock))

    print(f"{args.threads} threads; peak memory {peak / 2 ** 30:.2f} GB; loading once per run: "
          + ", ".join(f"{k} {v:.1f} s" for k, v in loads.items()))
    stages = ["read", "split", "format", "emblem", "minilm", "deployed", "blend"]
    print(frame[stages].describe(percentiles=[.5, .95]).loc[["mean", "50%", "95%", "max"]].round(2).to_string())
    print(f"{len(frame)} papers, body words median {frame.words.median():.0f}, max {frame.words.max()}")
    sizes, seconds = zip(*long_times)
    print(f"Sections repeated to {min(sizes)}-{max(sizes)} words: split + MiniLM 95th percentile "
          f"{np.percentile(seconds, 95):.2f} s, max {max(seconds):.2f} s")
    if args.output:
        frame.to_csv(args.output, index=False)


def time_committees(args):
    """The deployed path (read, split, format checks, emblem if the bank exists, model score) for every paper
    in real committee folders. Word and PDF are paired by the delegate ID in the file name; the ID is not
    reported. Scoring runs once per committee, as grade.py does, and its time is shared over the papers."""
    import platform
    import psutil
    from threadpoolctl import threadpool_limits
    threadpool_limits(limits=args.threads)

    from final_model import score
    from format_rules import paper_checks
    from grade import UnreadablePaper, read_paper, read_texts
    from pooled_data import find_files
    from text_pipeline import quality_flags, split_sections, words

    start = time.perf_counter()
    # Read directly: grade.load_inputs also needs artifacts/format/run.json, which is not on this machine
    # and is not needed to time the stages (format checks do not use the penalties).
    model = json.loads(Path(args.model).read_text(encoding="utf-8"))
    load_seconds = time.perf_counter() - start
    guard = None
    if args.padding_guard:
        import padding_guard
        guard = padding_guard.load_guard(args.padding_guard)
        if guard is None:
            raise SystemExit(f"Padding guard not found: {args.padding_guard}")
    ranker, encoder_times, encoder = None, [], {}
    if args.encoder:
        import encoder_rank
        clock = time.perf_counter()
        ranker = encoder_rank.choose(None if args.encoder == "default" else args.encoder, device="cpu")
        encoder["choose_seconds_with_hash_check"] = round(time.perf_counter() - clock, 3)
        if not ranker.uses_encoder:
            raise SystemExit(f"The encoder is not available: {ranker.reason}")
        clock = time.perf_counter()
        real = ranker._load("cpu")  # what Ranker.deviations does on its first call, timed on its own here
        encoder["load_seconds"] = round(time.perf_counter() - clock, 3)

        def timed(texts):  # the same per-paper scoring, with each paper's tokenize + forward pass timed
            values = []
            for text in texts:
                start = time.perf_counter()
                values.append(float(real([text])[0]))
                encoder_times.append(time.perf_counter() - start)
            return values
        ranker._scorer, ranker.loaded = timed, True
        import torch
        encoder.update(torch=torch.__version__, torch_threads=torch.get_num_threads(), device=ranker.device,
                       precision="float32", weights_sha256=ranker.spec["weights_sha256"])
    bank_path = Path("artifacts/format/emblem_bank.npz")
    emblem = bank_path.is_file()
    if emblem:
        from coat_of_arms import load_bank, review_new
        from grade import clip_model
        clip, bank = clip_model("artifacts/models"), load_bank(bank_path)

    committees = []
    for folder in sorted(p for p in Path(args.committees).iterdir() if p.is_dir()):
        pairs = [{k: Path(v) for k, v in files.items()} for _, files in sorted(find_files(folder).items())]
        if len(pairs) >= 2:
            committees.append(pairs)
    process, peak, rows, first, not_graded, one_file, problems_seen = psutil.Process(), 0, [], True, [], 0, []
    for c, pairs in enumerate(committees):
        records, members = [], []
        for files in ([pairs[0]] if first else []) + pairs:
            row, clock, stage = dict(committee=c), time.perf_counter(), "read"
            # As grade.assess does: an unreadable file is set aside, a paper with no readable file or an
            # unforeseen failure is reported as not graded, and the committee carries on.
            try:
                texts, problems = read_texts(files)
                text, word, _ = read_paper(files, texts, problems)
                row["read"], clock, stage = time.perf_counter() - clock, time.perf_counter(), "split"
                sections, method, diagnostics = split_sections(text)
                quality_flags(text)
                row["split"], clock, stage = time.perf_counter() - clock, time.perf_counter(), "format"
                check = paper_checks(word, files.get("pdf") if "pdf" in texts else None, sections)
                row["format"], clock = time.perf_counter() - clock, time.perf_counter()
            except Exception as error:  # UnreadablePaper, or the same last resort as grade.assess
                if first:  # a failed warm-up pass is dropped; the paper's own pass below is counted
                    first = False
                elif isinstance(error, UnreadablePaper):
                    not_graded.append("no readable file: " + "; ".join(error.problems.values()))
                else:
                    not_graded.append(f"{stage}: {type(error).__name__}")
                continue
            if problems and not first:
                one_file += 1
                problems_seen += problems.values()
            if emblem and files.get("pdf") and check.get("top_right_image_box"):
                review_new(files["pdf"], check["top_right_image_box"], bank, clip)
            row["emblem"] = time.perf_counter() - clock
            row["words"] = len(words(" ".join(sections.get(s, "") for s in ("introduction", "national",
                                                                          "international", "resolutions"))))
            peak = max(peak, process.memory_info().rss)
            if first:  # the very first paper is timed twice and its first pass dropped (warm-up)
                first = False
                continue
            records.append(dict(paper_id=str(len(records)), committee="batch", sections=sections,
                                section_method=method, body=diagnostics.get("model_text", "")))
            members.append(row)
        clock = time.perf_counter()
        score(model, records)
        share = (time.perf_counter() - clock) / len(records)
        if guard is not None:  # as grade.assess runs it: once per committee, after the score
            clock = time.perf_counter()
            padding_guard.check(records, guard)
            guard_share = (time.perf_counter() - clock) / len(records)
        if ranker is not None:  # as grade.assess runs it: after the ridge, every paper scored one at a time
            encoder_times.clear()
            if ranker.deviations(records) is None or len(encoder_times) != len(records):
                raise SystemExit(f"The encoder failed: {ranker.reason}")
            peak = max(peak, process.memory_info().rss)
        for i, row in enumerate(members):
            row["score"] = share
            if guard is not None:
                row["guard"] = guard_share
            if ranker is not None:
                row["encoder"] = encoder_times[i]
        rows += members
        print(f"Committee {c + 1}/{len(committees)}: {len(members)} papers", flush=True)
    frame = pd.DataFrame(rows)
    timed = ["read", "split", "format", "emblem", "score"] + (["guard"] if guard is not None else []) \
        + (["encoder"] if ranker is not None else [])
    frame["deployed"] = frame[timed].sum(axis=1)
    stages = timed + ["deployed"]
    table = frame[stages].describe(percentiles=[.5, .95]).loc[["mean", "50%", "95%", "max"]]
    if encoder:
        print(f"Encoder: chosen with the hash check in {encoder['choose_seconds_with_hash_check']} s, loaded in "
              f"{encoder['load_seconds']} s, {encoder['torch_threads']} torch threads")
    print(f"{args.threads} threads; peak memory {peak / 2 ** 30:.2f} GB; model load {load_seconds:.3f} s; "
          f"emblem check {'on' if emblem else 'skipped (no emblem bank)'}")
    print(table.round(3).to_string())
    print(f"{len(frame)} papers in {len(committees)} committees, body words median {frame.words.median():.0f}, "
          f"max {frame.words.max()}; {len(frame)} graded, {one_file} of them from one file "
          f"({sorted(set(problems_seen))}); {len(not_graded)} not graded: {not_graded}")
    if args.summary:
        summary = dict(
            model=args.model, papers=len(frame), committees=len(committees), threads=args.threads,
            graded_papers=len(frame), graded_from_one_file=one_file, unreadable_files=sorted(set(problems_seen)),
            not_graded=len(not_graded), not_graded_reasons=sorted(set(not_graded)),
            cpu=platform.processor(), cpu_count=os.cpu_count(), peak_memory_gb=round(peak / 2 ** 30, 3),
            model_load_seconds=round(load_seconds, 4), emblem_check=emblem,
            padding_guard=args.padding_guard if guard is not None else None,
            encoder=encoder or None,
            body_words=dict(median=float(frame.words.median()), max=int(frame.words.max())),
            seconds_per_paper={s: {k: round(float(v), 4) for k, v in
                                   zip(["mean", "median", "p95", "max"], table[s])} for s in stages},
            stages_timed="read (Word first, PDF fallback), section split and quality flags, format checks, "
                         "emblem check (only if the bank exists), ridge score once per committee shared per paper"
                         + (", padding guard once per committee shared per paper" if guard is not None else "")
                         + (", fine-tuned encoder per paper (tokenize + one CPU forward pass, the model loaded once "
                            "before the run and reported as load_seconds)" if ranker is not None else ""),
            limit_seconds=10)
        Path(args.summary).parent.mkdir(parents=True, exist_ok=True)
        Path(args.summary).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    if args.output:
        frame.drop(columns=["committee"]).to_csv(args.output, index=False)


if __name__ == "__main__":
    main()
