import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "worker"))
from gate import Denied, classify
from probe import ProbeError, TOOL, probe

class GateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Synthetic")
        self.git("config", "user.email", "synthetic@example.invalid")
        self.git("config", "core.autocrlf", "false")
        self.page = "openwiki/guide.md"
        self.meta = "openwiki/.last-update.json"
        self.write(self.page, "# Original\n")
        self.write(self.meta, '{"updatedAt":"2026-12-01T10:00:00Z"}\n')
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.receipt = {"base_sha": self.git("rev-parse", "HEAD").strip(), "finished": True,
                        "planned": [], "completed": [], "skipped": [], "quality_passed": True}

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], text=True)

    def write(self, name, content):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def stage(self):
        self.git("add", "-A")

    def finish_page(self):
        self.receipt["planned"] = [self.page]
        self.receipt["completed"] = [self.page]

    def test_timestamp_only(self):
        self.write(self.meta, '{"updatedAt":"2026-12-02T10:00:00Z"}\n')
        self.stage()
        self.assertEqual(classify(self.repo, self.receipt), {"result": "no_change", "publish_paths": []})

    def test_markdown_and_companion_only(self):
        self.finish_page()
        self.write(self.page, "# New fact\n")
        self.write("openwiki/.claims/guide.json", "{}\n")
        self.write("openwiki/.run.json", "{}\n")
        self.write(self.meta, "{}\n")
        self.stage()
        self.assertEqual(classify(self.repo, self.receipt)["publish_paths"],
                         ["openwiki/.claims/guide.json", self.page])

    def test_untracked_new_page_must_be_staged_and_planned(self):
        path = "openwiki/new.md"
        self.write(path, "# New page\n")
        self.stage()
        with self.assertRaisesRegex(Denied, "unplanned_page"):
            classify(self.repo, self.receipt)
        self.receipt["planned"] = self.receipt["completed"] = [path]
        self.assertEqual(classify(self.repo, self.receipt)["publish_paths"], [path])

    def test_exit_zero_partial_still_denied(self):
        self.receipt["planned"] = [self.page]
        self.receipt["skipped"] = [self.page]
        with self.assertRaisesRegex(Denied, "incomplete_plan"):
            classify(self.repo, self.receipt)

    def test_never_publish_failed_quality_even_for_timestamp(self):
        self.write(self.meta, "{}\n")
        self.stage()
        self.receipt["finished"] = False
        with self.assertRaisesRegex(Denied, "quality_failed"):
            classify(self.repo, self.receipt)

    def test_reject_outside_scope(self):
        self.write(".github/workflows/openwiki-update.yml", "name: unexpected\n")
        self.stage()
        with self.assertRaisesRegex(Denied, "unexpected_path"):
            classify(self.repo, self.receipt)

    def test_reject_symlink(self):
        (self.repo / "openwiki/new.md").symlink_to("/etc/passwd")
        self.stage()
        with self.assertRaisesRegex(Denied, "unexpected_file_mode"):
            classify(self.repo, self.receipt)

    def test_reject_base_mismatch(self):
        self.receipt["base_sha"] = "a" * 40
        with self.assertRaisesRegex(Denied, "base_changed"):
            classify(self.repo, self.receipt)

    def test_newline_representation_is_not_a_change(self):
        self.write(self.page, "# Original\r\n")
        self.stage()
        self.assertEqual(classify(self.repo, self.receipt)["result"], "no_change")

    def test_claim_only_does_not_publish(self):
        self.write("openwiki/.claims/guide.json", '{"statement":"test"}\n')
        self.stage()
        self.assertEqual(classify(self.repo, self.receipt)["result"], "no_change")

class ProbeTests(unittest.TestCase):
    def request(self, status, response=None):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", "https://nonapproved.example.invalid/")
                self.end_headers()
                self.wfile.write(json.dumps(response or {}).encode())
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.shutdown)
        return "http://127.0.0.1:" + str(server.server_port) + "/v1/chat/completions"

    def test_missing_credential(self):
        with self.assertRaisesRegex(ProbeError, "missing_credential"):
            probe("local-model", "")

    def test_provider_http_errors_are_distinct(self):
        for status, code in [(401, "authentication_rejected"), (403, "authorization_rejected"),
                             (429, "provider_rate_limited"), (404, "model_or_route_not_found")]:
            with self.subTest(status=status), self.assertRaisesRegex(ProbeError, code):
                probe("local-model", "test-token", url=self.request(status))

    def test_redirect_is_not_followed(self):
        with self.assertRaisesRegex(ProbeError, "upstream_http_failure"):
            probe("local-model", "test-token", url=self.request(302))

    def test_http_success_without_tool_is_not_success(self):
        with self.assertRaisesRegex(ProbeError, "model_incompatible"):
            probe("local-model", "test-token", url=self.request(200, {"choices": [{"message": {"content": "OK"}}]}))

    def test_valid_tool_call(self):
        message = {"tool_calls": [{"function": {"name": TOOL, "arguments": '{"marker":"OPENWIKI_OK_V1"}'}}]}
        probe("local-model", "test-token", url=self.request(200, {"choices": [{"message": message}]}))
