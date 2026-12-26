"""Local web page for grade.py: upload one committee's position papers and see their ranks.

The server listens on 127.0.0.1 only. Uploaded files go to a temporary folder that is deleted as soon as
the batch is graded or discarded, and when the server stops. The response holds ranks, checks and flags,
never paper text; with --scale-position it also holds each rank placed on the grade scale, which the page
labels as not a predicted grade. Nothing is sent to any other service. The ranking model is chosen once when the
server starts (encoder_rank.choose: the fine-tuned encoder if its tested weights are present, else the ridge) and
loaded on the first batch; the page shows which model ranked and, on a fallback, why.
"""

import argparse
import json
import os
import re
import secrets
import shutil
import tempfile
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import encoder_rank
from format_rules import CHECKS
from grade import AWARD_READING_HIT, AWARD_READING_SHARE, CHECK_TEXT, CONTENT, DEFAULT_MODEL, LABELS, \
    SCALE_POSITION_NOTE, assess, collect, load_inputs, read_grades
from papergrader import CRITERIA

ROOT = Path(__file__).resolve().parent
PAPER_TYPES = {".docx", ".pdf"}
MAX_FILE_BYTES = 30_000_000
MAX_FILES = 400


class Batches:
    """Uploaded files, one temporary folder per batch, kept only until the batch is graded or discarded."""

    def __init__(self, root):
        self.root = Path(root)
        self.folders = {}
        self.lock = threading.Lock()

    def create(self):
        batch = secrets.token_hex(8)
        folder = self.root / batch
        (folder / "papers").mkdir(parents=True)
        with self.lock:
            self.folders[batch] = folder
        return batch

    def folder(self, batch):
        with self.lock:
            if batch not in self.folders:
                raise KeyError("This batch no longer exists; upload the papers again.")
            return self.folders[batch]

    def add(self, batch, name, stream, size):
        folder = self.folder(batch)
        name = Path(name.replace("\\", "/")).name
        suffix = Path(name).suffix.lower()
        if suffix == ".doc":
            raise ValueError(f"{name} is a legacy .doc file; resave it as .docx in Word and add it again.")
        if suffix == ".csv":
            target = folder / "grades.csv"
        elif suffix in PAPER_TYPES and Path(name).stem.strip():
            target = folder / "papers" / name
        else:
            raise ValueError(f"Not a .docx or .pdf paper, or a grades .csv: {name}")
        if suffix != ".csv" and (target.exists() or len(list(target.parent.iterdir())) >= MAX_FILES):
            raise ValueError(f"{name} was already added, or the batch is full ({MAX_FILES} files).")
        if not 0 < size <= MAX_FILE_BYTES:
            raise ValueError(f"{name} is empty or larger than {MAX_FILE_BYTES // 1_000_000} MB.")
        try:
            with open(target, "wb") as out:
                remaining = size
                while remaining:
                    chunk = stream.read(min(remaining, 1 << 20))
                    if not chunk:
                        raise ValueError(f"{name} did not arrive completely.")
                    out.write(chunk)
                    remaining -= len(chunk)
        except BaseException:
            # A partial file would be graded, and would block sending the same file again.
            target.unlink(missing_ok=True)
            raise

    def discard(self, batch):
        with self.lock:
            folder = self.folders.pop(batch, None)
        if folder is not None:
            shutil.rmtree(folder, ignore_errors=True)


def to_json(value):
    """Numpy numbers to plain JSON."""
    return value.item() if hasattr(value, "item") else str(value)


def grade_batch(folder, settings, inputs, emblem_bank, cache_dir, scale_position=False, ranker=None):
    """Rank one uploaded batch. The placed rank (grade.place) is left out of the rows unless scale_position
    is on; then it is sent as scale_position, never as a grade. ranker: encoder_rank.Ranker (None: the ridge)."""
    ranker = ranker or encoder_rank.Ranker()
    model, format_run, error = inputs
    mean = float(settings.get("mean", model["label_mean"]["total"]))
    sd = float(settings.get("sd", model["label_sd"]["total"]))
    if not sd > 0:
        raise ValueError("The spread must be above zero.")
    papers = collect([folder / "papers"])
    grades_path = folder / "grades.csv"
    grades = read_grades(grades_path, papers) if grades_path.is_file() else None
    rows, graders = assess(papers, model, format_run, mean, sd, error, grades, emblem_bank, cache_dir, ranker=ranker)
    for row in rows:
        placed = row.pop("grade", None)
        if scale_position:
            row["scale_position"] = placed
    # Read after assess: a fallback during this batch is reported, with the ridge's error and hit rate.
    return dict(rows=rows, graders=graders, mean=mean, sd=sd, typical_error=ranker.error(error),
                used_grades=grades is not None, scale_position=scale_position, ranking_opening=ranker.opening(),
                award_hit=ranker.award_hit(AWARD_READING_HIT), **ranker.describe(),
                penalties={c: format_run["penalties"][c] for c in CHECKS} if format_run else None)


def make_handler(batches, inputs, port, token, emblem_bank, cache_dir, scale_position=False, ranker=None):
    allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
    ranker = ranker or encoder_rank.Ranker()
    grading = threading.Lock()
    model, _, error = inputs

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, body, content_type="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False, default=to_json).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; "
                                                        "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
                                                        "frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def same_origin(self):
            if self.headers.get("Host") not in allowed:
                return False
            origin = self.headers.get("Origin")
            return not origin or origin in {f"http://{host}" for host in allowed}

        def do_GET(self):
            if not self.same_origin():
                return self.reply(403, {"error": "Local access only."})
            path = urlparse(self.path).path
            if path == "/api/settings":
                return self.reply(200, dict(token=token, mean=model["label_mean"]["total"],
                                            sd=model["label_sd"]["total"], error=error,
                                            emblem_check=bool(emblem_bank and Path(emblem_bank).is_file()),
                                            criteria=CRITERIA, content=CONTENT, labels=LABELS, check_text=CHECK_TEXT,
                                            max_file_mb=MAX_FILE_BYTES // 1_000_000,
                                            award_share=AWARD_READING_SHARE, scale_position=scale_position,
                                            scale_position_note=SCALE_POSITION_NOTE, **ranker.describe()))
            if path == "/favicon.ico":
                return self.reply(204, b"", "image/x-icon")
            static = {"/": ("index.html", "text/html; charset=utf-8"),
                      "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                      "/style.css": ("style.css", "text/css; charset=utf-8")}
            if path in static:
                file, mime = static[path]
                return self.reply(200, (ROOT / "grade_ui" / file).read_bytes(), mime)
            return self.reply(404, {"error": "Not found."})

        def do_POST(self):
            if not self.same_origin() or self.headers.get("X-Grade-Token") != token:
                return self.reply(403, {"error": "Local authorization failed. Reload the page."})
            path = urlparse(self.path).path
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if path == "/api/batch":
                    return self.reply(200, {"batch": batches.create()})
                match = re.fullmatch(r"/api/batch/([0-9a-f]{16})/(file|grade|discard)", path)
                if not match:
                    return self.reply(404, {"error": "Not found."})
                batch, action = match.groups()
                if action == "file":
                    batches.add(batch, unquote(self.headers.get("X-File-Name", "")), self.rfile, size)
                    return self.reply(200, {"ok": True})
                if action == "discard":
                    batches.discard(batch)
                    return self.reply(200, {"ok": True})
                if not 0 <= size <= 10_000:
                    raise ValueError("Invalid settings.")
                settings = json.loads(self.rfile.read(size) or b"{}")
                folder = batches.folder(batch)
                try:
                    with grading:
                        return self.reply(200, grade_batch(folder, settings, inputs, emblem_bank, cache_dir,
                                                           scale_position, ranker))
                finally:
                    batches.discard(batch)
            except SystemExit as exc:
                return self.reply(400, {"error": str(exc)})
            except (KeyError, ValueError) as exc:
                return self.reply(400, {"error": str(exc.args[0]) if exc.args else "Invalid request."})
            except Exception as exc:
                traceback.print_exc()
                return self.reply(500, {"error": f"Grading failed ({type(exc).__name__}). See the server window."})

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--format-run", default="artifacts/format/run.json")
    parser.add_argument("--evaluation", default="artifacts/baselines/minilm/summary.csv")
    parser.add_argument("--emblem-bank", default="artifacts/format/emblem_bank.npz")
    parser.add_argument("--cache-dir", default="artifacts/models")
    parser.add_argument("--scale-position", action="store_true",
                        help="Also show each rank placed on the usual grade scale, labelled as not a predicted grade. "
                             "Off by default.")
    parser.add_argument("--encoder", help="Folder of the fine-tuned encoder's weights (default: $PAPERGRADER_ENCODER, "
                                          f"then {encoder_rank.DEFAULT_FOLDER}); used only if its SHA-256 is the "
                                          "tested model's")
    parser.add_argument("--ridge", action="store_true",
                        help="Rank with the ridge (M1) even if the encoder is available")
    parser.add_argument("--device", type=str.lower, choices=encoder_rank.VALID_DEVICES,
                        help="Compute device for the fine-tuned encoder: auto, cpu, cuda, or mps "
                             f"(default: ${encoder_rank.ENV_DEVICE} or auto)")
    args = parser.parse_args()
    # The emblem model is read from the local cache; never contact the model hub while papers are open.
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    try:
        ranker = encoder_rank.choose(args.encoder, args.ridge, device=args.device)
    except ValueError as error:  # an unknown device name in the environment
        parser.error(str(error))
    inputs = load_inputs(args.model, args.format_run, args.evaluation)
    with tempfile.TemporaryDirectory(prefix="papergrader-") as root:
        handler = make_handler(Batches(root), inputs, args.port, secrets.token_urlsafe(32),
                               args.emblem_bank, args.cache_dir, args.scale_position, ranker)
        server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
        print(f"PaperGrader: http://127.0.0.1:{args.port}", flush=True)
        print(f"Ranking model: {ranker.name}" + (" (loaded on the first batch)" if ranker.uses_encoder else
                                                   f"; the fine-tuned encoder is not used because {ranker.reason}"
                                                   if ranker.reason else ""), flush=True)
        print("Papers stay on this computer and are deleted after grading. Press Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()


if __name__ == "__main__":
    main()
