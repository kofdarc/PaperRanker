"""Grade one committee's position papers from their Word and/or PDF files, as set out in the proposal.

The overall rank comes from the fine-tuned text encoder (M4) when its tested weights are present, and from the
ridge on 15 surface features (M1) otherwise; encoder_rank.py decides, and every output says which model ranked
and, on a fallback, why. Criterion ranks always come from the ridge. The model ranks the papers within the
committee; committee leniency and topic cannot be separated in
the training data, so it predicts no absolute grade. The report shows no grade: with --scale-position
it also shows each rank placed on a conference grade distribution that the user sets, labelled as not a
predicted grade. Format is scored by the fixed rules. With the dais's grades, the
report also flags model-vs-consensus and grader-vs-grader disagreements and strict or lenient graders.
An emblem that looks like another country's is flagged for review. A paper that looks padded
(padding_guard.py, models/padding_guard.json) gets a review flag; the rank is never changed.
The top 40% of the ranked papers are marked as an award reading list for the chairs, not a pick.
Everything runs locally and no paper text is written.
"""

import argparse
import csv
import functools
import json
import math
import zlib
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import numpy as np
import pymupdf
from scipy.stats import norm, rankdata

import encoder_rank
import format_rules
import padding_guard
from baselines import TARGETS
from final_model import score
from format_rules import CHECKS, check_matrix, deducted_points, extract_pdf_pages, paper_checks
from papergrader import CRITERIA, fit_offsets
from review_app import MANUAL_CHECKS
from text_pipeline import SECTIONS, EncryptedPdfError, compare_texts, extract_docx, extract_pdf, normalize, open_pdf, \
    quality_flags, refuse_repaired, split_sections, words

CONTENT = ["crit1_intro", "crit2_national", "crit3_international", "crit4_resolutions"]
LABELS = dict(crit1_intro="Introduction", crit2_national="National actions",
              crit3_international="International actions", crit4_resolutions="Resolutions", total="Total")
CHECK_TEXT = {
    "body_on_first_page": "the four sections fit on page 1",
    "references_after_body": "references start after the body page",
    "times_new_roman": "Times New Roman",
    "size_12": "font size 12",
    "single_spacing": "single line spacing",
    "blank_line_between_paragraphs": "a blank line between paragraphs",
    "one_inch_margins": "1-inch margins",
    "justified": "justified text",
    "header_fields": "header with country, committee, topic and delegate ID",
    "image_top_right": "emblem in the top-right corner",
    "untitled_sections": "no section titles",
    "endnotes": "endnote citations in the text",
    "third_person": "written in the third person",
    "references_label": "a References label",
    "min_sources": "at least 8 sources",
}
# Flag thresholds are the top tenth of AUBMUNC 2026: grader offsets on the total (|offset| >= 9.1) and
# the spread between a paper's graders (>= 27.5 points). Model-vs-consensus uses twice the model's
# held-out within-committee error on the total.
DEFAULT_MODEL = "models/pooled_surface.json"
STRICT_OFFSET = 9.0
GRADER_SPREAD = 28.0
# Award reading list: the top share of the ranked papers, rounded up to a whole paper. 0.40 is the smallest
# share at which the ridge's development hit rate for the chairs' best paper had a lower interval bound of
# at least 0.80 (rule R8, docs/runs/2026-11-26-pooled-strategy/awards.md and awards.json). A list for the
# chairs to read, not a pick: neither the model nor one chair alone can name the winner. The share is kept
# when the encoder ranks; the report then quotes the encoder's own hit rate (models/encoder_m4.json).
AWARD_READING_SHARE = 0.40
AWARD_READING_HIT = "94% [84, 100] of development committee-years"
# The placed rank (place) is shown only on request (--scale-position), always with this label: it is the
# rank put on the usual grade scale, more spread out than the model's information justifies, not a mark.
SCALE_POSITION_NOTE = "the rank placed on the usual grade scale; not a predicted grade"
SCALE_POSITION_COLUMN = "scale_position_not_a_predicted_grade"


def collect(paths):
    """Pair files by name: paper.docx and paper.pdf are one paper. A folder contributes its paper files.

    Word papers must be .docx; a legacy .doc is refused with a request to resave it.
    """
    papers = {}
    expanded = []
    for path in map(Path, paths):
        expanded += sorted(p for p in path.iterdir() if p.suffix.lower() in (".docx", ".doc", ".pdf"))             if path.is_dir() else [path]
    for path in expanded:
        if path.suffix.lower() == ".doc":
            raise SystemExit(f"{path.name} is a legacy .doc file; resave it as .docx in Word and add it again.")
        kind = {".docx": "word", ".pdf": "pdf"}.get(path.suffix.lower())
        if kind is None or not path.is_file():
            raise SystemExit(f"Not a .docx or .pdf file: {path}")
        papers.setdefault(path.stem, {})[kind] = path
    return papers


KIND = dict(word="Word", pdf="PDF")
# What a damaged or mislabelled file raises while its text is read, in words a chair can act on.
READ_ERRORS = {
    "word": [((BadZipFile, zlib.error, EOFError), "is damaged and cannot be opened"),
             # A package whose main part is not word/document.xml, as some other programs export it.
             (KeyError, "is not laid out the way Word saves it (probably exported by another program)"),
             ((ParseError, ValueError), "has damaged or missing text")],
    "pdf": [(EncryptedPdfError, "is password-protected, so it cannot be opened"),
            # MuPDF's own errors (FzErrorBase), such as a broken page tree, are not RuntimeErrors.
            ((pymupdf.FileDataError, pymupdf.mupdf.FzErrorBase, RuntimeError, ValueError),
             "is damaged or is not a real PDF")],
}
# A file that opens but yields no words (found by scripts/reliability_check.py: a scanned PDF was ranked last
# as a 0-word paper, with no line saying it was a scan).
NO_TEXT = dict(word="The Word file contains no readable text",
               pdf="The PDF file contains no readable text (probably a scan without a text layer)")
KNOWN_READ_ERRORS = {kind: tuple(t for types, _ in pairs for t in (types if isinstance(types, tuple) else (types,)))
                     for kind, pairs in READ_ERRORS.items()}


class UnreadablePaper(Exception):
    """No file of the paper could be read; problems maps each file kind to its reason."""

    def __init__(self, problems):
        super().__init__("; ".join(problems.values()))
        self.problems = problems


def file_problem(kind, error):
    """Plain-language reason a file could not be read, ending with the error type for the record."""
    reason = next((text for types, text in READ_ERRORS[kind] if isinstance(error, types)),
                  "could not be read for an unexpected reason")
    return f"The {KIND[kind]} file {reason} ({type(error).__name__})"


def _open_pdf_once(path):
    """Open a PDF once with PyMuPDF and extract normalized text plus reusable page cache for pdf_checks."""
    previous_errors = pymupdf.TOOLS.mupdf_display_errors()
    pymupdf.TOOLS.mupdf_display_errors(False)
    document = None
    try:
        document = open_pdf(path)
        raw_pages, rawdict0, imginfo0 = extract_pdf_pages(document)
        refuse_repaired(document, path)
        text = normalize("\n\n".join(raw_pages))
        return text, (document, raw_pages, rawdict0, imginfo0)
    except Exception:
        if document is not None:
            document.close()
        raise
    finally:
        pymupdf.TOOLS.mupdf_display_errors(previous_errors)


def _read_texts_with_pdf(files):
    """Like read_texts, but keeps an open PyMuPDF handle and extracted pages to reuse in pdf_checks."""
    texts, problems, pdf_cache = {}, {}, None
    if files.get("word") is not None:
        try:
            text = extract_docx(files["word"])[0]
        except Exception as error:
            problems["word"] = file_problem("word", error)
        else:
            if words(text):
                texts["word"] = text
            else:
                problems["word"] = NO_TEXT["word"]
    if files.get("pdf") is not None:
        try:
            text, cache = _open_pdf_once(files["pdf"])
        except Exception as error:
            problems["pdf"] = file_problem("pdf", error)
        else:
            if words(text):
                texts["pdf"] = text
                pdf_cache = cache
            else:
                cache[0].close()
                problems["pdf"] = NO_TEXT["pdf"]
    if not texts:
        if pdf_cache is not None:
            pdf_cache[0].close()
        raise UnreadablePaper(problems or {"none": "No Word or PDF file was supplied"})
    return texts, problems, pdf_cache


def read_texts(files):
    """Text of each readable file. An unreadable file is set aside with its reason, as
    pooled_data.extract_one does in training; UnreadablePaper is raised when no file can be read."""
    texts, problems = {}, {}
    for kind, reader in (("word", extract_docx), ("pdf", extract_pdf)):
        if files.get(kind) is None:
            continue
        try:
            text = reader(files[kind])[0]
        except KNOWN_READ_ERRORS[kind] as error:
            problems[kind] = file_problem(kind, error)
            continue
        except Exception as error:  # last resort: an unforeseen reader failure is recorded by its type
            problems[kind] = file_problem(kind, error)
            continue
        if words(text):
            texts[kind] = text
        else:  # opens but holds no text, such as a scan without a text layer: not a paper with 0 words
            problems[kind] = NO_TEXT[kind]
    if not texts:
        raise UnreadablePaper(problems or {"none": "No Word or PDF file was supplied"})
    return texts, problems


def read_paper(files, texts=None, problems=None):
    """Text for the content model, with the same Word-first rule as the training pipeline.

    Returns the text, the Word path if it was readable, and flags. A file that cannot be read is
    skipped and flagged (word_unreadable, pdf_unreadable); read_texts gives the reasons. Before this,
    a damaged file raised here and stopped the whole committee: the Word-first rule only fell back
    to the PDF for short Word text, not for a file that failed to open.
    """
    if texts is None:
        texts, problems = read_texts(files)
    word_text, pdf_text = texts.get("word", ""), texts.get("pdf", "")
    flags = [f"{kind}_unreadable" for kind in problems]
    use_word = len(words(word_text)) >= 50 or len(words(pdf_text)) < 50
    if word_text and pdf_text:
        overlap, ratio = compare_texts(word_text, pdf_text)
        if overlap is not None and (overlap < .65 or ratio < .60):
            flags.append("word_pdf_mismatch")
    return (word_text if use_word else pdf_text), (files["word"] if "word" in texts else None), flags


def place(deviations, mean, sd):
    """Put each paper's position on the conference distribution: its mid-rank quantile of N(mean, sd)."""
    ranks = rankdata(np.asarray(deviations), method="average")
    return mean + sd * norm.ppf((ranks - .5) / len(ranks))


def likely_ranks(deviations, error):
    """Ranks the paper could hold if its true standing were one typical error better or worse."""
    deviations = np.asarray(deviations)
    best = [1 + int(np.sum(np.delete(deviations, i) > d + error)) for i, d in enumerate(deviations)]
    worst = [1 + int(np.sum(np.delete(deviations, i) > d - error)) for i, d in enumerate(deviations)]
    return best, worst


def award_reading_size(n):
    """Papers on the award reading list for n ranked papers: the top share rounded up to a whole paper,
    with the same rounding as pooled_awards.py."""
    return max(1, math.ceil(round(AWARD_READING_SHARE * n, 9))) if n else 0


def human_flags(grades, deviations, error):
    """Review flags from the dais's grades: (row, criterion values) pairs for papers in this batch."""
    pids, gids, fitted, components, count = fit_offsets(grades)
    flags = {pid: [] for pid in pids}
    graders = []
    for j, gid in enumerate(gids):
        offset = float(fitted[len(pids) + j].sum())
        graders.append(dict(grader=gid, offset=offset))
        if abs(offset) >= STRICT_OFFSET and count == 1:
            for row, _ in grades:
                if row["grader_id"] == gid:
                    flags[row["paper_id"]].append(f"graded by {gid}, who is "
                                                  f"{'lenient' if offset > 0 else 'strict'} by {abs(offset):.1f} points")
    totals = {}
    for row, values in grades:
        totals.setdefault(row["paper_id"], []).append(sum(values))
    for pid, values in totals.items():
        if len(values) > 1 and max(values) - min(values) >= GRADER_SPREAD:
            flags[pid].append(f"graders disagree by {max(values) - min(values):.0f} points")
    consensus = fitted[:len(pids)].sum(axis=1)
    if count == 1 and len(pids) > 1:
        model = np.asarray([deviations[pid] for pid in pids])
        # Compare positions on the papers the dais graded, both centred on those papers.
        gap = (model - model.mean()) - (consensus - consensus.mean())
        for pid, value in zip(pids, gap):
            if abs(value) >= 2 * error:
                flags[pid].append(f"model places it {abs(value):.0f} points {'above' if value > 0 else 'below'} "
                                  "the dais consensus")
    return flags, graders, dict(zip(pids, consensus)), count


def read_grades(path, names):
    rows = []
    with open(path, encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["paper"] not in names:
                raise SystemExit(f"Grades name a paper that was not supplied: {row['paper']}")
            rows.append((dict(paper_id=row["paper"], grader_id=row["grader_id"]),
                         [float(row[c]) for c in CRITERIA]))
    return rows


@functools.lru_cache(maxsize=None)
def clip_model(cache_dir):
    """Load CLIP once per process, so a running app does not reload it for every batch."""
    from coat_of_arms import load_clip
    return load_clip(cache_dir)


def emblem_reviews(papers, checks, bank_path, cache_dir):
    """Match each top-right emblem to the header's country with the saved bank (coat_of_arms.py)."""
    from coat_of_arms import load_bank, review_new
    bank, results = load_bank(bank_path), []
    for (name, files), check in zip(sorted(papers.items()), checks):
        if not files.get("pdf") or not check.get("top_right_image_box"):
            results.append(None)
            continue
        results.append(review_new(files["pdf"], check["top_right_image_box"], bank, clip_model(cache_dir)))
    return results


def load_inputs(model_path, format_run_path, evaluation_path):
    """The saved model, the format penalties and the model's held-out typical error on the total.

    The fitted penalties (artifacts/format/run.json) are not in the repository. Without them
    format_run is None: format points are left out and failed checks are still listed.
    """
    try:
        model = json.loads(Path(model_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:  # a plain message, not a traceback, for a missing or damaged file
        raise SystemExit(f"The model file {model_path} is missing or unreadable ({type(error).__name__}). Restore it "
                         "from the repository (models/pooled_surface.json) or point --model or PAPERGRADER_MODEL at "
                         "a valid model file.") from None
    if not isinstance(model, dict) or "label_mean" not in model:
        raise SystemExit("The saved model has no conference distribution; rerun: python final_model.py train")
    format_run = json.loads(Path(format_run_path).read_text(encoding="utf-8")) \
        if format_run_path and Path(format_run_path).is_file() else None
    # A model that carries its own held-out error (models/pooled_surface.json) uses it; the old model
    # reads it from the evaluation file.
    error = model.get("typical_error", {}).get("total")
    if error is None and Path(evaluation_path).is_file():
        with open(evaluation_path, encoding="utf-8", newline="") as stream:
            error = next((float(r["mean_rmse"]) for r in csv.DictReader(stream)
                          if r["model"] == "handcrafted" and r["target"] == "total"), None)
    return model, format_run, error


def assess(papers, model, format_run, mean, sd, error=None, grades=None, emblem_bank=None,
           cache_dir="artifacts/models", guard=padding_guard.DEFAULT_GUARD, ranker=None):
    """Rank one committee. guard: the padding guard (a path, a loaded dict, or None to skip it); it only
    adds a review flag and never changes a rank, deviation or grade. ranker: an encoder_rank.Ranker; when
    it uses the encoder, the overall rank, the total deviation and the typical error are the encoder's,
    and if the encoder fails the ridge ranks and the ranker records why. None ranks with the ridge."""
    if len(papers) < 2:
        raise SystemExit("Supply a whole committee: the model ranks papers within their committee.")
    records, checks, rows, readable, not_graded = [], [], [], {}, []
    for name, files in sorted(papers.items()):
        stage = "file reading"
        pdf_cache = None
        try:
            texts, problems, pdf_cache = _read_texts_with_pdf(files)
            text, word, flags = read_paper(files, texts, problems)
            stage = "section split"
            sections, method, diagnostics = split_sections(text)
            flags += quality_flags(text) + diagnostics["flags"]
            if any(not sections[s].strip() for s in SECTIONS[:4]):
                flags.append("missing_rubric_sections")
            stage = "format check"
            # Only readable files are checked: an unreadable PDF can still open as something else.
            pdf_path = files.get("pdf") if "pdf" in texts else None
            if pdf_cache is not None and paper_checks is format_rules.paper_checks:
                check = paper_checks(word, pdf_path, sections, pdf_cache=pdf_cache)
            else:
                check = paper_checks(word, pdf_path, sections)
        except UnreadablePaper as exc:  # not "error": that name is the model's typical error
            not_graded.append(ungraded_row(name, files, "No file could be read: " + "; ".join(
                exc.problems.values()) + ". Ask the delegate to resubmit the paper."))
            continue
        except Exception as exc:  # last resort: one paper must never stop the committee
            not_graded.append(ungraded_row(name, files, f"The {stage} failed for an unexpected reason "
                                           f"({type(exc).__name__}). Check the files by hand and report the "
                                           "paper to the tool's maintainer."))
            continue
        finally:
            if pdf_cache is not None:
                pdf_cache[0].close()
        # The split method and body text let the pooled model treat a failed split as in training.
        records.append(dict(paper_id=name, committee="batch", sections=sections, section_method=method,
                            body=diagnostics.get("model_text", "")))
        checks.append(check)
        readable[name] = {kind: files[kind] for kind in texts}
        review = list(dict.fromkeys(MANUAL_CHECKS[f] for f in flags if f in MANUAL_CHECKS))
        for kind, problem in problems.items():
            other = KIND["pdf" if kind == "word" else "word"]
            review.insert(0, f"{problem}; graded from the {other} file only. Ask the delegate to resubmit it.")
        rows.append(dict(paper=name, files="+".join(sorted(files)), words=len(words(text)), review=review))
    if len(records) < 2:
        raise SystemExit(f"Only {len(records)} of {len(papers)} papers could be graded, and the model ranks papers "
                         "within their committee. Not graded: " + " ".join(
                             f"{r['paper']}: {r['not_graded']}" for r in not_graded))
    scored = score(model, records)
    deviations = {t: [s[f"{t}_deviation"] for s in scored] for t in TARGETS}
    # The encoder replaces the ridge's total only; the criterion deviations stay the ridge's.
    encoder_total = ranker.deviations(records) if ranker is not None and ranker.uses_encoder else None
    if encoder_total is not None:
        deviations["total"] = encoder_total
        for s, rank in zip(scored, rankdata(-np.asarray(encoder_total), method="min").astype(int)):
            s["total_rank"] = int(rank)
        error = ranker.error(error)
    ranked_by = ranker.short if ranker is not None else encoder_rank.RIDGE_SHORT
    ranked_note = ranker.note() if ranker is not None else ""
    grade = place(deviations["total"], mean, sd)
    if format_run is None:  # no fitted penalties: no format points, failed checks still listed
        points = [None] * len(rows)
    else:
        penalties = np.asarray([format_run["penalties"][c] for c in CHECKS])
        points = [float(p) for p in deducted_points(check_matrix(checks), penalties)]
    if error:
        best, worst = likely_ranks(deviations["total"], error)
    for i, row in enumerate(rows):
        row.update(rank=scored[i]["total_rank"], grade=float(grade[i]), format_points=points[i],
                   total_deviation=deviations["total"][i], ranked_by=ranked_by, ranked_by_note=ranked_note)
        if error:
            row.update(likely_best=best[i], likely_worst=worst[i])
        for target in CONTENT:
            row[f"{target}_rank"] = int(rankdata(-np.asarray(deviations[target]), method="min")[i])
        row["failed_checks"] = [c for c in CHECKS if checks[i].get(c) is False]
        row["unknown_checks"] = [c for c in CHECKS if not isinstance(checks[i].get(c), bool)]
        row["flags"] = []
    # Award reading list, read off the finished ranks (min-method, so a tie at the edge keeps both papers on
    # the list). Papers that could not be graded have no rank and are never on it.
    reading = award_reading_size(len(rows))
    for row in rows:
        row["award_reading_list"] = bool(row["rank"] <= reading)
    # Padding guard: a review flag only, computed after the ranking and never fed back into it.
    loaded = guard if isinstance(guard, dict) or guard is None else padding_guard.load_guard(guard)
    padding_status, padding = padding_guard.check(records, loaded)
    for row, result in zip(rows, padding):
        row["padding_check"] = padding_status
        if result and result["flagged"]:
            row["flags"].append(result["message"])
    if emblem_bank and Path(emblem_bank).is_file():
        for row, result in zip(rows, emblem_reviews(readable, checks, emblem_bank, cache_dir)):
            row["emblem"] = result["emblem_status"] if result else "no emblem or PDF"
            if result and result["emblem_flag"]:
                row["flags"].append(result["emblem_flag"])
    graders = []
    # The dais's grades are compared on the scored papers only.
    for row in not_graded:
        if any(g[0]["paper_id"] == row["paper"] for g in grades or []):
            row["flags"].append("its dais grades were left out of the grader comparison")
    grades = [g for g in grades or [] if g[0]["paper_id"] in readable]
    if grades:
        flags, graders, consensus, components = human_flags(
            grades, {r["paper"]: r["total_deviation"] for r in rows}, error or float("inf"))
        for row in rows:
            row["flags"] += flags.get(row["paper"], [])
        if components > 1:
            graders.append(dict(note="The graders form separate groups, so offsets and consensus are not "
                                     "comparable across the whole committee."))
    # Papers that could not be graded follow the ranking without a rank; they are not ranked last.
    return sorted(rows, key=lambda r: (r["rank"], r["paper"])) + not_graded, graders


def ungraded_row(name, files, reason):
    """A report row for a paper that could not be graded: no rank, no grade, and the reason."""
    return dict(paper=name, files="+".join(sorted(files)), not_graded=reason, rank=None, grade=None, words=None,
                format_points=None, review=[], flags=[], failed_checks=[], unknown_checks=[], award_reading_list=False)


def award_reading_line(rows, hit=AWARD_READING_HIT):
    """One report line on the award reading list; rows are all rows, graded or not. hit: the development hit
    rate of the model that ranked (the ridge's by default)."""
    ranked = [r for r in rows if not r.get("not_graded")]
    listed = sum(bool(r.get("award_reading_list")) for r in ranked)
    line = (f"Award reading list: {listed} of {len(ranked)} ranked papers (the top {AWARD_READING_SHARE:.0%}, rounded up) "
            f"are marked for the chairs to read first for awards. It is a reading list, not a choice of winner: "
            f"it held the best paper in {hit}.")
    if len(ranked) < len(rows):
        line += " A paper that could not be graded is not on the list and has to be read by the chairs anyway."
    return line


def report(rows, graders, mean, sd, penalties, scale_position=False, ranker=None):
    """The text report. No grade is shown; scale_position adds each rank placed on the grade scale
    (mean, sd), labelled as not a predicted grade. ranker: the encoder_rank.Ranker passed to assess (read
    after assess, so a fallback during the run is reported); None means the ridge ranked."""
    ranker = ranker or encoder_rank.Ranker()
    ungraded = [r for r in rows if r.get("not_graded")]
    rows = [r for r in rows if not r.get("not_graded")]
    n = len(rows)
    lines = [f"{n} papers ranked within the committee {ranker.opening()} "
             "The model ranks papers; it predicts no grade."]
    if scale_position:
        lines[0] += (f" Scale positions place each rank on the usual grade scale (mean {mean:.1f}, spread {sd:.1f}); "
                     "a scale position is not a predicted grade.")
    if ungraded:
        lines[0] += f" {len(ungraded)} could not be graded and are listed at the end without a rank."
    lines.append(award_reading_line(rows + ungraded, ranker.award_hit(AWARD_READING_HIT)))
    for row in rows:
        likely = (f"  likely {row['likely_best']}-{row['likely_worst']}" if "likely_best" in row else "")
        placed = f"  scale position {row['grade']:.1f} ({SCALE_POSITION_NOTE})" if scale_position else ""
        lines.append(f"\n{row['rank']:>3} of {n}  {row['paper']}{likely}{placed}"
                     f"  ({row['files']}, {row['words']} words)" + ("  [award reading list]"
                                                                   if row.get("award_reading_list") else ""))
        lines.append("      Criterion ranks: " + ", ".join(f"{LABELS[t]} {row[f'{t}_rank']}" for t in CONTENT))
        if penalties is None:  # the fitted penalties are not available (see load_inputs)
            lines.append("      Format points unavailable" + (", fails: " + "; ".join(
                CHECK_TEXT[c] for c in row["failed_checks"]) if row["failed_checks"] else ""))
        else:
            lines.append(f"      Format {row['format_points']:.1f} / 5" + (", fails: " + "; ".join(
                f"{CHECK_TEXT[c]} (-{penalties[c]:.2f})" for c in row["failed_checks"]) if row["failed_checks"] else ""))
        if row["unknown_checks"]:
            lines.append("      Not checked: " + "; ".join(CHECK_TEXT[c] for c in row["unknown_checks"]))
        if row.get("emblem") and row["emblem"] != "review":
            lines.append(f"      Emblem: {row['emblem']}")
        for text in row["review"]:
            lines.append(f"      Check by hand: {text}")
        for text in row["flags"]:
            lines.append(f"      Flag: {text}")
    if ungraded:
        lines.append("\nNot graded (no rank):")
    for row in ungraded:
        lines.append(f"  --  {row['paper']}  ({row['files']})\n      {row['not_graded']}")
        for text in row["flags"]:
            lines.append(f"      Flag: {text}")
    if rows and rows[0].get("padding_check"):
        lines.append("\n" + rows[0]["padding_check"])
    if graders:
        lines.append("\nGrader offsets on the total (positive is lenient):")
        for grader in graders:
            lines.append(f"  {grader['note']}" if "note" in grader else f"  {grader['grader']}: {grader['offset']:+.1f}")
    lines.append("\nThe likely range is the ranking model's typical within-committee error on the total. Format "
                 "starts at 5 and loses the grader-fitted penalty for each failed rule. The dais remains the final grader.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", help="One committee's Word and/or PDF files, or a folder of them; same name = same paper")
    parser.add_argument("--scale-position", action="store_true",
                        help="Also show each rank placed on the usual grade scale (--mean, --sd), labelled as not "
                             "a predicted grade. Off by default.")
    parser.add_argument("--mean", type=float,
                        help="Grade scale mean for --scale-position (default: the 2026 corrected mean)")
    parser.add_argument("--sd", type=float,
                        help="Grade scale spread for --scale-position (default: the 2026 corrected spread)")
    parser.add_argument("--grades", help="Optional dais grades: paper (file name without extension), grader_id, "
                                         + ", ".join(CRITERIA))
    parser.add_argument("--model", default=DEFAULT_MODEL,
                        help="Saved model (default: the ridge trained on 2025 and 2026, pooled_model.py)")
    parser.add_argument("--format-run", default="artifacts/format/run.json")
    parser.add_argument("--evaluation", default="artifacts/baselines/minilm/summary.csv",
                        help="Held-out results giving the model's typical error")
    parser.add_argument("--emblem-bank", default="artifacts/format/emblem_bank.npz",
                        help="Reference emblems from coat_of_arms.py; the emblem check is skipped when missing")
    parser.add_argument("--cache-dir", default="artifacts/models")
    parser.add_argument("--output", help="Optional CSV of ranks, checks and flags (no paper text)")
    parser.add_argument("--padding-guard", default=padding_guard.DEFAULT_GUARD,
                        help="Padding guard file (review flag only; skipped when missing)")
    parser.add_argument("--encoder", help="Folder of the fine-tuned encoder's weights (default: $PAPERGRADER_ENCODER, "
                                          f"then {encoder_rank.DEFAULT_FOLDER}); used only if its SHA-256 is the "
                                          "tested model's")
    parser.add_argument("--ridge", action="store_true",
                        help="Rank with the ridge (M1) even if the encoder is available")
    parser.add_argument("--device", type=str.lower, choices=encoder_rank.VALID_DEVICES,
                        help="Compute device for the fine-tuned encoder: auto, cpu, cuda, or mps "
                             f"(default: ${encoder_rank.ENV_DEVICE} or auto)")
    args = parser.parse_args()
    try:
        ranker = encoder_rank.choose(args.encoder, args.ridge, device=args.device)
    except ValueError as error:  # an unknown device name in the environment
        parser.error(str(error))
    model, format_run, error = load_inputs(args.model, args.format_run, args.evaluation)
    mean = model["label_mean"]["total"] if args.mean is None else args.mean
    sd = model["label_sd"]["total"] if args.sd is None else args.sd
    papers = collect(args.files)
    grades = read_grades(args.grades, papers) if args.grades else None
    rows, graders = assess(papers, model, format_run, mean, sd, error, grades, args.emblem_bank, args.cache_dir,
                           guard=args.padding_guard, ranker=ranker)
    print(report(rows, graders, mean, sd, format_run["penalties"] if format_run else None, args.scale_position,
                 ranker))
    if args.output:
        write_rows(args.output, rows, args.scale_position)


def write_rows(path, rows, scale_position=False):
    """The report as CSV. A paper that could not be graded has an empty rank, its reason in not_graded,
    and award_reading_list False. No grade column; scale_position adds the placed rank under the column
    SCALE_POSITION_COLUMN (empty for a paper that could not be graded). ranked_by names the model that
    ranked; ranked_by_note says why the ridge ranked when the encoder was not used."""
    fields = ["rank", "paper", "not_graded", *([SCALE_POSITION_COLUMN] if scale_position else []),
              "award_reading_list", "likely_best", "likely_worst", *[f"{t}_rank" for t in CONTENT],
              "format_points", "failed_checks", "unknown_checks", "emblem", "review", "flags", "files", "words",
              "ranked_by", "ranked_by_note"]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            values = {k: ";".join(v) if isinstance(v, list) else v for k, v in row.items()}
            if scale_position:
                values[SCALE_POSITION_COLUMN] = row.get("grade")
            writer.writerow(values)


if __name__ == "__main__":
    main()
