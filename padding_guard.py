"""Padding guard: a review flag for papers that look padded. It never changes a rank.

The ranking model counts words and keywords, so filler, keyword stuffing, repeated resolutions and
fake references raise a paper's rank (scripts/padding_test.py). This module computes a few signals
per paper and flags papers that are unusual on them, learning only from unmodified papers. Its
definitions were fixed in WORK_LOG.md ("Padding guard: rules fixed before any run") before any run.

Signals, higher is more suspicious:
  repetition_lexical    share of body sentences with a near-copy in the paper (word-set Jaccard >= 0.8)
  repetition_semantic   the same with MiniLM sentence embeddings (cosine >= 0.85); optional, needs PyTorch
  length_z              body words, robust z-score within the committee
  resolutions_share_z   resolutions words / body words, robust z-score within the committee
  keyword_z             treaty, UN-body and proposal matches per 100 body words, robust z within the committee
  generic_share         share of sentences whose mean word IDF is below the training 10th percentile
  reference_repetition  share of reference lines with a near-duplicate once digits are removed

Two ways to flag: "rules" (any signal above its training quantile) and "detector" (distance to the
k-th nearest training paper above epsilon, DBSCAN's noise rule from lecture C5). Pure functions only;
no ranking-model code is used here.
"""
from collections import Counter
import json
import math
import re
from pathlib import Path

import numpy as np

from baselines import PROPOSAL_RE, SECTION_NAMES, TREATY_RE, UN_RE, words

LEXICAL_SIGNALS = ["repetition_lexical", "length_z", "resolutions_share_z", "keyword_z", "generic_share",
                   "reference_repetition"]
ALL_SIGNALS = ["repetition_lexical", "repetition_semantic"] + LEXICAL_SIGNALS[1:]
MIN_SENTENCE_WORDS = 6
MIN_REFERENCE_WORDS = 4
LEXICAL_CUTOFF = 0.8      # about one word in ten different
SEMANTIC_CUTOFF = 0.85    # paraphrases usually above, different sentences on one topic usually below
REFERENCE_CUTOFF = 0.8
MIN_IDF_PAPERS = 20       # the saved IDF table keeps only words used in at least this many papers
GENERIC_QUANTILE = 0.10
FLOORS = dict(length_z=25.0, resolutions_share_z=0.02, keyword_z=0.25)
COMMITTEE_RAW = dict(length_z="body_words", resolutions_share_z="resolutions_share", keyword_z="keyword_density")
MIN_COMMITTEE = 5
DEFAULT_GUARD = "models/padding_guard.json"

PHRASES = dict(
    repetition_lexical="sentences repeat almost word for word",
    repetition_semantic="sentences repeat the same idea in other words",
    length_z="the body is far longer than the committee's other papers",
    resolutions_share_z="the resolutions take a much larger share of the paper than in the committee's other papers",
    keyword_z="keyword density (treaties, UN bodies, proposals) is far above the committee's",
    generic_share="many sentences are generic, made mostly of common words",
    reference_repetition="reference lines repeat with only the numbers changed")

SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
DIGIT_RE = re.compile(r"\d")


# ---------- per-paper text units ----------

def body_text(sections):
    return "\n\n".join((sections or {}).get(name, "") or "" for name in SECTION_NAMES)


def sentences(body):
    """Body sentences of at least six words: paragraphs at line breaks, then after . ! or ? and a space."""
    result = []
    for paragraph in re.split(r"\n+", body or ""):
        for piece in SPLIT_RE.split(paragraph.strip()):
            if len(words(piece)) >= MIN_SENTENCE_WORDS:
                result.append(piece.strip())
    return result


def token_set(text):
    return frozenset(w.casefold() for w in words(text))


def _min_intersection(size, cutoff):
    """Smallest positive integer k such that k / size >= cutoff (exact under IEEE-754 division)."""
    k = max(1, math.floor(cutoff * size) - 1)
    while k < size and k / size < cutoff:
        k += 1
    return k


def near_copy_share(sets, cutoff):
    """Share of items whose word set has Jaccard >= cutoff with another item's set."""
    n = len(sets)
    if n < 2:
        return 0.0
    if cutoff <= 0.0:
        return 1.0 if any(sets) else 0.0
    if cutoff > 1.0:
        return 0.0

    # Deduplicate non-empty token sets: identical sets match each other (Jaccard = 1.0 >= cutoff),
    # while one representative stays in the index so unique sets can still match against it.
    counts = Counter(s if isinstance(s, frozenset) else frozenset(s) for s in sets if s)
    if not counts:
        return 0.0
    unique_sets = sorted(counts, key=len)
    m = len(unique_sets)
    sizes = [len(s) for s in unique_sets]
    weights = [counts[s] for s in unique_sets]
    hit = [w >= 2 for w in weights]
    if m < 2 or all(hit):
        return sum(w for w, h in zip(weights, hit) if h) / n

    # Exact AllPairs prefix filtering: order tokens globally by document frequency (rarest first).
    # If |A & B| / |A | B| >= cutoff, then |A & B| >= k(|A|) and |A & B| >= k(|B|), so their earliest
    # shared token lies in the first |A| - k(|A|) + 1 tokens of A AND the first |B| - k(|B|) + 1 of B.
    df = Counter()
    for s in unique_sets:
        df.update(s)
    rank = {tok: idx for idx, (tok, _) in enumerate(sorted(df.items(), key=lambda item: item[1]))}

    unhit_postings = {}
    hit_postings = {}
    for i, s in enumerate(unique_sets):
        size_i = sizes[i]
        prefix_len = size_i - _min_intersection(size_i, cutoff) + 1
        ordered = sorted(s, key=rank.__getitem__)
        # Tokens with df == 1 occupy prefix slots (bounding remaining overlap) but cannot match another set.
        prefix = [tok for tok in ordered[:prefix_len] if df[tok] > 1]
        min_size = cutoff * size_i
        seen = set()

        # Check unhit candidates first so i can mark them hit even if hit[i] is already True.
        for tok in prefix:
            plist = unhit_postings.get(tok)
            if not plist:
                continue
            still_unhit = []
            for j in plist:
                if sizes[j] < min_size:
                    continue
                if hit[j]:
                    hit_postings.setdefault(tok, []).append(j)
                    continue
                if j in seen:
                    still_unhit.append(j)
                    continue
                seen.add(j)
                inter = len(s & unique_sets[j])
                if inter / (size_i + sizes[j] - inter) >= cutoff:
                    hit[i] = hit[j] = True
                    hit_postings.setdefault(tok, []).append(j)
                else:
                    still_unhit.append(j)
            if still_unhit:
                unhit_postings[tok] = still_unhit
            else:
                del unhit_postings[tok]

        # If i is still unhit, scan already-hit candidates until the first match.
        if not hit[i]:
            for tok in prefix:
                plist = hit_postings.get(tok)
                if not plist:
                    continue
                alive = None
                for idx, j in enumerate(plist):
                    if sizes[j] < min_size:
                        if alive is None:
                            alive = plist[:idx]
                        continue
                    if alive is not None:
                        alive.append(j)
                    if j in seen:
                        continue
                    seen.add(j)
                    inter = len(s & unique_sets[j])
                    if inter / (size_i + sizes[j] - inter) >= cutoff:
                        hit[i] = True
                        if alive is not None:
                            alive.extend(plist[idx + 1:])
                            hit_postings[tok] = alive
                        break
                else:
                    if alive is not None:
                        if alive:
                            hit_postings[tok] = alive
                        else:
                            del hit_postings[tok]
                if hit[i]:
                    break

        target = hit_postings if hit[i] else unhit_postings
        for tok in prefix:
            target.setdefault(tok, []).append(i)

    return sum(w for w, h in zip(weights, hit) if h) / n


def reference_lines(references):
    """Token sets of reference lines with digits removed; lines under four words are left out."""
    lines = []
    for line in (references or "").splitlines():
        tokens = token_set(DIGIT_RE.sub("", line))
        if len(tokens) >= MIN_REFERENCE_WORDS and len(words(DIGIT_RE.sub("", line))) >= MIN_REFERENCE_WORDS:
            lines.append(tokens)
    return lines


def paper_features(sections):
    """Everything about one paper that does not depend on its committee or on fitted values."""
    sections = sections or {}
    body = body_text(sections)
    body_words = words(body)
    n = len(body_words)
    found = sentences(body)
    resolutions = len(words(sections.get("resolutions", "")))
    keywords = len(TREATY_RE.findall(body)) + len(UN_RE.findall(body)) + len(PROPOSAL_RE.findall(body))
    refs = reference_lines(sections.get("references", ""))
    return dict(
        body_words=float(n),
        resolutions_share=resolutions / n if n else 0.0,
        keyword_density=100.0 * keywords / n if n else 0.0,
        repetition_lexical=near_copy_share([token_set(s) for s in found], LEXICAL_CUTOFF),
        reference_repetition=near_copy_share(refs, REFERENCE_CUTOFF) if len(refs) >= 2 else 0.0,
        sentence_tokens=[[w.casefold() for w in words(s)] for s in found],
        sentences=found,
        vocabulary=sorted({w.casefold() for w in body_words}))


# ---------- generic sentences (IDF) ----------

def fit_idf(vocabularies):
    """IDF ln((1 + N) / (1 + df)) + 1 over papers; only words in at least 20 papers are kept."""
    counts = {}
    for vocabulary in vocabularies:
        for word in set(vocabulary):
            counts[word] = counts.get(word, 0) + 1
    n = len(vocabularies)
    kept = {w: math.log((1 + n) / (1 + df)) + 1 for w, df in counts.items() if df >= MIN_IDF_PAPERS}
    return dict(papers=n, min_papers=MIN_IDF_PAPERS, rare_idf=math.log((1 + n) / MIN_IDF_PAPERS) + 1, words=kept)


def sentence_idf(tokens, idf):
    table, rare = idf["words"], idf["rare_idf"]
    return float(np.mean([table.get(t, rare) for t in tokens])) if tokens else rare


def generic_cutoff(feature_list, idf):
    values = [sentence_idf(t, idf) for f in feature_list for t in f["sentence_tokens"]]
    return float(np.quantile(values, GENERIC_QUANTILE)) if values else 0.0


def generic_share(features, idf, cutoff):
    tokens = features["sentence_tokens"]
    if not tokens:
        return 0.0
    return float(np.mean([sentence_idf(t, idf) < cutoff for t in tokens]))


# ---------- repetition by meaning (optional) ----------

class SemanticEncoder:
    """MiniLM sentence embeddings, from the local cache only. Raises ImportError/OSError when unavailable."""

    def __init__(self, cache_dir="artifacts/models"):
        import os
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        from sentence_transformers import SentenceTransformer
        from embeddings import MODEL, REVISION
        self.model = SentenceTransformer(MODEL, revision=REVISION, cache_folder=cache_dir, device="cpu",
                                         local_files_only=True).eval()
        self.cache = {}

    def encode(self, texts, batch_size=64):
        missing = [t for t in dict.fromkeys(texts) if t not in self.cache]
        if missing:
            vectors = self.model.encode(missing, batch_size=batch_size, convert_to_numpy=True,
                                        normalize_embeddings=True)
            self.cache.update(zip(missing, vectors))
        return np.array([self.cache[t] for t in texts]) if texts else np.zeros((0, 384))

    def share(self, found):
        return semantic_share(self.encode(found))


def semantic_share(vectors):
    """Share of sentences whose embedding has cosine >= 0.85 with another sentence of the same paper."""
    if len(vectors) < 2:
        return 0.0
    similarity = vectors @ vectors.T
    np.fill_diagonal(similarity, -1.0)
    return float((similarity.max(axis=1) >= SEMANTIC_CUTOFF).mean())


def load_encoder(cache_dir="artifacts/models"):
    """The encoder, or (None, reason) when PyTorch or the cached model is missing."""
    try:
        return SemanticEncoder(cache_dir), None
    except Exception as error:  # ImportError without PyTorch, OSError without the cached files
        return None, f"the meaning-based repetition signal is unavailable ({type(error).__name__})"


# ---------- committee signals ----------

def robust_z(values, floor):
    """(x - median) / max(1.4826 x MAD, floor), negatives set to zero. The paper itself is included."""
    values = np.asarray(values, dtype=float)
    median = np.median(values)
    scale = max(1.4826 * np.median(np.abs(values - median)), floor)
    return np.maximum((values - median) / scale, 0.0)


def signal_matrix(feature_list, idf, cutoff, signals, semantic=None):
    """Signals for one committee's papers, in the order of `signals`. semantic: list of shares or None."""
    columns = []
    for name in signals:
        if name in COMMITTEE_RAW:
            columns.append(robust_z([f[COMMITTEE_RAW[name]] for f in feature_list], FLOORS[name]))
        elif name == "generic_share":
            columns.append([generic_share(f, idf, cutoff) for f in feature_list])
        elif name == "repetition_semantic":
            if semantic is None:
                raise ValueError("the meaning-based signal was requested without semantic shares")
            columns.append(semantic)
        else:
            columns.append([f[name] for f in feature_list])
    return np.column_stack(columns).astype(float)


# ---------- rules (A) ----------

def fit_rules(x, budget):
    """Per-signal thresholds at one shared upper quantile: the smallest whose union flags <= budget."""
    x = np.asarray(x, dtype=float)
    for q in np.linspace(0.5, 1.0, 5001):
        thresholds = np.quantile(x, q, axis=0)
        if (x > thresholds).any(axis=1).mean() <= budget:
            return dict(quantile=float(q), thresholds=[float(t) for t in thresholds],
                        training_flag_rate=float((x > thresholds).any(axis=1).mean()))
    raise RuntimeError("no quantile meets the budget")


def apply_rules(x, rules):
    fired = np.asarray(x, dtype=float) > np.asarray(rules["thresholds"])
    return fired.any(axis=1), fired


# ---------- density-based detector (B) ----------

def fit_detector(x, budget):
    """Standardise on the training papers; epsilon is the budget quantile of their k-distance.

    k = MinPts = 2 x the number of signals. A training paper is left out of its own neighbours.
    """
    x = np.asarray(x, dtype=float)
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale = np.where(scale > 1e-12, scale, 1.0)
    points = (x - mean) / scale
    k = 2 * x.shape[1]
    scores = k_distance(points, points, k, exclude_self=True)
    epsilon = float(np.quantile(scores, 1 - budget))
    return dict(mean=mean.tolist(), scale=scale.tolist(), k=k, epsilon=epsilon, points=points.tolist(),
                training_flag_rate=float((scores > epsilon).mean()), training_scores=scores)


def k_distance(queries, points, k, exclude_self=False):
    queries, points = np.asarray(queries, dtype=float), np.asarray(points, dtype=float)
    gaps = np.sqrt(((queries[:, None, :] - points[None, :, :]) ** 2).sum(axis=2))
    if exclude_self:
        np.fill_diagonal(gaps, np.inf)
    return np.partition(gaps, k - 1, axis=1)[:, k - 1]


def detector_scores(x, detector):
    queries = (np.asarray(x, dtype=float) - np.asarray(detector["mean"])) / np.asarray(detector["scale"])
    return k_distance(queries, detector["points"], detector["k"])


def apply_detector(x, detector):
    return detector_scores(x, detector) > detector["epsilon"]


# ---------- fitting and checking a committee ----------

def committee_signals(groups, feature_list, idf, cutoff, signals, semantic=None):
    """Signals for many papers, each committee's z-scores computed on its own papers."""
    groups = np.asarray(groups)
    result = np.zeros((len(feature_list), len(signals)))
    for group in np.unique(groups):
        rows = np.flatnonzero(groups == group)
        result[rows] = signal_matrix([feature_list[i] for i in rows], idf, cutoff, signals,
                                     None if semantic is None else [semantic[i] for i in rows])
    return result


def fit(records, variant="rules", signals=LEXICAL_SIGNALS, budget=0.10, semantic=None):
    """Fit the guard on unmodified papers. records: dicts with sections and committee_year (or committee)."""
    features = [paper_features(r["sections"]) for r in records]
    groups = [r.get("committee_year", r.get("committee")) for r in records]
    idf = fit_idf([f["vocabulary"] for f in features])
    cutoff = generic_cutoff(features, idf)
    x = committee_signals(groups, features, idf, cutoff, signals, semantic)
    rules = fit_rules(x, budget)
    guard = dict(kind="padding_guard", variant=variant, signals=list(signals), budget=budget,
                 rules=rules, idf=idf, generic_cutoff=cutoff,
                 cutoffs=dict(lexical_jaccard=LEXICAL_CUTOFF, semantic_cosine=SEMANTIC_CUTOFF,
                              reference_jaccard=REFERENCE_CUTOFF, min_sentence_words=MIN_SENTENCE_WORDS,
                              min_reference_words=MIN_REFERENCE_WORDS, generic_quantile=GENERIC_QUANTILE),
                 floors=FLOORS, min_committee=MIN_COMMITTEE, training_papers=len(records),
                 training_committees=len(set(groups)))
    if variant == "detector":
        detector = fit_detector(x, budget)
        detector.pop("training_scores")
        guard["detector"] = detector
    return guard


def load_guard(path=DEFAULT_GUARD):
    path = Path(path) if path else None
    if path is None or not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def message(fired):
    return ("Possible padding (check by hand; the rank is not changed): " + "; ".join(PHRASES[s] for s in fired)
            + ".") if fired else None


def check(committee_records, guard, encoder=None):
    """Check one committee. Returns (status, results); results has one dict per record, in order:
    flagged, fired (signal names) and message. Ranks and deviations are never touched."""
    if guard is None:
        return "Padding check skipped: the padding guard file is not available.", [None] * len(committee_records)
    if len(committee_records) < guard.get("min_committee", MIN_COMMITTEE):
        return (f"Padding check skipped: it needs at least {guard.get('min_committee', MIN_COMMITTEE)} papers in "
                f"the committee, and {len(committee_records)} were graded.", [None] * len(committee_records))
    signals = list(guard["signals"])
    thresholds = list(guard["rules"]["thresholds"])
    notes = []
    features = [paper_features(r["sections"]) for r in committee_records]
    semantic = None
    if "repetition_semantic" in signals:
        if encoder is None:
            encoder, reason = load_encoder()
        if encoder is None:
            if guard["variant"] == "detector":
                return f"Padding check skipped: {reason}.", [None] * len(committee_records)
            index = signals.index("repetition_semantic")
            signals.pop(index)
            thresholds.pop(index)
            notes.append(reason)
        else:
            semantic = [encoder.share(f["sentences"]) for f in features]
    x = signal_matrix(features, guard["idf"], guard["generic_cutoff"], signals, semantic)
    fired = x > np.asarray(thresholds)
    if guard["variant"] == "detector":
        flagged = apply_detector(x, guard["detector"])
    else:
        flagged = fired.any(axis=1)
    results = []
    for row, flag in enumerate(flagged):
        names = [s for s, f in zip(signals, fired[row]) if f]
        if flag and not names:  # the detector's unusual combination: name its two largest standardised signals
            z = (x[row] - np.asarray(guard["detector"]["mean"])) / np.asarray(guard["detector"]["scale"])
            names = [signals[i] for i in np.argsort(-z)[:2]]
        results.append(dict(flagged=bool(flag), fired=names if flag else [], message=message(names) if flag else None))
    status = (f"Padding check ran on {len(committee_records)} papers ({guard['variant']}, review budget "
              f"{guard['budget']:.0%}); {int(flagged.sum())} flagged.")
    if notes:
        status += " " + "; ".join(n[0].upper() + n[1:] for n in notes) + "."
    return status, results
