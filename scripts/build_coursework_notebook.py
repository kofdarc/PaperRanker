"""Build the standalone PaperGrader coursework notebook from the project code."""

import ast
from pathlib import Path
from textwrap import dedent

import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]
cells = []


def markdown(source):
    cells.append(nbf.v4.new_markdown_cell(dedent(source).strip()))


def code(source, collapsed=False):
    metadata = {"jupyter": {"source_hidden": True}} if collapsed else {}
    cells.append(nbf.v4.new_code_cell(dedent(source).strip(), metadata=metadata))


def project_code(filename, *names, collapsed=False):
    source = (ROOT / filename).read_text(encoding="utf-8")
    definitions = {}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            definitions[node.name] = node
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    definitions[target.id] = node
    blocks = [ast.get_source_segment(source, definitions[name]) for name in names]
    code(f"# From {filename}\n" + "\n\n".join(blocks), collapsed=collapsed)


markdown("""
# PaperGrader · from position paper to predicted rank

This walkthrough follows the EECE 490/690 workflow. Extract the text and build the feature matrix
(C2), explore the data (C3), fit a supervised regression model (C4), then tune and evaluate it
with whole committees held out (C6).

Open this notebook in Google Colab and choose **Runtime → Run all**. The default uses fictional
papers and grades, generated in the notebook. Its results illustrate the method.
To use your reviewed data, select **reviewed_jsonl** in the settings and upload
`artifacts/dataset/training_ready.jsonl` or a sample in the same format. Select at least **three
committees with three graded papers each**, ideally complete committees. The JSONL includes
reviewed section text and prepared labels. Use only material approved for your Colab session.
""")

code("""
from collections import Counter, defaultdict
import importlib.util
import io
import json
import logging
import math
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unicodedata
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import display
from scipy.linalg import eigh, solve
from scipy.stats import pearsonr, rankdata

for module, package in [("pypdf", "pypdf>=5"), ("pymupdf", "pymupdf==2.2"), ("docx", "python-docx")]:
    if importlib.util.find_spec(module) is None:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", package])

from docx import Document

DATA_MODE = "synthetic"  # @param ["synthetic", "reviewed_jsonl"]
DATA_PATH = ""  # @param {type:"string"}
UPLOAD_NEW_PAPERS = False  # @param {type:"boolean"}

SEED = 20261029
ALPHAS = [0.1, 1, 10, 100, 1000, 10000]
pd.set_option("display.max_columns", 18)
""")

markdown("""
## 1. Extract text and find the rubric sections

PaperGrader reads Word paragraphs in document order and can extract selectable text from PDFs.
It removes recognizable personal metadata before sectioning. The cell below uses a fictional
Word file so you can inspect the extraction safely. For scanned or image-only PDFs, run the
project's local OCR pipeline before exporting a reviewed dataset for this notebook.
""")

project_code("text_pipeline.py", "W", "normalize", "paragraph_text", "extract_docx", "EncryptedPdfError",
             "open_pdf", "refuse_repaired", "extract_pdf",
             "Redactor", collapsed=True)
sectioning = (ROOT / "sectioning.py").read_text(encoding="utf-8")
code("# From sectioning.py\n" + sectioning, collapsed=True)

code("""
def read_document(path):
    readers = {".docx": extract_docx, ".pdf": extract_pdf}
    reader = readers.get(path.suffix.lower())
    if reader is None:
        raise ValueError("Choose a .docx or a PDF with selectable text.")
    text = reader(path)[0]
    if not text.strip():
        raise ValueError("The document has no extractable text. Run OCR locally first.")
    return text


def paper_sections(text):
    redacted, _ = Redactor([]).redact(text)
    sections, _, diagnostics = split_ordered(redacted)
    return sections, diagnostics


SAMPLE_PAPER = {
    "Introduction": "Flooding has disrupted bus service in several river communities.",
    "National Position": "Our country has allocated 10 million dollars to repair roads.",
    "International Action": "The United Nations discussed disaster risk under a regional convention.",
    "Proposed Resolutions": "We recommend establishing an early warning system and publishing quarterly reports.",
    "References": "Regional Flood Observatory. https://example.org/floods",
}

with TemporaryDirectory() as directory:
    example_path = Path(directory) / "example.docx"
    document = Document()
    document.add_paragraph("Delegate Name: Fictional Example")
    for section_title, paragraph in SAMPLE_PAPER.items():
        document.add_heading(section_title, level=1)
        document.add_paragraph(paragraph)
    document.save(example_path)
    example_text = read_document(example_path)

example_sections, example_diagnostics = paper_sections(example_text)
print("Extracted text from the fictional Word file:")
print(example_text)
display(pd.Series({name: text for name, text in example_sections.items() if text}, name="Section text"))
""")

markdown("""
## 2. Compute the 15 features for one paper

Read `extract_features()` below. It counts words in each section, computes measurements over the
whole body, then counts words, URLs and lines in the references. Each returned dictionary becomes a
row in **X**, the feature matrix. The **target y** comes from the human grades.
""")

project_code("baselines.py", "SECTION_NAMES", "WORD_RE", "SENTENCE_RE", "URL_RE", "TREATY_RE",
             "UN_RE", "PROPOSAL_RE", "words", "lexical_diversity", "extract_features")
code("""
example_features = extract_features({"sections": example_sections})
display(pd.Series(example_features, name="Value").to_frame())
""")

markdown("""
## 3. Build the dataset and adjust for grader leniency

The demo generates six committees with 12 fictional papers each and two or three grades per paper.
Grades depend partly on the constructed differences between the papers, plus grader effects and
noise. For each criterion the project estimates a paper effect and a grader offset within the
committee. It then shrinks estimates from papers with fewer grades a little more toward the
committee's average. For a reviewed export, PaperGrader has already prepared these targets.
""")

project_code("papergrader.py", "CRITERIA", "DEFAULT_MAX", "fit_offsets", collapsed=True)
project_code("baselines.py", "TARGETS")

code(r"""
NATIONAL_DETAILS = [
    "The transport ministry mapped the crossings affected by seasonal floods.",
    "Regional agencies maintain shelters and run annual evacuation drills.",
    "The government publishes quarterly estimates of service disruption.",
]
INTERNATIONAL_DETAILS = [
    "The General Assembly encouraged regional cooperation on preparedness.",
    "UNESCO and local researchers collected historical observations.",
    "The convention asks members to share hydrological data.",
]
RESOLUTION_DETAILS = [
    "We propose that local agencies publish warnings in three languages.",
    "We recommend training volunteer teams to staff evacuation centers.",
    "We call upon regional partners to fund shared monitoring stations.",
    "We urge the working group to publish annual implementation reports.",
    "We propose an independent review of the warning system after 12 months.",
]


def synthetic_inputs(seed):
    rng = np.random.default_rng(seed)
    papers, raw_grades = [], []
    for committee_number in range(1, 7):
        committee = f"Demo committee {committee_number}"
        for paper_number in range(1, 13):
            paper_id = f"D{committee_number}-{paper_number:02d}"
            national, international = rng.integers(0, 4, size=2)
            proposals = rng.integers(0, 6)
            sections = dict(SAMPLE_PAPER)
            for title, options, count in [
                ("National Position", NATIONAL_DETAILS, national),
                ("International Action", INTERNATIONAL_DETAILS, international),
                ("Proposed Resolutions", RESOLUTION_DETAILS, proposals),
            ]:
                additions = rng.choice(options, size=count, replace=False)
                sections[title] = " ".join([sections[title], *additions])
            text = "\n\n".join(f"{title}\n\n{paragraph}" for title, paragraph in sections.items())
            papers.append({"paper_id": paper_id, "committee": committee, "sections": paper_sections(text)[0]})

            base = np.array([10, 11 + national, 10 + international, 17 + 2.3 * proposals, 4])
            for grader, offset in [("A", -0.9), ("B", 0.0), ("C", 0.9)]:
                if grader == "C" and paper_number % 3 == 0:
                    continue
                grades = np.clip(base + offset + rng.normal(0, 1.4, len(CRITERIA)), 0, DEFAULT_MAX)
                raw_grades.append({"paper_id": paper_id, "committee": committee, "grader_id": grader,
                                   **dict(zip(CRITERIA, grades))})
    return papers, raw_grades


def prepare_demo_labels(papers, raw_grades):
    by_committee = defaultdict(list)
    for row in raw_grades:
        by_committee[row["committee"]].append((row, [row[criterion] for criterion in CRITERIA]))

    targets, weights, offsets = {}, {}, []
    for committee, grades in by_committee.items():
        paper_ids, graders, estimates, _, count = fit_offsets(grades)
        assert count == 1, f"Demo grading graph for {committee} is disconnected."
        counts = Counter(row["paper_id"] for row, _ in grades)
        paper_mean = estimates[:len(paper_ids)].mean(axis=0)
        for index, paper_id in enumerate(paper_ids):
            weight = counts[paper_id] / (counts[paper_id] + 1)
            values = paper_mean + weight * (estimates[index] - paper_mean)
            targets[paper_id] = dict(zip(CRITERIA, values), total=float(values.sum()))
            weights[paper_id] = weight
        for grader, values in zip(graders, estimates[len(paper_ids):]):
            offsets.append({"committee": committee, "grader": grader, "total offset": values.sum()})
    records = [
        dict(paper, targets=targets[paper["paper_id"]], weight=weights[paper["paper_id"]])
        for paper in papers
    ]
    return records, pd.DataFrame(offsets)


def read_reviewed_sample(content):
    records = [json.loads(line) for line in content.decode("utf-8-sig").splitlines() if line.strip()]
    if not records or not all(record.get("training_ready") is True for record in records):
        raise ValueError("Use reviewed, training-ready records from training_ready.jsonl.")
    return records


if DATA_MODE == "synthetic":
    papers, raw_grades = synthetic_inputs(SEED)
    records, grader_offsets = prepare_demo_labels(papers, raw_grades)
    print("Raw fictional grades")
    display(pd.DataFrame(raw_grades).head())
    print("Estimated grader offsets")
    display(grader_offsets.head(3))
elif DATA_MODE == "reviewed_jsonl":
    if DATA_PATH:
        content = Path(DATA_PATH).read_bytes()
    else:
        from google.colab import files
        uploaded = files.upload()
        if len(uploaded) != 1 or not next(iter(uploaded)).lower().endswith(".jsonl"):
            raise ValueError("Upload one reviewed .jsonl file.")
        content = next(iter(uploaded.values()))
        del uploaded
    records = read_reviewed_sample(content)
    del content
else:
    raise ValueError(f"Unknown data mode: {DATA_MODE}")
""")

markdown("""
## 4. Inspect the feature matrix and target

Each row is a paper. The 15 columns of **X** are calculated from the section text. The columns of
**y** are the corrected rubric scores and overall total. The chart shows the relationship
between resolutions length and corrected total after removing each committee's mean.
""")

project_code("baselines.py", "center_by_group")
code("""
paper_ids = pd.Index([record["paper_id"] for record in records], name="paper_id")
X = pd.DataFrame([extract_features(record) for record in records], index=paper_ids)
y = pd.DataFrame([record["targets"] for record in records], index=paper_ids, columns=TARGETS)
groups = np.asarray([record["committee"] for record in records])
weights = np.asarray([float(record.get("weight", 1)) for record in records])
committee_sizes = pd.Series(groups).value_counts()

assert X.shape[1] == 15 and paper_ids.is_unique, "Expected 15 features and one row per paper ID."
if not (np.isfinite(X.to_numpy()).all() and np.isfinite(y.to_numpy()).all()
        and np.isfinite(weights).all() and (weights > 0).all()):
    raise ValueError("Features, targets and weights must be finite, and weights must be positive.")
if len(committee_sizes) < 3 or (committee_sizes < 3).any():
    raise ValueError("Include at least three committees with at least three papers each.")

print(f"Data mode: {DATA_MODE}. X: {X.shape}. y: {y.shape}. Committees: {len(committee_sizes)}.")
display(X.head())
display(y.head())

X_centered = center_by_group(X.to_numpy(), groups)
y_centered = center_by_group(y.to_numpy(), groups)

fig, axes = plt.subplots(1, 2, figsize=(10, 3.3), layout="constrained")
committee_sizes.sort_index().plot.bar(ax=axes[0], title="Papers per committee", ylabel="Papers")
axes[1].scatter(X_centered[:, X.columns.get_loc("words_resolutions")], y_centered[:, -1], alpha=0.55)
axes[1].set(xlabel="Resolutions words relative to committee mean",
            ylabel="Corrected total relative to committee mean",
            title="Feature vs. target")
plt.show()
""")

markdown("""
## 5. Train and evaluate with entire committees held out

For each outer fold, train on one set of committees and predict the others. The model uses a whole
committee's unlabeled feature vectors for within-committee centering. Global feature scaling
comes from the training set. Inside each outer fold, a separate committee split picks the ridge
penalty by weighted squared error. The outer scores compare three models on the same papers.

- **Committee mean:** predict zero deviation for every paper. All ranks tie, so Spearman is
  undefined. The model still has an RMSE.
- **Word count:** fit ridge with body word count as the sole feature.
- **15-feature ridge:** fit one weighted ridge regression per target. The penalty shrinks large
  coefficients. The outer Spearman score tells us how well the predicted order matches the
  corrected human order inside each committee.

This walkthrough uses one pass of grouped cross-validation. The project benchmark repeats the
outer splits. Real-data results from a small sample will differ from the full benchmark.
""")

project_code("baselines.py", "balanced_group_folds", "standardize", "fit_ridge", "choose_alpha",
             collapsed=True)
project_code("baselines.py", "spearman")

code("""
def evaluate(feature_sets, x, targets, weights, groups):
    folds = balanced_group_folds(groups, min(5, len(set(groups))), SEED)
    predictions = {name: np.zeros_like(targets) for name in feature_sets}
    tuning = []

    for fold, committees in enumerate(folds, start=1):
        test = np.isin(groups, committees)
        train = ~test
        print(f"Fold {fold}: train {train.sum()} papers, test {test.sum()} papers | {', '.join(committees)}")
        for model, columns in feature_sets.items():
            if not columns:
                continue
            train_x, test_x = standardize(x[train][:, columns], x[test][:, columns])
            for index, target in enumerate(TARGETS):
                train_y = targets[train, index]
                alpha = choose_alpha(x[train][:, columns], train_y, weights[train],
                                     groups[train], ALPHAS, SEED + fold + index)
                beta = fit_ridge(train_x, train_y, weights[train], alpha)
                predictions[model][test, index] = test_x @ beta
                tuning.append({"fold": fold, "model": model, "target": target, "alpha": alpha})
    return predictions, pd.DataFrame(tuning)


feature_sets = {
    "Committee mean": [],
    "Word count": [X.columns.get_loc("word_count")],
    "15-feature ridge": list(range(X.shape[1])),
}
oof, tuning = evaluate(feature_sets, X_centered, y_centered, weights, groups)
display(tuning[tuning.target == "total"].pivot(index="fold", columns="model", values="alpha"))
""")

code("""
results = []
for model, predictions in oof.items():
    for committee in sorted(set(groups)):
        mask = groups == committee
        for index, target in enumerate(TARGETS):
            actual, predicted = y_centered[mask, index], predictions[mask, index]
            rho = spearman(actual, predicted) if np.ptp(actual) > 0 and np.ptp(predicted) > 0 else np.nan
            results.append({"model": model, "committee": committee, "target": target,
                            "Spearman": rho, "RMSE": np.sqrt(np.mean((actual - predicted) ** 2))})
metrics = pd.DataFrame(results)
total_metrics = metrics[metrics.target == "total"]
print("Total score metrics, averaged across held-out committees")
display(total_metrics.groupby("model")[["Spearman", "RMSE"]].mean().round(3))
print("Rank agreement by rubric criterion")
display(metrics.pivot_table(index="target", columns="model", values="Spearman").reindex(TARGETS).round(3))

fig, ax = plt.subplots(figsize=(7.5, 3.6), layout="constrained")
total_metrics.pivot(index="committee", columns="model", values="Spearman")[
    ["Word count", "15-feature ridge"]
].plot.bar(ax=ax, ylim=(-1, 1), ylabel="Spearman rank correlation")
ax.set_title(f"Held-out ranking agreement · {DATA_MODE}")
ax.tick_params(axis="x", labelrotation=30)
plt.show()
""")

markdown("""
## 6. Fit the final ridge model and rank a new batch

After evaluation, refit the 15-feature model using all the selected training papers. Inspect the
coefficients to see which standardized features move the predicted total. Correlated inputs such as
section length and total length make individual weights difficult to interpret in isolation.

By default, the notebook ranks three newly written fictional submissions. Select **UPLOAD_NEW_PAPERS**
to try two or more already-anonymized `.docx` or text-based `.pdf` files from the same committee.
The score is a predicted deviation from the batch. The notebook reports ranks for the total and the
four content criteria. The app's document-format checks and human-review workflow live in the project.
""")

project_code("final_model.py", "DIAGNOSTIC_TARGETS", "feature_matrix", "train", "score", collapsed=True)
code(r"""
model = train(records, ALPHAS, SEED)
coefficients = pd.Series(model["targets"]["total"]["coefficients"], index=model["features"],
                         name="Total ridge coefficient")
display(coefficients.sort_values(key=abs, ascending=False).to_frame().round(3))

if UPLOAD_NEW_PAPERS:
    from google.colab import files
    uploaded = files.upload()
    if len(uploaded) < 2:
        raise ValueError("Upload at least two anonymized papers from one committee.")
    new_texts = []
    with TemporaryDirectory() as directory:
        for index, (name, contents) in enumerate(uploaded.items(), start=1):
            path = Path(directory) / f"paper-{index}{Path(name).suffix.lower()}"
            path.write_bytes(contents)
            new_texts.append(read_document(path))
    del uploaded
else:
    new_texts = [
        f"Introduction\n\nSeasonal storms close roads.\n\n"
        f"National Position\n\nThe ministry funds route repairs.\n\n"
        f"International Action\n\nThe United Nations has discussed disaster preparedness.\n\n"
        f"Proposed Resolutions\n\n{proposal}\n\n"
        f"References\n\nExample public report. https://example.org/report"
        for proposal in [
            "We recommend better communication between agencies.",
            "We propose publishing closure warnings in three languages. "
            "We urge transit agencies to report response times at monthly meetings.",
            "We call upon local offices to pilot flood alerts near schools. "
            "We recommend funding a public response-time dashboard. "
            "We urge an independent review after the first year.",
        ]
    ]

new_batch, section_flags = [], []
for index, text in enumerate(new_texts, start=1):
    sections, diagnostics = paper_sections(text)
    paper_id = f"New paper {index}"
    new_batch.append({"paper_id": paper_id, "committee": "New batch", "sections": sections})
    section_flags.append({"paper_id": paper_id, "section flags": ", ".join(diagnostics["flags"])})

ranked = pd.DataFrame(score(model, new_batch)).sort_values("total_rank")
content_ranks = {
    "intro rank": "crit1_intro", "national rank": "crit2_national",
    "international rank": "crit3_international", "resolutions rank": "crit4_resolutions",
}
for label, target in content_ranks.items():
    ranked[label] = ranked[f"{target}_deviation"].rank(ascending=False, method="min").astype(int)
ranked = ranked.merge(pd.DataFrame(section_flags), on="paper_id", validate="one_to_one")
display(ranked[["paper_id", "total_rank", "total_deviation", *content_ranks, "section flags"]].round(3))
""")

markdown("""
## 7. Read the result

Use the word-count baseline to see whether the other 14 measurements add useful ranking signal.
Compare committees as well as their average. A committee with tied human grades can offer little
ranking information. Colab results from fictional papers illustrate the workflow. Results from a
reviewed real sample apply to that sample. To test transfer to a new conference, freeze the model
and decision criteria before examining that conference's scores.
""")

notebook = nbf.v4.new_notebook(cells=cells, metadata={
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "colab": {"name": "PaperGrader_coursework.ipynb", "provenance": []},
})
for index, cell in enumerate(notebook.cells):
    cell.id = f"cell-{index:02d}"
    if cell.cell_type == "code":
        compile(cell.source, cell.id, "exec")
nbf.validate(notebook)
nbf.write(notebook, ROOT / "notebooks" / "PaperGrader_coursework.ipynb")
