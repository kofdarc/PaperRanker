"""Rule-based format checks from the original Word and PDF files, following the AUBMUNC 2026 guide.

Only measurements and pass/fail values are written. Header text, names and delegate IDs are read
locally to detect labels but never saved.
"""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

import numpy as np

from baselines import bootstrap_interval, center_by_group, metrics_by_committee, read_jsonl, write_csv

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
W = "{%s}" % NS["w"]
W_BODY = W + "body"
W_P = W + "p"
W_R = W + "r"
W_T = W + "t"
W_PPR = W + "pPr"
W_RPR = W + "rPr"
W_PSTYLE = W + "pStyle"
W_RSTYLE = W + "rStyle"
W_BASEDON = W + "basedOn"
W_JC = W + "jc"
W_SPACING = W + "spacing"
W_RFONTS = W + "rFonts"
W_SZ = W + "sz"
W_STYLE = W + "style"
W_STYLE_ID = W + "styleId"
W_TYPE = W + "type"
W_DEFAULT = W + "default"
W_VAL = W + "val"
W_ENDNOTE_REF = W + "endnoteReference"
W_FOOTNOTE_REF = W + "footnoteReference"
W_VERT_ALIGN = W + "vertAlign"
W_LINE_RULE = W + "lineRule"
W_LINE = W + "line"
FONT_ATTRS = (("ascii", W + "ascii"), ("hAnsi", W + "hAnsi"),
              ("asciiTheme", W + "asciiTheme"), ("hAnsiTheme", W + "hAnsiTheme"))
DEHYPHEN = re.compile(r"-\s*\n\s*")
# What MuPDF expands when TEXT_PRESERVE_LIGATURES is off. Not NFKC, which would also turn the superscript
# letters of endnote markers into plain letters and join them to the word before.
LIGATURES = {0xFB00: "ff", 0xFB01: "fi", 0xFB02: "fl", 0xFB03: "ffi", 0xFB04: "ffl", 0xFB05: "st", 0xFB06: "st"}

# Guide section III: Times New Roman 12, single spacing, a skipped line between paragraphs,
# 1-inch margins, justified. Tolerances absorb 2.5 cm margins and rounding in Word.
MARGIN_TWIPS = (1410, 1470)
SINGLE_LINE_MAX = 252          # "auto" line spacing in 240ths of a line; 240 is single
EXACT_LINE_MAX = 300           # "exact"/"atLeast" spacing in twips (15 pt) for 12 pt text
BLANK_LINE_TWIPS = 200         # 10 pt of paragraph spacing counts as a skipped line
BODY_MIN_WORDS = 20
MIN_SOURCES = 8
MIN_ENDNOTES = 4
SHARE = 0.9

# Special committees may change the header (guide section V), so role labels count for the country field.
HEADER_LABELS = {"country": r"country|representation|representative|role|news\s*outlet|delegation|character|judge|club",
                 "committee": r"committee", "topic": r"topic|case|agenda",
                 "delegate_id": r"delegate\s*id|\bid\s*(?:number|no\b)|delegate\s*number"}
EXACT_LABELS = ["Country Name:", "Name of Committee:", "Name of Topic:", "Delegate ID:"]
REFERENCE_LABEL = re.compile(r"^\s*(references|sources|works\s+cited|bibliography|citations|refrences)\s*:?\s*$", re.I)
SECTION_TITLE = re.compile(r"^\s*(introduction|national(\s+actions?)?|international(\s+actions?)?|"
                           r"resolutions?|proposed\s+solutions?|solutions?|recommendations?)\s*:?\s*$", re.I)
SECTION_TITLE_PREFIX = re.compile(r"^\s*(introduction|national\s+actions?|international\s+actions?|resolutions?)\s*:", re.I)
FIRST_PERSON = re.compile(r"\b(?:[Ww]e|[Oo]urs?|[Oo]urselves|us|[Mm]y|me)\b")
MARKER = re.compile(r"^\s*(?:[ivxlc]+|\d+)\s*$", re.I)

# Provisional point scheme: one point per guide area, split equally among that area's known checks.
# The guide does not assign points to individual rules; confirm with the organisers before use.
GROUPS = {"page_layout": ["body_on_first_page", "references_after_body"],
          "typography": ["times_new_roman", "size_12", "single_spacing", "blank_line_between_paragraphs",
                         "one_inch_margins", "justified"],
          "header": ["header_fields", "image_top_right"],
          "structure": ["untitled_sections", "endnotes", "third_person"],
          "references": ["references_label", "min_sources"]}
CHECKS = [check for checks in GROUPS.values() for check in checks]


def format_points(row):
    """Score out of 5; a group with no known checks is left out and the rest are rescaled."""
    shares = []
    for checks in GROUPS.values():
        known = [row[c] for c in checks if isinstance(row.get(c), bool)]
        if known:
            shares.append(sum(known) / len(known))
    return 5 * float(np.mean(shares)) if shares else float("nan")


def check_matrix(rows):
    """1 for pass, 0 for fail, NaN when a check could not be run."""
    return np.asarray([[float(r[c]) if isinstance(r.get(c), bool) else np.nan for c in CHECKS] for r in rows])


def fit_penalties(x, label, committees):
    """Nonnegative points deducted per failed check, fitted to within-committee human format grades."""
    from scipy.optimize import nnls
    x = x.copy()
    groups = np.asarray(committees)
    for j in range(x.shape[1]):
        # An unknown check carries no evidence: fill it with its committee's pass rate.
        column = x[:, j]
        overall = np.nanmean(column) if np.isfinite(column).any() else 1.0
        for committee in set(committees):
            mask = groups == committee
            known = column[mask][np.isfinite(column[mask])]
            column[mask & ~np.isfinite(column)] = known.mean() if len(known) else overall
    centered = center_by_group(x, committees)
    return nnls(centered, center_by_group(np.asarray(label, dtype=float)[:, None], committees)[:, 0])[0]


def deducted_points(x, penalties):
    """Start from 5 and deduct each failed check's penalty; unknown checks deduct nothing."""
    failed = np.nan_to_num(1 - x, nan=0.0)
    return np.clip(5 - failed @ penalties, 0, 5)


def held_out_comparison(scored, x, label, seed, repeats=10, folds=5):
    """Committee-held-out Spearman of fitted deductions, paired with the fixed equal-area points."""
    from baselines import balanced_group_folds
    committees = [r["committee"] for r in scored]
    groups = np.asarray(committees)
    fitted = defaultdict(list)
    for repeat in range(repeats):
        for held in balanced_group_folds(committees, folds, seed + repeat):
            test = np.isin(groups, held)
            penalties = fit_penalties(x[~test], label[~test], list(groups[~test]))
            rows = [scored[i] for i in np.flatnonzero(test)]
            for metric in metrics_by_committee(rows, label[test], deducted_points(x[test], penalties)):
                fitted[metric["committee"]].append(metric["spearman"])
    equal = {m["committee"]: m["spearman"] for m in metrics_by_committee(
        scored, label, np.asarray([r["format_points"] for r in scored]))}
    names = sorted(c for c in fitted if np.isfinite(equal.get(c, np.nan)))
    fitted_mean = [float(np.nanmean(fitted[c])) for c in names]
    diffs = [f - equal[c] for f, c in zip(fitted_mean, names)]
    low, high = bootstrap_interval(fitted_mean, seed, 10000)
    diff_low, diff_high = bootstrap_interval(diffs, seed + 1, 10000)
    return dict(committees=len(names), fitted_spearman=float(np.mean(fitted_mean)), fitted_low=float(low),
                fitted_high=float(high), equal_area_spearman=float(np.mean([equal[c] for c in names])),
                fitted_minus_equal=float(np.mean(diffs)), difference_low=float(diff_low),
                difference_high=float(diff_high), repeats=repeats, folds=folds)


def words(text):
    return re.findall(r"[^\W_]+(?:['’-][^\W_]+)*", text or "")


MEASURE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*(mm|cm|in|pt|pc|pi)?\s*$")
UNIT_TWIPS = {"mm": 1440 / 25.4, "cm": 1440 / 2.54, "in": 1440, "pt": 20, "pc": 240, "pi": 240}


def measure(value, auto_line=False):
    """A Word spacing or margin attribute as a number, or None when it cannot be read.

    ECMA-376 stores these as whole numbers of twentieths of a point (twips), except w:line with
    lineRule="auto", which counts 240ths of a line. Some programs other than Word write the same
    number as a decimal, for example 278.00000000000006 for Word's default 278 (1.16 lines); it means
    that number. ISO strict files may give a unit ("12pt"), which converts to twips; a unit on an
    automatic line value has no defined meaning, so it is unreadable.
    """
    match = MEASURE.match(value or "")
    if not match:
        return None
    number, unit = float(match.group(1)), match.group(2)
    if unit is None:
        return number
    return None if auto_line else number * UNIT_TWIPS[unit]


def text_of(element):
    return "".join(node.text or "" for node in element.iter(W_T))


def _child_val(element, tag, attr_key=W_VAL):
    if element is None:
        return None
    found = element.find(tag)
    return None if found is None else found.get(attr_key)


def val(element, path, attr="val"):
    if element is None:
        return None
    if path.startswith("w:") and "/" not in path and "[" not in path:
        found = element.find(W + path[2:])
    else:
        found = element.find(path, NS)
    return None if found is None else found.get(W + attr)


class WordStyles:
    """Resolve effective run and paragraph properties: direct, character style, paragraph style, defaults."""

    def __init__(self, archive, names=None):
        names = set(archive.namelist()) if names is None else names
        styles = ET.fromstring(archive.read("word/styles.xml")) if "word/styles.xml" in names else ET.Element("x")
        self.styles = {}
        self.default_paragraph = None
        self._style_ppr = {}
        self._style_rpr = {}
        for style in styles.findall(W_STYLE):
            sid = style.get(W_STYLE_ID)
            self.styles[sid] = style
            self._style_ppr[sid] = style.find(W_PPR)
            self._style_rpr[sid] = style.find(W_RPR)
            if self.default_paragraph is None and style.get(W_TYPE) == "paragraph" and style.get(W_DEFAULT) == "1":
                self.default_paragraph = sid
        self.rpr_default = styles.find("w:docDefaults/w:rPrDefault/w:rPr", NS)
        self.ppr_default = styles.find("w:docDefaults/w:pPrDefault/w:pPr", NS)
        self.theme = {}
        if "word/theme/theme1.xml" in names:
            theme = ET.fromstring(archive.read("word/theme/theme1.xml"))
            # Theme slots: majorHAnsi/majorAscii use the Latin font, majorBidi the complex-script font,
            # majorEastAsia the East Asian font (likewise for minor).
            for kind in ["major", "minor"]:
                for script, slot in [("latin", ""), ("cs", "Bidi"), ("ea", "EastAsia")]:
                    font = theme.find(f".//a:{kind}Font/a:{script}", NS)
                    if font is not None and font.get("typeface"):
                        self.theme[kind + slot] = font.get("typeface")
                # An empty complex-script slot falls back to the per-script list; Arabic is Word's usual choice.
                arabic = theme.find(f".//a:{kind}Font/a:font[@script='Arab']", NS)
                if kind + "Bidi" not in self.theme and arabic is not None:
                    self.theme[kind + "Bidi"] = arabic.get("typeface")
        self._chains = {}
        self._ppr_chains = {}
        self._rpr_chains = {}
        self._para_font_cache = {}
        self._para_size_cache = {}
        self._char_font_cache = {}
        self._char_size_cache = {}

    def _build_style_cache(self, style_id):
        if style_id in self._chains:
            return
        chain, pprs, rprs, seen = [], [], [], set()
        current = style_id
        while current and current in self.styles and current not in seen:
            seen.add(current)
            node = self.styles[current]
            chain.append(node)
            ppr = self._style_ppr[current]
            if ppr is not None:
                pprs.append(ppr)
            rpr = self._style_rpr[current]
            if rpr is not None:
                rprs.append(rpr)
            current = _child_val(node, W_BASEDON)
        self._chains[style_id] = chain
        if self.ppr_default is not None:
            pprs.append(self.ppr_default)
        self._ppr_chains[style_id] = tuple(pprs)
        self._rpr_chains[style_id] = tuple(rprs)

    def _run_chain(self, style_id, defaults):
        """The rPr elements a style inherits, then the document defaults if asked for."""
        self._build_style_cache(style_id)
        return self._rpr_chains[style_id] + ((self.rpr_default,) if defaults and self.rpr_default is not None else ())

    def _resolve_theme_font(self, value):
        kind = "major" if value.startswith("major") else "minor"
        slot = next((s for s in ("Bidi", "EastAsia") if value.endswith(s)), "")
        return self.theme.get(kind + slot) or self.theme.get(kind)

    def _font_in_rpr(self, rpr):
        if rpr is None:
            return False, None
        rfonts = rpr.find(W_RFONTS)
        if rfonts is None:
            return False, None
        for attr, key in FONT_ATTRS:
            value = rfonts.get(key)
            if value is not None:
                # A declared but empty font is Word's built-in fallback, as when nothing is declared.
                return True, self._resolve_theme_font(value) if attr.endswith("Theme") else (
                    value or "Times New Roman")
        return False, None

    def _font_in_levels(self, rprs):
        for rpr in rprs:
            found, value = self._font_in_rpr(rpr)
            if found:
                return True, value
        return False, None

    def _size_in_rpr(self, rpr):
        if rpr is None:
            return False, None
        sz = rpr.find(W_SZ)
        if sz is None:
            return False, None
        value = sz.get(W_VAL)
        if value is not None:
            # Read only when a run uses it: a style that no body text uses may hold anything ("12pt", "").
            return True, int(value) / 2 if value else 10.0
        return False, None

    def _size_in_levels(self, rprs):
        for rpr in rprs:
            found, value = self._size_in_rpr(rpr)
            if found:
                return True, value
        return False, None

    def chain(self, style_id):
        if style_id not in self._chains:
            self._build_style_cache(style_id)
        return self._chains[style_id]

    def paragraph_levels(self, paragraph):
        ppr = paragraph.find(W_PPR)
        style = _child_val(ppr, W_PSTYLE) or self.default_paragraph
        return ppr, self.chain(style)

    def paragraph_property_from(self, ppr, style_id, tag, attr_key):
        value = _child_val(ppr, tag, attr_key)
        if value is not None:
            return value
        pprs = self._ppr_chains.get(style_id)
        if pprs is None:
            self._build_style_cache(style_id)
            pprs = self._ppr_chains[style_id]
        for element in pprs:
            value = _child_val(element, tag, attr_key)
            if value is not None:
                return value
        return None

    def paragraph_property(self, paragraph, path, attr):
        ppr = paragraph.find(W_PPR)
        style_id = _child_val(ppr, W_PSTYLE) or self.default_paragraph
        if path.startswith("w:") and "/" not in path and "[" not in path:
            return self.paragraph_property_from(ppr, style_id, W + path[2:], W + attr)
        pprs = self._ppr_chains.get(style_id)
        if pprs is None:
            self._build_style_cache(style_id)
            pprs = self._ppr_chains[style_id]
        for element in (ppr,) + pprs:
            value = val(element, path, attr)
            if value is not None:
                return value
        return None

    def run_property(self, paragraph, run, path, attrs):
        ppr = paragraph.find(W_PPR)
        pstyle = _child_val(ppr, W_PSTYLE) or self.default_paragraph
        rpr = run.find(W_RPR)
        rstyle = _child_val(rpr, W_RSTYLE)
        if rstyle not in self._rpr_chains:
            self._build_style_cache(rstyle)
        if pstyle not in self._rpr_chains:
            self._build_style_cache(pstyle)
        levels = ((rpr,) if rpr is not None else ()) + self._rpr_chains[rstyle] + self._rpr_chains[pstyle]
        if self.rpr_default is not None:
            levels = levels + (self.rpr_default,)
        for element in levels:
            for attr in attrs:
                value = val(element, path, attr)
                if value is not None:
                    return attr, value
        return None, None

    def font_from(self, rpr, pstyle):
        if rpr is not None:
            found, value = self._font_in_rpr(rpr)
            if found:
                return value
            rstyle = _child_val(rpr, W_RSTYLE)
            if rstyle is not None:
                if rstyle not in self._char_font_cache:
                    self._char_font_cache[rstyle] = self._font_in_levels(self._run_chain(rstyle, False))
                found, value = self._char_font_cache[rstyle]
                if found:
                    return value
        if pstyle not in self._para_font_cache:
            found, value = self._font_in_levels(self._run_chain(pstyle, True))
            self._para_font_cache[pstyle] = value if found else "Times New Roman"
        return self._para_font_cache[pstyle]

    def size_from(self, rpr, pstyle):
        if rpr is not None:
            found, value = self._size_in_rpr(rpr)
            if found:
                return value
            rstyle = _child_val(rpr, W_RSTYLE)
            if rstyle is not None:
                if rstyle not in self._char_size_cache:
                    self._char_size_cache[rstyle] = self._size_in_levels(self._run_chain(rstyle, False))
                found, value = self._char_size_cache[rstyle]
                if found:
                    return value
        if pstyle not in self._para_size_cache:
            found, value = self._size_in_levels(self._run_chain(pstyle, True))
            self._para_size_cache[pstyle] = value if found else 10.0
        return self._para_size_cache[pstyle]

    def font(self, paragraph, run):
        ppr = paragraph.find(W_PPR)
        pstyle = _child_val(ppr, W_PSTYLE) or self.default_paragraph
        return self.font_from(run.find(W_RPR), pstyle)

    def size(self, paragraph, run):
        ppr = paragraph.find(W_PPR)
        pstyle = _child_val(ppr, W_PSTYLE) or self.default_paragraph
        return self.size_from(run.find(W_RPR), pstyle)


def word_checks(path):
    result = {}
    try:
        archive = ZipFile(path)
    except BadZipFile:
        return result
    with archive:
        try:
            document = ET.fromstring(archive.read("word/document.xml"))
        except (BadZipFile, KeyError, ET.ParseError):
            return result
        archive_names = set(archive.namelist())
        styles = WordStyles(archive, archive_names)
        body = document.find(W_BODY)
        paragraphs = [p for p in body if p.tag == W_P]  # tables are excluded from body text checks
        texts = [text_of(p).strip() for p in paragraphs]
        label = next((i for i, t in enumerate(texts) if REFERENCE_LABEL.match(t)), None)
        end = label if label is not None else len(paragraphs)
        body_index = [i for i in range(end) if len(words(texts[i])) >= BODY_MIN_WORDS]
        if not body_index:
            return result

        # Resolve each body paragraph's direct pPr and style ID once outside the per-run and spacing loops.
        para_meta = {}
        chars, fonts, sizes, justified = 0, Counter(), Counter(), 0
        for i in body_index:
            paragraph = paragraphs[i]
            ppr = paragraph.find(W_PPR)
            pstyle = _child_val(ppr, W_PSTYLE) or styles.default_paragraph
            para_meta[i] = (ppr, pstyle)
            alignment = styles.paragraph_property_from(ppr, pstyle, W_JC, W_VAL) or "left"
            is_justified = alignment in ("both", "distribute")
            for run in paragraph.iter(W_R):
                n = len(text_of(run).strip())
                if not n:
                    continue
                rpr = run.find(W_RPR)
                chars += n
                fonts[(styles.font_from(rpr, pstyle) or "").strip()] += n
                sizes[styles.size_from(rpr, pstyle)] += n
                if is_justified:
                    justified += n
        if chars:
            result["times_new_roman_share"] = sum(n for f, n in fonts.items() if "times new roman" in f.lower()) / chars
            result["size_12_share"] = sum(n for s, n in sizes.items() if abs(s - 12) < 0.26) / chars
            result["justified_share"] = justified / chars
            result["times_new_roman"] = result["times_new_roman_share"] >= SHARE
            result["size_12"] = result["size_12_share"] >= SHARE
            result["justified"] = result["justified_share"] >= SHARE

        single = []
        for i in body_index:
            ppr, pstyle = para_meta[i]
            rule = styles.paragraph_property_from(ppr, pstyle, W_SPACING, W_LINE_RULE) or "auto"
            line = styles.paragraph_property_from(ppr, pstyle, W_SPACING, W_LINE)
            line = measure(line, auto_line=rule == "auto") if line else 240
            if line is not None:  # an unreadable value leaves that paragraph out of the check
                single.append(line <= (SINGLE_LINE_MAX if rule == "auto" else EXACT_LINE_MAX))
        if single:
            result["single_spacing_share"] = float(np.mean(single))
            result["single_spacing"] = result["single_spacing_share"] >= .75

        def spacing(index, side):
            ppr, pstyle = para_meta[index]
            # Automatic spacing renders as 14 pt, a full skipped line at 12 pt.
            if styles.paragraph_property_from(ppr, pstyle, W_SPACING, W + side + "Autospacing") in ("1", "true", "on"):
                return 280
            return measure(styles.paragraph_property_from(ppr, pstyle, W_SPACING, W + side) or "0")

        gaps = []
        for left, right in zip(body_index, body_index[1:]):
            after, before = spacing(left, "after"), spacing(right, "before")
            empty = any(not texts[k] for k in range(left + 1, right))
            if empty or (after is not None and before is not None):
                gaps.append(empty or max(after, before) >= BLANK_LINE_TWIPS)
        if gaps:
            result["blank_line_share"] = float(np.mean(gaps))
            result["blank_line_between_paragraphs"] = result["blank_line_share"] >= .75

        margins = body.find("w:sectPr/w:pgMar", NS)
        if margins is not None:
            values = [measure(margins.get(W + side, "0")) for side in ["top", "bottom", "left", "right"]]
            if None not in values:
                values = [int(v) for v in values]
                result["margin_min_twips"], result["margin_max_twips"] = min(values), max(values)
                result["one_inch_margins"] = all(MARGIN_TWIPS[0] <= v <= MARGIN_TWIPS[1] for v in values)

        header_text = "\n".join(texts[:body_index[0]])
        for name in archive.namelist():
            if re.match(r"word/header\d*\.xml$", name):
                header_text += "\n" + "\n".join(text_of(p) for p in ET.fromstring(archive.read(name)).iter(W_P))
        found = {key: bool(re.search(pattern, header_text, re.I)) for key, pattern in HEADER_LABELS.items()}
        result["header_fields_found"] = sum(found.values())
        result["header_fields"] = all(found.values())
        result["header_exact_labels"] = all(label_text in header_text for label_text in EXACT_LABELS)

        body_texts = [t for t in texts[:end] if t]  # a title can precede the first body paragraph
        result["section_titles"] = sum(bool(SECTION_TITLE.match(t) or SECTION_TITLE_PREFIX.match(t)) for t in body_texts)
        result["untitled_sections"] = result["section_titles"] == 0

        markers = 0
        for i in range(body_index[0], end):
            for run in paragraphs[i].iter(W_R):
                if run.find(W_ENDNOTE_REF) is not None or run.find(W_FOOTNOTE_REF) is not None:
                    markers += 1
                elif _child_val(run.find(W_RPR), W_VERT_ALIGN) == "superscript" and MARKER.match(text_of(run)):
                    markers += 1
        result["endnote_markers"] = markers
        result["endnotes"] = markers >= MIN_ENDNOTES

        entries = 0
        if label is not None:
            result["references_label_exact"] = texts[label] == "References:"
            entries = sum(len(words(t)) >= 3 for t in texts[label + 1:])
        notes = 0
        for part in ["word/endnotes.xml", "word/footnotes.xml"]:
            if part in archive_names:
                root = ET.fromstring(archive.read(part))
                notes += sum(len(words(text_of(n))) >= 3 for n in root if int(n.get(W + "id", "0")) > 0)
        result["reference_entries"] = max(entries, notes)
        result["references_label"] = label is not None or notes >= MIN_SOURCES
        result["min_sources"] = result["reference_entries"] >= MIN_SOURCES

        pronouns = sum(len(FIRST_PERSON.findall(texts[i])) for i in body_index)
        result["first_person_pronouns"] = pronouns
        result["third_person"] = pronouns == 0
    return result


def normalized(text):
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _joined(text):
    """Page text with ligatures expanded and words split over two lines joined, as MuPDF's TEXT_DEHYPHENATE does."""
    return DEHYPHEN.sub("", (text or "").translate(LIGATURES))


def _header_labels(page, rawdict, clip):
    """Which header fields the text in clip names, from the page's rawdict.

    MuPDF's own clipping tests each glyph's ink, but rawdict holds taller character boxes. So the page is read
    again with the clip only when the line crossing the clip's edge decides a field.
    """
    def found(text):
        return {key for key, pattern in HEADER_LABELS.items() if re.search(pattern, text, re.I)}
    labels = found(_text_in_clip(rawdict, clip))
    if labels != found(_text_in_clip(rawdict, clip, whole=True)):
        labels = found(page.get_text(clip=clip))
    return labels


def _text_in_clip(rawdict, clip, whole=False):
    """Text of the characters whose box touches clip or, with whole, lies entirely above its lower edge."""
    lines_out = []
    for block in rawdict["blocks"]:
        if "lines" not in block:
            continue
        bx0, by0, bx1, by1 = block["bbox"]
        if bx1 <= clip.x0 or bx0 >= clip.x1 or by1 <= clip.y0 or by0 >= clip.y1:
            continue
        for line in block["lines"]:
            parts = []
            for span in line["spans"]:
                for char in span["chars"]:
                    cx0, cy0, cx1, cy1 = char["bbox"]
                    if cx1 > clip.x0 and cx0 < clip.x1 and cy1 > clip.y0 and (cy1 if whole else cy0) < clip.y1:
                        parts.append(char["c"])
            if parts:
                lines_out.append("".join(parts))
    return "\n".join(lines_out)


def emblem_box(page, min_height=20, min_width=15, min_density=.1, rawdict=None):
    """Largest block of non-text ink in the top-right of the page, however it is stored.

    Emblems can be raster images, many small tiles or vector drawings. The corner is rendered at
    1 px per point, text spans are blanked, and nearby ink is joined. Thin rules and borders fail
    the size and density limits.
    """
    import pymupdf
    from scipy import ndimage
    clip = pymupdf.Rect(.55 * page.rect.width, 0, page.rect.width, .2 * page.rect.height)
    pix = page.get_pixmap(clip=clip, dpi=72, alpha=False)
    pixels = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n).copy()
    # Blank visible characters only: line boxes can run under an emblem through trailing spaces.
    data = page.get_text("rawdict", clip=clip) if rawdict is None else rawdict
    for block in data["blocks"]:
        if "lines" not in block:
            continue
        if rawdict is not None:
            bx0, by0, bx1, by1 = block["bbox"]
            if bx1 <= clip.x0 or bx0 >= clip.x1 or by1 <= clip.y0 or by0 >= clip.y1:
                continue
        for line in block["lines"]:
            if rawdict is not None:
                lx0, ly0, lx1, ly1 = line["bbox"]
                if lx1 <= clip.x0 or lx0 >= clip.x1 or ly1 <= clip.y0 or ly0 >= clip.y1:
                    continue
            for span in line["spans"]:
                for char in span["chars"]:
                    if char["c"].isspace():
                        continue
                    if rawdict is not None:
                        cx0, cy0, cx1, cy1 = char["bbox"]
                        if cx1 <= clip.x0 or cx0 >= clip.x1 or cy1 <= clip.y0 or cy0 >= clip.y1:
                            continue
                    x0, y0, x1, y1 = (pymupdf.Rect(char["bbox"]) & clip) - (clip.x0, clip.y0, clip.x0, clip.y0)
                    pixels[max(int(y0) - 1, 0):int(y1) + 2, max(int(x0) - 1, 0):int(x1) + 2] = 255
    ink = pixels.min(axis=2) < 200
    labels, count = ndimage.label(ndimage.binary_dilation(ink, iterations=2))
    best = None
    for index, region in enumerate(ndimage.find_objects(labels), start=1):
        height, width = region[0].stop - region[0].start, region[1].stop - region[1].start
        density = ink[region][labels[region] == index].mean()
        if height >= min_height and width >= min_width and density >= min_density:
            if best is None or height * width > best[0]:
                best = (height * width, region)
    if best is None:
        return None
    rows, cols = best[1]
    return pymupdf.Rect(clip.x0 + cols.start, clip.y0 + rows.start, clip.x0 + cols.stop, clip.y0 + rows.stop)


def extract_pdf_pages(document):
    """Extract raw per-page text, page 0's rawdict, and page 0's image info in one TextPage pass per page."""
    import pymupdf
    raw_pages = []
    rawdict0 = None
    imginfo0 = ()
    for idx, page in enumerate(document):
        if idx == 0:
            tp = page.get_textpage(flags=pymupdf.TEXTFLAGS_RAWDICT)
            raw_pages.append(tp.extractText())
            rawdict0 = tp.extractRAWDICT()
            imginfo0 = tp.extractIMGINFO()
        else:
            raw_pages.append(page.get_text())
    return raw_pages, rawdict0, imginfo0


def pdf_checks(path, sections, *, pdf_cache=None):
    import pymupdf
    result = {}
    owned = pdf_cache is None
    if owned:
        try:
            document = pymupdf.open(path)
        except Exception:
            return result
    else:
        document, raw_pages, rawdict0, imginfo0 = pdf_cache
    try:
        if owned:
            raw_pages, rawdict0, imginfo0 = extract_pdf_pages(document)
        pages = [normalized(_joined(t)) for t in raw_pages]
        result["pdf_pages"] = len(pages)
        tail = normalized(sections.get("resolutions", "")).split()
        end_page = None
        # Find the latest six-word window of the resolutions that the PDF text contains.
        for stop in range(len(tail), max(len(tail) - 40, 5), -1):
            window = " ".join(tail[stop - 6:stop])
            hits = [i for i, page in enumerate(pages) if window in page]
            if hits:
                end_page = hits[-1] + 1
                break
        if end_page:
            result["body_end_page"] = end_page
            result["body_on_first_page"] = end_page == 1
        label_page = next((i + 1 for i, t in enumerate(raw_pages)
                           if any(REFERENCE_LABEL.match(line) for line in t.splitlines())), None)
        if label_page is None:
            # Without a standalone label, locate the first reference entry instead.
            head = normalized(sections.get("references", "")).split()
            for start in range(0, max(len(head) - 6, 0), 3):
                window = " ".join(head[start:start + 6])
                hits = [i for i, page in enumerate(pages) if window in page]
                if hits:
                    label_page = hits[0] + 1
                    break
        if label_page and end_page:
            result["references_start_page"] = label_page
            result["references_after_body"] = label_page > end_page
        if not len(document):
            return result
        first = document[0]
        width, height = first.rect.width, first.rect.height
        result["pdf_header_fields_found"] = len(_header_labels(first, rawdict0, pymupdf.Rect(0, 0, width, .35 * height)))
        images = [pymupdf.Rect(info["bbox"]) & first.rect for info in imginfo0]
        if any(b.width * b.height > .4 * width * height for b in images):
            result["page_is_image"] = True  # a flattened page hides any emblem; leave the check unknown
        else:
            box = emblem_box(first, rawdict=rawdict0)
            result["image_top_right"] = box is not None
            if box is not None:
                result["top_right_image_box"] = [round(v, 1) for v in box]
                result["top_right_image_aspect"] = box.width / max(box.height, 1e-6)
        spans = Counter()
        for block in rawdict0["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    text = "".join(c["c"] for c in span["chars"])
                    if text.strip():
                        spans[span["font"]] += len(text)
        total = sum(spans.values())
        named = sum(n for f, n in spans.items() if not f.startswith("CIDFont"))
        if total and named / total > .5:
            result["pdf_times_share"] = sum(n for f, n in spans.items() if "times" in f.lower()) / total
        return result
    finally:
        if owned:
            document.close()


DESCRIPTIONS = {
    "body_on_first_page": "Four sections end on page 1 (PDF)",
    "references_after_body": "References start on a later page than the body (PDF)",
    "times_new_roman": "Times New Roman for at least 90% of body text (PDF fonts; Word if unnamed)",
    "size_12": "12 pt for at least 90% of body text (Word)",
    "single_spacing": "Single line spacing (Word; matches 13.8 pt PDF line pitch)",
    "blank_line_between_paragraphs": "Empty paragraph or at least 10 pt between body paragraphs (Word)",
    "one_inch_margins": "All margins 1 inch, within 2.5 to 2.6 cm (Word)",
    "justified": "Justified alignment for at least 90% of body text (Word)",
    "header_fields": "Country or role, committee, topic and delegate ID labels (Word or PDF top)",
    "image_top_right": "An emblem in the top-right of page 1, raster or vector (PDF)",
    "untitled_sections": "No section titles such as \"Introduction\" in the body (Word)",
    "endnotes": "At least four endnote markers in the body (Word)",
    "references_label": "A references label or Word endnote list (Word)",
    "min_sources": "At least eight reference entries (Word)",
    "third_person": "No first-person pronouns in the body (Word)",
}


def write_report(output, summary, agreement, rows, penalties, comparison):
    exact = [r for r in rows if isinstance(r.get("header_exact_labels"), bool)]
    lines = ["# Format rules", "",
             "Checks follow the AUBMUNC 2026 Delegates' Position Paper Guide and read the original Word and PDF "
             "files locally. Only measurements and pass/fail values are saved; header text, names and IDs are not.", "",
             "Each paper gets up to 5 points, one per guide area (page layout, typography, header, structure, "
             "references). Each area's point is split equally among its checks. The guide does not assign "
             "points to individual rules, so this weighting is provisional.", "",
             f"On {agreement['papers']} section-cleared papers in {agreement['committees']} committees, the mean "
             f"rule score is {agreement['mean_points']:.2f} of 5, against a mean human format label of "
             f"{agreement['mean_human_format']:.2f}. The within-committee Spearman correlation with the "
             f"grader-corrected human format label is {agreement['mean_spearman']:.3f} "
             f"(95% committee bootstrap {agreement['spearman_low']:.3f} to {agreement['spearman_high']:.3f}).", "",
             "| Check | Rule | Known | Pass rate | Human format gap, pass − fail |",
             "| --- | --- | ---: | ---: | ---: |"]
    for r in summary:
        lines.append(f"| {r['check']} | {DESCRIPTIONS[r['check']]} | {r['known']} | {r['pass_rate']:.0%} | "
                     f"{r['label_gap_pass_minus_fail']:+.2f} |")
    lines += ["", "The gap is the mean within-committee-centered human format label of passing papers minus "
              "failing papers. Checks with few failures (size 12, untitled sections, Times New Roman) have "
              "large but imprecise gaps.", "",
              f"{sum(r['header_exact_labels'] for r in exact)} of {len(exact)} papers use the guide's exact header "
              "labels; the header check also accepts close variants and special-committee role labels.", "",
              "## Penalties fitted to graders", "",
              "`format_points_fitted` starts at 5 and deducts a fixed penalty for each failed check. Penalties "
              "are nonnegative least-squares coefficients of the within-committee human format label on the "
              "within-committee pass/fail indicators. Unknown checks deduct nothing.", "",
              f"Fitted on training committees only and scored on held-out committees ({comparison['folds']} folds, "
              f"{comparison['repeats']} repeats), the mean committee Spearman is {comparison['fitted_spearman']:.3f} "
              f"({comparison['fitted_low']:.3f} to {comparison['fitted_high']:.3f}), against "
              f"{comparison['equal_area_spearman']:.3f} for the equal-area points. The paired difference is "
              f"{comparison['fitted_minus_equal']:+.3f} ({comparison['difference_low']:+.3f} to "
              f"{comparison['difference_high']:+.3f}). The penalties below are refitted on all committees.", "",
              "| Check | Points deducted when failed |", "| --- | ---: |"]
    for check, penalty in sorted(penalties.items(), key=lambda item: -item[1]):
        lines.append(f"| {check} | {penalty:.2f} |")
    lines += ["", f"The mean fitted score is {comparison['mean_points']:.2f} of 5. Penalties set the ranking within "
              "committee; graders' lower average reflects committee leniency and deductions outside these "
              "rules. Penalties for checks with few failures (untitled sections, size 12, Times New Roman) rest "
              "on a handful of papers. A zero penalty means graders gave no detectable extra deduction for that "
              "rule once the others are counted, not that the rule is unimportant.", "",
              "## Validation", "",
              "Word and PDF font detection agree on about 98% of papers with named PDF fonts. Papers passing "
              "the Word single-spacing check render with a 13.8 pt PDF line pitch; failing papers render at "
              "14.5 to 16 pt. Of papers failing the endnote check, most show no superscript markers on PDF page 1. "
              "The emblem check matched a hand review of all 48 papers an image-only check had missed.", "",
              "## Limits", "",
              "The emblem check does not decide whether the emblem is a coat of arms; coat_of_arms.py classifies "
              "it with a local CLIP model for review, and no 2026 paper used a flag. "
              "MLA 9 style and citation validity are not checked. Word's default 8 pt paragraph spacing does not "
              "count as a skipped line. Legacy .doc files are not parsed, so their Word checks are unknown. "
              "Human format grades may also reflect penalties outside this list."]
    (output / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def paper_checks(word, pdf, sections, *, pdf_cache=None):
    """Every check for one paper; Word supplies declared formatting, the PDF what graders saw."""
    row = {}
    if word is not None and Path(word).exists():
        row.update(word_checks(word))
    if pdf is not None and (pdf_cache is not None or Path(pdf).exists()):
        row.update(pdf_checks(pdf, sections, pdf_cache=pdf_cache))
    if "pdf_times_share" in row:
        # The rendered PDF is what graders saw; Word is used only when the PDF fonts are unnamed.
        row["font_source"] = "pdf"
        row["times_new_roman"] = row["pdf_times_share"] >= SHARE
    elif "times_new_roman" in row:
        row["font_source"] = "word"
    if "pdf_header_fields_found" in row:
        # Headers drawn as images or text boxes can be missing from the Word text but visible in the PDF.
        row["header_fields"] = max(row.get("header_fields_found", 0), row["pdf_header_fields_found"]) == 4
    known = [row[c] for c in CHECKS if isinstance(row.get(c), bool)]
    row["checks_known"] = len(known)
    row["checks_passed"] = sum(known)
    row["format_points"] = format_points(row)
    return row


def run(args):
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    candidates = read_jsonl(args.candidates)
    from review_app import manual_check_reasons
    rows = []
    for record in candidates:
        pid = record["paper_id"]
        word = Path(args.word_dir) / f"{pid}.docx"
        pdf = Path(args.pdf_dir) / f"{pid}.pdf"
        row = dict(paper_id=pid, committee=record["committee"], section_cleared=not manual_check_reasons(record),
                   word_available=word.exists(), pdf_available=pdf.exists())
        row.update(paper_checks(word, pdf, record.get("sections") or {}))
        row["format_label"] = record["targets"]["crit5_format"]
        rows.append(row)

    # How each rule relates to the human format grades, within committee.
    scored = [r for r in rows if r["section_cleared"]]
    committees = [r["committee"] for r in scored]
    label = center_by_group([[r["format_label"]] for r in scored], committees)[:, 0]
    x = check_matrix(scored)
    comparison = held_out_comparison(scored, x, label, args.seed)
    penalties = fit_penalties(x, label, committees)
    for row, value in zip(rows, deducted_points(check_matrix(rows), penalties)):
        row["format_points_fitted"] = float(value)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    write_csv(output / "checks.csv", rows, fields)
    write_csv(output / "penalties.csv", [dict(check=c, penalty=float(p)) for c, p in zip(CHECKS, penalties)],
              ["check", "penalty"])
    summary = []
    for check in CHECKS:
        known = [i for i, r in enumerate(scored) if isinstance(r.get(check), bool)]
        passed = [i for i in known if scored[i][check]]
        failed = [i for i in known if not scored[i][check]]
        summary.append(dict(check=check, known=len(known), pass_rate=len(passed) / len(known) if known else float("nan"),
                            label_gap_pass_minus_fail=float(label[passed].mean() - label[failed].mean())
                            if passed and failed else float("nan")))
    points = np.asarray([r["format_points"] for r in scored])
    keep = np.isfinite(points)
    metrics = metrics_by_committee([scored[i] for i in np.flatnonzero(keep)], label[keep], points[keep])
    values = [m["spearman"] for m in metrics]
    low, high = bootstrap_interval(values, args.seed, 10000)
    agreement = dict(papers=int(keep.sum()), committees=len(metrics),
                     mean_spearman=float(np.nanmean(values)), spearman_low=float(low), spearman_high=float(high),
                     mean_points=float(points[keep].mean()),
                     mean_human_format=float(np.mean([r["format_label"] for r in scored])))
    write_csv(output / "rule_summary.csv", summary, list(summary[0]))
    fitted = np.asarray([r["format_points_fitted"] for r in scored])
    comparison["mean_points"] = float(fitted.mean())
    write_report(output, summary, agreement, rows, dict(zip(CHECKS, penalties.tolist())), comparison)
    metadata = dict(guide="AUBMUNC 2026 Delegates' Position Paper Guide", groups=GROUPS,
                    format_points_vs_human_format=agreement, penalties=dict(zip(CHECKS, penalties.tolist())),
                    fitted_penalties_held_out=comparison,
                    thresholds=dict(margin_twips=MARGIN_TWIPS, single_line_max=SINGLE_LINE_MAX,
                                    exact_line_max=EXACT_LINE_MAX, blank_line_twips=BLANK_LINE_TWIPS,
                                    body_min_words=BODY_MIN_WORDS, min_sources=MIN_SOURCES,
                                    min_endnotes=MIN_ENDNOTES, share=SHARE),
                    inputs={args.candidates: hashlib.sha256(Path(args.candidates).read_bytes()).hexdigest()},
                    notes=["Word supplies declared formatting; the PDF supplies rendered page placement and images.",
                           "Header labels are detected locally; no header text, names or IDs are written.",
                           "The top-right emblem is found from rendered ink with text blanked, so raster, tiled and "
                           "vector emblems count; whether it is a coat of arms is reviewed with coat_of_arms.py.",
                           "Unknown checks (missing or legacy files, unmatched text) are left blank and excluded "
                           "from format_points.",
                           "format_points uses equal guide areas; format_points_fitted uses penalties fitted to "
                           "graders, which the guide does not define."])
    (output / "run.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps(agreement, indent=2))
    print(json.dumps(comparison, indent=2))
    print(json.dumps(dict(zip(CHECKS, penalties.round(3).tolist())), indent=2))
    for r in summary:
        print(f"{r['check']:32s} known {r['known']:4d}  pass {r['pass_rate']:.2f}  "
              f"label gap {r['label_gap_pass_minus_fail']:+.2f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", default="artifacts/dataset/candidates.jsonl")
    parser.add_argument("--word-dir", default="data/word")
    parser.add_argument("--pdf-dir", default="data/pdfs")
    parser.add_argument("--output", default="artifacts/format")
    parser.add_argument("--seed", type=int, default=20261029)
    run(parser.parse_args())
