"""Local Word-first text extraction, redaction, sectioning, and label joins."""
import argparse
from collections import Counter
import hashlib
import io
import json
import logging
from pathlib import Path
import re
import shutil
import unicodedata
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from papergrader import CRITERIA, read_csv, write_csv

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
SECTIONS = ['introduction', 'national', 'international', 'resolutions', 'references', 'unassigned']
HEADING_PATTERNS = {
    'introduction': r'introduction|background|overview|issue background|background of (?:the )?(?:issue|topic)',
    'national': r'national (?:position|policy|policies|actions?)|country(?:\x27s)? (?:position|policy)|domestic (?:policy|actions?)',
    'international': r'international (?:position|policy|actions?|efforts)|past international actions?|international community',
    'resolutions': r'(?:proposed |possible |suggested )?(?:solutions|resolutions)|recommendations|proposals|future actions?',
    'references': r'references|bibliography|works cited|sources',
}
CUES = {
    'national': re.compile(r'\b(?:our country|our nation|domestically|domestic policy|national polic\w*|'
                           r'national legislation|government has|has implemented|constitution)\b', re.I),
    'international': re.compile(r'\b(?:united nations|international community|security council|general assembly|'
                                r'treat(?:y|ies)|convention|international cooperation|resolution \d|global efforts)\b', re.I),
    'resolutions': re.compile(r'\b(?:proposes?|recommends?|calls? (?:for|on)|urges?|should|must|'
                              r'we suggest|we propose|proposed solutions?|it is essential to)\b', re.I),
}


def normalize(text):
    text = unicodedata.normalize('NFKC', text).replace('\u00ad', '')
    text = text.replace('\xa0', ' ').replace('\r\n', '\n').replace('\r', '\n')
    return '\n\n'.join(re.sub(r'[ \t]+', ' ', p).strip()
                       for p in re.split(r'\n\s*\n', text) if p.strip())


def words(text):
    return re.findall(r"\b[^\W\d_]+(?:['’-][^\W\d_]+)*\b", text, flags=re.UNICODE)


def digest(content):
    return hashlib.sha256(content).hexdigest()


def paragraph_text(node):
    parts = []
    def visit(element):
        # Deleted tracked changes and field instructions are not visible body text.
        if element.tag in (W + 'del', W + 'instrText'):
            return
        if element.tag == W + 't':
            parts.append(element.text or '')
        elif element.tag in (W + 'tab', W + 'br', W + 'cr'):
            parts.append(' ' if element.tag == W + 'tab' else '\n')
        else:
            for child in element:
                visit(child)
    visit(node)
    return ''.join(parts).strip()


def extract_docx(path):
    """Preserve body/table paragraph order; exclude headers, footers and metadata."""
    with ZipFile(path) as package:
        root = ET.fromstring(package.read('word/document.xml'))
        body = root.find(W + 'body')
        if body is None:
            raise ValueError('missing_word_body')
        paragraphs = []
        def walk(node):
            if node.tag == W + 'del':
                return
            if node.tag == W + 'p':
                value = paragraph_text(node)
                if value:
                    paragraphs.append(value)
            else:
                for child in node:
                    walk(child)
        walk(body)
        notes = []
        for name in ['word/footnotes.xml', 'word/endnotes.xml']:
            if name not in package.namelist():
                continue
            for note in ET.fromstring(package.read(name)):
                if int(note.attrib.get(W + 'id', '0')) <= 0:
                    continue
                for paragraph in note.iter(W + 'p'):
                    value = paragraph_text(paragraph)
                    if value:
                        notes.append(value)
        if notes:
            paragraphs.extend(['References', *notes])
        excluded_parts = sum(bool(re.fullmatch(r'word/(?:header|footer)\d+\.xml', name))
                             for name in package.namelist())
    return normalize('\n\n'.join(paragraphs)), excluded_parts


class EncryptedPdfError(RuntimeError):
    """The PDF needs a password to be opened, so its text cannot be read."""


def open_pdf(path):
    """Open a PDF with PyMuPDF, refusing a file that needs a password or that is damaged."""
    import pymupdf
    document = pymupdf.open(path, filetype='pdf')
    try:
        if not document.is_pdf:
            raise pymupdf.FileDataError('not a PDF')
        if document.needs_pass:
            raise EncryptedPdfError('the PDF needs a password')
        refuse_repaired(document, path)
    except Exception:
        document.close()
        raise
    return document


def _repaired_pdf_passes_second_opinion(path, page_count):
    """For a PDF MuPDF marked as repaired, accept it only if it ends with %%EOF and pypdf reads all pages."""
    try:
        with open(path, 'rb') as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - 2048))
            tail = fh.read()
        if b'%%EOF' not in tail:
            return False
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        if len(reader.pages) == 0 or (page_count and len(reader.pages) != page_count):
            return False
        for page in reader.pages:
            page.extract_text()
        return True
    except Exception:
        return False


def refuse_repaired(document, path=None):
    """MuPDF rebuilds a cut-off PDF without an error and returns the pages that survived, so the paper would
    be graded on part of its text. It can also start a repair while pages are read: call this after reading too.
    If MuPDF flagged a repair, ask pypdf + an %%EOF tail check for a second opinion so genuinely truncated files
    are still rejected while intact PDFs with a minor xref quirk continue to grade."""
    import pymupdf
    if document.is_repaired:
        if path is not None and _repaired_pdf_passes_second_opinion(path, len(document)):
            return
        raise pymupdf.FileDataError('the PDF is damaged: MuPDF had to repair it')


def extract_pdf(path):
    import pymupdf
    pymupdf.TOOLS.reset_mupdf_warnings()
    previous_errors = pymupdf.TOOLS.mupdf_display_errors()
    pymupdf.TOOLS.mupdf_display_errors(False)
    try:
        with open_pdf(path) as document:
            pages = [page.get_text() for page in document]
            refuse_repaired(document, path)
            warnings = pymupdf.TOOLS.mupdf_warnings(reset=True)
            return normalize('\n\n'.join(pages)), len(pages), len(warnings.splitlines()) if warnings else 0
    except pymupdf.mupdf.FzErrorBase as error:  # such as a broken page tree
        raise pymupdf.FileDataError(f'the PDF is damaged: {error}') from error
    finally:
        pymupdf.TOOLS.mupdf_display_errors(previous_errors)


class Redactor:
    def __init__(self, key_rows):
        names = set()
        self.single_names = {}
        for row in key_rows:
            first, last = row.get('first_name', '').strip(), row.get('last_name', '').strip()
            if first and last:
                name = normalize(first + ' ' + last)
                names.add(name)
                folded = ''.join(c for c in unicodedata.normalize('NFKD', name) if not unicodedata.combining(c))
                names.add(folded)
                names.add(normalize(last + ', ' + first))
            self.single_names[row['paper_id']] = [v for v in [first, last] if len(v) >= 3]
        escaped = [re.escape(name).replace(r'\ ', r'\s+') for name in sorted(names, key=len, reverse=True)]
        self.names = re.compile(r'(?<!\w)(?:' + '|'.join(escaped) + r')(?!\w)', re.I) if escaped else None
        self.email = re.compile(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}')
        # Delegate identifiers are eight digits. Flag all isolated eight-digit numbers.
        self.identifier = re.compile(r'(?<!\w)\d{8}(?!\w)')
        self.phone = re.compile(r'(?<!\w)\+\d[\d ()-]{6,}\d(?!\w)')
        self.metadata = re.compile(
            r'^\s*(?:(?:delegate|student|full|first|last)\s+name|name|delegate(?:\s+id)?|'
            r'student\s+id|id(?:\s+number)?|school|institution|university|email|e-mail|phone|'
            r'author|prepared\s+by|written\s+by|submitted\s+by)\s*[:：]\s*.*$', re.I)

    def redact(self, text, paper_id=''):
        text, counts = normalize(text), Counter()
        lines = []
        for line in text.splitlines():
            if len(line) < 300 and self.metadata.fullmatch(line):
                counts['personal_metadata_lines'] += 1
                # Remove the whole line rather than preserving an identifying value.
                continue
            lines.append(line)
        text = '\n'.join(lines)
        for name, pattern, replacement in [
                ('known_names', self.names, '[PERSON]'), ('emails', self.email, '[EMAIL]'),
                ('delegate_ids', self.identifier, '[ID]'), ('phones', self.phone, '[PHONE]')]:
            if pattern:
                text, counts[name] = pattern.subn(replacement, text)
        # Names alone in a short header line may omit the other part of the name.
        for token in self.single_names.get(paper_id, []):
            pattern = re.compile(r'^\s*' + re.escape(token) + r'\s*$', re.I | re.M)
            text, found = pattern.subn('[PERSON]', text)
            counts['standalone_header_names'] += found
        return normalize(text), dict(counts)

    def remaining_known_identity(self, text):
        return bool((self.names and self.names.search(text)) or self.email.search(text) or self.identifier.search(text))


def identify_heading(text):
    title = text.strip().strip(':：.- ')
    title = re.sub(r'^(?:(?:section|part)\s+)?(?:[IVX]+|\d+)[.)\s:-]+', '', title, flags=re.I)
    if len(words(title)) > 10:
        return None
    return next((section for section, pattern in HEADING_PATTERNS.items()
                 if re.fullmatch(pattern, title, flags=re.I)), None)


def split_sections(text):
    """Use the user's fixed rubric order and exclude a separate bibliography."""
    from sectioning import split_ordered
    return split_ordered(text)


def quality_flags(text):
    tokens = words(text)
    flags = []
    if len(tokens) < 100:
        flags.append('short_text')
    if len(tokens) > 2000:
        flags.append('long_text')
    if '\ufffd' in text or any(ord(c) < 32 and c not in '\n\t' for c in text):
        flags.append('broken_characters')
    if not tokens:
        flags.append('empty_text')
    return flags


def compare_texts(word, pdf):
    a, b = [w.casefold() for w in words(word)], [w.casefold() for w in words(pdf)]
    if not a or not b:
        return None, None
    ca, cb = Counter(a), Counter(b)
    overlap = sum((ca & cb).values()) / min(len(a), len(b))
    ratio = min(len(a), len(b)) / max(len(a), len(b))
    return round(overlap, 4), round(ratio, 4)


def build(args):
    out, data = Path(args.output), Path(args.data)
    papers = read_csv(data / 'papers.csv')
    labels = read_csv(args.labels)
    lookup = {row['paper_id']: row for row in labels}
    assert len(lookup) == len(labels), 'Duplicate label IDs'
    assert {p['paper_id'] for p in papers} == set(lookup), 'Paper/label cohorts do not match'
    key = Path(args.identity_key).resolve()
    if key.is_relative_to(Path.cwd().resolve()):
        raise ValueError('Identity key must remain outside the project')
    key_rows = read_csv(key)
    assert {p['paper_id'] for p in papers} <= {p['paper_id'] for p in key_rows}, 'Identity key incomplete'
    redactor = Redactor(key_rows)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'text').mkdir(exist_ok=True)
    decisions = {}
    decision_path = out / 'review_decisions.csv'
    if decision_path.is_file():
        decisions = {row['paper_id']: row for row in read_csv(decision_path)}
    records, manifest, review_template = [], [], []
    redaction_counts = Counter()
    with (out / 'candidates.jsonl').open('w', encoding='utf-8') as candidates, \
            (out / 'training_ready.jsonl').open('w', encoding='utf-8') as ready:
        for i, paper in enumerate(papers):
            pid = paper['paper_id']
            if not re.fullmatch(r'P\d+', pid):
                raise ValueError('Unsafe paper ID')
            # Only .docx is accepted; the two 2026 .doc files were converted once (artifacts/backups/legacy_doc).
            word_path = data / 'word' / (pid + '.docx')
            word_path = word_path if word_path.is_file() else None
            pdf_path = data / 'pdfs' / (pid + '.pdf')
            errors, raw_word, raw_pdf, header_parts = [], '', '', 0
            source_kind = 'docx'
            try:
                if word_path is None:
                    raise FileNotFoundError('word_missing')
                raw_word, header_parts = extract_docx(word_path)
            except Exception as exc:
                errors.append('word_' + type(exc).__name__)
            pages, warnings = 0, 0
            try:
                raw_pdf, pages, warnings = extract_pdf(pdf_path)
            except Exception as exc:
                errors.append('pdf_' + type(exc).__name__)
            word_text, word_counts = redactor.redact(raw_word, pid)
            pdf_text, pdf_counts = redactor.redact(raw_pdf, pid)
            # Fallback only for unusably short Word extraction, never blend versions.
            use_word = len(words(word_text)) >= 50 or len(words(pdf_text)) < 50
            text = word_text if use_word else pdf_text
            if not use_word:
                source_kind = 'pdf_fallback'
            counts = word_counts if use_word else pdf_counts
            redaction_counts.update(counts)
            flags = quality_flags(text) + errors
            if source_kind == 'pdf_fallback':
                flags.append('word_extraction_unusable')
            overlap, ratio = compare_texts(word_text, pdf_text)
            if overlap is not None and (overlap < .65 or ratio < .60):
                flags.append('word_pdf_mismatch')
            if not raw_pdf.strip():
                flags.append('pdf_text_unavailable')
            sections, section_method, section_counts = split_sections(text)
            missing = [name for name in SECTIONS[:4] if not sections[name].strip()]
            if missing:
                flags.append('missing_rubric_sections')
            if section_method != 'headings':
                flags.append('heuristic_sections')
            remaining_identity = redactor.remaining_known_identity(text)
            if remaining_identity:
                flags.append('known_identity_remaining')
            text_hash = digest(text.encode('utf-8'))
            decision = decisions.get(pid, {})
            reviewed = (decision.get('text_sha256') == text_hash and all(
                decision.get(name, '').strip().casefold() in ('yes', 'true', '1')
                for name in ['privacy_reviewed', 'sections_reviewed', 'quality_reviewed']))
            training_ready = bool(text.strip()) and not remaining_identity and reviewed
            target = lookup[pid]
            if target['committee'] != paper['committee']:
                raise ValueError('Committee mismatch in label join')
            record = dict(paper_id=pid, committee=paper['committee'], source=source_kind,
                          text=text, sections=sections, section_method=section_method,
                          section_diagnostics=section_counts, quality_flags=sorted(set(flags)),
                          redactions=counts, text_sha256=text_hash,
                          n_grades=int(target['n_grades']), weight=float(target['weight']),
                          targets={c: float(target[c]) for c in CRITERIA + ['total']},
                          privacy_status='reviewed' if reviewed else 'needs_review',
                          training_ready=training_ready)
            candidates.write(json.dumps(record, ensure_ascii=False) + '\n')
            if training_ready:
                ready.write(json.dumps(record, ensure_ascii=False) + '\n')
            (out / 'text' / (pid + '.txt')).write_text(text, encoding='utf-8')
            manifest.append(dict(paper_id=pid, source=source_kind, words=len(words(text)),
                paragraphs=len(re.split(r'\n\s*\n', text)) if text else 0,
                pdf_pages=pages, pdf_parser_warnings=warnings, excluded_header_footer_parts=header_parts,
                word_pdf_token_overlap=overlap, word_pdf_length_ratio=ratio,
                section_method=section_method, missing_sections=';'.join(missing),
                quality_flags=';'.join(sorted(set(flags))), redaction_count=sum(counts.values()),
                text_sha256=text_hash, privacy_status=record['privacy_status'], training_ready=training_ready,
                word_sha256=digest(word_path.read_bytes()) if word_path else '',
                pdf_sha256=digest(pdf_path.read_bytes()) if pdf_path.is_file() else ''))
            review_template.append(dict(paper_id=pid, text_sha256=text_hash,
                privacy_reviewed='', sections_reviewed='', quality_reviewed='', notes=''))
            records.append(record)
            if (i + 1) % 50 == 0 or i + 1 == len(papers):
                print(f'Processed {i+1}/{len(papers)} papers', flush=True)
    write_csv(out / 'manifest.csv', manifest, list(manifest[0]))
    # Never overwrite a human's existing decisions; refresh hashes in a separate template.
    write_csv(out / 'review_template.csv', review_template, list(review_template[0]))
    if not decision_path.exists():
        shutil.copy2(out / 'review_template.csv', decision_path)
    hashes = Counter(r['text_sha256'] for r in records if r['text'].strip())
    duplicate_ids = [dict(paper_id=r['paper_id'], text_sha256=r['text_sha256'])
                     for r in records if hashes[r['text_sha256']] > 1]
    write_csv(out / 'duplicate_texts.csv', duplicate_ids, ['paper_id', 'text_sha256'])
    summary = dict(papers=len(papers), records=len(records),
        sources=dict(Counter(r['source'] for r in records)),
        nonempty_texts=sum(bool(r['text'].strip()) for r in records),
        training_ready=sum(r['training_ready'] for r in records),
        needs_privacy_review=sum(r['privacy_status'] != 'reviewed' for r in records),
        section_methods=dict(Counter(r['section_method'] for r in records)),
        flags=dict(Counter(f for r in records for f in r['quality_flags'])),
        duplicate_text_papers=len(duplicate_ids), redactions=dict(redaction_counts),
        inputs={'papers_sha256': digest((data / 'papers.csv').read_bytes()),
                'labels_sha256': digest(Path(args.labels).read_bytes()),
                'identity_key_sha256': digest(key.read_bytes())},
        notes=['Heuristic sections are provisional; no model-based semantic segmentation.',
               'Known-name redaction cannot guarantee removal of unknown personal information.',
               'Targets are provisional grader-corrected labels, not held-out evaluation targets.',
               'Original source documents and the identity key are unchanged.'])
    (out / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    refresh_sections(out)
    print((out / 'summary.json').read_text(encoding='utf-8'))


def refresh_sections(out):
    """Rebuild section views from existing redacted text without re-reading sources."""
    out = Path(out)
    records = [json.loads(line) for line in (out / 'candidates.jsonl').read_text(encoding='utf-8').splitlines()]
    manifests = read_csv(out / 'manifest.csv')
    manifest = {r['paper_id']: r for r in manifests}
    corrections_path = out / 'manual_corrections.json'
    corrections = json.loads(corrections_path.read_text(encoding='utf-8')) if corrections_path.exists() else {}
    decisions_path = out / 'review_decisions.csv'
    decision_rows = read_csv(decisions_path) if decisions_path.is_file() else []
    decisions = {r['paper_id']: r for r in decision_rows}
    templates, joined, boundary_rows, qa_rows = [], [], [], []
    (out / 'model_text').mkdir(exist_ok=True)
    segmentation_flags = {'heuristic_sections', 'missing_rubric_sections', 'sources_heading_missing',
                          'out_of_order_or_repeated_headings', 'insufficient_section_blocks',
                          'heading_constraints_conflict', 'sentence_boundaries_used',
                          'ambiguous_section_boundaries', 'inferred_multiple_paragraph_boundaries',
                          'sources_unavailable', 'national_international_swapped', 'epigraph_merged',
                          'opening_cue_conflict'}
    for record in records:
        pid = record['paper_id']
        correction = corrections.get(pid)
        manual = bool(correction and all(manifest[pid].get(k, '') == v
                      for k, v in correction['source_hashes'].items()))
        if manual:
            record['text'] = correction['text']
            record['text_sha256'] = digest(record['text'].encode('utf-8'))
            sections = correction['sections']
            method = 'manual_review'
            diagnostics = dict(version='manual-v1', references_boundary='manual',
                               substantive_blocks=sum(bool(sections[s]) for s in SECTIONS[:4]),
                               flags=[], boundaries=[], model_text='\n\n'.join(sections[s] for s in SECTIONS[:4]))
            record['manual_revision'] = correction['revision']
            record['quality_flags'] = [f for f in record['quality_flags'] if f not in
                                      {'broken_characters', 'ocr_text_needs_review', 'correction_source_changed'}]
            record['quality_flags'] += quality_flags(record['text'])
        else:
            sections, method, diagnostics = split_sections(record['text'])
            if correction:
                record['quality_flags'] = sorted(set(record['quality_flags']) | {'correction_source_changed'})
                record.pop('manual_revision', None)
        model_text = diagnostics.pop('model_text')
        (out / 'model_text' / (pid + '.txt')).write_text(model_text, encoding='utf-8')
        section_hash = digest(json.dumps(sections, sort_keys=True, ensure_ascii=False).encode('utf-8'))
        record.update(sections=sections, section_method=method, section_diagnostics=diagnostics,
                      sections_sha256=section_hash, model_text=model_text,
                      model_text_sha256=digest(model_text.encode('utf-8')))
        flags = set(record['quality_flags']) - segmentation_flags
        flags.update(diagnostics['flags'])
        missing = [name for name in SECTIONS[:4] if not sections[name].strip()]
        if method not in {'ordered_headings', 'manual_review'}:
            flags.add('heuristic_sections')
        if missing:
            flags.add('missing_rubric_sections')
        record['quality_flags'] = sorted(flags)
        decision = decisions.get(pid, {})
        reviewed = (decision.get('text_sha256') == record['text_sha256'] and
                    decision.get('sections_sha256') == section_hash and all(
                        decision.get(name, '').strip().casefold() in ('yes', 'true', '1')
                        for name in ['privacy_reviewed', 'sections_reviewed', 'quality_reviewed']))
        record['privacy_status'] = 'reviewed' if reviewed else 'needs_review'
        record['training_ready'] = (bool(record['text'].strip()) and not missing and
                                   not {'known_identity_remaining', 'correction_source_changed'} & flags and reviewed)
        (out / 'text').mkdir(exist_ok=True)
        (out / 'text' / (pid + '.txt')).write_text(record['text'], encoding='utf-8')
        manifest[pid].update(section_method=method, missing_sections=';'.join(missing),
                             quality_flags=';'.join(sorted(flags)), privacy_status=record['privacy_status'],
                             training_ready=record['training_ready'], sections_sha256=section_hash)
        manifest[pid].update(text_sha256=record['text_sha256'], words=len(words(record['text'])))
        manifest[pid].update(model_words=len(words(model_text)),
                             references_boundary=diagnostics['references_boundary'],
                             references_words=len(words(sections['references'])))
        for boundary in diagnostics['boundaries']:
            boundary_rows.append(dict(paper_id=pid, method=method, **boundary))
        qa_rows.append(dict(paper_id=pid, method=method, complete=not bool(missing),
                            references_boundary=diagnostics['references_boundary'],
                            model_words=len(words(model_text)), references_words=len(words(sections['references'])),
                            substantive_blocks=diagnostics['substantive_blocks'],
                            alternative_margin=diagnostics.get('alternative_margin'),
                            flags=';'.join(diagnostics['flags'])))
        templates.append(dict(paper_id=pid, text_sha256=record['text_sha256'], sections_sha256=section_hash,
                              privacy_reviewed='', sections_reviewed='', quality_reviewed='', notes=''))
        joined.append(dict(paper_id=pid, committee=record['committee'], source=record['source'],
            text=record['text'], model_text=model_text, **sections,
            **{'target_' + name: value for name, value in record['targets'].items()},
            n_grades=record['n_grades'], weight=record['weight'], section_method=method,
            privacy_status=record['privacy_status'], training_ready=record['training_ready'],
            text_sha256=record['text_sha256'], sections_sha256=section_hash))
    hashes = Counter(r['text_sha256'] for r in records if r['text'].strip())
    duplicates = [dict(paper_id=r['paper_id'], text_sha256=r['text_sha256'])
                  for r in records if hashes[r['text_sha256']] > 1]
    write_csv(out / 'duplicate_texts.csv', duplicates, ['paper_id', 'text_sha256'])
    for filename, subset in [('candidates.jsonl', records), ('training_ready.jsonl',
                             [r for r in records if r['training_ready']])]:
        with (out / filename).open('w', encoding='utf-8') as handle:
            for record in subset:
                handle.write(json.dumps(record, ensure_ascii=False) + '\n')
    write_csv(out / 'dataset.csv', joined, list(joined[0]))
    write_csv(out / 'manifest.csv', manifests, list(manifests[0]))
    write_csv(out / 'section_boundaries.csv', boundary_rows,
              ['paper_id', 'method', 'section', 'start', 'end', 'blocks', 'evidence'])
    write_csv(out / 'section_qa.csv', qa_rows, list(qa_rows[0]))
    write_csv(out / 'review_template.csv', templates, list(templates[0]))
    # Upgrade an untouched blank review form; never overwrite entered decisions.
    if not decision_rows or not any(row.get(k, '').strip() for row in decision_rows
                                   for k in ['privacy_reviewed', 'sections_reviewed', 'quality_reviewed', 'notes']):
        write_csv(decisions_path, templates, list(templates[0]))
    summary = json.loads((out / 'summary.json').read_text(encoding='utf-8'))
    summary.update(duplicate_text_papers=len(duplicates),
                   section_methods=dict(Counter(r['section_method'] for r in records)),
                   flags=dict(Counter(f for r in records for f in r['quality_flags'])),
                   needs_privacy_review=sum(r['privacy_status'] != 'reviewed' for r in records),
                   training_ready=sum(r['training_ready'] for r in records),
                   complete_section_sets=sum(all(r['sections'][name] for name in SECTIONS[:4]) for r in records),
                   references_boundaries=dict(Counter(r['section_diagnostics']['references_boundary'] for r in records)))
    (out / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')


def recover_ocr(args):
    """Recover empty papers locally; never send document contents to an API."""
    import pymupdf
    from rapidocr_onnxruntime import RapidOCR

    out, data = Path(args.output), Path(args.data)
    key = Path(args.identity_key).resolve()
    if key.is_relative_to(Path.cwd().resolve()):
        raise ValueError('Identity key must remain outside the project')
    summary = json.loads((out / 'summary.json').read_text(encoding='utf-8'))
    if digest(key.read_bytes()) != summary['inputs']['identity_key_sha256']:
        raise ValueError('Identity key changed; rebuild extraction before OCR')
    redactor = Redactor(read_csv(key))
    records = [json.loads(line) for line in (out / 'candidates.jsonl').read_text(encoding='utf-8').splitlines()]
    manifests = read_csv(out / 'manifest.csv')
    manifest = {r['paper_id']: r for r in manifests}
    pending = [r for r in records if not r['text'].strip()]
    if not pending:
        print('No empty papers need OCR.')
        return
    engine = RapidOCR()
    for record in pending:
        pid = record['paper_id']
        source = data / 'pdfs' / (pid + '.pdf')
        if digest(source.read_bytes()) != manifest[pid]['pdf_sha256']:
            raise ValueError('PDF changed; rebuild extraction before OCR')
        pages, confidence = [], []
        with pymupdf.open(source) as document:
            for i, page in enumerate(document):
                pixmap = page.get_pixmap(dpi=200, colorspace=pymupdf.csRGB, alpha=False)
                detected, _ = engine(pixmap.tobytes('png'))
                pages.append('\n'.join(row[1] for row in (detected or [])))
                confidence.extend(float(row[2]) for row in (detected or []))
                print(f'{pid}: OCR page {i+1}/{len(document)}', flush=True)
        text, counts = redactor.redact('\n\n'.join(pages), pid)
        flags = set(record['quality_flags']) - {'empty_text', 'short_text', 'broken_characters'}
        flags.update(quality_flags(text))
        flags.add('ocr_text_needs_review')
        if redactor.remaining_known_identity(text):
            flags.add('known_identity_remaining')
        record.update(text=text, source='pdf_ocr', redactions=counts,
                      text_sha256=digest(text.encode('utf-8')), quality_flags=sorted(flags),
                      privacy_status='needs_review', training_ready=False,
                      ocr_mean_line_confidence=sum(confidence) / len(confidence) if confidence else None)
        manifest[pid].update(source='pdf_ocr', words=len(words(text)),
            paragraphs=len(re.split(r'\n\s*\n', text)) if text else 0,
            redaction_count=sum(counts.values()), text_sha256=record['text_sha256'])
        (out / 'text' / (pid + '.txt')).write_text(text, encoding='utf-8')
    with (out / 'candidates.jsonl').open('w', encoding='utf-8') as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + '\n')
    write_csv(out / 'manifest.csv', manifests, list(manifests[0]))
    redactions = Counter()
    for record in records:
        redactions.update(record['redactions'])
    summary.update(sources=dict(Counter(r['source'] for r in records)),
                   nonempty_texts=sum(bool(r['text'].strip()) for r in records),
                   redactions=dict(redactions))
    (out / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    refresh_sections(out)
    print(f'OCR attempted for {len(pending)} papers; outputs refreshed.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', default='data')
    parser.add_argument('--labels', default='artifacts/prepared/labels.csv')
    parser.add_argument('--identity-key')
    parser.add_argument('--refresh-sections', action='store_true')
    parser.add_argument('--recover-ocr', action='store_true', help='OCR empty records from an existing build')
    parser.add_argument('--ocr-empty', action='store_true', help='OCR empty papers after building')
    parser.add_argument('--output', default='artifacts/dataset')
    args = parser.parse_args()
    if args.recover_ocr:
        if not args.identity_key:
            parser.error('--identity-key is required to redact OCR text')
        recover_ocr(args)
    elif args.refresh_sections:
        refresh_sections(Path(args.output))
    else:
        if not args.identity_key:
            parser.error('--identity-key outside the repo is required for redaction')
        build(args)
        if args.ocr_empty:
            recover_ocr(args)


if __name__ == '__main__':
    main()
