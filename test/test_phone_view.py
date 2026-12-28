import http.client
import json
import sys
import tkinter
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import customtkinter as ctk

from config import DisplaySettings
from inventory_view import InventoryView
from phone_view import PhoneServer, PhoneState


class PhoneServerTests(unittest.TestCase):
    def setUp(self):
        self.state = PhoneState()
        self.server = PhoneServer(self.state, port=0, host="127.0.0.1")
        self.server.start()
        self.addCleanup(self.server.stop)
        self.host = f"127.0.0.1:{self.server.port}"

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=3)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def acknowledge(self, warning_id):
        return self.request(
            "POST", "/api/acknowledge", json.dumps({"id": warning_id}),
            {"Origin": f"http://{self.host}", "Content-Type": "application/json"},
        )[0]

    def test_mobile_page_and_scan_state(self):
        status, page = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"textContent", page)
        self.assertEqual(json.loads(self.request("GET", "/api/state")[1]), {
            "scan": None, "warning": None,
        })
        self.state.set_scan("001", "2,5", "<termék>", "Sikeres beolvasás.")
        scan = json.loads(self.request("GET", "/api/state")[1])["scan"]
        self.assertEqual(scan, {
            "code": "001", "quantity": "2,5", "name": "<termék>", "result": "Sikeres beolvasás.",
        })
        self.state.set_scan("999", "1", "", "Nem található.")
        self.assertEqual(json.loads(self.request("GET", "/api/state")[1])["scan"]["result"],
                         "Nem található.")
        self.state.clear_scan()
        self.assertIsNone(json.loads(self.request("GET", "/api/state")[1])["scan"])

    def test_warning_precedes_scan_in_reading_order(self):
        _, page = self.request("GET", "/")
        self.assertLess(page.index(b'<section id="warning"'), page.index(b"Utols"))

    def test_acknowledgement_is_once_only_and_stale_ids_cannot_close_new_warning(self):
        first = self.state.open_warning()
        self.assertEqual(self.acknowledge(first), 202)
        self.assertEqual(self.acknowledge(first), 409)
        self.assertTrue(json.loads(self.request("GET", "/api/state")[1])["warning"]["pending"])
        self.state.close_warning(first)
        second = self.state.open_warning()
        self.assertEqual(self.acknowledge(first), 409)
        self.assertEqual(self.state.next_acknowledgement(), first)
        self.assertEqual(self.acknowledge(second), 202)
        self.assertEqual(self.state.next_acknowledgement(), second)
        self.state.close_warning(second)
        self.assertIsNone(json.loads(self.request("GET", "/api/state")[1])["warning"])

    def test_rejects_cross_origin_invalid_body_and_unknown_paths(self):
        body = json.dumps({"id": self.state.open_warning()})
        self.assertEqual(self.request("POST", "/api/acknowledge", body, {
            "Origin": "http://example.com", "Content-Type": "application/json",
        })[0], 403)
        self.assertEqual(self.request("POST", "/api/acknowledge", "invalid", {
            "Origin": f"http://{self.host}", "Content-Type": "application/json",
        })[0], 400)
        self.assertEqual(self.request("GET", "/missing")[0], 404)
        self.assertIsNone(self.state.next_acknowledgement())

    def test_port_conflict_and_stop_release_port(self):
        with self.assertRaises(OSError):
            PhoneServer(self.state, port=self.server.port, host="127.0.0.1")
        self.assertEqual(self.request("GET", "/api/state")[0], 200)
        self.server.stop()
        replacement = PhoneServer(self.state, port=self.server.port, host="127.0.0.1")
        replacement.start()
        replacement.stop()


class PhoneDialogTests(unittest.TestCase):
    def test_local_and_remote_acknowledgement_close_only_current_dialog(self):
        try:
            app = ctk.CTk()
        except tkinter.TclError:
            self.skipTest("A grafikus felület nem érhető el.")
        self.addCleanup(app.destroy)
        state = PhoneState()
        view = InventoryView(app, DisplaySettings(), lambda: None, lambda: None, phone_state=state)
        server = PhoneServer(state, port=0, host="127.0.0.1")
        server.start()
        self.addCleanup(server.stop)
        old_warning = state.open_warning()
        self.assertTrue(state.acknowledge(old_warning))
        state.close_warning(old_warning)
        results = []

        def acknowledge_new():
            warning = state.snapshot()["warning"]
            results.append((view._warning_id, warning["id"]))
            connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=3)
            try:
                connection.request(
                    "POST", "/api/acknowledge", json.dumps({"id": warning["id"]}),
                    {"Origin": f"http://127.0.0.1:{server.port}", "Content-Type": "application/json"},
                )
                response = connection.getresponse()
                results.append(response.status)
                response.read()
            finally:
                connection.close()

        with patch("inventory_view.play_scan_sound"):
            timeout = app.after(3000, lambda: view._warning_window.destroy())
            app.after(200, acknowledge_new)
            view._show_scan_warning(app)
            app.after_cancel(timeout)
        self.assertEqual(results, [(old_warning + 1, old_warning + 1), 202])
        self.assertIsNone(state.snapshot()["warning"])
        self.assertIsNone(view._warning_window)

        def close_locally():
            results.append(state.snapshot()["warning"] is not None)
            view._warning_window.destroy()

        with patch("inventory_view.play_scan_sound"):
            app.after(100, close_locally)
            view._show_scan_warning(app)
        self.assertTrue(results[-1])
        self.assertIsNone(state.snapshot()["warning"])


if __name__ == "__main__":
    unittest.main()
