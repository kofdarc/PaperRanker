"""The HTTP API on synthetic Word files, through FastAPI's test client (no server, no network)."""

import json
import logging
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

import api
from format_rules import CHECKS
from tests.test_format_rules import BODY, compliant_body, docx, paragraph

BODIES = {"long": paragraph(BODY * 4) * 4 + compliant_body(), "mid": paragraph(BODY * 2) * 2 + compliant_body(),
          "short": compliant_body()}


def paper_bytes(body):
    with tempfile.TemporaryDirectory() as folder:
        return docx(folder, body).read_bytes()


def upload(name, data, kind="application/octet-stream"):
    return ("files", (name, data, kind))


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        api.log.setLevel(logging.WARNING)  # the per-request count lines are not needed in test output
        # The repository's model and no format penalties, as in the Docker image.
        cls.client = TestClient(api.create_app(format_run_path="no-such-file.json", force_ridge=True))
        cls.papers = {name: paper_bytes(body) for name, body in BODIES.items()}

    def committee(self, *extra):
        return [upload(f"{name}.docx", data) for name, data in self.papers.items()] + list(extra)

    def test_health_names_the_model_and_its_training_data(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["model"], "pooled_surface_ridge_within_committee")
        self.assertEqual((body["trained_on_papers"], body["trained_on_committee_years"]), (1231, 40))
        self.assertFalse(body["format_points_available"])
        self.assertEqual(len(body["model_sha256"]), 64)
        self.assertIn("device", body)
        self.assertIsNone(body["device"])

    def test_a_committee_is_ranked_without_format_penalties(self):
        response = self.client.post("/rank", files=self.committee())
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual([p["paper"] for p in body["ranked"]], ["long", "mid", "short"])
        self.assertEqual([p["rank"] for p in body["ranked"]], [1, 2, 3])
        self.assertEqual(body["not_graded"], [])
        self.assertFalse(body["format_points_available"])
        first = body["ranked"][0]
        self.assertEqual(first["of"], 3)
        self.assertGreater(first["deviation"], body["ranked"][-1]["deviation"])
        self.assertEqual(len(first["likely_rank_range"]), 2)
        self.assertIsNone(first["format_points"])
        # Without a PDF the page and emblem checks cannot run; they are listed, not dropped.
        self.assertIn("image_top_right", [c["id"] for c in first["unchecked"]])
        self.assertEqual(set(first["criterion_ranks"]), {"Introduction", "National actions",
                                                         "International actions", "Resolutions"})

    def test_format_points_are_given_when_the_penalties_exist(self):
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder) / "run.json"
            run.write_text(json.dumps({"penalties": {c: .25 for c in CHECKS}}), encoding="utf-8")
            client = TestClient(api.create_app(format_run_path=str(run), force_ridge=True))
            body = client.post("/rank", files=self.committee()).json()
        self.assertTrue(body["format_points_available"])
        self.assertTrue(all(0 <= p["format_points"] <= 5 for p in body["ranked"]))
        # The ranking does not depend on the format penalties.
        plain = self.client.post("/rank", files=self.committee()).json()
        self.assertEqual([(p["paper"], p["deviation"]) for p in body["ranked"]],
                         [(p["paper"], p["deviation"]) for p in plain["ranked"]])

    def test_a_damaged_file_is_reported_and_the_rest_are_ranked(self):
        response = self.client.post("/rank", files=self.committee(
            upload("broken.docx", b"PK\x03\x04 this is not a complete file")))
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["papers_received"], 4)
        self.assertEqual([p["rank"] for p in body["ranked"]], [1, 2, 3])
        self.assertEqual(len(body["not_graded"]), 1)
        self.assertEqual(body["not_graded"][0]["paper"], "broken")
        self.assertIn("The Word file is damaged", body["not_graded"][0]["reason"])

    def test_award_reading_list_is_marked_on_ranked_papers_only(self):
        body = self.client.post("/rank", files=self.committee(
            upload("broken.docx", b"PK\x03\x04 this is not a complete file"))).json()
        # Three ranked papers: ceil(0.4 x 3) = 2, by rank; the not-graded paper carries no mark.
        self.assertEqual([(p["rank"], p["award_reading_list"]) for p in body["ranked"]],
                         [(1, True), (2, True), (3, False)])
        self.assertEqual((body["award_reading_list_size"], body["award_reading_share"]), (2, 0.4))
        self.assertNotIn("award_reading_list", body["not_graded"][0])
        self.assertIn("not a choice of winner", api.DESCRIPTION)

    def test_word_and_pdf_with_the_same_name_are_one_paper(self):
        files = self.committee(upload("mid.pdf", b"<!DOCTYPE html>"))
        body = self.client.post("/rank", files=files).json()
        mid = next(p for p in body["ranked"] if p["paper"] == "mid")
        self.assertEqual(mid["files"], "pdf+word")
        self.assertIn("The PDF file is damaged", mid["review"][0])

    def test_too_few_papers_are_refused(self):
        response = self.client.post("/rank", files=[upload("long.docx", self.papers["long"])])
        self.assertEqual(response.status_code, 422)
        self.assertIn("whole committee", response.json()["detail"])
        response = self.client.post("/rank", files=[upload("long.docx", self.papers["long"]),
                                                    upload("broken.docx", b"PK\x03\x04 broken")])
        self.assertEqual(response.status_code, 422)
        self.assertIn("Only 1 of 2 papers could be graded", response.json()["detail"])

    def test_wrong_file_types_and_bad_uploads_are_refused(self):
        response = self.client.post("/rank", files=self.committee(upload("notes.txt", b"hello")))
        self.assertEqual(response.status_code, 415)
        self.assertIn("Only .docx and .pdf", response.json()["detail"])
        response = self.client.post("/rank", files=self.committee(upload("old.doc", b"x")))
        self.assertEqual(response.status_code, 415)
        self.assertIn("resave it as .docx", response.json()["detail"])
        response = self.client.post("/rank", files=self.committee(upload("long.docx", self.papers["long"])))
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/rank", files=self.committee(upload("empty.pdf", b"")))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.post("/rank").status_code, 422)

    def test_oversize_files_are_refused(self):
        limit = api.MAX_FILE_BYTES
        try:
            api.MAX_FILE_BYTES = 1000
            response = self.client.post("/rank", files=self.committee())
        finally:
            api.MAX_FILE_BYTES = limit
        self.assertEqual(response.status_code, 413)

    def test_no_upload_is_left_on_disk(self):
        before = set(Path(tempfile.gettempdir()).glob("papergrader-api-*"))
        self.client.post("/rank", files=self.committee())
        self.client.post("/rank", files=self.committee(upload("notes.txt", b"hello")))
        self.assertEqual(set(Path(tempfile.gettempdir()).glob("papergrader-api-*")), before)

    def test_upload_folders_of_a_stopped_server_process_are_removed(self):
        # Found by scripts/reliability_check.py: a server killed during a request left the uploaded papers on disk.
        dead = subprocess.Popen([sys.executable, "-c", "pass"])
        dead.wait()
        with tempfile.TemporaryDirectory() as folder:
            names = [f"{api.UPLOAD_PREFIX}{dead.pid}-abc", f"{api.UPLOAD_PREFIX}{os.getpid()}-def",
                     f"{api.UPLOAD_PREFIX}old-style", "something-else"]
            for name in names:
                (Path(folder) / name).mkdir()
                (Path(folder) / name / "paper.docx").write_bytes(b"x")
            removed = api.remove_stale_uploads(folder)
            left = sorted(p.name for p in Path(folder).iterdir())
        if os.name == "posix":
            self.assertEqual(removed, 1)
            self.assertEqual(left, sorted(names[1:]))
        else:  # not attempted on Windows
            self.assertEqual((removed, left), (0, sorted(names)))


if __name__ == "__main__":
    unittest.main()
