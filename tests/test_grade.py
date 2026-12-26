import csv
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pymupdf

import grade
from final_model import train
from format_rules import CHECKS
from grade import assess, collect, human_flags, likely_ranks, place, report, write_rows
from tests.test_final_model import fixture
from tests.test_text_pipeline import broken_page_tree
from tests.test_format_rules import BODY, compliant_body, docx, paragraph


def grade_row(pid, gid, total):
    return dict(paper_id=pid, grader_id=gid), [0, 0, 0, total, 0]


class GradeTests(unittest.TestCase):
    def test_files_with_the_same_name_are_one_paper(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder) / name for name in ["a.docx", "a.pdf", "b.pdf"]]
            for path in paths:
                path.write_bytes(b"")
            self.assertEqual({k: sorted(v) for k, v in collect(paths).items()}, {"a": ["pdf", "word"], "b": ["pdf"]})
            self.assertEqual(sorted(collect([folder])), ["a", "b"])
            (Path(folder) / "c.txt").write_bytes(b"")
            with self.assertRaises(SystemExit):
                collect([Path(folder) / "c.txt"])
            (Path(folder) / "d.doc").write_bytes(b"")
            with self.assertRaisesRegex(SystemExit, "resave it as .docx"):
                collect([folder])

    def test_positions_are_placed_on_the_user_distribution(self):
        grades = place([3.0, -1.0, 0.5, -2.5], 70, 10)
        self.assertEqual(list(np.argsort(-grades)), [0, 2, 1, 3])
        self.assertAlmostEqual(grades.mean(), 70)
        # Only the order matters, not the size of the predicted gaps.
        np.testing.assert_allclose(place([30.0, -1.0, 0.5, -2.5], 70, 10), grades)

    def test_likely_ranks_widen_with_the_error(self):
        best, worst = likely_ranks([10, 4, 3, -8], 2)
        self.assertEqual((best, worst), ([1, 2, 2, 4], [1, 3, 3, 4]))

    def test_flags_strict_graders_disagreement_and_model_gaps(self):
        grades = []
        for i, quality in enumerate([60, 70, 80, 90]):
            grades += [grade_row(f"P{i}", "A", quality + 10), grade_row(f"P{i}", "B", quality - 10)]
        grades.append(grade_row("P0", "C", 30))  # C disagrees sharply on P0 only
        deviations = dict(P0=-12.0, P1=-4.0, P2=4.0, P3=40.0)
        flags, graders, consensus, components = human_flags(grades, deviations, error=5)
        self.assertEqual(components, 1)
        offsets = {g["grader"]: g["offset"] for g in graders}
        self.assertGreater(offsets["A"], 9)
        self.assertTrue(any("lenient" in f for f in flags["P1"]))
        self.assertTrue(any("disagree" in f for f in flags["P0"]))
        self.assertTrue(any("above the dais consensus" in f for f in flags["P3"]))

    def test_a_committee_is_ranked_and_a_lone_paper_rejected(self):
        model = train(fixture(), [0.1], 1)
        run = dict(penalties=dict(zip(CHECKS, np.full(len(CHECKS), .25))))
        with tempfile.TemporaryDirectory() as folder:
            short, long = Path(folder) / "short", Path(folder) / "long"
            short.mkdir(), long.mkdir()
            papers = {"short": dict(word=docx(short, compliant_body())),
                      "long": dict(word=docx(long, paragraph(BODY * 4) * 4 + compliant_body()))}
            rows, _ = assess(papers, model, run, 70, 10, error=1)
            with self.assertRaises(SystemExit):
                assess({"short": papers["short"]}, model, run, 70, 10)
        self.assertEqual([r["paper"] for r in rows], ["long", "short"])
        self.assertGreater(rows[0]["grade"], 70)
        self.assertGreater(70, rows[1]["grade"])
        # Page placement and the emblem need the PDF.
        self.assertIn("image_top_right", rows[0]["unknown_checks"])


def pdf_paper(folder, text):
    document = pymupdf.open()
    document.new_page().insert_textbox(pymupdf.Rect(72, 72, 540, 770), text, fontsize=10)
    path = Path(folder) / "paper.pdf"
    document.save(path)
    return path


def damaged(folder, name):
    path = Path(folder) / name
    path.write_bytes(b"PK\x03\x04 this is not a complete file" if name.endswith(".docx") else b"<!DOCTYPE html>")
    return path


class UnreadablePaperTests(unittest.TestCase):
    """A damaged file must not stop the committee: grade from the other file, or report it ungraded."""

    def setUp(self):
        self.model = train(fixture(), [0.1], 1)
        self.run = dict(penalties=dict(zip(CHECKS, np.full(len(CHECKS), .25))))
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        self.good = {}
        for name, body in [("long", paragraph(BODY * 4) * 4 + compliant_body()), ("short", compliant_body()),
                           ("mid", paragraph(BODY * 2) * 2 + compliant_body())]:
            (root / name).mkdir()
            self.good[name] = dict(word=docx(root / name, body))
        (root / "bad").mkdir()
        self.root = root

    def tearDown(self):
        self.folder.cleanup()

    def test_damaged_word_file_is_graded_from_the_pdf_with_a_flag(self):
        papers = dict(self.good, bad=dict(word=damaged(self.root / "bad", "paper.docx"),
                                          pdf=pdf_paper(self.root / "bad", " ".join([BODY] * 6))))
        rows, _ = assess(papers, self.model, self.run, 70, 10, error=1)
        self.assertEqual(sorted(r["rank"] for r in rows), [1, 2, 3, 4])
        bad = next(r for r in rows if r["paper"] == "bad")
        self.assertGreater(bad["words"], 50)
        self.assertIn("The Word file is damaged", bad["review"][0])
        self.assertIn("(BadZipFile)", bad["review"][0])
        self.assertIn("graded from the PDF file only", bad["review"][0])
        self.assertNotIn("not_graded", bad)

    def test_paper_with_no_readable_file_is_reported_without_a_rank(self):
        papers = dict(self.good, bad=dict(word=damaged(self.root / "bad", "paper.docx"),
                                          pdf=damaged(self.root / "bad", "paper.pdf")))
        rows, _ = assess(papers, self.model, self.run, 70, 10, error=1)
        alone, _ = assess(self.good, self.model, self.run, 70, 10, error=1)
        # The scored papers are ranked, centred and placed exactly as if the bad paper were absent.
        self.assertEqual([(r["paper"], r["rank"], r["grade"]) for r in rows[:3]],
                         [(r["paper"], r["rank"], r["grade"]) for r in alone])
        bad = rows[-1]
        self.assertEqual((bad["paper"], bad["rank"], bad["grade"]), ("bad", None, None))
        for part in ["No file could be read", "The Word file is damaged", "(BadZipFile)",
                     "The PDF file is damaged or is not a real PDF", "resubmit"]:
            self.assertIn(part, bad["not_graded"])
        text = report(rows, [], 70, 10, self.run["penalties"])
        self.assertIn("3 papers ranked", text)
        self.assertIn("1 could not be graded", text)
        self.assertIn("Not graded (no rank):", text)
        output = self.root / "ranking.csv"
        write_rows(output, rows)
        with open(output, encoding="utf-8", newline="") as stream:
            csv_rows = list(csv.DictReader(stream))
        self.assertEqual((csv_rows[-1]["paper"], csv_rows[-1]["rank"]), ("bad", ""))
        self.assertIn("resubmit", csv_rows[-1]["not_graded"])
        self.assertEqual(csv_rows[0]["not_graded"], "")

    def test_pdf_without_a_text_layer_is_not_ranked_as_an_empty_paper(self):
        # Found by scripts/reliability_check.py: a scan was ranked last as a 0-word paper, with no line saying why.
        scan = self.root / "bad" / "paper.pdf"
        document = pymupdf.open()
        document.new_page().draw_rect(pymupdf.Rect(72, 72, 300, 300), color=(0, 0, 0), fill=(0.5, 0.5, 0.5))
        document.save(scan)
        rows, _ = assess(dict(self.good, bad=dict(pdf=scan)), self.model, self.run, 70, 10, error=1)
        self.assertEqual(sorted(r["rank"] for r in rows[:3]), [1, 2, 3])
        self.assertEqual((rows[-1]["paper"], rows[-1]["rank"]), ("bad", None))
        self.assertIn("no readable text (probably a scan without a text layer)", rows[-1]["not_graded"])
        # With a readable Word file the paper is graded from it, and the review line names the PDF.
        word = docx(self.root / "bad", compliant_body())
        rows, _ = assess(dict(self.good, bad=dict(word=word, pdf=scan)), self.model, self.run, 70, 10, error=1)
        bad = next(r for r in rows if r["paper"] == "bad")
        self.assertIsNotNone(bad["rank"])
        self.assertIn("The PDF file contains no readable text", bad["review"][0])
        self.assertIn("graded from the Word file only", bad["review"][0])

    def test_cut_off_pdf_is_not_graded_on_the_pages_that_survive(self):
        document = pymupdf.open()
        for _ in range(4):
            document.new_page().insert_textbox(pymupdf.Rect(72, 72, 540, 770), " ".join([BODY] * 6), fontsize=10)
        whole = document.tobytes()
        document.close()
        pdf, word = self.root / "bad" / "paper.pdf", docx(self.root / "bad", compliant_body())
        reason = "The PDF file is damaged or is not a real PDF"
        for content in (whole[:len(whole) // 2], broken_page_tree(whole)):
            pdf.write_bytes(content)
            with self.assertRaises(grade.UnreadablePaper) as raised:
                grade.read_texts(dict(pdf=pdf))
            self.assertIn(reason, raised.exception.problems["pdf"])
            rows, _ = assess(dict(self.good, bad=dict(pdf=pdf)), self.model, self.run, 70, 10, error=1)
            self.assertEqual((rows[-1]["paper"], rows[-1]["rank"]), ("bad", None))
            self.assertIn(reason, rows[-1]["not_graded"])
            # With a readable Word file the paper is graded from it, and the PDF's problem is reported.
            rows, _ = assess(dict(self.good, bad=dict(word=word, pdf=pdf)), self.model, self.run, 70, 10, error=1)
            bad = next(r for r in rows if r["paper"] == "bad")
            self.assertIsNotNone(bad["rank"])
            self.assertIn(reason, bad["review"][0])

    def test_encrypted_pdf_and_single_open_pdf_cache_parity(self):
        enc = self.root / "bad" / "encrypted.pdf"
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 72), "Confidential text that requires a password.")
        doc.save(enc, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
        doc.close()
        rows, _ = assess(dict(self.good, bad=dict(pdf=enc)), self.model, self.run, 70, 10, error=1)
        self.assertEqual((rows[-1]["paper"], rows[-1]["rank"]), ("bad", None))
        self.assertIn("The PDF file is password-protected", rows[-1]["not_graded"])

        paired = {}
        for name, files in self.good.items():
            pdf = pdf_paper(self.root / name, " ".join([BODY] * 4) + "\n\nReferences:\nAuthor. Title. 2024.")
            paired[name] = dict(word=files["word"], pdf=pdf)
        real_open = pymupdf.open
        open_calls = []

        def counting_open(*args, **kwargs):
            open_calls.append(args[0] if args else None)
            return real_open(*args, **kwargs)

        with mock.patch.object(pymupdf, "open", side_effect=counting_open):
            cached_rows, _ = assess(paired, self.model, self.run, 70, 10, error=1)
        self.assertEqual(len(open_calls), len(paired))
        real_pc = grade.paper_checks
        with mock.patch.object(grade, "paper_checks", side_effect=lambda w, p, s: real_pc(w, p, s)):
            standalone_rows, _ = assess(paired, self.model, self.run, 70, 10, error=1)
        self.assertEqual(cached_rows, standalone_rows)

    def test_too_few_readable_papers_and_unforeseen_check_failures(self):
        bad = dict(word=damaged(self.root / "bad", "paper.docx"))
        with self.assertRaisesRegex(SystemExit, "Only 1 of 2 papers could be graded"):
            assess(dict(short=self.good["short"], bad=bad), self.model, self.run, 70, 10)
        real = grade.paper_checks

        def failing(word, pdf, sections):
            if word == self.good["mid"]["word"]:
                raise TypeError("an unforeseen layout")
            return real(word, pdf, sections)

        with mock.patch.object(grade, "paper_checks", side_effect=failing):
            rows, _ = assess(self.good, self.model, self.run, 70, 10)
        self.assertEqual([(r["paper"], r["rank"]) for r in rows[:2]], [("long", 1), ("short", 2)])
        self.assertIn("format check failed for an unexpected reason (TypeError)", rows[-1]["not_graded"])

    def test_award_reading_list_marks_the_top_ranks_and_never_an_ungraded_paper(self):
        papers = dict(self.good, bad=dict(word=damaged(self.root / "bad", "paper.docx")))
        rows, _ = assess(papers, self.model, self.run, 70, 10, error=1)
        # Three ranked papers: ceil(0.4 x 3) = 2 on the list, by rank; the ungraded paper is not.
        self.assertEqual([(r["rank"], r["award_reading_list"]) for r in rows[:3]], [(1, True), (2, True), (3, False)])
        self.assertEqual((rows[-1]["paper"], rows[-1]["award_reading_list"]), ("bad", False))
        text = report(rows, [], 70, 10, self.run["penalties"])
        self.assertIn("Award reading list: 2 of 3 ranked papers", text)
        self.assertIn("not a choice of winner", text)
        self.assertIn("94% [84, 100]", text)
        self.assertIn("has to be read by the chairs anyway", text)
        self.assertEqual(text.count("[award reading list]"), 2)
        output = self.root / "ranking.csv"
        write_rows(output, rows)
        with open(output, encoding="utf-8", newline="") as stream:
            self.assertEqual([r["award_reading_list"] for r in csv.DictReader(stream)], ["True", "True", "False", "False"])
        # The list is read off the ranks and changes nothing else.
        with mock.patch.object(grade, "AWARD_READING_SHARE", 1.0):
            everyone, _ = assess(papers, self.model, self.run, 70, 10, error=1)
        keep = ["paper", "rank", "grade", "total_deviation", "likely_best", "likely_worst", "flags", "review"]
        self.assertEqual([{k: r.get(k) for k in keep} for r in rows], [{k: r.get(k) for k in keep} for r in everyone])
        self.assertEqual([r["award_reading_list"] for r in everyone], [True, True, True, False])


    def test_placed_grade_is_hidden_unless_scale_position_is_asked_for(self):
        papers = dict(self.good, bad=dict(word=damaged(self.root / "bad", "paper.docx")))
        rows, _ = assess(papers, self.model, self.run, 70, 10, error=1)
        placed = [f"{r['grade']:.1f}" for r in rows[:3]]
        # Default: no grade anywhere in the report or the CSV.
        text = report(rows, [], 70, 10, self.run["penalties"])
        self.assertNotIn("grades place", text)
        self.assertNotIn("scale position", text.lower())
        self.assertIn("it predicts no grade", text)
        for value in placed:
            self.assertNotIn(value, text)
        first = rows[0]
        self.assertIn(f"\n  1 of 3  {first['paper']}  likely {first['likely_best']}-{first['likely_worst']}  "
                      f"({first['files']}, {first['words']} words)", text)
        output = self.root / "default.csv"
        write_rows(output, rows)
        with open(output, encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            csv_rows = list(reader)
        self.assertFalse({"grade", grade.SCALE_POSITION_COLUMN} & set(reader.fieldnames))
        self.assertEqual([r["rank"] for r in csv_rows], ["1", "2", "3", ""])
        # Opt-in: the placed rank, labelled as not a predicted grade, in the line, the opening and the CSV.
        text = report(rows, [], 70, 10, self.run["penalties"], scale_position=True)
        self.assertIn("usual grade scale (mean 70.0, spread 10.0); a scale position is not a predicted grade", text)
        for row, value in zip(rows[:3], placed):
            self.assertIn(f"{row['paper']}  likely {row['likely_best']}-{row['likely_worst']}  scale position {value} "
                          "(the rank placed on the usual grade scale; not a predicted grade)", text)
        output = self.root / "scale.csv"
        write_rows(output, rows, scale_position=True)
        with open(output, encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            csv_rows = list(reader)
        self.assertNotIn("grade", reader.fieldnames)
        self.assertEqual(grade.SCALE_POSITION_COLUMN, "scale_position_not_a_predicted_grade")
        self.assertEqual([f"{float(r[grade.SCALE_POSITION_COLUMN]):.1f}" for r in csv_rows[:3]], placed)
        self.assertEqual(csv_rows[-1][grade.SCALE_POSITION_COLUMN], "")
        # Ranks, likely ranges, flags and the reading list do not depend on the option.
        self.assertEqual(report(rows, [], 70, 10, None).count("[award reading list]"),
                         report(rows, [], 70, 10, None, scale_position=True).count("[award reading list]"))


class LoadInputsTests(unittest.TestCase):
    def test_a_missing_or_damaged_model_file_stops_with_a_plain_message(self):
        # Found by scripts/reliability_check.py: both gave a Python traceback, and the damaged one did not name the file.
        with tempfile.TemporaryDirectory() as folder:
            missing, damaged = Path(folder) / "missing.json", Path(folder) / "damaged.json"
            damaged.write_text('{"label_mean": {', encoding="utf-8")
            for path in (missing, damaged):
                with self.assertRaisesRegex(SystemExit, f"The model file {re.escape(str(path))} is missing or unreadable"):
                    grade.load_inputs(str(path), "no-such-file.json", "no-such-file.csv")


class AwardReadingSizeTests(unittest.TestCase):
    def test_the_top_forty_percent_is_rounded_up_to_a_whole_paper(self):
        self.assertEqual(grade.AWARD_READING_SHARE, 0.40)
        expected = {0: 0, 1: 1, 2: 1, 3: 2, 5: 2, 9: 4, 10: 4, 11: 5, 15: 6, 31: 13, 35: 14, 45: 18}
        self.assertEqual({n: grade.award_reading_size(n) for n in expected}, expected)


if __name__ == "__main__":
    unittest.main()
