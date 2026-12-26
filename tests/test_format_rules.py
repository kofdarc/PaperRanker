import re
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pymupdf

import numpy as np

from format_rules import CHECKS, NS, deducted_points, emblem_box, fit_penalties, format_points, measure, pdf_checks, \
    word_checks

WNS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
BODY = " ".join(["Spain supports cooperation on universal health coverage across regions"] * 3)
THEME = ('<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:themeElements><a:fontScheme>'
         '<a:majorFont><a:latin typeface="Calibri Light"/><a:cs typeface=""/>'
         '<a:font script="Arab" typeface="Times New Roman"/></a:majorFont>'
         '<a:minorFont><a:latin typeface="Calibri"/></a:minorFont></a:fontScheme></a:themeElements></a:theme>')


def paragraph(text, ppr="", rpr=""):
    return f"<w:p><w:pPr>{ppr}</w:pPr><w:r><w:rPr>{rpr}</w:rPr><w:t xml:space=\"preserve\">{text}</w:t></w:r></w:p>"


def docx(folder, body, styles="", header="Country Name: X\nName of Committee: Y\nName of Topic: Z\nDelegate ID: 1",
         margin=1440):
    path = Path(folder) / "paper.docx"
    head = "".join(paragraph(line) for line in header.splitlines())
    document = (f"<w:document {WNS}><w:body>{head}{body}<w:sectPr><w:pgMar w:top=\"{margin}\" w:bottom=\"1440\" "
                f"w:left=\"1440\" w:right=\"1440\"/></w:sectPr></w:body></w:document>")
    style_xml = (f"<w:styles {WNS}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:asciiTheme=\"minorHAnsi\"/>"
                 f"<w:sz w:val=\"24\"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after=\"160\" "
                 f"w:line=\"278\" w:lineRule=\"auto\"/></w:pPr></w:pPrDefault></w:docDefaults>{styles}</w:styles>")
    with ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)
        archive.writestr("word/styles.xml", style_xml)
        archive.writestr("word/theme/theme1.xml", THEME)
    return path


def compliant_body(gap="<w:spacing w:after=\"0\" w:afterAutospacing=\"1\" w:line=\"240\" w:lineRule=\"auto\"/>"):
    marker = '<w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>i</w:t></w:r>'
    ppr = f'<w:jc w:val="both"/>{gap}'
    font = '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/>'
    body = "".join(f"<w:p><w:pPr>{ppr}</w:pPr><w:r><w:rPr>{font}</w:rPr><w:t>{BODY}</w:t></w:r>{marker}</w:p>"
                   for _ in range(4))
    references = paragraph("References:") + "".join(paragraph(f"Author {i}. Title of a source. 2024.") for i in range(8))
    return body + references


class WordCheckTests(unittest.TestCase):
    def test_compliant_paper_passes_word_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            result = word_checks(docx(folder, compliant_body()))
        for check in ["times_new_roman", "size_12", "single_spacing", "blank_line_between_paragraphs",
                      "one_inch_margins", "justified", "header_fields", "header_exact_labels", "untitled_sections",
                      "endnotes", "references_label", "min_sources", "third_person"]:
            self.assertIs(result[check], True, check)

    def test_word_defaults_fail_spacing_font_and_alignment(self):
        body = "".join(paragraph(BODY + " We support our partners.") for _ in range(4))
        with tempfile.TemporaryDirectory() as folder:
            result = word_checks(docx(folder, body, margin=1800))
        # Defaults: Calibri via the minor theme font, 1.16 line spacing, 8 pt after, left aligned.
        for check in ["times_new_roman", "single_spacing", "blank_line_between_paragraphs", "justified",
                      "one_inch_margins", "endnotes", "references_label", "third_person"]:
            self.assertIs(result[check], False, check)
        self.assertIs(result["size_12"], True)

    def test_complex_script_theme_font_falls_back_to_arabic_entry(self):
        font = '<w:rFonts w:asciiTheme="majorBidi" w:hAnsiTheme="majorBidi"/>'
        body = "".join(paragraph(BODY, rpr=font) for _ in range(4))
        with tempfile.TemporaryDirectory() as folder:
            self.assertIs(word_checks(docx(folder, body))["times_new_roman"], True)

    def test_role_labels_count_for_special_committees(self):
        header = "Role: Judge\nCommittee: ICC\nCase: Z\nDelegate ID: 1"
        with tempfile.TemporaryDirectory() as folder:
            result = word_checks(docx(folder, compliant_body(), header=header))
        self.assertIs(result["header_fields"], True)
        self.assertIs(result["header_exact_labels"], False)

    def test_section_titles_are_detected(self):
        body = paragraph("Introduction") + compliant_body()
        with tempfile.TemporaryDirectory() as folder:
            self.assertIs(word_checks(docx(folder, body))["untitled_sections"], False)

    def test_decimal_line_spacing_is_read_as_the_number_it_means(self):
        # Some exporters write Word's default 278 (1.16 lines, in 240ths) as a floating-point decimal.
        def spacing(line, rule="auto"):
            gap = f'<w:spacing w:after="240" w:line="{line}" w:lineRule="{rule}"/>'
            with tempfile.TemporaryDirectory() as folder:
                return word_checks(docx(folder, "".join(paragraph(BODY, ppr=gap) for _ in range(4))))
        self.assertIs(spacing("278.00000000000006")["single_spacing"], False)
        self.assertIs(spacing("240.00000000000003")["single_spacing"], True)
        self.assertIs(spacing("12pt", "exact")["single_spacing"], True)  # ISO strict unit, 240 twips
        # A unit on an automatic line value has no defined meaning: the check is left unknown.
        self.assertNotIn("single_spacing", spacing("12pt"))
        self.assertIs(spacing("278.00000000000006")["blank_line_between_paragraphs"], True)
        self.assertEqual((measure("278.00000000000006"), measure("1in"), measure("1.5pt", auto_line=True),
                          measure("abc")), (278.00000000000006, 1440, None, None))

    def test_word_styles_caches_chains_and_resolves_inherited_and_character_styles(self):
        styles = (
            '<w:style w:type="paragraph" w:styleId="BasePara" w:default="1">'
            '<w:pPr><w:jc w:val="both"/><w:spacing w:after="240" w:line="240" w:lineRule="auto"/></w:pPr>'
            '<w:rPr><w:rFonts w:ascii="Times New Roman"/><w:sz w:val="24"/></w:rPr></w:style>'
            '<w:style w:type="paragraph" w:styleId="ChildPara"><w:basedOn w:val="BasePara"/></w:style>'
            '<w:style w:type="character" w:styleId="CharTimes">'
            '<w:rPr><w:rFonts w:ascii="Times New Roman"/><w:sz w:val="24"/></w:rPr></w:style>'
        )
        ppr = '<w:pStyle w:val="ChildPara"/>'
        rpr = '<w:rStyle w:val="CharTimes"/>'
        body = "".join(paragraph(BODY, ppr=ppr, rpr=rpr) for _ in range(4))
        with tempfile.TemporaryDirectory() as folder:
            path = docx(folder, body, styles=styles)
            result = word_checks(path)
            with ZipFile(path) as archive:
                from format_rules import WordStyles
                ws = WordStyles(archive)
                self.assertIs(ws.chain("ChildPara"), ws.chain("ChildPara"))
                self.assertEqual(len(ws.chain("ChildPara")), 2)
        for check in ("times_new_roman", "size_12", "single_spacing", "blank_line_between_paragraphs", "justified"):
            self.assertIs(result[check], True, check)

    def test_sizes_are_read_only_from_styles_that_body_text_uses(self):
        for size in ("21.5", "12pt", ""):
            unused = f'<w:style w:type="paragraph" w:styleId="Unused"><w:rPr><w:sz w:val="{size}"/></w:rPr></w:style>'
            with self.subTest(size=size), tempfile.TemporaryDirectory() as folder:
                self.assertEqual(word_checks(docx(folder, compliant_body(), styles=unused))["size_12_share"], 1)
                # A style whose size every run overrides is not read either.
                body = "".join(paragraph(BODY, ppr='<w:pStyle w:val="Unused"/>', rpr='<w:sz w:val="24"/>')
                               for _ in range(4))
                self.assertEqual(word_checks(docx(folder, body, styles=unused))["size_12_share"], 1)
        with tempfile.TemporaryDirectory() as folder:  # used, it is still an error, as it always was
            style = '<w:style w:type="paragraph" w:styleId="Used"><w:rPr><w:sz w:val="12pt"/></w:rPr></w:style>'
            with self.assertRaises(ValueError):
                word_checks(docx(folder, paragraph(BODY, ppr='<w:pStyle w:val="Used"/>'), styles=style))

    def test_empty_size_and_empty_font_mean_words_built_in_defaults(self):
        from format_rules import WordStyles
        styles = ('<w:style w:type="paragraph" w:styleId="Big"><w:rPr><w:rFonts w:ascii="Arial"/><w:sz w:val="40"/>'
                  '</w:rPr></w:style><w:style w:type="character" w:styleId="Empty"><w:rPr><w:rFonts w:ascii=""/>'
                  '<w:sz w:val=""/></w:rPr></w:style>')
        # The empty value counts as declared: it hides the style's Arial 20 pt instead of falling through to it.
        for rpr in ('<w:rFonts w:ascii=""/><w:sz w:val=""/>', '<w:rStyle w:val="Empty"/>'):
            with self.subTest(rpr=rpr), tempfile.TemporaryDirectory() as folder:
                path = docx(folder, paragraph(BODY, ppr='<w:pStyle w:val="Big"/>', rpr=rpr), styles=styles)
                result = word_checks(path)
                self.assertEqual((result["times_new_roman_share"], result["size_12_share"]), (1, 0))
                with ZipFile(path) as archive:
                    resolver = WordStyles(archive)
                    item = ET.fromstring(archive.read("word/document.xml")).findall(".//w:p", NS)[-1]
                    run = item.find("w:r", NS)
                    self.assertEqual((resolver.font(item, run), resolver.size(item, run)), ("Times New Roman", 10.0))


class PdfAndScoreTests(unittest.TestCase):
    def pdf(self, folder, body_pages):
        document = pymupdf.open()
        for index in range(body_pages + 1):
            page = document.new_page()
            if index == 0:
                page.insert_text((72, 60), "Country Name: X\nName of Committee: Y\nName of Topic: Z\nDelegate ID: 1")
            text = "References:\nAuthor. Title. 2024." if index == body_pages else \
                ("the final proposal ends here with funding and oversight" if index == body_pages - 1 else BODY)
            page.insert_text((72, 200), text)
        path = Path(folder) / "paper.pdf"
        document.save(path)
        return path

    def test_body_page_and_references_page(self):
        sections = dict(resolutions="Some words. The final proposal ends here with funding and oversight.")
        with tempfile.TemporaryDirectory() as folder:
            one = pdf_checks(self.pdf(folder, 1), sections)
            two = pdf_checks(self.pdf(folder, 2), sections)
        self.assertEqual((one["body_on_first_page"], one["references_after_body"]), (True, True))
        self.assertEqual((two["body_end_page"], two["body_on_first_page"]), (2, False))
        self.assertEqual(one["pdf_header_fields_found"], 4)
        self.assertIs(one["image_top_right"], False)

    def test_emblem_detected_however_stored_but_not_text_or_rules(self):
        documents = [pymupdf.open(), pymupdf.open()]
        vector, text_only = [d.new_page() for d in documents]
        vector.draw_circle((540, 70), 30, color=(.8, .1, .1), fill=(.9, .7, .1))  # a vector emblem
        for page in [vector, text_only]:
            page.insert_text((340, 60), "Name of Committee: World Health Organization (WHO)")
            page.draw_line((340, 120), (580, 120), color=(0, 0, 0), width=.5)  # a thin header rule
        box = emblem_box(vector)
        self.assertIsNotNone(box)
        self.assertTrue(505 <= box.x0 <= 512 and 568 <= box.x1 <= 575)
        self.assertIsNone(emblem_box(text_only))
        rawdict_vec = vector.get_textpage(flags=pymupdf.TEXTFLAGS_TEXT).extractRAWDICT()
        rawdict_txt = text_only.get_textpage(flags=pymupdf.TEXTFLAGS_TEXT).extractRAWDICT()
        self.assertEqual(emblem_box(vector, rawdict=rawdict_vec), box)
        self.assertIsNone(emblem_box(text_only, rawdict=rawdict_txt))

    def test_pdf_checks_builds_one_textpage_per_page_and_matches_cache(self):
        from unittest import mock
        from format_rules import extract_pdf_pages
        sections = dict(resolutions="Some words. The final proposal ends here with funding and oversight.")
        with tempfile.TemporaryDirectory() as folder:
            path = self.pdf(folder, 1)  # 2 pages total
            real_get_tp = pymupdf.Page.get_textpage
            calls = []

            def counting_tp(page_self, *args, **kwargs):
                calls.append(page_self.number)
                return real_get_tp(page_self, *args, **kwargs)

            with mock.patch.object(pymupdf.Page, "get_textpage", counting_tp):
                standalone = pdf_checks(path, sections)
            self.assertEqual(len(calls), 2)
            with pymupdf.open(path) as doc:
                raw_pages, rawdict0, imginfo0 = extract_pdf_pages(doc)
                cached = pdf_checks(path, sections, pdf_cache=(doc, raw_pages, rawdict0, imginfo0))
            self.assertEqual(standalone, cached)

    def test_superscript_letter_markers_do_not_join_the_word_before(self):
        from format_rules import _joined, normalized
        self.assertEqual(normalized(_joined("policy\u2071 co-\noperation \ufb01nance\u1d5b")), "policy cooperation finance")

    def test_header_line_crossing_the_clip_edge_is_read_as_mupdf_clips_it(self):
        from format_rules import HEADER_LABELS, _header_labels, _text_in_clip, extract_pdf_pages
        document = pymupdf.open()
        page = document.new_page()
        page.insert_text((72, 60), "Country: X    Committee: Y")
        page.insert_text((72, 300), "Topic: Z")
        rawdict = extract_pdf_pages(document)[1]
        x0, y0, x1, y1 = page.get_text("words")[-1][:4]
        seen = set()
        for step in range(-2, 24):
            clip = pymupdf.Rect(0, 0, page.rect.width, y0 + step * (y1 - y0) / 20)
            text = page.get_text(clip=clip)
            expected = {key for key, pattern in HEADER_LABELS.items() if re.search(pattern, text, re.I)}
            self.assertEqual(_header_labels(page, rawdict, clip), expected)
            seen.add(("topic" in expected, "Topic" in _text_in_clip(rawdict, clip)))
        # The sweep must include a position where the character boxes alone would give the wrong answer.
        self.assertEqual(seen, {(False, False), (False, True), (True, True)})

    def test_points_average_known_checks_within_groups(self):
        row = dict(body_on_first_page=True, references_after_body=False, header_fields=True, image_top_right=True,
                   untitled_sections=True, endnotes=True, third_person=True, references_label=True, min_sources=True)
        # Typography unknown: four groups remain, page layout scores half a point.
        self.assertAlmostEqual(format_points(row), 5 * 3.5 / 4)

    def test_penalties_recover_grader_deductions_within_committee(self):
        rng = np.random.default_rng(0)
        x = (rng.random((200, len(CHECKS))) > .3).astype(float)
        committees = [f"C{i % 4}" for i in range(200)]
        lenient = np.asarray([2.0 * (i % 4) for i in range(200)])  # committee leniency must not matter
        a, b = CHECKS.index("justified"), CHECKS.index("endnotes")
        label = lenient + 1.0 * x[:, a] + 0.5 * x[:, b]
        penalties = fit_penalties(x, label, committees)
        self.assertAlmostEqual(penalties[a], 1.0, places=6)
        self.assertAlmostEqual(penalties[b], 0.5, places=6)
        self.assertAlmostEqual(np.delete(penalties, [a, b]).max(), 0.0, places=6)

    def test_unknown_checks_deduct_nothing(self):
        penalties = np.full(len(CHECKS), .5)
        x = np.ones((2, len(CHECKS)))
        x[0, 0], x[1, 0] = np.nan, 0
        np.testing.assert_allclose(deducted_points(x, penalties), [5, 4.5])


if __name__ == "__main__":
    unittest.main()
