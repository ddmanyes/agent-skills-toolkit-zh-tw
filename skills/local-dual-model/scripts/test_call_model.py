"""Regression tests for call_model.make_request header handling."""

import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import call_model  # noqa: E402


class _FakeResponse(io.BytesIO):
    def __init__(self):
        super().__init__(json.dumps({"ok": True}).encode("utf-8"))
        self.headers = {"X-LLM-Request-Id": "req-123"}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class MakeRequestHeaderTests(unittest.TestCase):
    def setUp(self):
        self._saved = dict(call_model._LOG_CONTEXT)
        self.addCleanup(lambda: call_model._LOG_CONTEXT.update(self._saved))

    def _send(self, key):
        captured = {}

        def fake_urlopen(req, timeout):
            captured.update({k.lower(): v for k, v in req.header_items()})
            return _FakeResponse()

        with mock.patch.object(call_model, "get_api_key", return_value=key), mock.patch.object(
            call_model.urllib.request, "urlopen", side_effect=fake_urlopen
        ):
            call_model.make_request("/v1/test", data={"q": "測試"})
        return captured

    def test_authorization_and_content_type_are_verbatim(self):
        call_model.set_log_context(task="sb-related-v1", prompt_version="v1", client="unit")
        headers = self._send("ab+c/d=")
        self.assertEqual(headers["authorization"], "Bearer ab+c/d=")
        self.assertEqual(headers["content-type"], "application/json; charset=utf-8")
        self.assertEqual(headers["x-llm-task"], "sb-related-v1")
        self.assertEqual(call_model.last_request_id(), "req-123")

    def test_non_latin1_logging_values_are_percent_encoded(self):
        call_model.set_log_context(task="相關性", prompt_version="v1", client="主機")
        headers = self._send("key")
        for name in ("x-llm-task", "x-llm-client"):
            headers[name].encode("latin-1")
        self.assertEqual(call_model.urllib.parse.unquote(headers["x-llm-task"]), "相關性")


if __name__ == "__main__":
    unittest.main()
