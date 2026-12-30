import io
import sys
import tkinter
import unittest
import wave
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import customtkinter as ctk

import scan_sound
from config import DisplaySettings
from inventory_view import InventoryView
from models import Product
from phone_view import PhoneState


class ScanWarningTests(unittest.TestCase):
    def test_scan_sounds_are_distinct_valid_wave_data(self):
        sounds = [scan_sound._sound_data(name) for name in ("success", "warning", "error")]
        self.assertEqual(len(set(sounds)), 3)
        for data in sounds:
            with wave.open(io.BytesIO(data), "rb") as audio:
                self.assertEqual(audio.getnchannels(), 1)
                self.assertGreater(audio.getnframes(), 0)

    def test_non_windows_fallback_uses_distinct_bell_patterns(self):
        parent = Mock()
        with patch.object(scan_sound.sys, "platform", "linux"):
            for name, count in (("success", 1), ("warning", 3), ("error", 2)):
                with self.subTest(name=name):
                    parent.reset_mock()
                    scan_sound.play_scan_sound(parent, name)
                    self.assertEqual(parent.after.call_count, count)

    def test_windows_plays_generated_audio_in_background(self):
        windows_sound = Mock(SND_MEMORY=4, SND_NODEFAULT=2)
        with (
            patch.object(scan_sound.sys, "platform", "win32"),
            patch.object(scan_sound, "winsound", windows_sound, create=True),
            patch.object(scan_sound, "Thread") as thread,
        ):
            scan_sound.play_scan_sound(Mock(), "success")
            thread.assert_called_once()
            self.assertTrue(thread.call_args.kwargs["daemon"])
            thread.return_value.start.assert_called_once_with()
            thread.call_args.kwargs["target"]()
            windows_sound.PlaySound.assert_called_once_with(
                scan_sound._sound_data("success"), 6,
            )

    def test_copy_clicked_cell_uses_header_column_and_value(self):
        view = InventoryView.__new__(InventoryView)
        view.imported_table = Mock()
        view.imported_table.set.return_value = " 001 "
        view.imported_table.identify_row.return_value = "item"
        view.imported_table.identify_column.return_value = "#3"

        value = view._get_clicked_cell_value(view.imported_table, "item", "#3")

        self.assertEqual(value, " 001 ")
        view.imported_table.set.assert_called_once_with("item", "Termékkód")

    def test_copy_imported_cell_copies_to_clipboard(self):
        view = InventoryView.__new__(InventoryView)
        view.imported_table = Mock()
        view.imported_copy_value = "Másolandó szöveg"

        view.copy_imported_cell()

        view.imported_table.clipboard_clear.assert_called_once_with()
        view.imported_table.clipboard_append.assert_called_once_with("Másolandó szöveg")

    def test_reset_scan_history_clears_previous_scans_and_entry(self):
        view = InventoryView.__new__(InventoryView)
        view.scanned_codes = {"001", "002"}
        view.last_scanned_code = "002"
        view.last_scanned_label = Mock()
        view.scan_entry = Mock()
        view.phone_state = PhoneState()
        view.phone_state.set_scan("001", "1", "Termék", "Sikeres")
        view.reset_scan_history()
        self.assertEqual(view.scanned_codes, set())
        self.assertIsNone(view.last_scanned_code)
        view.last_scanned_label.configure.assert_called_once_with(text="Előző beolvasott termék: -")
        view.scan_entry.delete.assert_called_once_with(0, "end")
        self.assertIsNone(view.phone_state.snapshot()["scan"])

    def test_warning_only_when_returning_to_a_successfully_scanned_product(self):
        view = InventoryView.__new__(InventoryView)
        view.scanned_codes = set()
        view.last_scanned_code = None
        view.scan_entry = Mock()
        view.quantity_entry = Mock()
        view.quantity_entry.get.return_value = "1"
        view.scanned_table = Mock()
        view.scanned_status = Mock()
        view.scanned_table.get_children.return_value = []
        view.phone_state = PhoneState()
        on_scan = Mock(side_effect=[None, None, "Hiba", None, None, None, None, None])
        parent = view.scan_entry.winfo_toplevel.return_value

        with (
            patch.object(view, "_show_scan_warning") as warning,
            patch("inventory_view.play_scan_sound") as sound,
        ):
            scans = (
                (" 001 ", 0, "success"), ("001", 0, "success"),
                ("002", 0, "error"), ("001", 0, "success"),
                ("002", 0, "success"), ("001", 1, "warning"),
                ("001", 1, "success"), ("002", 2, "warning"),
            )
            for code, warning_count, expected_sound in scans:
                view.scan_entry.get.return_value = code
                sound.reset_mock()
                view.submit_scan(on_scan)
                if expected_sound == "warning":
                    sound.assert_not_called()
                else:
                    sound.assert_called_once_with(parent, expected_sound)
                self.assertEqual(warning.call_count, warning_count)
            warning.assert_called_with(parent)

        self.assertEqual(on_scan.call_count, 8)
        self.assertEqual(view.scan_entry.delete.call_count, 7)
        self.assertEqual(view.scanned_codes, {"001", "002"})
        self.assertEqual(view.last_scanned_code, "002")
        on_scan.assert_called_with("002", Decimal("1"))

    def test_quantity_validation_and_reset_only_on_success(self):
        view = InventoryView.__new__(InventoryView)
        view.scanned_codes = set()
        view.last_scanned_code = None
        view.scan_entry = Mock()
        view.scan_entry.get.return_value = "001"
        view.quantity_entry = Mock()
        view.scanned_table = Mock()
        view.scanned_table.get_children.return_value = []
        view.scanned_status = Mock()
        view.phone_state = PhoneState()
        on_scan = Mock(side_effect=["Hiba", None])

        with patch("inventory_view.play_scan_sound") as sound:
            for value in ("", "0", "-1", "abc", "NaN", "Infinity"):
                with self.subTest(value=value):
                    view.quantity_entry.get.return_value = value
                    view.submit_scan(on_scan)
                    on_scan.assert_not_called()
                    sound.assert_not_called()
                    view.quantity_entry.delete.assert_not_called()
                    view.scanned_status.configure.assert_called_with(
                        text="Adjon meg egy pozitív mennyiséget."
                    )
                    self.assertEqual(view.phone_state.snapshot()["scan"]["result"],
                                     "Adjon meg egy pozitív mennyiséget.")

            view.quantity_entry.get.return_value = "2,5"
            view.submit_scan(on_scan)
            on_scan.assert_called_with("001", Decimal("2.5"))
            view.quantity_entry.delete.assert_not_called()
            self.assertEqual(view.phone_state.snapshot()["scan"]["result"], "Hiba")

            view.submit_scan(on_scan)
            view.quantity_entry.delete.assert_called_once_with(0, "end")
            view.quantity_entry.insert.assert_called_once_with(0, "1")
            self.assertEqual(view.phone_state.snapshot()["scan"]["result"], "Sikeres beolvasás.")


class InventorySearchTests(unittest.TestCase):
    def test_name_suggestions_match_case_insensitively_and_exclude_products_without_codes(self):
        products = [
            Product(1, "Kék kabát", "1", "002"),
            Product(2, "Piros kabát", "1", "001"),
            Product(3, "Kabát kód nélkül", "1", ""),
        ]

        matches = InventoryView._filter_name_products(products, "KABÁT")

        self.assertEqual([product.code for product in matches], ["002", "001"])

    def test_name_selection_submits_product_code_and_clears_only_after_success(self):
        view = InventoryView.__new__(InventoryView)
        view._selected_name_product = Product(1, "Kék kabát", "1", "002")
        view.name_entry = Mock()
        view.submit_scan = Mock(return_value=True)
        on_scan = Mock()

        view.submit_named_scan(on_scan)

        view.submit_scan.assert_called_once_with(on_scan, "002")
        view.name_entry.delete.assert_called_once_with(0, "end")
        self.assertIsNone(view._selected_name_product)

        view._selected_name_product = Product(1, "Kék kabát", "1", "002")
        view.submit_scan.return_value = False
        view.name_entry.reset_mock()
        view.submit_named_scan(on_scan)
        view.name_entry.delete.assert_not_called()
        self.assertIsNotNone(view._selected_name_product)

    def test_typing_and_clicking_a_suggestion_keeps_the_name_field_uncovered(self):
        try:
            app = ctk.CTk()
        except tkinter.TclError:
            self.skipTest("A grafikus felület nem érhető el.")

        try:
            app.geometry("900x600")
            on_scan = Mock(return_value=None)
            view = InventoryView(app, DisplaySettings(), lambda: None, lambda: None, on_scan)
            view.show_imported(
                [Product(1, "Alma lé", "1", "001"), Product(2, "Alma pite", "1", "002")],
                [], DisplaySettings(),
            )
            app.update()
            entry = view.name_entry
            entry.focus_force()
            entry.insert(0, "alma")
            entry._entry.event_generate("<KeyRelease>")
            app.update()
            table = view.name_suggestions
            self.assertTrue(table.winfo_ismapped())
            self.assertLessEqual(table.winfo_rooty() + table.winfo_height(), entry.winfo_rooty())

            x, y, _, height = table.bbox(table.get_children()[1])
            table.event_generate("<Button-1>", x=x + 5, y=y + height // 2)
            app.update()
            self.assertFalse(table.winfo_ismapped())
            self.assertEqual(entry.get(), "Alma pite")

            with patch("inventory_view.play_scan_sound"):
                entry._entry.event_generate("<Return>")
            on_scan.assert_called_once_with("002", Decimal("1"))
        finally:
            app.destroy()

    def test_context_menu_finds_visible_product_and_reports_hidden_or_missing(self):
        try:
            app = ctk.CTk()
        except tkinter.TclError:
            self.skipTest("A grafikus felület nem érhető el.")

        try:
            app.geometry("900x600")
            view = InventoryView(app, DisplaySettings(), lambda: None, lambda: None)
            imported = [Product(i, f"Termék {i:02}", "1", f"{i:03}") for i in range(50)]
            imported.append(Product(50, "Rejtett", "0", "050"))
            scanned = [
                Product(1, "Másik név", "1", " 001 "),
                Product(2, "Rejtett", "1", "050"),
                Product(3, "Hiányzó", "1", "999"),
            ]
            view.show_imported(imported, scanned, DisplaySettings())
            view.show_scanned(scanned)
            for table in (view.imported_table, view.scanned_table):
                self.assertEqual(table.column("Megnevezés", "width"), 220)
                self.assertEqual(table.column("Készlet", "width"), 80)
                self.assertEqual(table.column("Termékkód", "width"), 100)
            view.imported_sorter.select("Megnevezés")
            view.imported_sorter.select("Megnevezés")
            app.update()

            first, hidden, missing = view.scanned_table.get_children()
            view.scanned_table.selection_set(hidden)
            x, y, _, height = view.scanned_table.bbox(first)
            with patch.object(view.scanned_menu, "tk_popup") as popup:
                view.scanned_table.event_generate("<Button-3>", x=x + 5, y=y + height // 2)
                app.update()
                popup.assert_called_once()
                popup.reset_mock()
                _, last_y, _, last_height = view.scanned_table.bbox(missing)
                view.scanned_table.event_generate(
                    "<Button-3>", x=x + 5, y=last_y + last_height + 5
                )
                popup.assert_not_called()
            self.assertEqual(view.scanned_table.selection(), (first,))
            self.assertEqual(view.scanned_menu.entrycget(0, "label"), "Cella másolása")
            self.assertEqual(view.scanned_menu.entrycget(1, "label"), "Keresés leltárban")
            view.scanned_menu.invoke(1)
            selected = view.imported_table.selection()
            self.assertEqual(len(selected), 1)
            self.assertEqual(view.imported_table.set(selected[0], "Termékkód"), "001")
            self.assertEqual(view.imported_table.focus(), selected[0])
            app.update()
            self.assertTrue(view.imported_table.bbox(selected[0]))

            with patch("inventory_view.messagebox.showerror") as error:
                for row in (hidden, missing):
                    view.scanned_table.selection_set(row)
                    view.scanned_menu.invoke(1)
                self.assertEqual(error.call_count, 2)
                self.assertIn("beállításokat", error.call_args.args[1])
                self.assertEqual(view.imported_table.selection(), selected)

                view.show_imported(imported, scanned, DisplaySettings(show_only_differences=True))
                view.scanned_table.selection_set(first)
                view.scanned_menu.invoke(1)
                self.assertEqual(error.call_count, 3)

            view.show_imported(imported, scanned, DisplaySettings(show_zero_stock=True))
            view.scanned_table.selection_set(hidden)
            view.scanned_menu.invoke(1)
            selected = view.imported_table.selection()
            self.assertEqual(view.imported_table.set(selected[0], "Termékkód"), "050")
        finally:
            app.destroy()


if __name__ == "__main__":
    unittest.main()
