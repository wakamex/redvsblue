"""Retry behavior of rb.net.http_get against a local HTTP server."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import unittest
from unittest import mock
import urllib.error

from rb.net import http_get


class FlakyHandler(BaseHTTPRequestHandler):
    """Serves the scripted responses in order: an int is a status code, "reset" drops the connection mid-body."""
    script: list = []

    def do_GET(self):
        step = self.script.pop(0)
        if step == "reset":
            self.send_response(200)
            self.send_header("Content-Length", "100")
            self.end_headers()
            self.wfile.write(b"partial")
            self.connection.shutdown(2)
            return
        body = b"ok"
        self.send_response(step)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class HttpGetRetryTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FlakyHandler)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}/"
        sleep = mock.patch("rb.net.time.sleep")
        self.sleep = sleep.start()
        self.addCleanup(sleep.stop)

    def test_retries_server_errors_and_body_resets_until_success(self):
        FlakyHandler.script = [503, "reset", 200]
        status, _, body = http_get(self.url)
        self.assertEqual((status, body), (200, b"ok"))
        self.assertEqual([c.args[0] for c in self.sleep.call_args_list], [2, 4])

    def test_client_error_fails_without_retry(self):
        FlakyHandler.script = [404]
        with self.assertRaises(urllib.error.HTTPError):
            http_get(self.url)
        self.sleep.assert_not_called()

    def test_gives_up_after_last_attempt(self):
        FlakyHandler.script = [503] * 5
        with self.assertRaises(urllib.error.HTTPError):
            http_get(self.url)
        self.assertEqual(self.sleep.call_count, 4)


if __name__ == "__main__":
    unittest.main()
