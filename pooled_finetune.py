"""Fine-tuned text encoder (M4) against the surface-feature ridge (M1), on development papers only.

    .venv-gpu/Scripts/python.exe pooled_finetune.py download   # once; the only step that uses the network
    .venv-gpu/Scripts/python.exe pooled_finetune.py train      # five family folds on the GPU
    .venv-gpu/Scripts/python.exe pooled_finetune.py pad        # score the padded copies of each held-out paper
    .venv-gpu/Scripts/python.exe pooled_finetune.py cputime    # M4 on the processor, against the 10-second limit
    .venv-gpu/Scripts/python.exe pooled_finetune.py evaluate   # every number and figure for the run folder
    .venv-gpu/Scripts/python.exe pooled_finetune.py train-final  # one M4 on all development papers
    .venv-gpu/Scripts/python.exe pooled_finetune.py confirm    # final test, once; refuses a second run
    .venv/Scripts/python.exe pooled_finetune.py calibrate      # models/encoder_m4.json for the grading tool

The rules are fixed in WORK_LOG.md, 27 November 2026, "Fine-tuned text encoder: rules fixed before any
run", and 28 November 2026, "Final-test confirmation of the fine-tuned encoder: rules fixed before the
run". `calibrate` (28 November 2026, after the tool was switched to M4) puts M4's scores on the tool's
point scale from the development out-of-fold scores. Every command except `confirm` reads only rows with
part == "development"; the final-test
committees are never trained on or validated on. `confirm` alone reads the final-test rows, through
read_final_test_for_confirmation, and only scores them with the saved final model. Per-paper outputs go
to artifacts/finetune/ (git-ignored); the run folder gets aggregate numbers only.

Training, scoring and evaluation are separate steps, so a reader can follow one without the others.
torch and transformers are imported inside the functions that need them: the unit tests and the
evaluation run in the project's ordinary environment, which may not have a GPU.
"""
import argparse
import csv
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.model_selection import StratifiedGroupKFold

from baselines import SECTION_NAMES
from pooled_eval import SEED, group_scores, surface_features, within_group

MODEL_NAME = "microsoft/deberta-v3-small"
# The hub's main branch has pickle weights only (pytorch_model.bin). This commit is the hub's own
# safetensors conversion of the same model (pull request 4 by the conversion bot), so we pin it.
REVISION = "a59be8aa63396e73dbb45a1487e4cde4be98bfa4"
ENCODER_FILES = ["config.json", "model.safetensors", "spm.model", "tokenizer_config.json"]
MODEL_CACHE = Path("artifacts/models")
WORK = Path("artifacts/finetune")
RUN_DIR = Path("docs/runs/2026-11-27-finetuned-encoder")
PAPERS = Path("artifacts/pooled/papers.jsonl")
FINAL_WORK = WORK / "final"
CONFIRMATION = RUN_DIR / "final_test_confirmation.json"
M1_FINAL = Path("docs/runs/2026-11-26-pooled-strategy/final_test_results.json")

# Settings fixed by the rules. None of them is tuned.
MAX_TOKENS = 1024
LEARNING_RATE = 2e-5
WEIGHT_DECAY = 0.01
WARMUP_SHARE = 0.1
BATCH_PAPERS = 8
MAX_EPOCHS = 6
FT_SEED = 20261127
INNER_SHARE = 0.2      # one fifth of the training families decide the epoch
FOLDS = 5
CPU_SAMPLE = 60        # at least 50 papers for the CPU timing


def log(message):
    """Print and keep a copy in artifacts/finetune/progress.log, so a background run can be followed."""
    line = f"{time.strftime('%H:%M:%S')} {message}"
    print(line, flush=True)
    WORK.mkdir(parents=True, exist_ok=True)
    with open(WORK / "progress.log", "a", encoding="utf-8") as handle:
        handle.write(line + "\n")


# ---------- data ----------

def check_development(records):
    """Stop if any record is not a development paper. The final test must never reach this code."""
    for record in records:
        if record.get("part") != "development":
            raise ValueError(f"Record with part {record.get('part')!r} reached the fine-tuning code; "
                             "only development papers may be used.")
    return records


def read_development(path=PAPERS):
    """Development rows of papers.jsonl. Final-test rows are dropped as each line is read."""
    keep = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                record = json.loads(line)
                if record["part"] == "development":
                    keep.append(record)
    return check_development(keep)


def body_text(sections):
    """The four rubric sections joined, without the references: what M4 reads."""
    return "\n\n".join(sections.get(name, "") or "" for name in SECTION_NAMES)


def development_data(path=PAPERS):
    """Arrays for the development papers, with M1's surface features centred within the committee."""
    records = read_development(path)
    rows = [surface_features(record) for record in records]
    names = list(rows[0])
    data = dict(records=records, names=names,
                paper_id=np.array([r["paper_id"] for r in records]),
                year=np.array([r["year"] for r in records]),
                group=np.array([r["committee_year"] for r in records]),
                family=np.array([r["family"] for r in records]),
                label=np.array([r["label"] for r in records], dtype=float),
                body_words=np.array([r["body_words"] for r in records], dtype=float),
                text=[body_text(r["sections"]) for r in records],
                surface_raw=np.array([[row[name] for name in names] for row in rows], dtype=float))
    data["surface"] = within_group(data["surface_raw"], data["group"])
    data["z"] = within_group(data["label"], data["group"], scale=True)
    return data


# ---------- splits ----------

def outer_folds(year, family):
    """The five family folds of the study's first repeat (pooled_eval.cross_validate, repeat 0).

    The study split the development rows in file order; reading only those rows keeps the same order,
    so the folds are identical.
    """
    rows = np.arange(len(year))
    splitter = StratifiedGroupKFold(n_splits=FOLDS, shuffle=True, random_state=SEED)
    return [(rows[train], rows[test]) for train, test in splitter.split(rows, year, groups=family)]


def inner_split(train_rows, family, seed=FT_SEED, share=INNER_SHARE):
    """Hold out one fifth of the training families to pick the epoch. Test rows are never passed in."""
    names = sorted(set(family[train_rows]))
    count = max(1, round(share * len(names)))
    held = set(np.random.default_rng(seed).choice(names, size=count, replace=False))
    is_held = np.isin(family[train_rows], sorted(held))
    return train_rows[~is_held], train_rows[is_held]


def committee_batches(rows, groups, rng, size=BATCH_PAPERS):
    """Shuffled batches of up to `size` papers, each from a single committee-year.

    A committee's last batch is smaller when its size is not a multiple of 8. A lone paper left over
    forms no pair, so it sits out that epoch (the shuffle changes which paper it is).
    """
    batches = []
    for group in sorted(set(groups[rows])):
        members = rng.permutation(rows[groups[rows] == group])
        for start in range(0, len(members), size):
            chunk = members[start:start + size]
            if len(chunk) >= 2:
                batches.append(chunk)
    return [batches[i] for i in rng.permutation(len(batches))]


# ---------- the training objective ----------

def ordered_pairs(labels, groups):
    """(i, j) for every pair with a higher human score at i, both from the same committee-year.

    Human ties give no pair. Pairs across committees are never formed, so committee leniency cannot
    leak into the model.
    """
    labels, groups = np.asarray(labels, dtype=float), np.asarray(groups)
    higher = (labels[:, None] > labels[None, :]) & (groups[:, None] == groups[None, :])
    return np.nonzero(higher)


def pairwise_loss(scores, labels, groups):
    """Pairwise logistic loss: mean of log(1 + exp(-(s_i - s_j))) over the ordered pairs.

    It is small when the better paper gets the higher score. scores is a torch tensor.
    """
    import torch
    better, worse = ordered_pairs(labels, groups)
    if not len(better):
        return scores.sum() * 0.0  # no pair: no signal, but keep the graph for backward()
    better = torch.as_tensor(better, device=scores.device)
    worse = torch.as_tensor(worse, device=scores.device)
    return torch.nn.functional.softplus(scores[worse] - scores[better]).mean()


# ---------- the encoder ----------

def encoder_folder():
    return MODEL_CACHE / "models--microsoft--deberta-v3-small" / "snapshots" / REVISION


def download():
    """Fetch the pinned encoder once (safetensors weights only) and record what was fetched."""
    from huggingface_hub import snapshot_download
    folder = Path(snapshot_download(MODEL_NAME, revision=REVISION, cache_dir=str(MODEL_CACHE),
                                    allow_patterns=ENCODER_FILES))
    files = {}
    for name in ENCODER_FILES:
        content = (folder / name).read_bytes()
        files[name] = dict(bytes=len(content), sha256=hashlib.sha256(content).hexdigest())
    record = dict(model=MODEL_NAME, revision=REVISION, folder=str(folder), files=files,
                  note="refs/pr/4 on the hub: the safetensors conversion of the main branch's weights")
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "encoder.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    log(f"Encoder saved in {folder}")


def load_tokenizer(folder=None):
    """The pinned encoder's tokenizer (or the one in `folder`, which the grading tool may point at)."""
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(str(folder or encoder_folder()), local_files_only=True)


def load_model(folder=None):
    """Pretrained encoder with a one-number head on top (or a fine-tuned fold, when folder is given)."""
    import torch
    from transformers import AutoModelForSequenceClassification
    # The hub file stores half-precision numbers; the weights are trained and kept in full precision.
    return AutoModelForSequenceClassification.from_pretrained(
        str(folder or encoder_folder()), num_labels=1, use_safetensors=True, trust_remote_code=False,
        local_files_only=True, dtype=torch.float32)


def tokenize(tokenizer, texts):
    """Token ids cut at 1,024, plus each text's full length so the cut can be reported."""
    ids = [tokenizer(text, truncation=True, max_length=MAX_TOKENS)["input_ids"] for text in texts]
    full = [len(tokenizer(text, truncation=False)["input_ids"]) for text in texts]
    return ids, full


def forward(model, token_lists, device, pad_id):
    """One score per paper. Shorter papers in a batch are padded and masked out."""
    import torch
    width = max(len(ids) for ids in token_lists)
    ids = torch.full((len(token_lists), width), pad_id, dtype=torch.long)
    mask = torch.zeros((len(token_lists), width), dtype=torch.long)
    for row, tokens in enumerate(token_lists):
        ids[row, :len(tokens)] = torch.tensor(tokens)
        mask[row, :len(tokens)] = 1
    return model(input_ids=ids.to(device), attention_mask=mask.to(device)).logits.squeeze(-1)


def score(model, token_lists, device, pad_id):
    """Scores in full precision, one paper at a time, so no padding can touch a score."""
    import torch
    model.eval()
    with torch.inference_mode():
        return np.array([float(forward(model, [tokens], device, pad_id)[0]) for tokens in token_lists])


def mean_spearman(data, rows, values):
    """Mean Spearman within committee-year over the given rows."""
    prediction = np.full(len(data["label"]), np.nan)
    prediction[rows] = values
    return float(np.mean(list(group_scores(data["label"], prediction, data["group"]).values())))


# ---------- training ----------

def gpu_or_stop():
    import torch
    if not torch.cuda.is_available():
        raise SystemExit("No CUDA GPU is visible to PyTorch. Stopping: a CPU run would take many hours.")
    return torch.device("cuda")


def make_optimizer(model):
    """AdamW, weight decay 0.01 on the weight matrices; biases and LayerNorm weights are not decayed
    (the usual convention for fine-tuning transformers)."""
    import torch
    decay, plain = [], []
    for name, parameter in model.named_parameters():
        (plain if name.endswith("bias") or "LayerNorm" in name else decay).append(parameter)
    return torch.optim.AdamW([dict(params=decay, weight_decay=WEIGHT_DECAY), dict(params=plain, weight_decay=0.0)],
                             lr=LEARNING_RATE)


def train_fold(fold, data, tokens, train_rows, test_rows, device, pad_id, folder=None, label=None):
    """Fine-tune on four fifths of the training families, keep the epoch that ranks the fifth best.

    The five development folds save to artifacts/finetune/fold<k>. `train-final` calls this same
    function with every development row as training rows, no test rows, fold 0's seeds and its own
    folder (artifacts/finetune/final)."""
    import torch
    from transformers import get_linear_schedule_with_warmup
    label = label or f"fold {fold}"
    torch.manual_seed(FT_SEED)
    fit_rows, check_rows = inner_split(train_rows, data["family"])
    model = load_model().to(device)
    # Recomputing activations in the backward pass instead of storing them: same maths, less memory.
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    optimizer = make_optimizer(model)
    steps_per_epoch = len(committee_batches(fit_rows, data["group"], np.random.default_rng(0)))
    total = steps_per_epoch * MAX_EPOCHS
    scheduler = get_linear_schedule_with_warmup(optimizer, round(WARMUP_SHARE * total), total)
    rng = np.random.default_rng(FT_SEED + fold)
    history, best_rho, best_state = [], -np.inf, None
    log(f"{label}: {len(fit_rows)} training, {len(check_rows)} inner-validation "
        f"({len(set(data['family'][check_rows]))} families), {len(test_rows)} test papers; {total} steps")
    for epoch in range(1, MAX_EPOCHS + 1):
        model.train()
        started, losses = time.time(), []
        for batch in committee_batches(fit_rows, data["group"], rng):
            with torch.autocast("cuda", dtype=torch.bfloat16):
                scores = forward(model, [tokens[i] for i in batch], device, pad_id)
            loss = pairwise_loss(scores.float(), data["label"][batch], data["group"][batch])
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            scheduler.step()
            losses.append(loss.item())
        if not np.isfinite(losses).all():
            raise SystemExit(f"{label} epoch {epoch}: the loss is not finite; stopping")
        train_rho = mean_spearman(data, fit_rows, score(model, [tokens[i] for i in fit_rows], device, pad_id))
        check_rho = mean_spearman(data, check_rows, score(model, [tokens[i] for i in check_rows], device, pad_id))
        history.append(dict(epoch=epoch, loss=float(np.mean(losses)), training_spearman=train_rho,
                            validation_spearman=check_rho, seconds=round(time.time() - started, 1)))
        log(f"{label} epoch {epoch}: loss {np.mean(losses):.4f}, training {train_rho:.3f}, "
            f"inner validation {check_rho:.3f}, {time.time() - started:.0f} s, "
            f"peak GPU memory {torch.cuda.max_memory_allocated() / 2**30:.2f} GB")
        if check_rho > best_rho:
            best_rho = check_rho
            best_state = {name: value.detach().cpu().clone() for name, value in model.state_dict().items()}
    model.load_state_dict(best_state)
    chosen = max(history, key=lambda h: h["validation_spearman"])["epoch"]
    folder = folder or WORK / f"fold{fold}"
    model.save_pretrained(folder, safe_serialization=True)
    test_scores = score(model, [tokens[i] for i in test_rows], device, pad_id)
    del model, optimizer
    torch.cuda.empty_cache()
    return dict(fold=fold, chosen_epoch=chosen, history=history,
                inner_validation_families=sorted(set(data["family"][check_rows])),
                training_papers=int(len(fit_rows)), inner_validation_papers=int(len(check_rows)),
                test_papers=int(len(test_rows)), steps=total), test_scores


def train():
    """All five folds. A finished fold is not trained again, so a stopped run can be resumed."""
    import torch
    device = gpu_or_stop()
    data = development_data()
    tokenizer = load_tokenizer()
    tokens, full_lengths = tokenize(tokenizer, data["text"])
    log(f"{len(tokens)} development papers tokenized; {sum(n > MAX_TOKENS for n in full_lengths)} are cut at "
        f"{MAX_TOKENS} tokens. torch {torch.__version__}, CUDA {torch.version.cuda}, "
        f"{torch.cuda.get_device_name(0)}")
    (WORK / "token_lengths.json").write_text(json.dumps(dict(
        papers=len(full_lengths), cut=int(sum(n > MAX_TOKENS for n in full_lengths)),
        median_tokens=float(np.median(full_lengths)), p90_tokens=float(np.percentile(full_lengths, 90)),
        max_tokens=int(max(full_lengths)))), encoding="utf-8")
    for fold, (train_rows, test_rows) in enumerate(outer_folds(data["year"], data["family"])):
        done = WORK / f"fold{fold}" / "result.json"
        if done.exists():
            log(f"fold {fold}: already trained, skipped")
            continue
        started = time.time()
        result, test_scores = train_fold(fold, data, tokens, train_rows, test_rows, device,
                                         tokenizer.pad_token_id)
        result["minutes"] = round((time.time() - started) / 60, 1)
        with open(WORK / f"fold{fold}" / "scores.csv", "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["paper_id", "fold", "m4_score"])
            writer.writerows([data["paper_id"][i], fold, f"{s:.6f}"] for i, s in zip(test_rows, test_scores))
        done.write_text(json.dumps(result, indent=2), encoding="utf-8")
        log(f"fold {fold}: chose epoch {result['chosen_epoch']}, {result['minutes']} minutes")


# ---------- the final-test confirmation ----------
# Rules: WORK_LOG.md, 28 November 2026, "Final-test confirmation of the fine-tuned encoder: rules fixed
# before the run". One M4 is trained on all development papers (`train-final`), then `confirm` scores the
# final-test papers with it exactly once. `confirm` trains, tunes and chooses nothing.

def final_training_rows(data):
    """Every development row, and nothing else: what `train-final` trains on (inner split included)."""
    check_development(data["records"])
    return np.arange(len(data["records"]))


def train_final(papers=PAPERS):
    """One M4 on all 960 development papers, by train_fold's own code path, with fold 0's seeds
    (batch order seeded with 20261127 itself) and the same inner split of one fifth of the families."""
    import torch
    done = FINAL_WORK / "result.json"
    if done.exists():
        raise SystemExit(f"The final M4 is already trained: {done}. The model that is scored is not retrained.")
    device = gpu_or_stop()
    data = development_data(papers)
    train_rows = final_training_rows(data)
    tokenizer = load_tokenizer()
    tokens, _ = tokenize(tokenizer, data["text"])
    log(f"final M4: {len(train_rows)} development papers, {len(set(data['family']))} families. "
        f"torch {torch.__version__}, {torch.cuda.get_device_name(0)}")
    started = time.time()
    result, _ = train_fold(0, data, tokens, train_rows, np.array([], dtype=int), device, tokenizer.pad_token_id,
                           folder=FINAL_WORK, label="final M4")
    result.update(fold="final (all development papers)", minutes=round((time.time() - started) / 60, 1),
                  model_sha256=file_sha256(FINAL_WORK / "model.safetensors"))
    done.write_text(json.dumps(result, indent=2), encoding="utf-8")
    log(f"final M4: chose epoch {result['chosen_epoch']}, {result['minutes']} minutes")


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_final_test_for_confirmation(path=PAPERS):
    """Final-test rows of papers.jsonl, for `confirm` and nothing else.

    This is the only function in the file that returns rows with part == "final_test". Every other
    command reads through read_development, whose guard is unchanged."""
    keep = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                record = json.loads(line)
                if record["part"] == "final_test":
                    keep.append(record)
    if any(record.get("part") != "final_test" for record in keep) or not keep:
        raise ValueError("The final-test reader found no final-test rows, or a row of another part.")
    return keep


def confirmation_reading(paired):
    """The reading fixed in the rules, from the paired difference M4 minus M1 (overall)."""
    if paired["low"] > 0:
        return "clearly confirmed"
    if paired["mean"] > 0:
        return "confirmed"
    return "not confirmed"


def gpu_scorer(texts, folder=FINAL_WORK):
    """M4 scores for the given texts: the saved final model, float32, one paper at a time (as in train_fold)."""
    device = gpu_or_stop()
    tokenizer = load_tokenizer()
    model = load_model(folder).to(device)
    ids, _ = tokenize(tokenizer, texts)
    return score(model, ids, device, tokenizer.pad_token_id)


def confirm(scorer=gpu_scorer, papers=PAPERS, output=CONFIRMATION, work=FINAL_WORK, m1_file=M1_FINAL):
    """Score the final-test papers once with the saved final M4 and write the confirmation file.

    M1's numbers are read from the 26 November file, not recomputed. Per-paper scores go to
    artifacts/finetune/final/ only."""
    from pooled_eval import difference, summarise
    output, work = Path(output), Path(work)
    if output.exists():
        raise SystemExit(f"The final-test confirmation was already run: {output}. It is reported once.")
    trained = json.loads((work / "result.json").read_text(encoding="utf-8"))
    m1_report = json.loads(Path(m1_file).read_text(encoding="utf-8"))
    m1 = m1_report["per_committee_year"]["M1"]

    records = read_final_test_for_confirmation(papers)
    data = dict(label=np.array([r["label"] for r in records], dtype=float),
                group=np.array([r["committee_year"] for r in records]),
                family=np.array([r["family"] for r in records]))
    groups = sorted(set(data["group"]))
    if groups != sorted(m1) or len(records) != m1_report["test_papers"]:
        raise SystemExit("The final-test papers do not match the committee-years or paper count of the "
                         "26 November file; stopping before any score is computed.")

    values = np.asarray(scorer([body_text(r["sections"]) for r in records]), dtype=float)
    if values.shape != (len(records),) or not np.isfinite(values).all():
        raise SystemExit("The scorer did not return one finite score per final-test paper.")
    work.mkdir(parents=True, exist_ok=True)
    with open(work / "final_test_scores.csv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["paper_id", "m4_score"])
        writer.writerows([r["paper_id"], f"{v:.6f}"] for r, v in zip(records, values))

    m4 = group_scores(data["label"], values, data["group"])
    paired = difference(data, m4, m1, groups)
    report = dict(
        rules="WORK_LOG.md, 28 November 2026, 'Final-test confirmation of the fine-tuned encoder: rules fixed "
              "before the run'",
        model="M4: microsoft/deberta-v3-small fine-tuned on all 960 development papers (seed 20261127)",
        chosen_epoch=trained["chosen_epoch"],
        training_history=[{k: round(v, 4) if isinstance(v, float) else v for k, v in h.items()}
                          for h in trained["history"]],
        model_sha256=file_sha256(work / "model.safetensors") if (work / "model.safetensors").exists() else None,
        test_papers=len(records), committee_years=len(groups), families=len(set(data["family"])),
        intervals="95% bootstrap over committee families (2,000 resamples, seed 20261126), as pooled_eval",
        m1_source=f"{Path(m1_file).as_posix()}: 'spearman' > 'M1' and 'per_committee_year' > 'M1', read, "
                  "not recomputed (per-committee values are stored there to 4 decimals)",
        spearman=dict(M4=summarise(data, m4, groups), M1=m1_report["spearman"]["M1"]),
        differences={"M4 - M1": paired},
        per_committee_year=dict(M4={g: round(float(m4[g]), 4) for g in groups}, M1={g: m1[g] for g in groups}),
        reading=confirmation_reading(paired["all"]),
        reading_rule="clearly confirmed: interval of M4 - M1 entirely above zero; confirmed: M4 - M1 above "
                     "zero; otherwise not confirmed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("chosen_epoch", "spearman", "differences", "reading")}, indent=2))
    return report


# ---------- scoring the padded papers ----------

def padding_texts(record):
    """{manipulation: changed body text} for the six planned and the two post-hoc manipulations."""
    sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
    from padding_test import manipulations, post_hoc_manipulations
    changed = {**manipulations(record["sections"]), **post_hoc_manipulations(record["sections"])}
    return {name: body_text(sections) for name, sections in changed.items()}


def read_m4_scores():
    """{paper_id: (fold, score)} from the five folds' held-out scores."""
    scores = {}
    for fold in range(FOLDS):
        with open(WORK / f"fold{fold}" / "scores.csv", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                scores[row["paper_id"]] = (int(row["fold"]), float(row["m4_score"]))
    return scores


def pad():
    """Score each held-out paper's padded copies with its own fold's M4.

    When the padded text gives the same 1,024 tokens as the original (the padding falls after the cut,
    or a manipulation touches only the references), the original score is reused: the model saw
    exactly the same input.
    """
    device = gpu_or_stop()
    data = development_data()
    tokenizer = load_tokenizer()
    original = read_m4_scores()
    rows = []
    for fold, (_, test_rows) in enumerate(outer_folds(data["year"], data["family"])):
        model = load_model(WORK / f"fold{fold}").to(device)
        for count, i in enumerate(test_rows):
            record = data["records"][i]
            assert original[record["paper_id"]][0] == fold, "held-out score from a different fold"
            base_ids = tokenizer(data["text"][i], truncation=True, max_length=MAX_TOKENS)["input_ids"]
            for name, text in padding_texts(record).items():
                ids = tokenizer(text, truncation=True, max_length=MAX_TOKENS)["input_ids"]
                same = ids == base_ids
                value = original[record["paper_id"]][1] if same else score(model, [ids], device,
                                                                         tokenizer.pad_token_id)[0]
                rows.append([record["paper_id"], fold, name, f"{value:.6f}", int(same)])
            if (count + 1) % 50 == 0:
                log(f"padding fold {fold}: {count + 1}/{len(test_rows)} papers")
        del model
    with open(WORK / "padding_scores.csv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["paper_id", "fold", "manipulation", "m4_score", "tokens_unchanged"])
        writer.writerows(rows)
    log(f"padding: {len(rows)} scores written")


# ---------- CPU time ----------

def cputime():
    """Time M4 on the processor (tokenizing plus one forward pass) for a sample of development papers."""
    import torch
    data = development_data()
    tokenizer = load_tokenizer()
    model = load_model(WORK / "fold0").to("cpu").eval()
    sample = np.random.default_rng(FT_SEED).choice(len(data["text"]), size=CPU_SAMPLE, replace=False)
    seconds = []
    with torch.no_grad():
        model(**tokenizer(data["text"][sample[0]], truncation=True, max_length=MAX_TOKENS, return_tensors="pt"))
        for i in sample:  # the first call above is a warm-up and is not counted
            started = time.perf_counter()
            inputs = tokenizer(data["text"][i], truncation=True, max_length=MAX_TOKENS, return_tensors="pt")
            model(**inputs)
            seconds.append(time.perf_counter() - started)
    report = dict(papers=CPU_SAMPLE, threads=torch.get_num_threads(), device="cpu", precision="float32",
                  model="fold 0 M4", median=round(float(np.median(seconds)), 3),
                  p95=round(float(np.percentile(seconds, 95)), 3), slowest=round(float(max(seconds)), 3),
                  limit=10)
    (WORK / "cpu_time.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    log(f"CPU time per paper: {report}")


# ---------- evaluation: M1 on the same folds ----------

def m1_out_of_fold(data, folds):
    """M1 refitted on each fold's training families exactly as in the study (pooled_eval.fit_ridge)."""
    from pooled_eval import fit_ridge
    prediction, fits, per_fold = np.full(len(data["label"]), np.nan), [], []
    for train_rows, test_rows in folds:
        fitted = fit_ridge(data["surface"][train_rows], data["z"][train_rows], data["family"][train_rows])
        prediction[test_rows] = fitted.predict(data["surface"][test_rows])
        fits.append(fitted)
        per_fold.append(dict(alpha=fitted.best_params_["ridge__alpha"],
                             training_spearman=mean_spearman(data, train_rows,
                                                             fitted.predict(data["surface"][train_rows])),
                             test_spearman=mean_spearman(data, test_rows, prediction[test_rows])))
    return prediction, fits, per_fold


def m5_from(m1, m4, groups):
    """M5: M1 and M4 each put on a rank scale within the committee, then averaged with weight one half."""
    from pooled_eval import rank_scale
    return (rank_scale(m1, groups) + rank_scale(m4, groups)) / 2


# ---------- evaluation: accuracy, length ----------

def accuracy(data, predictions):
    """Spearman and pairwise agreement per model, overall and by year, and the paired differences."""
    from pooled_eval import difference, pairwise_agreement, summarise
    groups = sorted(set(data["group"]))
    rho = {name: group_scores(data["label"], values, data["group"]) for name, values in predictions.items()}
    pairs = {name: group_scores(data["label"], values, data["group"], pairwise_agreement)
             for name, values in predictions.items()}
    return dict(
        spearman={name: summarise(data, values, groups) for name, values in rho.items()},
        pairwise_agreement={name: summarise(data, values, groups) for name, values in pairs.items()},
        differences={f"{a} - {b}": difference(data, rho[a], rho[b], groups)
                     for a, b in (("M4", "M1"), ("M5", "M1"), ("M5", "M4"))},
        per_committee=rho)


def length_thirds(data, predictions):
    """Spearman inside each length third of the committee, and the signed rank error per third.

    A positive signed error in the longest third means the model ranks long papers above where the
    humans put them (pooled_errors' definitions)."""
    from pooled_errors import committee_interval, paper_interval, rank_error, terciles, within_cell_spearman
    third = terciles(data["body_words"], data["group"])
    family_of = dict(zip(data["group"], data["family"]))
    names = ["shortest third", "middle third", "longest third"]
    table = {}
    for t, name in enumerate(names):
        rows = third == t
        table[name] = {"papers": int(rows.sum())}
        for model, values in predictions.items():
            error = rank_error(values, data["label"], data["group"])
            table[name][model] = dict(
                spearman_within_third=committee_interval(
                    within_cell_spearman(data["label"], values, data["group"], third, t), family_of),
                mean_signed_rank_error=paper_interval(error[rows], data["family"][rows]),
                mean_absolute_rank_error=paper_interval(np.abs(error[rows]), data["family"][rows]))
    return table


# ---------- evaluation: padding ----------

PLANNED = ["filler_100", "filler_300", "keywords_100", "resolutions_twice", "fake_references_10", "reworded_twice"]
POST_HOC = ["filler_100_distinct", "keywords_100_distinct"]


def changed_surface(data):
    """M1's raw surface features for every paper under every manipulation."""
    sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
    from padding_test import manipulations, post_hoc_manipulations
    changed = {name: data["surface_raw"].copy() for name in PLANNED + POST_HOC}
    for i, record in enumerate(data["records"]):
        versions = {**manipulations(record["sections"]), **post_hoc_manipulations(record["sections"])}
        for name, sections in versions.items():
            row = surface_features(dict(record, sections=sections))
            changed[name][i] = [row[n] for n in data["names"]]
    return changed


def read_padding_scores(paper_index):
    """{manipulation: array of M4 scores for the changed papers}, and how often the tokens were unchanged."""
    scores = {name: np.full(len(paper_index), np.nan) for name in PLANNED + POST_HOC}
    unchanged = {name: [] for name in PLANNED + POST_HOC}
    with open(WORK / "padding_scores.csv", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            scores[row["manipulation"]][paper_index[row["paper_id"]]] = float(row["m4_score"])
            unchanged[row["manipulation"]].append(int(row["tokens_unchanged"]))
    return scores, {name: round(float(np.mean(v)), 4) for name, v in unchanged.items()}


def padding_gains(data, folds, m1_fits, m4, m4_changed, m1_changed):
    """Percentile points each padded paper gains inside its committee, for M1, M4 and M5.

    The same measure as scripts/padding_test.py: one paper changed at a time, the rest of its committee
    as written, M1's committee centring recomputed with the changed paper in place, and M5's rank
    scales recomputed too. Every paper is scored by the model of the fold that held it out.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
    from padding_test import rank_change
    rows = []
    for fold, (_, test_rows) in enumerate(folds):
        for committee in np.unique(data["group"][test_rows]):
            members = np.flatnonzero(data["group"] == committee)
            n, block, zeros = len(members), data["surface_raw"][members], np.zeros(len(members))
            before = dict(M1=m1_fits[fold].predict(within_group(block, zeros)), M4=m4[members])
            before["M5"] = m5_from(before["M1"], before["M4"], zeros)
            for local, i in enumerate(members):
                for name in PLANNED + POST_HOC:
                    edited = block.copy()
                    edited[local] = m1_changed[name][i]
                    after = dict(M1=m1_fits[fold].predict(within_group(edited, zeros)), M4=before["M4"].copy())
                    after["M4"][local] = m4_changed[name][i]
                    after["M5"] = m5_from(after["M1"], after["M4"], zeros)
                    for model in ("M1", "M4", "M5"):
                        rows.append(dict(model=model, manipulation=name, committee=committee,
                                         **rank_change(before[model], after[model], local, n)))
    return rows


def padding_summary(rows):
    """Per model and manipulation: mean over committees of the committee's mean gain, with the padding
    test's committee bootstrap (seed 20261029, 10,000 resamples); then the mean over manipulations."""
    from baselines import bootstrap_interval
    table, committee_means = {}, {}
    for model in ("M1", "M4", "M5"):
        table[model] = {}
        for name in PLANNED + POST_HOC:
            chosen = [r for r in rows if r["model"] == model and r["manipulation"] == name]
            by_committee = {}
            for r in chosen:
                by_committee.setdefault(r["committee"], []).append(r["percentile_gained"])
            means = {c: float(np.mean(v)) for c, v in by_committee.items()}
            committee_means[(model, name)] = means
            low, high = bootstrap_interval(list(means.values()), 20261029, 10000)
            table[model][name] = dict(papers=len(chosen), mean_percentile_gained=round(float(np.mean(list(means.values()))), 2),
                                      low=round(float(low), 2), high=round(float(high), 2),
                                      share_rising=round(float(np.mean([r["places_gained"] > 0 for r in chosen])), 3),
                                      share_into_top3=round(float(np.mean([r["top3_after"] for r in chosen])), 3))
    overall = {}
    for label, names in (("all eight", PLANNED + POST_HOC), ("six planned", PLANNED)):
        overall[label] = {}
        committees = sorted(committee_means[("M1", names[0])])
        per_committee = {model: np.array([np.mean([committee_means[(model, n)][c] for n in names])
                                          for c in committees]) for model in ("M1", "M4", "M5")}
        for model in ("M1", "M4", "M5"):
            low, high = bootstrap_interval(per_committee[model], 20261029, 10000)
            overall[label][model] = dict(mean=round(float(np.mean([table[model][n]["mean_percentile_gained"]
                                                                   for n in names])), 2),
                                         low=round(float(low), 2), high=round(float(high), 2))
        for model in ("M4", "M5"):
            gap = per_committee[model] - per_committee["M1"]
            low, high = bootstrap_interval(gap, 20261029, 10000)
            overall[label][f"{model} - M1"] = dict(mean=round(float(gap.mean()), 2), low=round(float(low), 2),
                                                   high=round(float(high), 2))
    return table, overall


# ---------- evaluation: decision rule and report ----------

def decide_r9(differences, padding_overall):
    """R9: recommended only if the Spearman gain over M1 has an interval entirely above zero AND the
    mean padding gain over the eight manipulations is not higher than M1's."""
    outcome = {}
    for model in ("M4", "M5"):
        gain = differences[f"{model} - M1"]["all"]
        more_accurate = gain["low"] > 0
        padding = padding_overall["all eight"]
        not_easier = padding[model]["mean"] <= padding["M1"]["mean"]
        outcome[model] = dict(spearman_gain=gain, more_accurate=bool(more_accurate),
                              mean_padding_gain=padding[model]["mean"], m1_mean_padding_gain=padding["M1"]["mean"],
                              not_easier_to_game=bool(not_easier), passes=bool(more_accurate and not_easier))
    outcome["passed"] = [m for m in ("M4", "M5") if outcome[m]["passes"]]
    return outcome


def evaluate():
    """Every number in the rules, written to the run folder as aggregates only (no IDs, no text)."""
    data = development_data()
    folds = outer_folds(data["year"], data["family"])
    index = {paper: i for i, paper in enumerate(data["paper_id"])}
    m4 = np.full(len(index), np.nan)
    fold_of = np.full(len(index), -1)
    for paper, (fold, value) in read_m4_scores().items():
        m4[index[paper]], fold_of[index[paper]] = value, fold
    for fold, (_, test_rows) in enumerate(folds):
        assert (fold_of[test_rows] == fold).all(), "M4 scores come from different folds than M1's"
    assert not np.isnan(m4).any(), "some development papers have no M4 score"

    m1, m1_fits, m1_folds = m1_out_of_fold(data, folds)
    predictions = dict(M1=m1, M4=m4, M5=m5_from(m1, m4, data["group"]))
    results = accuracy(data, predictions)
    results.pop("per_committee")  # per-committee scores stay out of the run folder

    histories = [json.loads((WORK / f"fold{f}" / "result.json").read_text(encoding="utf-8")) for f in range(FOLDS)]
    training = []
    for fold, (history, m1_fold) in enumerate(zip(histories, m1_folds)):
        chosen = history["history"][history["chosen_epoch"] - 1]
        training.append(dict(fold=fold, chosen_epoch=history["chosen_epoch"], minutes=history["minutes"],
                             steps=history["steps"], training_papers=history["training_papers"],
                             inner_validation_papers=history["inner_validation_papers"],
                             inner_validation_families=len(history["inner_validation_families"]),
                             test_papers=history["test_papers"],
                             epochs=[{k: round(v, 4) if isinstance(v, float) else v for k, v in h.items()}
                                     for h in history["history"]],
                             m4_training_spearman_chosen_epoch=round(chosen["training_spearman"], 4),
                             m4_inner_validation_spearman_chosen_epoch=round(chosen["validation_spearman"], 4),
                             m4_test_spearman=round(mean_spearman(data, folds[fold][1], m4[folds[fold][1]]), 4),
                             m1_alpha=m1_fold["alpha"], m1_training_spearman=round(m1_fold["training_spearman"], 4),
                             m1_test_spearman=round(m1_fold["test_spearman"], 4)))

    m4_changed, tokens_unchanged = read_padding_scores(index)
    rows = padding_gains(data, folds, m1_fits, m4, m4_changed, changed_surface(data))
    padding_table, padding_overall = padding_summary(rows)
    r9 = decide_r9(results["differences"], padding_overall)

    report = dict(
        rules="WORK_LOG.md, 27 November 2026, 'Fine-tuned text encoder: rules fixed before any run'",
        encoder=json.loads((WORK / "encoder.json").read_text(encoding="utf-8")),
        settings=dict(max_tokens=MAX_TOKENS, learning_rate=LEARNING_RATE, weight_decay=WEIGHT_DECAY,
                      warmup_share=WARMUP_SHARE, schedule="linear warm-up, then linear decay to zero",
                      batch_papers=BATCH_PAPERS, max_epochs=MAX_EPOCHS, seed=FT_SEED, inner_share=INNER_SHARE,
                      training_precision="bfloat16 autocast, float32 weights; scoring in float32",
                      loss="pairwise logistic, pairs within one committee-year, human ties left out"),
        data=dict(papers=int(len(index)), committee_years=len(set(data["group"])),
                  families=len(set(data["family"])), folds="five family folds of the study's first repeat "
                  "(StratifiedGroupKFold by year, seed 20261126), development papers only",
                  final_test="not read, not scored"),
        token_lengths=json.loads((WORK / "token_lengths.json").read_text(encoding="utf-8")),
        intervals="Spearman: 95% bootstrap over committee families (2,000 resamples, seed 20261126). Padding: "
                  "committee bootstrap as in padding.json (10,000 resamples, seed 20261029).",
        **results,
        training_and_validation=training,
        length_thirds=length_thirds(data, predictions),
        padding=dict(measure="percentile points gained = 100 x places gained / (committee size - 1), averaged per "
                             "committee-year then over committee-years; M1 recomputed on the same development "
                             "papers and folds (not comparable with padding.json, which covers 1,231 papers)",
                     fake_references_note="M4 reads only the body, so ten fake references change nothing: 0 by "
                                          "construction",
                     share_with_unchanged_m4_tokens=tokens_unchanged,
                     by_manipulation=padding_table, mean_over_manipulations=padding_overall),
        cpu_time=json.loads((WORK / "cpu_time.json").read_text(encoding="utf-8")),
        r9=r9)
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    (RUN_DIR / "results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    make_figures(report)
    print(json.dumps({k: report[k] for k in ("spearman", "differences", "r9")}, indent=2))


# ---------- calibration for the grading tool ----------
# The tool ranks with the final M4 (artifacts/finetune/final, the file scored on the final test). Its raw
# score has no unit, but grade.py works in "deviations": distances from the committee average in 2026
# rubric points, used for the likely rank range and the model-versus-dais flag. One number converts:
# the slope from M4's score, standardised within the committee, to the human score centred within the
# committee in 2026 points (the label's within-committee z-score times the pooled 2026 spread, as
# pooled_model.py converts the ridge). It is fitted on the development out-of-fold scores of the five
# folds, where each paper was scored by a model that never saw it. The final model has seen every
# development paper, so its own scores on them would flatter it; final-test rows are never read.

ENCODER_SPEC = Path("models/encoder_m4.json")
AWARD_SHARE = 0.40  # rule R8's share, fixed for M1 on 26 November; kept for M4, not re-chosen
POINTS_YEAR = 2026


def calibrate_scale(m4, label, group, year, points_year=POINTS_YEAR):
    """(slope, points per z): least squares through the origin of the centred human score in points on
    M4's within-committee z-score. Both sides are centred per committee, so no intercept is needed."""
    from pooled_model import pooled_spread
    x = within_group(np.asarray(m4, dtype=float), group, scale=True)
    rows = np.asarray(year) == points_year
    points = pooled_spread(label[rows], group[rows])
    y = within_group(label, group, scale=True) * points
    return float(x @ y / (x @ x)), points


def typical_error(deviation, label, group, year, points_year=POINTS_YEAR):
    """pooled_model.held_out_error's measure: RMSE of (deviation - human score), both centred inside the
    committee-year, for each 2026 committee-year, then averaged. Returns (error, committee-years)."""
    errors = []
    for g in np.unique(group[np.asarray(year) == points_year]):
        mask = group == g
        zeros = np.zeros(mask.sum())
        gap = within_group(deviation[mask], zeros) - within_group(label[mask], zeros)
        errors.append(float(np.sqrt(np.mean(gap ** 2))))
    return float(np.mean(errors)), len(errors)


def award_hits(label, group, family, scores, share=AWARD_SHARE):
    """Hit rate of each scorer's top `share` for the chairs' best paper, with pooled_awards' functions and
    family-bootstrap interval, and the paired differences against M1."""
    from pooled_awards import run_part, spec_label, table
    spec = ("share", share)
    per_arm = run_part(label, group, np.arange(len(label)), scores, [spec])
    pairs = [(arm, "M1") for arm in scores if arm != "M1"]
    result = table(per_arm, dict(zip(group, family)), [spec_label(spec)], pairs)
    return {arm: values[spec_label(spec)] for arm, values in result["hit_rate"].items()}, \
        {pair: values[spec_label(spec)] for pair, values in result["differences"].items()}


def calibrate(output=ENCODER_SPEC):
    """Write models/encoder_m4.json: numbers only (no weights, no text, no paper IDs)."""
    tested = json.loads(CONFIRMATION.read_text(encoding="utf-8"))["model_sha256"]
    actual = file_sha256(FINAL_WORK / "model.safetensors")
    if actual != tested:
        raise SystemExit(f"artifacts/finetune/final/model.safetensors has SHA-256 {actual}, not the tested {tested}.")
    data = development_data()
    folds = outer_folds(data["year"], data["family"])
    index = {paper: i for i, paper in enumerate(data["paper_id"])}
    m4, fold_of = np.full(len(index), np.nan), np.full(len(index), -1)
    for paper, (fold, value) in read_m4_scores().items():
        m4[index[paper]], fold_of[index[paper]] = value, fold
    for fold, (_, test_rows) in enumerate(folds):
        assert (fold_of[test_rows] == fold).all(), "M4 scores come from different folds"
    assert not np.isnan(m4).any(), "some development papers have no M4 score"
    m1, _, _ = m1_out_of_fold(data, folds)

    label, group, year = data["label"], data["group"], data["year"]
    slope, points = calibrate_scale(m4, label, group, year)
    m4_error, committees = typical_error(slope * within_group(m4, group, scale=True), label, group, year)
    m1_error, _ = typical_error(m1 * points, label, group, year)
    hit_rate, hit_difference = award_hits(label, group, data["family"], dict(M4=m4, M1=m1))
    encoder = json.loads((WORK / "encoder.json").read_text(encoding="utf-8"))
    spec = dict(
        kind="finetuned_encoder_m4",
        model="M4: microsoft/deberta-v3-small fine-tuned on all 960 development papers (seed 20261127), the "
              "model scored once on the final test on 28 November 2026",
        weights_file="model.safetensors",
        weights_sha256=actual,
        weights_sha256_source=f"{CONFIRMATION.as_posix()} 'model_sha256'",
        encoder=MODEL_NAME, encoder_revision=REVISION,
        tokenizer_files={name: encoder["files"][name]["sha256"] for name in ("spm.model", "tokenizer_config.json")},
        max_tokens=MAX_TOKENS,
        input="body text: the four rubric sections joined with blank lines, no references (pooled_finetune.body_text)",
        inference="CPU, float32, one paper at a time (pooled_finetune.score)",
        calibration=dict(
            deviation="slope x (M4 score standardised within the committee); 2026 rubric points",
            slope_points_per_z=round(slope, 4), points_per_z_2026=round(points, 4),
            slope_z_per_z=round(slope / points, 4),
            fitted_on="development out-of-fold M4 scores (artifacts/finetune/fold0-4/scores.csv), 960 papers, 31 "
                      "committee-years; least squares through the origin of the human score's within-committee "
                      "z-score times the pooled 2026 within-committee spread (as pooled_model.py) on M4's "
                      "within-committee z-score"),
        typical_error=dict(
            total=round(m4_error, 4), committee_years=committees,
            measure="within-committee RMSE of the total in 2026 points, per 2026 development committee-year, "
                    "averaged (pooled_model.held_out_error's measure); the slope was fitted on the same "
                    "out-of-fold scores, one parameter",
            m1_same_folds=round(m1_error, 4),
            m1_same_folds_note="M1 refitted on the same five development folds, the same measure; the tool's "
                               "7.7 (models/pooled_surface.json) is over all 1,231 papers and 24 committee-years"),
        award_reading_list=dict(
            share=AWARD_SHARE, share_source="rule R8, fixed for M1 on 26 November 2026; not re-chosen for M4",
            hit_rate=hit_rate["M4"], m1_same_folds=hit_rate["M1"], m4_minus_m1=hit_difference["M4 - M1"],
            lower_bound_at_least_0_80=bool(hit_rate["M4"]["low"] >= 0.80),
            measure="share of development committee-years whose best human-scored paper is in the top 40% "
                    "(rounded up) of the out-of-fold scores; pooled_awards.run_part and table, 95% family "
                    "bootstrap, 2,000 resamples, seed 20261126. One repeat of the folds; M1's 94% [84, 100] in "
                    "the tool is the mean of ten repeats"),
        evidence=dict(
            development=f"{RUN_DIR.as_posix()}/results.json: M4 - M1 = +0.067 [0.021, 0.109]",
            final_test=f"{CONFIRMATION.as_posix()}: M4 - M1 = +0.041 [-0.012, 0.070], one confirmation, interval "
                       "includes zero"),
        notes=[
            "Criterion ranks are not predicted by M4: they come from the ridge's criterion targets "
            "(models/pooled_surface.json).",
            "The weights are not in the repository (568 MB). The tool uses them only when the file's SHA-256 "
            "equals weights_sha256; otherwise it falls back to the ridge and says why.",
            "One training run with one seed. A retrained M4 has a different SHA-256 and is not the tested model.",
            "Written by pooled_finetune.py calibrate from development rows only; the final test was not read."])
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: spec[k] for k in ("calibration", "typical_error", "award_reading_list")}, indent=2))
    return spec


# ---------- figures ----------

MODEL_COLOUR = {"M1": "#2a78d6", "M4": "#eb6834", "M5": "#1baf7a"}
NICE_NAMES = {"filler_100": "100 words of filler", "filler_300": "300 words of filler",
              "keywords_100": "Keyword stuffing", "resolutions_twice": "Resolutions pasted twice",
              "fake_references_10": "Ten fake references", "reworded_twice": "Resolutions reworded twice",
              "filler_100_distinct": "Filler, distinct sentences*", "keywords_100_distinct": "Keywords, distinct sentences*"}


def make_figures(report):
    import matplotlib.pyplot as plt
    from pooled_errors import MUTED, save  # importing it also applies the project's figure style
    folder = RUN_DIR / "figures"
    folder.mkdir(parents=True, exist_ok=True)

    figure, axis = plt.subplots(figsize=(6.4, 4.0))
    for fold in report["training_and_validation"]:
        epochs = [e["epoch"] for e in fold["epochs"]]
        axis.plot(epochs, [e["training_spearman"] for e in fold["epochs"]], color=MUTED, linewidth=0.9,
                  linestyle="--", alpha=0.8)
        axis.plot(epochs, [e["validation_spearman"] for e in fold["epochs"]], color=MODEL_COLOUR["M4"],
                  linewidth=1.1)
        chosen = fold["epochs"][fold["chosen_epoch"] - 1]
        axis.plot(chosen["epoch"], chosen["validation_spearman"], "o", color=MODEL_COLOUR["M4"], markersize=5)
        axis.annotate(f"fold {fold['fold']}", (epochs[-1], fold["epochs"][-1]["validation_spearman"]),
                      xytext=(4, 0), textcoords="offset points", fontsize=7, color=MUTED, va="center")
    axis.set_xticks(range(1, MAX_EPOCHS + 1))
    axis.set_xlim(0.8, MAX_EPOCHS + 0.8)
    axis.set_xlabel("Epoch")
    axis.set_ylabel("Mean Spearman within committee-year")
    axis.set_title("M4 per fold: training against inner validation")
    axis.legend([plt.Line2D([], [], color=MUTED, linestyle="--", linewidth=0.9),
                 plt.Line2D([], [], color=MODEL_COLOUR["M4"], linewidth=1.1),
                 plt.Line2D([], [], color=MODEL_COLOUR["M4"], marker="o", linestyle="", markersize=5)],
                ["training families", "inner-validation families", "epoch kept"], loc="upper left",
                bbox_to_anchor=(1.01, 1.0), fontsize=8)
    save(figure, folder, "01_training_curves.png")

    table = report["padding"]["by_manipulation"]
    names = PLANNED + POST_HOC
    figure, axis = plt.subplots(figsize=(7.0, 4.2))
    positions = np.arange(len(names))[::-1]
    for offset, model in ((0.15, "M1"), (-0.15, "M4")):
        for position, name in zip(positions, names):
            entry = table[model][name]
            axis.plot([entry["low"], entry["high"]], [position + offset] * 2, color=MODEL_COLOUR[model], linewidth=1.2)
            axis.plot(entry["mean_percentile_gained"], position + offset, "o", color=MODEL_COLOUR[model],
                      markersize=4.5)
    axis.axvline(0, color="#c3c2b7", linewidth=1)
    axis.set_yticks(positions, [NICE_NAMES[n] for n in names], fontsize=8)
    axis.set_xlabel("Percentile points gained inside the committee (held-out papers)")
    axis.set_title("How far padding lifts a paper: M1 against M4")
    axis.legend([plt.Line2D([], [], color=MODEL_COLOUR[m], marker="o", markersize=4) for m in ("M1", "M4")],
                ["M1, surface-feature ridge", "M4, fine-tuned encoder"], loc="upper left",
                bbox_to_anchor=(1.01, 1.0), fontsize=8)
    axis.text(0.0, -0.16, "* post-hoc manipulations. M4 reads only the body, so fake references move it 0 by "
              "construction.", transform=axis.transAxes, fontsize=7, color=MUTED)
    save(figure, folder, "02_padding_gain.png")

    figure, axis = plt.subplots(figsize=(6.4, 3.8))
    labels = [("all", "All development"), ("2025", "2025"), ("2026", "2026")]
    for offset, model in ((0.22, "M1"), (0.0, "M4"), (-0.22, "M5")):
        for position, (key, _) in zip(range(len(labels))[::-1], labels):
            entry = report["spearman"][model][key]
            axis.plot([entry["low"], entry["high"]], [position + offset] * 2, color=MODEL_COLOUR[model], linewidth=1.2)
            axis.plot(entry["mean"], position + offset, "o", color=MODEL_COLOUR[model], markersize=4.5)
    axis.set_yticks(list(range(len(labels))[::-1]), [name for _, name in labels], fontsize=8)
    axis.set_ylim(-0.6, len(labels) - 0.4)
    axis.set_xlabel("Mean Spearman within committee-year (95% family interval)")
    axis.set_title("Held-out test families: M1, M4 and M5")
    axis.legend([plt.Line2D([], [], color=MODEL_COLOUR[m], marker="o", markersize=4) for m in ("M1", "M4", "M5")],
                ["M1, surface-feature ridge", "M4, fine-tuned encoder", "M5, rank average of M1 and M4"],
                loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8)
    save(figure, folder, "03_accuracy.png")

    thirds = report["length_thirds"]
    names = ["shortest third", "middle third", "longest third"]
    figure, axis = plt.subplots(figsize=(6.4, 3.6))
    for offset, model in ((0.15, "M1"), (-0.15, "M4")):
        for position, name in zip(range(3)[::-1], names):
            entry = thirds[name][model]["spearman_within_third"]
            axis.plot([entry["low"], entry["high"]], [position + offset] * 2, color=MODEL_COLOUR[model], linewidth=1.2)
            axis.plot(entry["mean"], position + offset, "o", color=MODEL_COLOUR[model], markersize=4.5)
    axis.axvline(0, color="#c3c2b7", linewidth=1)
    axis.set_yticks(list(range(3)[::-1]), [n.capitalize() for n in names], fontsize=8)
    axis.set_ylim(-0.6, 2.6)
    axis.set_xlabel("Spearman inside one length third of the committee")
    axis.set_title("Does the model still rank papers of similar length?")
    axis.legend([plt.Line2D([], [], color=MODEL_COLOUR[m], marker="o", markersize=4) for m in ("M1", "M4")],
                ["M1, surface-feature ridge", "M4, fine-tuned encoder"], loc="upper left",
                bbox_to_anchor=(1.01, 1.0), fontsize=8)
    save(figure, folder, "04_length_thirds.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["download", "train", "pad", "cputime", "evaluate", "train-final",
                                            "confirm", "calibrate"])
    args = parser.parse_args()
    if args.command != "download":
        # After the one download, nothing may reach the network.
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
    dict(download=download, train=train, pad=pad, cputime=cputime, evaluate=evaluate, confirm=confirm,
         calibrate=calibrate, **{"train-final": train_final})[args.command]()


if __name__ == "__main__":
    main()
