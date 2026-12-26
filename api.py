"""HTTP API for PaperGrader's core inference: rank one committee's position papers.

Serving only. Reading the files, the format checks and the model all live in grade.py,
format_rules.py, final_model.py and encoder_rank.py; this module receives the upload, calls grade.assess
and returns its answer as JSON. The ranking model is chosen when the service starts: the fine-tuned
encoder (M4) if its tested weights, PyTorch, transformers and sentencepiece are present (loaded on the
first request), otherwise the ridge (M1). The slim Docker image has no PyTorch and no weights, so it
always ranks with the ridge. /health and every /rank response say which model ranks and, on a
fallback, why.

Run locally:  uvicorn api:app --host 127.0.0.1 --port 8000 --no-access-log
Environment:  PAPERGRADER_ENCODER (weights folder, default artifacts/finetune/final),
              PAPERGRADER_RIDGE_ONLY=1 (rank with the ridge even if the encoder is available),
              PAPERGRADER_DEVICE=auto|cpu|cuda|mps (compute device for the encoder, default auto)
Docs page:    http://127.0.0.1:8000/docs
"""

import hashlib
import logging
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import encoder_rank
from grade import AWARD_READING_HIT, AWARD_READING_SHARE, CHECK_TEXT, CONTENT, LABELS, DEFAULT_MODEL, assess, collect, \
    load_inputs
from padding_guard import DEFAULT_GUARD, load_guard

API_VERSION = "1.0.0"
PAPER_TYPES = {".docx", ".pdf"}
MAX_FILE_BYTES = 20_000_000      # one Word or PDF file
MAX_FILES = 400                  # about 200 papers with a Word and a PDF file each
MAX_REQUEST_BYTES = 300_000_000  # the whole upload, checked before it is parsed
CHUNK = 1 << 20
UPLOAD_PREFIX = "papergrader-api-"  # then the server's process ID: papergrader-api-<pid>-<random>

# Counts and timings only: never file names, paper text or error details that could hold them.
log = logging.getLogger("papergrader.api")
if not log.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False

DESCRIPTION = """
Ranks the position papers of **one Model UN committee** against each other. The overall rank comes from
the fine-tuned text encoder (M4, `microsoft/deberta-v3-small` fine-tuned on 960 development papers) when
its tested weights and PyTorch are present, and otherwise from the ridge regression on 15 surface
features (M1, trained on 1,231 graded papers from the 2025 and 2026 conferences). Criterion ranks always
come from the ridge. `ranked_by` and `fallback_reason` in every response (and in `/health`) say which
model ranked and, if the encoder was not used, why. The slim Docker image ranks with the ridge only. It
does not predict an absolute grade, and a single paper cannot be ranked: send the whole committee. The
dais remains the final grader.

**Privacy.** Uploaded files are written to a temporary folder that is deleted when the request
ends. Nothing is stored. The service logs only counts and timings, never file names or text, and
it makes no outbound network calls. (This page's own scripts are loaded by your browser from a
public CDN; the service itself does not contact it.)

**Format points.** The fitted format penalties are not part of the repository. Without them,
`format_points` is null and `format_points_available` is false; the failed format checks are
still listed. The emblem check is not run by this API.

**Padding check.** A paper that looks padded (repeated sentences, far more words or keywords than the
committee's other papers, generic sentences, repeated reference lines) gets a "Possible padding" line
in its `flags`. It is a reason to look, not proof, and it never changes a rank. It needs at least
five graded papers; `padding_check` says whether it ran.

**Award reading list.** `award_reading_list` is true for the top 40% of the ranked papers, rounded up
to a whole paper (`award_reading_list_size`, `award_reading_share`). It is a list for the chairs to
read first for awards, not a choice of winner: neither the model nor one chair alone reliably names
the best paper. `award_reading_hit_rate` gives the development hit rate of the model that ranked: 94%
of committee-years (95% interval 84 to 100) for both the ridge and the encoder; this cannot be
confirmed on untouched data until the next conference.
Papers in `not_graded` are never on the list and have to be read by the chairs anyway.

**Status.** The Dockerfile in the repository was written but the image has not been built and
tested yet; the service was tested by running it directly with Python.
"""


class Check(BaseModel):
    id: str
    text: str


class RankedPaper(BaseModel):
    paper: str = Field(description="File name without extension; a .docx and a .pdf with the same name are one paper")
    files: str = Field(description="Which files were received for the paper: pdf, word or pdf+word")
    rank: int = Field(description="1 is the strongest paper in the committee")
    of: int = Field(description="Number of papers ranked")
    deviation: float = Field(description="Predicted distance from the committee average, in 2026 rubric points")
    likely_rank_range: Optional[list[int]] = Field(
        description="Best and worst rank if the paper's true standing were one typical model error better or worse")
    criterion_ranks: dict[str, int]
    words: int = Field(description="Words read from the paper")
    format_points: Optional[float] = Field(description="Format score out of 5; null when the penalties are unavailable")
    failed_checks: list[Check]
    unchecked: list[Check] = Field(description="Format checks that could not be run on the files received")
    review: list[str] = Field(description="Things a person should check by hand, such as an unreadable file")
    flags: list[str]
    award_reading_list: bool = Field(
        False, description="On the award reading list: among the top 40% of the ranked papers, rounded up. "
                           "Papers for the chairs to read first for awards, not a choice of winner")


class NotGradedPaper(BaseModel):
    paper: str
    files: str
    reason: str


class RankResponse(BaseModel):
    model: str = Field(description="The ridge model file's kind: it gives the criterion ranks, and the overall rank "
                                   "when the encoder is not used")
    ranked_by: str = Field("M1 ridge", description="The model that gave the overall rank")
    ranking_model: str = Field("", description="The ranking model in words")
    fallback_reason: Optional[str] = Field(None, description="Why the ridge ranked instead of the encoder; null when "
                                                             "the encoder ranked")
    award_reading_hit_rate: str = Field(
        "", description="Development hit rate of the ranking model's award reading list")
    papers_received: int
    ranked: list[RankedPaper]
    not_graded: list[NotGradedPaper]
    typical_error_points: Optional[float]
    format_points_available: bool
    padding_check: Optional[str] = Field(
        None, description="Whether the padding check ran or why it was skipped; a flagged paper's reason is in its flags")
    award_reading_list_size: int = Field(0, description="Ranked papers marked award_reading_list")
    award_reading_share: float = Field(AWARD_READING_SHARE,
                                       description="Share of the ranked papers on the award reading list, rounded up")
    seconds: float


class Health(BaseModel):
    status: str
    version: str
    model: str = Field(description="The ridge model file's kind (criterion ranks; overall rank on a fallback)")
    ranked_by: str = Field("M1 ridge", description="The model that gives the overall rank")
    ranking_model: str = ""
    fallback_reason: Optional[str] = Field(None, description="Why the ridge ranks instead of the encoder")
    encoder_loaded: bool = Field(False, description="Whether the encoder is in memory (it loads on the first request)")
    encoder_weights_sha256: Optional[str] = None
    device: Optional[str] = Field(None, description="Compute device running the encoder once loaded (cuda, mps, or cpu)")
    model_sha256: str
    trained_on_papers: int
    trained_on_committee_years: int
    trained_on_families: Optional[int]
    format_points_available: bool
    emblem_check: bool
    padding_guard: bool = Field(False, description="Whether the padding guard file is loaded (review flag only)")


def check_list(ids):
    return [Check(id=c, text=CHECK_TEXT[c]) for c in ids]


def to_response(rows, model_kind, received, error, format_available, seconds, ranker=None):
    ranked = [r for r in rows if not r.get("not_graded")]
    ranker = ranker or encoder_rank.Ranker()
    status = ranker.describe()
    return RankResponse(
        model=model_kind, papers_received=received, typical_error_points=ranker.error(error),
        ranked_by=status["ranked_by"], ranking_model=status["ranking_model"],
        fallback_reason=status["fallback_reason"], award_reading_hit_rate=ranker.award_hit(AWARD_READING_HIT),
        format_points_available=format_available, seconds=round(seconds, 3),
        padding_check=next((r.get("padding_check") for r in ranked), None),
        award_reading_list_size=sum(bool(r.get("award_reading_list")) for r in ranked),
        award_reading_share=AWARD_READING_SHARE,
        ranked=[RankedPaper(
            paper=r["paper"], files=r["files"], rank=int(r["rank"]), of=len(ranked),
            deviation=round(float(r["total_deviation"]), 3),
            likely_rank_range=[r["likely_best"], r["likely_worst"]] if "likely_best" in r else None,
            criterion_ranks={LABELS[t]: int(r[f"{t}_rank"]) for t in CONTENT}, words=int(r["words"]),
            format_points=r["format_points"], failed_checks=check_list(r["failed_checks"]),
            unchecked=check_list(r["unknown_checks"]), review=r["review"], flags=r["flags"],
            award_reading_list=bool(r.get("award_reading_list"))) for r in ranked],
        not_graded=[NotGradedPaper(paper=r["paper"], files=r["files"], reason=r["not_graded"])
                    for r in rows if r.get("not_graded")])


def safe_name(raw):
    """The bare file name, without any folder part a client may send."""
    name = Path((raw or "").replace("\\", "/")).name.strip()
    if not Path(name).stem.strip() or name.startswith("."):
        raise HTTPException(400, f"A file has no usable name: {raw!r}")
    return name


def save_upload(upload, folder):
    """Write one uploaded paper into the request's folder, refusing wrong types and oversize files."""
    name = safe_name(upload.filename)
    suffix = Path(name).suffix.lower()
    if suffix == ".doc":
        raise HTTPException(415, f"{name} is a legacy .doc file; resave it as .docx in Word and send it again.")
    if suffix not in PAPER_TYPES:
        raise HTTPException(415, f"Only .docx and .pdf papers are accepted: {name}")
    target = folder / name
    if any(p.name.lower() == name.lower() for p in folder.iterdir()):
        raise HTTPException(400, f"{name} was sent twice.")
    size = 0
    with open(target, "wb") as out:
        while chunk := upload.file.read(CHUNK):
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                raise HTTPException(413, f"{name} is larger than {MAX_FILE_BYTES // 1_000_000} MB.")
            out.write(chunk)
    if size == 0:
        raise HTTPException(400, f"{name} is empty.")


def remove_stale_uploads(folder=None):
    """Delete upload folders left by a server process that no longer runs. A process killed during a request
    (a crash, an out-of-memory kill) never reaches the request's cleanup, so its uploaded papers would stay on
    disk (found by scripts/reliability_check.py). Folders of live processes, and folders whose owner cannot
    be told, are kept. POSIX only: on Windows os.kill(pid, 0) would end the process instead of probing it."""
    if os.name != "posix":
        return 0
    removed = 0
    for path in Path(folder or tempfile.gettempdir()).glob(UPLOAD_PREFIX + "*"):
        pid = path.name[len(UPLOAD_PREFIX):].split("-", 1)[0]
        if not path.is_dir() or not pid.isdigit() or int(pid) == os.getpid():
            continue
        try:
            os.kill(int(pid), 0)
        except ProcessLookupError:  # its process is gone
            shutil.rmtree(path, ignore_errors=True)
            removed += 1
        except OSError:  # alive under another user, or unknown: keep it
            pass
    return removed


def create_app(model_path=None, format_run_path=None, evaluation_path=None, guard_path=None, encoder_path=None,
               force_ridge=False, ranker=None):
    """The service. Paths default to the environment (PAPERGRADER_MODEL, PAPERGRADER_FORMAT_RUN,
    PAPERGRADER_GUARD, PAPERGRADER_ENCODER), then to the repository's defaults. The ranking model is chosen
    here, once (encoder_rank.choose; PAPERGRADER_RIDGE_ONLY=1 or force_ridge keeps the ridge); ranker
    replaces that choice (tests)."""
    ranker = ranker or encoder_rank.choose(encoder_path, force_ridge)
    model_path = model_path or os.environ.get("PAPERGRADER_MODEL", DEFAULT_MODEL)
    guard = load_guard(guard_path or os.environ.get("PAPERGRADER_GUARD", DEFAULT_GUARD))
    format_run_path = format_run_path or os.environ.get("PAPERGRADER_FORMAT_RUN", "artifacts/format/run.json")
    evaluation_path = evaluation_path or "artifacts/baselines/minilm/summary.csv"
    model, format_run, error = load_inputs(model_path, format_run_path, evaluation_path)
    model_sha = hashlib.sha256(Path(model_path).read_bytes()).hexdigest()
    kind = model.get("kind", "handcrafted_ridge_within_committee")
    grading = threading.Lock()  # one committee at a time keeps memory use predictable
    stale = remove_stale_uploads()
    if stale:
        log.warning("removed %d upload folder(s) left by a server process that stopped during a request", stale)

    app = FastAPI(title="PaperGrader API", version=API_VERSION, description=DESCRIPTION)

    @app.middleware("http")
    async def limit_size(request: Request, call_next):
        length = request.headers.get("content-length")
        if length is not None and (not length.isdigit() or int(length) > MAX_REQUEST_BYTES):
            return JSONResponse({"detail": f"The upload is larger than {MAX_REQUEST_BYTES // 1_000_000} MB."},
                                status_code=413)
        return await call_next(request)

    @app.get("/health", response_model=Health, summary="Model and service status")
    def health():
        return Health(status="ok", version=API_VERSION, model=kind, model_sha256=model_sha, **ranker.describe(),
                      trained_on_papers=int(model.get("papers", 0)),
                      trained_on_committee_years=int(model.get("committee_years", model.get("committees", 0))),
                      trained_on_families=model.get("families"), format_points_available=format_run is not None,
                      emblem_check=False, padding_guard=guard is not None)

    @app.post("/rank", response_model=RankResponse, summary="Rank one committee's papers",
              responses={400: {"description": "Bad upload"}, 413: {"description": "Too large"},
                         415: {"description": "Not a .docx or .pdf file"},
                         422: {"description": "Fewer than two papers could be graded"}})
    def rank(files: list[UploadFile] = File(description="One committee's papers as .docx and/or .pdf; "
                                                        "paper.docx and paper.pdf are the same paper")):
        start = time.perf_counter()
        if len(files) > MAX_FILES:
            raise HTTPException(413, f"At most {MAX_FILES} files per request.")
        folder = Path(tempfile.mkdtemp(prefix=f"{UPLOAD_PREFIX}{os.getpid()}-"))
        try:
            for upload in files:
                save_upload(upload, folder)
            papers = collect([folder])
            try:
                with grading:
                    rows, _ = assess(papers, model, format_run, model["label_mean"]["total"],
                                     model["label_sd"]["total"], error, grades=None, emblem_bank=None,
                                     guard=guard, ranker=ranker)
            except SystemExit as exc:  # grade.py's refusal: too few gradable papers
                raise HTTPException(422, str(exc)) from None
        except HTTPException:
            raise
        except Exception as exc:
            # Handled here, not by the server: its traceback could name a paper's file.
            log.error("request failed: %s", type(exc).__name__)
            raise HTTPException(500, f"Grading failed ({type(exc).__name__}).") from None
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        seconds = time.perf_counter() - start
        ungraded = sum(bool(r.get("not_graded")) for r in rows)
        log.info("ranked %d papers (%d not graded) from %d files in %.2f s with the %s", len(rows) - ungraded,
                 ungraded, len(files), seconds, ranker.short)
        return to_response(rows, kind, len(papers), error, format_run is not None, seconds, ranker)

    return app


app = create_app()
