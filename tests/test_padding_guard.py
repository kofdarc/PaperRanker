"""Padding guard (padding_guard.py): each signal on synthetic text, the review budget, a pasted-twice paper
flagged in a synthetic committee, and ranks unchanged by the guard. All text here is invented."""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

import grade
import padding_guard as pg

sys.path.append(str(Path(__file__).resolve().parents[1] / "scripts"))
import make_sample  # noqa: E402
from padding_test import manipulations, reword  # noqa: E402

VOCABULARY = [f"word{i}" for i in range(400)]
COMMON = ["the", "of", "and", "to", "in", "a", "that", "is", "for", "all"]


def sentence(rng, length=None):
    length = length or int(rng.integers(9, 16))
    picks = [COMMON[rng.integers(len(COMMON))] if rng.random() < 0.3 else VOCABULARY[rng.integers(len(VOCABULARY))]
             for _ in range(length)]
    return " ".join(picks).capitalize() + "."


def paper(rng, sentences_per_section=(3, 5, 5, 5), references=8):
    names = ["introduction", "national", "international", "resolutions"]
    sections = {n: " ".join(sentence(rng) for _ in range(k)) for n, k in zip(names, sentences_per_section)}
    sections["references"] = "\n".join(f"Author{rng.integers(1000)}. {sentence(rng, 8)} {2000 + i}."
                                       for i in range(references))
    return sections


def committee(rng, name, size):
    return [dict(committee_year=name, sections=paper(rng, (3, int(rng.integers(3, 7)), int(rng.integers(3, 7)),
                                                           int(rng.integers(3, 7)))))
            for _ in range(size)]


class SignalTests(unittest.TestCase):
    def test_sentences_need_six_words_and_split_on_lines_and_stops(self):
        body = "One two three four five six. Too short here.\nSeven eight nine ten eleven twelve! And more"
        self.assertEqual(pg.sentences(body), ["One two three four five six.", "Seven eight nine ten eleven twelve!"])

    def test_lexical_repetition(self):
        text = "Alpha beta gamma delta epsilon zeta eta theta iota kappa."
        other = "Lambda mu nu xi omicron pi rho sigma tau upsilon."
        third = "Phi chi psi omega one two three four five six."
        copied = pg.paper_features(dict(introduction=f"{text} {other}", resolutions=f"{third} {text}"))
        self.assertAlmostEqual(copied["repetition_lexical"], 0.5)  # 2 of 4 sentences have a copy
        distinct = pg.paper_features(dict(introduction=f"{text} {other}", resolutions=third))
        self.assertEqual(distinct["repetition_lexical"], 0.0)
        # One word in ten changed is still a near-copy (Jaccard 9/11 = 0.82); three is not.
        self.assertEqual(pg.near_copy_share([pg.token_set(text), pg.token_set(text.replace("kappa", "lambda"))],
                                            pg.LEXICAL_CUTOFF), 1.0)
        changed = text.replace("kappa", "x1").replace("iota", "x2").replace("theta", "x3")
        self.assertEqual(pg.near_copy_share([pg.token_set(text), pg.token_set(changed)], pg.LEXICAL_CUTOFF), 0.0)

    def test_near_copy_share_exact_parity_with_brute_force(self):
        import random

        def brute(sets, cutoff):
            n = len(sets)
            if n < 2:
                return 0.0
            hit = [False] * n
            sizes = [len(s) for s in sets]
            for i in range(n):
                for j in range(i + 1, n):
                    if hit[i] and hit[j]:
                        continue
                    small, large = sorted((sizes[i], sizes[j]))
                    if large == 0 or small < cutoff * large:
                        continue
                    inter = len(sets[i] & sets[j])
                    if inter / (sizes[i] + sizes[j] - inter) >= cutoff:
                        hit[i] = hit[j] = True
            return sum(hit) / n

        # Edge cases: empty sets, mutable sets, duplicates matching a unique near-copy, float boundary cutoffs
        edge_cases = [
            ([], 0.8),
            ([frozenset()], 0.8),
            ([frozenset(), frozenset()], 0.0),
            ([frozenset(), frozenset({"a"})], 0.0),
            ([{"a", "b", "c", "d", "e"}, {"a", "b", "c", "d", "e"}, {"a", "b", "c", "d"}], 0.8),
            ([frozenset(range(100)), frozenset(range(14))], 0.14),
            ([frozenset(range(100)), frozenset(range(29))], 0.29),
            ([frozenset({"a"}), frozenset({"a"})], 1.0),
            ([frozenset({"a"}), frozenset({"a"})], 1.1),
        ]
        for sets, cutoff in edge_cases:
            self.assertEqual(pg.near_copy_share(sets, cutoff), brute(sets, cutoff), (sets, cutoff))

        rng = random.Random(490)
        cutoffs = [0.0, 0.14, 0.29, 0.5, 0.6, 0.75, 0.8, 0.9, 1.0]
        for _ in range(1000):
            cutoff = rng.choice(cutoffs)
            vocab = [f"w{k}" for k in range(rng.randint(1, 18))]
            sets = []
            for _ in range(rng.randint(0, 16)):
                if sets and rng.random() < 0.25:
                    base = set(rng.choice(sets))
                    if base and rng.random() < 0.5:
                        base.discard(rng.choice(tuple(base)))
                    if rng.random() < 0.5:
                        base.add(rng.choice(vocab))
                    sets.append(frozenset(base))
                else:
                    sets.append(frozenset(rng.sample(vocab, rng.randint(0, min(10, len(vocab))))))
            self.assertEqual(pg.near_copy_share(sets, cutoff), brute(sets, cutoff))

    def test_semantic_share_on_given_vectors(self):
        a, b, c = np.eye(3)
        close = (a + 0.2 * b) / np.linalg.norm(a + 0.2 * b)  # cosine 0.98 with a
        self.assertAlmostEqual(pg.semantic_share(np.array([a, close, b, c])), 0.5)
        self.assertEqual(pg.semantic_share(np.array([a, b, c])), 0.0)
        self.assertEqual(pg.semantic_share(np.zeros((1, 3))), 0.0)

    def test_robust_z_uses_median_mad_floor_and_drops_negatives(self):
        z = pg.robust_z([100, 110, 120, 130, 400], floor=1.0)
        # median 120, MAD 10, scale 14.826
        self.assertAlmostEqual(z[-1], (400 - 120) / 14.826, places=6)
        self.assertEqual(z[0], 0.0)
        flat = pg.robust_z([100, 100, 100, 100, 150], floor=25.0)  # MAD 0: the floor applies
        self.assertAlmostEqual(flat[-1], 2.0)

    def test_keyword_density_and_resolutions_share(self):
        f = pg.paper_features(dict(introduction="The treaty and the convention matter here today.",
                                   resolutions="The delegation proposes that UNESCO implement it."))
        # treaty, convention (treaty), UNESCO (UN), proposes, implement (proposal) = 5 in 15 words
        self.assertAlmostEqual(f["keyword_density"], 100 * 5 / 15)
        self.assertAlmostEqual(f["resolutions_share"], 7 / 15)

    def test_generic_sentences_by_idf(self):
        rng = np.random.default_rng(1)
        docs = [paper(rng) for _ in range(60)]
        features = [pg.paper_features(d) for d in docs]
        idf = pg.fit_idf([f["vocabulary"] for f in features])
        self.assertTrue(all(w in idf["words"] for w in COMMON))
        self.assertTrue(all(df_ok for df_ok in [idf["words"][w] <= idf["rare_idf"] for w in idf["words"]]))
        cutoff = pg.generic_cutoff(features, idf)
        common = pg.paper_features(dict(introduction=" ".join(["The of and to in a that is for all."] * 3)))
        rare = pg.paper_features(dict(introduction="Zzq yyq xxq wwq vvq uuq ttq."))
        self.assertEqual(pg.generic_share(common, idf, cutoff), 1.0)
        self.assertEqual(pg.generic_share(rare, idf, cutoff), 0.0)

    def test_reference_repetition_ignores_digits(self):
        sections = manipulations(dict(resolutions="Some text here.", references=""))["fake_references_10"]
        self.assertEqual(pg.paper_features(sections)["reference_repetition"], 1.0)
        distinct = "\n".join(["Smith. Water policy in dry regions. Journal, 2020.",
                              "Jones. Refugee law after the war. Press, 2019.",
                              "Lee. Trade rules and small economies. Review, 2018."])
        self.assertEqual(pg.paper_features(dict(references=distinct))["reference_repetition"], 0.0)
        self.assertEqual(pg.paper_features(dict(references="Only one line with words here."))["reference_repetition"], 0.0)

    def test_post_hoc_padding_has_no_repeated_or_near_copied_sentence(self):
        from padding_test import post_hoc_manipulations
        changed = post_hoc_manipulations(dict(resolutions="", references=""))
        self.assertEqual(sorted(changed), ["filler_100_distinct", "keywords_100_distinct"])
        self.assertNotIn("filler_100_distinct", manipulations(dict(resolutions="", references="")))
        for sections in changed.values():
            found = pg.sentences(sections["resolutions"])
            self.assertGreaterEqual(len(pg.words(sections["resolutions"])), 100)
            self.assertEqual(len(found), len(set(found)))
            self.assertEqual(pg.near_copy_share([pg.token_set(s) for s in found], pg.LEXICAL_CUTOFF), 0.0)

    def test_reworded_twice_changes_words_and_order(self):
        text = "The delegation proposes a fund. It will support countries."
        self.assertEqual(reword(text), "It shall back nations. The delegation puts forward a fund.")


class FlagTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(7)
        cls.records = [r for c in range(30) for r in committee(rng, f"c{c}", int(rng.integers(8, 14)))]
        cls.guard = pg.fit(cls.records, "rules", pg.LEXICAL_SIGNALS, 0.10)

    def test_budget_property(self):
        rng = np.random.default_rng(3)
        x = rng.gamma(2.0, size=(800, 6))
        for budget in (0.05, 0.10, 0.20):
            rules = pg.fit_rules(x, budget)
            rate = pg.apply_rules(x, rules)[0].mean()
            self.assertLessEqual(rate, budget)
            self.assertGreater(rate, budget - 0.02)
            detector = pg.fit_detector(x, budget)
            self.assertEqual(detector["k"], 12)
            self.assertAlmostEqual(detector["training_flag_rate"], budget, delta=0.01)
        self.assertLessEqual(self.guard["rules"]["training_flag_rate"], 0.10)
        self.assertGreater(self.guard["rules"]["training_flag_rate"], 0.05)

    def test_pasted_twice_paper_is_flagged_in_a_synthetic_committee(self):
        rng = np.random.default_rng(11)
        members = committee(rng, "new", 10)
        members[4] = dict(members[4], sections=manipulations(members[4]["sections"])["resolutions_twice"])
        status, results = pg.check(members, self.guard)
        self.assertIn("ran on 10 papers", status)
        self.assertTrue(results[4]["flagged"])
        self.assertIn("repetition_lexical", results[4]["fired"])
        self.assertIn("repeat almost word for word", results[4]["message"])

    def test_detector_variant_flags_the_same_paper(self):
        rng = np.random.default_rng(11)
        guard = pg.fit(self.records, "detector", pg.LEXICAL_SIGNALS, 0.10)
        members = committee(rng, "new", 10)
        members[2] = dict(members[2], sections=manipulations(members[2]["sections"])["keywords_100"])
        _, results = pg.check(members, guard)
        self.assertTrue(results[2]["flagged"])
        self.assertTrue(results[2]["fired"])

    def test_skipped_without_guard_or_with_too_few_papers(self):
        rng = np.random.default_rng(5)
        status, results = pg.check(committee(rng, "x", 6), None)
        self.assertTrue(status.startswith("Padding check skipped"))
        self.assertEqual(results, [None] * 6)
        status, results = pg.check(committee(rng, "x", 4), self.guard)
        self.assertIn("at least 5 papers", status)

    def test_meaning_signal_is_optional(self):
        guard = copy.deepcopy(self.guard)
        guard["signals"] = pg.ALL_SIGNALS
        guard["rules"]["thresholds"].insert(1, 0.5)
        # Without PyTorch, load_encoder returns (None, reason); the rules then run without that signal.
        original = pg.load_encoder
        pg.load_encoder = lambda *a, **k: (None, "the meaning-based repetition signal is unavailable (ImportError)")
        try:
            status, results = pg.check(committee(np.random.default_rng(2), "y", 8), guard)
        finally:
            pg.load_encoder = original
        self.assertIn("unavailable", status)
        self.assertEqual(len(results), 8)


class GradeIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        make_sample.generate(Path(cls.temp.name))
        cls.papers = grade.collect([Path(cls.temp.name) / "2026" / make_sample.COMMITTEES[0]["folder"]])
        cls.model, _, cls.error = grade.load_inputs(grade.DEFAULT_MODEL, "no-such-file.json", "no-such-file.csv")
        rng = np.random.default_rng(7)
        cls.guard = pg.fit([r for c in range(20) for r in committee(rng, f"c{c}", 10)], "rules")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def assess(self, guard):
        return grade.assess(self.papers, self.model, None, 70.0, 14.0, self.error, guard=guard)[0]

    def test_ranks_and_deviations_are_unchanged_by_the_guard(self):
        without = self.assess(None)
        everything = copy.deepcopy(self.guard)
        everything["rules"]["thresholds"] = [-1.0] * len(everything["signals"])  # flags every paper
        flagged = self.assess(everything)
        key = lambda rows: [(r["paper"], r["rank"], r["total_deviation"], r["grade"], r.get("likely_best"),
                             r.get("likely_worst")) for r in rows]
        self.assertEqual(key(without), key(flagged))
        self.assertTrue(all(any(f.startswith("Possible padding") for f in r["flags"]) for r in flagged))
        self.assertFalse(any(f.startswith("Possible padding") for r in without for f in r["flags"]))
        self.assertIn("skipped", without[0]["padding_check"])
        self.assertIn("10 flagged", flagged[0]["padding_check"])
        report = grade.report(flagged, [], 70.0, 14.0, None)
        self.assertIn("Flag: Possible padding", report)
        self.assertIn("Padding check ran on 10 papers", report)

    def test_saved_guard_holds_no_text_or_ids(self):
        path = Path(pg.DEFAULT_GUARD)
        if not path.is_file():
            self.skipTest("models/padding_guard.json not trained yet")
        guard = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(guard["kind"], "padding_guard")
        self.assertEqual(guard["training_papers"], 1231)
        self.assertNotIn("paper_id", json.dumps(guard))
        self.assertTrue(all(" " not in w for w in guard["idf"]["words"]))  # single words only
        self.assertGreaterEqual(min(guard["idf"]["words"].values()), 1.0)
        self.assertLessEqual(max(guard["idf"]["words"].values()), guard["idf"]["rare_idf"] + 1e-6)
        if guard["variant"] == "detector":
            self.assertEqual(np.shape(guard["detector"]["points"])[1], len(guard["signals"]))


if __name__ == "__main__":
    unittest.main()
