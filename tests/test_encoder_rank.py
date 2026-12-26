"""The ranking model switch (encoder_rank.py) and its use in grade.py, grade_app.py and api.py.

No GPU, no PyTorch and no real weights: the encoder is replaced by a stub scorer, and the weights by a few
bytes whose SHA-256 is written into a temporary calibration file.
"""

import ast
import csv
import hashlib
import json
import logging
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import encoder_rank
import grade
from final_model import train
from format_rules import CHECKS
from grade import assess, report, write_rows
from tests.test_final_model import fixture
from tests.test_format_rules import BODY, compliant_body, docx, paragraph

ROOT = Path(__file__).resolve().parents[1]
BODIES = {"long": paragraph(BODY * 4) * 4 + compliant_body(), "mid": paragraph(BODY * 2) * 2 + compliant_body(),
          "short": compliant_body()}
SLOPE, ERROR = 7.0, 7.5


def spec_for(weights, hit=(0.71, 0.55, 0.90)):
    """A calibration file like models/encoder_m4.json, for the given weight bytes."""
    mean, low, high = hit
    return dict(kind="finetuned_encoder_m4", weights_sha256=hashlib.sha256(weights).hexdigest(), max_tokens=1024,
                encoder_revision="test", calibration=dict(slope_points_per_z=SLOPE),
                typical_error=dict(total=ERROR, committee_years=20),
                award_reading_list=dict(share=0.4, hit_rate=dict(mean=mean, low=low, high=high)))


def shortest_first(texts):
    """A stub encoder that prefers shorter papers: the opposite of the length-leaning ridge on these fixtures."""
    return [-float(len(text)) for text in texts]


class Fixture(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        self.weights = root / "weights"
        self.weights.mkdir()
        (self.weights / "model.safetensors").write_bytes(b"not really weights")
        (self.weights / "config.json").write_text("{}", encoding="utf-8")
        self.spec = root / "encoder_m4.json"
        self.spec.write_text(json.dumps(spec_for(b"not really weights")), encoding="utf-8")
        self.papers = {}
        for name, body in BODIES.items():
            (root / name).mkdir()
            self.papers[name] = dict(word=docx(root / name, body))
        self.root = root
        self.model = train(fixture(), [0.1], 1)
        self.run = dict(penalties=dict(zip(CHECKS, np.full(len(CHECKS), .25))))

    def tearDown(self):
        self.folder.cleanup()

    def encoder(self, scorer=shortest_first):
        ranker = encoder_rank.choose(self.weights, spec_path=self.spec, scorer=scorer)
        self.assertTrue(ranker.uses_encoder, ranker.reason)
        return ranker


class ChoiceTests(Fixture):
    def test_missing_folder_falls_back_and_says_why(self):
        ranker = encoder_rank.choose(self.root / "nowhere", spec_path=self.spec, scorer=shortest_first)
        self.assertFalse(ranker.uses_encoder)
        self.assertIn("no encoder weights folder", ranker.reason)
        self.assertEqual(ranker.short, "M1 ridge")

    def test_a_weight_file_with_another_hash_is_not_used(self):
        (self.weights / "model.safetensors").write_bytes(b"a retrained model")
        ranker = encoder_rank.choose(self.weights, spec_path=self.spec, scorer=shortest_first)
        self.assertFalse(ranker.uses_encoder)
        self.assertIn("not the model that was tested", ranker.reason)
        self.assertIn(hashlib.sha256(b"a retrained model").hexdigest()[:12], ranker.reason)

    def test_the_ridge_can_be_forced_by_option_or_environment(self):
        self.assertIn("asked for", encoder_rank.choose(self.weights, True, self.spec, shortest_first).reason)
        with mock.patch.dict(os.environ, {encoder_rank.ENV_RIDGE: "1"}):
            self.assertFalse(encoder_rank.choose(self.weights, spec_path=self.spec, scorer=shortest_first).uses_encoder)

    def test_the_weights_folder_can_come_from_the_environment(self):
        with mock.patch.dict(os.environ, {encoder_rank.ENV_FOLDER: str(self.weights)}):
            self.assertTrue(encoder_rank.choose(spec_path=self.spec, scorer=shortest_first).uses_encoder)

    def test_missing_libraries_fall_back_without_importing_them(self):
        with mock.patch.object(encoder_rank, "missing_libraries", return_value=["sentencepiece"]):
            ranker = encoder_rank.choose(self.weights, spec_path=self.spec)
        self.assertEqual(ranker.reason, "sentencepiece is not installed")

    def test_a_missing_calibration_file_falls_back(self):
        ranker = encoder_rank.choose(self.weights, spec_path=self.root / "none.json", scorer=shortest_first)
        self.assertIn("calibration file", ranker.reason)

    def test_resolve_device_and_single_pass_tokenization_and_device_metadata(self):
        import importlib.util
        if importlib.util.find_spec("torch") is None:
            self.skipTest("torch is not installed")
        import torch
        import pooled_finetune
        with mock.patch.dict(os.environ, {encoder_rank.ENV_DEVICE: "cpu"}):
            self.assertEqual(str(encoder_rank.resolve_device()), "cpu")
        with mock.patch.object(torch.cuda, "is_available", return_value=False):
            with mock.patch.dict(os.environ, {encoder_rank.ENV_DEVICE: "cuda"}):
                with self.assertRaises(RuntimeError):
                    encoder_rank.resolve_device()
            with mock.patch.dict(os.environ, {encoder_rank.ENV_DEVICE: "invalid"}):
                with self.assertRaises(ValueError):
                    encoder_rank.resolve_device()
        with mock.patch.object(torch.cuda, "is_available", return_value=True):
            self.assertEqual(str(encoder_rank.resolve_device("auto")), "cuda")

        # Verify single-pass tokenization and device metadata recording inside Ranker._load()
        calls = []

        class StubTokenizer:
            pad_token_id = 0

            def __call__(self, text, **kwargs):
                calls.append(kwargs)
                return {"input_ids": [1, 2, 3]}

        class StubModel:
            def to(self, device):
                self.moved_to = str(device)
                return self

            def eval(self):
                return self

        stub_model = StubModel()
        ranker = encoder_rank.Ranker(spec=json.loads(self.spec.read_text(encoding="utf-8")),
                                     folder=self.weights, tokenizer_folder=self.weights, device="cpu")
        self.assertIsNone(ranker.describe()["device"])
        with mock.patch.object(pooled_finetune, "load_tokenizer", return_value=StubTokenizer()), \
                mock.patch.object(pooled_finetune, "load_model", return_value=stub_model), \
                mock.patch.object(pooled_finetune, "score", side_effect=lambda m, ids, dev, pad: np.arange(len(ids), dtype=float)):
            scorer = ranker._load()
            ranker.loaded = True
            out = scorer(["paper one", "paper two", "paper three"])
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(c == {"truncation": True, "max_length": 1024} for c in calls))
        self.assertEqual(stub_model.moved_to, "cpu")
        self.assertEqual(ranker.describe()["device"], "cpu")
        self.assertEqual(out.tolist(), [0.0, 1.0, 2.0])
        ranker.fall_back("test")
        self.assertIsNone(ranker.describe()["device"])


class DeviceTests(Fixture):
    def test_an_unknown_device_is_refused_before_anything_is_served(self):
        import api
        with self.assertRaisesRegex(ValueError, "unsupported device 'gpu'; expected one of auto, cpu, cuda, mps"):
            encoder_rank.choose(self.weights, spec_path=self.spec, scorer=shortest_first, device="gpu")
        with mock.patch.dict(os.environ, {encoder_rank.ENV_DEVICE: "gpu"}):
            for force_ridge in (False, True):
                with self.assertRaises(ValueError):
                    api.create_app(format_run_path="no-such-file.json", force_ridge=force_ridge)
        for device in encoder_rank.VALID_DEVICES + (" CPU ", "", None):
            self.assertTrue(encoder_rank.choose(self.weights, spec_path=self.spec, scorer=shortest_first,
                                                device=device).uses_encoder)

    def run_with(self, load, device="auto", committees=1):
        """assess() with Ranker._load replaced; load(device name) returns a scorer or raises, on a fake GPU."""
        ranker = encoder_rank.Ranker(spec=json.loads(self.spec.read_text(encoding="utf-8")), device=device)
        tried = []

        def fake_load(asked=None):
            name = asked or ranker._requested_device
            ranker.device = "cuda" if name in ("auto", "cuda") else name
            tried.append(ranker.device)
            return load(ranker.device)
        with mock.patch.object(ranker, "_load", side_effect=fake_load):
            for _ in range(committees):
                rows, _ = assess(self.papers, self.model, self.run, 70, 10, error=1, ranker=ranker)
        return ranker, [r["paper"] for r in rows], tried

    def test_auto_scores_again_on_the_cpu_when_the_gpu_fails(self):
        def load_fails(device):
            if device == "cuda":
                raise RuntimeError("CUDA out of memory")
            return shortest_first

        def scoring_fails(device):
            def scorer(texts):
                raise RuntimeError("CUDA out of memory")
            return scorer if device == "cuda" else shortest_first

        def scores_are_nan(device):
            return (lambda texts: [float("nan")] * len(texts)) if device == "cuda" else shortest_first
        for load in (load_fails, scoring_fails, scores_are_nan):
            with self.subTest(load=load.__name__):
                ranker, order, tried = self.run_with(load, committees=2)
                self.assertEqual(order, ["short", "mid", "long"])  # the encoder's order, not the ridge's
                self.assertEqual(tried, ["cuda", "cpu"])  # the second committee goes straight to the CPU
                self.assertTrue(ranker.uses_encoder)
                self.assertEqual((ranker.describe()["device"], ranker.describe()["encoder_loaded"]), ("cpu", True))

    def test_the_ridge_ranks_when_the_cpu_fails_too_or_the_gpu_was_asked_for(self):
        def broken(device):
            raise RuntimeError(f"no luck on {device}")
        ranker, order, tried = self.run_with(broken)
        self.assertEqual((order, tried), (["long", "mid", "short"], ["cuda", "cpu"]))
        self.assertIn("on cuda, RuntimeError: no luck on cuda; on cpu, RuntimeError: no luck on cpu", ranker.reason)
        for device in ("cuda", "cpu"):
            ranker, order, tried = self.run_with(broken, device=device)
            self.assertEqual((order, tried), (["long", "mid", "short"], [device]))
            self.assertFalse(ranker.uses_encoder)

    def test_scripts_that_record_the_cpu_load_the_encoder_on_the_cpu(self):
        for name in ("recheck_final_comparison.py", "time_grading.py"):
            tree = ast.parse((ROOT / "scripts" / name).read_text(encoding="utf-8"))
            calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                     and isinstance(node.func, ast.Attribute) and node.func.attr == "_load"]
            self.assertEqual([[arg.value for arg in call.args] for call in calls], [["cpu"]], name)


class RankingTests(Fixture):
    def test_ranks_follow_the_encoder_and_criterion_ranks_stay_the_ridges(self):
        ridge, _ = assess(self.papers, self.model, self.run, 70, 10, error=1)
        ranker = self.encoder()
        rows, _ = assess(self.papers, self.model, self.run, 70, 10, error=1, ranker=ranker)
        self.assertEqual([r["paper"] for r in ridge], ["long", "mid", "short"])
        self.assertEqual([r["paper"] for r in rows], ["short", "mid", "long"])
        criteria = [f"{t}_rank" for t in grade.CONTENT]
        by_paper = {r["paper"]: r for r in ridge}
        for row in rows:
            self.assertEqual({c: row[c] for c in criteria}, {c: by_paper[row["paper"]][c] for c in criteria})
            self.assertEqual(row["ranked_by"], "M4 fine-tuned encoder")
            self.assertEqual(row["ranked_by_note"], "")
        # Deviations are slope x the within-committee z-score of the stub's scores.
        lengths = np.array([len(" ".join(BODIES[r["paper"]])) for r in rows], dtype=float)
        deviations = np.array([r["total_deviation"] for r in rows])
        self.assertAlmostEqual(float(deviations.mean()), 0.0)
        self.assertAlmostEqual(float(deviations.std()), SLOPE)
        self.assertTrue(np.all(np.diff(deviations) < 0) and np.all(np.diff(lengths) > 0))
        # The likely range uses the encoder's typical error (7.5 points), not the ridge's 1 point.
        likely = [(r["likely_best"], r["likely_worst"]) for r in rows]
        self.assertEqual(likely, list(zip(*grade.likely_ranks(deviations, ERROR))))
        self.assertNotEqual(likely, list(zip(*grade.likely_ranks(deviations, 1))))

    def test_a_failing_encoder_falls_back_to_the_ridge_and_says_why(self):
        def broken(texts):
            raise RuntimeError("out of memory")
        ranker = self.encoder(broken)
        rows, _ = assess(self.papers, self.model, self.run, 70, 10, error=1, ranker=ranker)
        self.assertEqual([r["paper"] for r in rows], ["long", "mid", "short"])
        self.assertFalse(ranker.uses_encoder)
        self.assertIn("RuntimeError: out of memory", ranker.reason)
        self.assertTrue(all(r["ranked_by"] == "M1 ridge" and "out of memory" in r["ranked_by_note"] for r in rows))
        self.assertIn("the fine-tuned encoder was not used because the encoder could not score",
                      report(rows, [], 70, 10, None, ranker=ranker))


class OutputTests(Fixture):
    def test_report_and_csv_say_which_model_ranked(self):
        ranker = self.encoder()
        rows, _ = assess(self.papers, self.model, self.run, 70, 10, error=1, ranker=ranker)
        text = report(rows, [], 70, 10, self.run["penalties"], ranker=ranker)
        first = text.splitlines()[0]
        self.assertTrue(first.startswith("3 papers ranked within the committee by M4, the fine-tuned text encoder"))
        self.assertIn("Criterion ranks come from the ridge (M1); the encoder predicts the total only.", first)
        self.assertIn("it predicts no grade", first)
        output = self.root / "ranking.csv"
        write_rows(output, rows)
        with open(output, encoding="utf-8", newline="") as stream:
            self.assertEqual({r["ranked_by"] for r in csv.DictReader(stream)}, {"M4 fine-tuned encoder"})

        forced = encoder_rank.choose(self.weights, True, self.spec, shortest_first)
        rows, _ = assess(self.papers, self.model, self.run, 70, 10, error=1, ranker=forced)
        first = report(rows, [], 70, 10, None, ranker=forced).splitlines()[0]
        self.assertIn("by M1, the ridge on 15 surface features; the fine-tuned encoder was not used because the "
                      "ridge was asked for", first)
        write_rows(output, rows)
        with open(output, encoding="utf-8", newline="") as stream:
            values = list(csv.DictReader(stream))
        self.assertEqual({r["ranked_by"] for r in values}, {"M1 ridge"})
        self.assertTrue(all("asked for" in r["ranked_by_note"] for r in values))

    def test_the_award_line_quotes_the_ranking_models_hit_rate(self):
        ranker = self.encoder()
        rows, _ = assess(self.papers, self.model, self.run, 70, 10, error=1, ranker=ranker)
        text = report(rows, [], 70, 10, None, ranker=ranker)
        self.assertIn("it held the best paper in 71% [55, 90] of development committee-years (the encoder's own", text)
        self.assertIn("its lower bound, 55%, is under the 80% that rule R8 required", text)
        self.assertNotIn("94% [84, 100]", text)
        ridge = report(rows, [], 70, 10, None)
        self.assertIn("94% [84, 100] of development committee-years.", ridge)
        self.assertTrue(ridge.startswith("3 papers ranked within the committee by M1, the ridge on 15 surface features."))

    def test_the_api_names_the_ranking_model_in_health_and_rank(self):
        from fastapi.testclient import TestClient
        import api
        api.log.setLevel(logging.WARNING)
        files = [("files", (f"{name}.docx", Path(paper["word"]).read_bytes(), "application/octet-stream"))
                 for name, paper in self.papers.items()]
        client = TestClient(api.create_app(format_run_path="no-such-file.json", ranker=self.encoder()))
        health = client.get("/health").json()
        self.assertEqual((health["ranked_by"], health["fallback_reason"]), ("M4 fine-tuned encoder", None))
        body = client.post("/rank", files=files).json()
        self.assertEqual([p["paper"] for p in body["ranked"]], ["short", "mid", "long"])
        self.assertEqual((body["ranked_by"], body["fallback_reason"], body["typical_error_points"]),
                         ("M4 fine-tuned encoder", None, ERROR))
        self.assertIn("71% [55, 90]", body["award_reading_hit_rate"])
        self.assertTrue(client.get("/health").json()["encoder_loaded"])

        client = TestClient(api.create_app(format_run_path="no-such-file.json", force_ridge=True))
        health = client.get("/health").json()
        self.assertEqual(health["ranked_by"], "M1 ridge")
        self.assertIn("asked for", health["fallback_reason"])
        body = client.post("/rank", files=files).json()
        self.assertEqual([p["paper"] for p in body["ranked"]], ["long", "mid", "short"])
        self.assertIn("asked for", body["fallback_reason"])
        self.assertIn("94% [84, 100]", body["award_reading_hit_rate"])

    def test_the_page_gets_the_ranking_model(self):
        import grade_app
        inputs = (dict(self.model, label_mean={"total": 70.0}, label_sd={"total": 11.0}), self.run, 1.0)
        folder = self.root / "batch"
        (folder / "papers").mkdir(parents=True)
        for name, paper in self.papers.items():
            (folder / "papers" / f"{name}.docx").write_bytes(Path(paper["word"]).read_bytes())
        value = grade_app.grade_batch(folder, {}, inputs, None, "unused", ranker=self.encoder())
        self.assertEqual(value["ranked_by"], "M4 fine-tuned encoder")
        self.assertIn("by M4, the fine-tuned text encoder", value["ranking_opening"])
        self.assertEqual(value["typical_error"], ERROR)
        self.assertIn("71% [55, 90]", value["award_hit"])
        value = grade_app.grade_batch(folder, {}, inputs, None, "unused")
        self.assertEqual((value["ranked_by"], value["typical_error"]), ("M1 ridge", 1.0))


class RidgeOnlyTests(unittest.TestCase):
    def test_a_ridge_only_run_does_not_import_torch(self):
        code = ("import contextlib, io, runpy, sys\n"
                "for flag in (['--ridge'], ['--encoder', 'no-such-folder']):\n"
                "    sys.argv = ['grade.py', 'sample/2026/glacier-orchard-committee', *flag]\n"
                "    with contextlib.redirect_stdout(io.StringIO()) as out:\n"
                "        runpy.run_path('grade.py', run_name='__main__')\n"
                "    assert 'by M1, the ridge' in out.getvalue().splitlines()[0]\n"
                "print(sorted({'torch', 'transformers', 'sentencepiece'} & set(sys.modules)))\n")
        result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip().splitlines()[-1], "[]")


class RecordedModelTests(unittest.TestCase):
    def test_the_recorded_hash_is_the_one_scored_on_the_final_test(self):
        spec = json.loads((ROOT / encoder_rank.DEFAULT_SPEC).read_text(encoding="utf-8"))
        confirmation = json.loads((ROOT / "docs/runs/2026-11-27-finetuned-encoder/final_test_confirmation.json")
                                  .read_text(encoding="utf-8"))
        self.assertEqual(spec["weights_sha256"], confirmation["model_sha256"])
        self.assertEqual(spec["max_tokens"], 1024)
        self.assertEqual(spec["award_reading_list"]["share"], grade.AWARD_READING_SHARE)

    def test_calibration_slope_and_error_on_a_perfect_scorer(self):
        from pooled_finetune import calibrate_scale, typical_error
        rng = np.random.default_rng(0)
        group = np.repeat(["2026|A", "2026|B", "2025|C"], 6)
        year = np.array([int(g[:4]) for g in group])
        label = rng.normal(70, 10, len(group))
        slope, points = calibrate_scale(label * 3 + 5, label, group, year)
        self.assertAlmostEqual(slope, points)  # a perfect scorer: one z of score is one z of the human score
        error, committees = typical_error(label + 3.0, label, group, year)  # right positions: no error
        self.assertEqual((committees, round(error, 9)), (2, 0.0))  # only the two 2026 committees count
        error, _ = typical_error(np.zeros(len(group)), label, group, year)  # no information: the 2026 spread
        self.assertAlmostEqual(error, np.mean([label[group == g].std() for g in ("2026|A", "2026|B")]))
        noisy, _ = calibrate_scale(label + rng.normal(0, 20, len(group)), label, group, year)
        self.assertLess(abs(noisy), points)  # a noisy scorer gets a smaller slope


if __name__ == "__main__":
    unittest.main()
