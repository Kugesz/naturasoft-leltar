import sys
import tkinter
import unittest
from pathlib import Path
from tkinter import ttk
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import main
from config import DisplaySettings
from models import Product, ProductData
from repositories import StorageError


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


class MainWindowTests(unittest.TestCase):
    def test_phone_server_controls_and_shutdown(self):
        app, database, view, server = Mock(), Mock(), Mock(), Mock()
        server.port = 8765
        with (
            patch.object(main.ctk, "set_appearance_mode"),
            patch.object(main.ctk, "CTk", return_value=app),
            patch.object(main, "prepare_data_directory", return_value=Path("data")),
            patch.object(main, "load_settings", return_value=DisplaySettings()),
            patch.object(main, "SQLiteDatabaseRepository", return_value=database),
            patch.object(main, "ImportedProductRepository"),
            patch.object(main, "ScannedProductRepository"),
            patch.object(main, "InventoryView", return_value=view) as create_view,
            patch.object(main, "PhoneServer", return_value=server) as create_server,
            patch.object(main, "phone_addresses", return_value=["http://192.168.1.2:8765/"]),
            patch.object(main.messagebox, "askokcancel", return_value=True),
            patch.object(main.messagebox, "showinfo") as info,
        ):
            def interact():
                toggle = create_view.call_args.kwargs["on_toggle_phone"]
                toggle()
                create_server.assert_called_once_with(create_view.call_args.kwargs["phone_state"])
                server.start.assert_called_once()
                view.set_phone_enabled.assert_called_with(True)
                self.assertIn("http://192.168.1.2:8765/", info.call_args.args[1])
                toggle()
                server.stop.assert_called_once()
                view.set_phone_enabled.assert_called_with(False)
                toggle()
            app.mainloop.side_effect = interact
            main.main()
        self.assertEqual(server.stop.call_count, 2)
        database.close.assert_called_once()

    def test_phone_server_bind_failure_is_reported(self):
        app, database, view = Mock(), Mock(), Mock()
        with (
            patch.object(main.ctk, "set_appearance_mode"),
            patch.object(main.ctk, "CTk", return_value=app),
            patch.object(main, "prepare_data_directory", return_value=Path("data")),
            patch.object(main, "load_settings", return_value=DisplaySettings()),
            patch.object(main, "SQLiteDatabaseRepository", return_value=database),
            patch.object(main, "ImportedProductRepository"),
            patch.object(main, "ScannedProductRepository"),
            patch.object(main, "InventoryView", return_value=view) as create_view,
            patch.object(main, "PhoneServer", side_effect=OSError("foglalt")),
            patch.object(main.messagebox, "askokcancel", return_value=True),
            patch.object(main.messagebox, "showerror") as error,
        ):
            app.mainloop.side_effect = lambda: create_view.call_args.kwargs["on_toggle_phone"]()
            main.main()
        self.assertIn("foglalt", error.call_args.args[1])
        view.set_phone_enabled.assert_not_called()
        database.close.assert_called_once()

    def test_menu_exports_and_confirmed_reset_preserve_imported_items(self):
        app = Mock()
        database = Mock()
        imported = Mock()
        scanned = Mock()
        imported.get_all.return_value = [Product(1, "A", "3", "001")]
        scanned.get_all.return_value = [Product(2, "A", "2", "001")]
        view = Mock()

        with (
            patch.object(main.ctk, "set_appearance_mode"),
            patch.object(main.ctk, "CTk", return_value=app),
            patch.object(main, "prepare_data_directory", return_value=Path("data")),
            patch.object(main, "load_settings", return_value=DisplaySettings()),
            patch.object(main, "SQLiteDatabaseRepository", return_value=database),
            patch.object(main, "ImportedProductRepository", return_value=imported),
            patch.object(main, "ScannedProductRepository", return_value=scanned),
            patch.object(main, "InventoryView", return_value=view) as create_view,
            patch.object(main.filedialog, "asksaveasfilename", return_value="result.xls"),
            patch.object(main, "export_scanned_inventory") as export_scanned,
            patch.object(main, "export_stock_adjustments") as export_adjustments,
            patch.object(main.messagebox, "showinfo"),
            patch.object(main.messagebox, "showerror") as error,
            patch.object(main.messagebox, "askyesno", side_effect=[False, True, True]),
        ):
            def interact():
                args = create_view.call_args.args
                args[5]()
                args[6]()
                export_scanned.assert_called_once_with("result.xls", scanned.get_all.return_value)
                export_adjustments.assert_called_once_with(
                    "result.xls", imported.get_all.return_value, scanned.get_all.return_value,
                )
                args[7]()
                scanned.replace_all.assert_not_called()
                scanned.replace_all.side_effect = StorageError("hiba")
                args[7]()
                error.assert_called_once()
                view.reset_scan_history.assert_not_called()
                scanned.replace_all.side_effect = None
                args[7]()
                scanned.replace_all.assert_called_with([])
                view.reset_scan_history.assert_called_once()
                view.show_scanned.assert_called_with([])
                view.show_imported.assert_called_with(
                    imported.get_all.return_value, [], DisplaySettings(),
                )
                imported.replace_all.assert_not_called()
                args[5]()
                export_scanned.assert_called_once()

            app.mainloop.side_effect = interact
            main.main()

    def test_application_uses_prepared_directory_for_database_and_settings(self):
        app = Mock()
        database = Mock()
        data_dir = Path("user-data")
        with (
            patch.object(main.ctk, "set_appearance_mode"),
            patch.object(main.ctk, "CTk", return_value=app),
            patch.object(main, "prepare_data_directory", return_value=data_dir) as prepare,
            patch.object(main, "load_settings", return_value=DisplaySettings()) as load,
            patch.object(main, "SQLiteDatabaseRepository", return_value=database) as open_database,
            patch.object(main, "ImportedProductRepository"),
            patch.object(main, "ScannedProductRepository"),
            patch.object(main, "InventoryView"),
        ):
            main.main()

        prepare.assert_called_once_with(Path(main.__file__).resolve().parent.parent / "data")
        load.assert_called_once_with(data_dir / "settings.json")
        open_database.assert_called_once_with(data_dir / "db.sqlite3")
        database.close.assert_called_once()

    def test_scanner_accepts_enter_and_rejects_unknown_codes(self):
        try:
            probe = tkinter.Tk()
        except tkinter.TclError:
            self.skipTest("A grafikus felület nem érhető el.")
        probe.withdraw()
        probe.destroy()

        database = Mock()
        imported = Mock()
        imported.get_all.return_value = [
            Product(1, "Teszt termék", "5.5", "001"),
        ]
        scanned = Mock()
        scanned_items = [
            Product(10, "Teszt termék", "1", "001"),
            Product(11, "Teszt termék", "1", "001"),
        ]
        scanned.get_all.side_effect = lambda: list(scanned_items)

        def replace_scanned(products):
            scanned_items[:] = [
                Product(index, product.name, product.stock, product.code)
                for index, product in enumerate(products, start=1)
            ]

        scanned.replace_all.side_effect = replace_scanned

        def check_window(app):
            try:
                app.update()
                widgets = list(descendants(app))
                tables = sorted(
                    (widget for widget in widgets
                     if isinstance(widget, ttk.Treeview) and widget.master is not app),
                    key=lambda widget: widget.winfo_rootx(),
                )
                entry = next(
                    widget for widget in widgets
                    if isinstance(widget, main.ctk.CTkEntry)
                    and widget.cget("placeholder_text") == "Vonalkód"
                )
                button = next(
                    widget for widget in widgets
                    if isinstance(widget, main.ctk.CTkButton)
                    and widget.cget("text") == "Hozzáadás"
                )
                quantity = next(
                    widget for widget in widgets
                    if isinstance(widget, main.ctk.CTkEntry)
                    and widget.cget("placeholder_text") not in {"Vonalkód", "Termék neve"}
                )
                self.assertEqual(quantity.get(), "1")
                quantity.delete(0, "end")
                quantity.insert(0, "2,5")
                entry.delete(0, "end")
                entry.insert(0, "001")
                button.invoke()
                app.update()
                scanned.replace_all.assert_called_once_with(
                    [ProductData("Teszt termék", "4.5", "001")]
                )
                self.assertEqual(tables[1].item(tables[1].get_children()[0], "values"),
                                 ("Teszt termék", "4.5", "001"))
                self.assertEqual(quantity.get(), "1")
                last_scanned = next(
                    widget for widget in widgets
                    if isinstance(widget, main.ctk.CTkLabel)
                    and widget.cget("text").startswith("Előző beolvasott termék:")
                )
                self.assertEqual(
                    last_scanned.cget("text"),
                    "Előző beolvasott termék: Teszt termék",
                )

                difference = next(
                    widget for widget in widgets
                    if isinstance(widget, main.ctk.CTkCheckBox)
                    and widget.cget("text") == "Csak az eltérő termékek megjelenítése"
                )
                difference.toggle()
                app.update()
                self.assertEqual(len(tables[0].get_children()), 1)

                entry.delete(0, "end")
                entry.insert(0, "001")
                quantity.focus_force()
                app.update()
                app.focus_get().event_generate("<Return>")
                app.update()
                self.assertEqual(app.focus_get(), entry._entry)
                app.focus_get().event_generate("<Return>")
                app.update()
                scanned.replace_all.assert_called_with(
                    [ProductData("Teszt termék", "5.5", "001")]
                )
                self.assertEqual(len(tables[1].get_children()), 1)
                self.assertEqual(tables[1].item(tables[1].get_children()[0], "values"),
                                 ("Teszt termék", "5.5", "001"))
                self.assertEqual(len(tables[0].get_children()), 0)
                self.assertEqual(
                    last_scanned.cget("text"),
                    "Előző beolvasott termék: Teszt termék",
                )

                entry.delete(0, "end")
                entry.insert(0, "999")
                quantity.delete(0, "end")
                quantity.insert(0, "3")
                button.invoke()
                app.update()
                self.assertEqual(scanned.replace_all.call_count, 2)
                self.assertEqual(quantity.get(), "3")

                imported.get_all.return_value.append(Product(2, "Új termék", "8", "002"))
                entry.delete(0, "end")
                entry.insert(0, "002")
                button.invoke()
                app.update()
                scanned.replace_all.assert_called_with([
                    ProductData("Teszt termék", "5.5", "001"),
                    ProductData("Új termék", "3", "002"),
                ])
                self.assertEqual(quantity.get(), "1")
            finally:
                app.destroy()

        with (
            patch.object(main, "prepare_data_directory", return_value=Path("data")),
            patch.object(main, "SQLiteDatabaseRepository", return_value=database),
            patch.object(main, "ImportedProductRepository", return_value=imported),
            patch.object(main, "ScannedProductRepository", return_value=scanned),
            patch.object(main, "load_settings", return_value=DisplaySettings()),
            patch.object(main, "save_settings"),
            patch("inventory_view.play_scan_sound") as sound,
            patch.object(main.ctk.CTk, "mainloop", check_window),
        ):
            main.main()

        self.assertEqual([call.args[1] for call in sound.call_args_list],
                         ["success", "success", "error", "success"])
        self.assertEqual(scanned.get_all.call_count, 4)
        database.close.assert_called_once()

    def test_database_read_error_closes_connection(self):
        app = Mock()
        database = Mock()
        imported = Mock()
        imported.get_all.side_effect = StorageError("Nem olvasható")
        with (
            patch.object(main.ctk, "set_appearance_mode"),
            patch.object(main.ctk, "CTk", return_value=app),
            patch.object(main, "prepare_data_directory", return_value=Path("data")),
            patch.object(main, "load_settings", return_value=DisplaySettings()),
            patch.object(main, "SQLiteDatabaseRepository", return_value=database),
            patch.object(main, "ImportedProductRepository", return_value=imported),
            patch.object(main, "ScannedProductRepository"),
            patch.object(main.messagebox, "showerror") as error,
        ):
            main.main()

        error.assert_called_once_with("Adatbázishiba", "Nem olvasható", parent=app)
        database.close.assert_called_once()
        app.destroy.assert_called_once()
        app.mainloop.assert_not_called()

    def test_lists_are_separate_and_import_updates_only_the_left(self):
        try:
            probe = tkinter.Tk()
        except tkinter.TclError:
            self.skipTest("A grafikus felület nem érhető el.")
        probe.withdraw()
        probe.destroy()

        database = Mock()
        imported = Mock()
        scanned = Mock()
        imported.get_all.side_effect = [
            [
                Product(1, "Régi", "1", "001"),
                Product(2, "Nulla", "0", "002"),
                Product(3, "Kód nélkül", "2", ""),
                Product(6, "Negatív", "-2", ""),
            ],
            [Product(4, "Új", "2", "004"), Product(5, "Új nulla", "0", "005")],
        ]
        scanned.get_all.return_value = [
            Product(1, "Saját", "1", "001"),
            Product(2, "Másik", "2", "004"),
        ]

        def check_window(app):
            try:
                app.update()
                self.assertEqual(app.state(), "zoomed")
                self.assertFalse(app.attributes("-fullscreen"))
                self.assertFalse(app.overrideredirect())
                app.state("normal")
                app.geometry("700x500")
                app.update()
                widgets = list(descendants(app))
                scan_entry = next(
                    widget for widget in widgets
                    if isinstance(widget, main.ctk.CTkEntry)
                    and widget.cget("placeholder_text") == "Vonalkód"
                )
                quantity = next(
                    widget for widget in widgets
                    if isinstance(widget, main.ctk.CTkEntry)
                    and widget.cget("placeholder_text") not in {"Vonalkód", "Termék neve"}
                )
                button = next(
                    widget for widget in widgets
                    if isinstance(widget, main.ctk.CTkButton)
                    and widget.cget("text") == "Hozzáadás"
                )
                panel = scan_entry.master.master
                self.assertGreater(scan_entry.winfo_width(), 20)
                self.assertGreaterEqual(
                    quantity.winfo_rootx(), scan_entry.winfo_rootx() + scan_entry.winfo_width()
                )
                self.assertLessEqual(
                    button.winfo_rootx() + button.winfo_width(),
                    panel.winfo_rootx() + panel.winfo_width(),
                )
                tables = sorted(
                    (widget for widget in widgets
                     if isinstance(widget, ttk.Treeview) and widget.master is not app),
                    key=lambda widget: widget.winfo_rootx(),
                )
                self.assertEqual(len(tables), 2)
                self.assertGreaterEqual(tables[0].winfo_height(), 140)
                self.assertEqual(tables[0].winfo_height(), tables[1].winfo_height())
                statistics = next(
                    widget for widget in widgets
                    if isinstance(widget, main.ctk.CTkLabel)
                    and widget.cget("text").startswith("Összes készlet")
                )
                self.assertEqual(
                    statistics.cget("text"),
                    "Összes készlet (negatív nélkül): 3  |  Negatív készletű termékek: 1",
                )

                def values(table):
                    return [table.item(row, "values") for row in table.get_children()]

                self.assertEqual(values(tables[0]), [
                    ("Régi", "1", "001"), ("Kód nélkül", "2", ""), ("Negatív", "-2", "")
                ])
                self.assertEqual(values(tables[1]), [("Saját", "1", "001"), ("Másik", "2", "004")])
                tables[1].tk.call(tables[1].heading("Készlet", "command"))
                tables[1].tk.call(tables[1].heading("Készlet", "command"))
                self.assertEqual(values(tables[1]), [("Másik", "2", "004"), ("Saját", "1", "001")])
                checkboxes = {
                    widget.cget("text"): widget
                    for widget in widgets if isinstance(widget, main.ctk.CTkCheckBox)
                }
                self.assertEqual(len(checkboxes), 3)
                self.assertFalse(any(isinstance(widget, main.ctk.CTkToplevel) for widget in widgets))
                for checkbox in checkboxes.values():
                    self.assertLess(checkbox.winfo_rooty() + checkbox.winfo_height(), tables[0].winfo_rooty())
                difference = checkboxes["Csak az eltérő termékek megjelenítése"]
                difference.toggle()
                self.assertEqual(values(tables[0]), [("Kód nélkül", "2", ""), ("Negatív", "-2", "")])
                self.assertTrue(save.call_args.args[1].show_only_differences)
                checkboxes["Nulla készletű termékek megjelenítése"].toggle()
                checkboxes["Termékkód nélküli termékek megjelenítése"].toggle()
                self.assertEqual(values(tables[0]), [("Nulla", "0", "002")])
                checkboxes["Termékkód nélküli termékek megjelenítése"].toggle()
                checkboxes["Nulla készletű termékek megjelenítése"].toggle()
                difference.toggle()
                checkboxes["Nulla készletű termékek megjelenítése"].toggle()
                self.assertEqual(len(values(tables[0])), 4)
                checkboxes["Termékkód nélküli termékek megjelenítése"].toggle()
                self.assertEqual(values(tables[0]), [("Régi", "1", "001"), ("Nulla", "0", "002")])
                self.assertEqual(
                    statistics.cget("text"),
                    "Összes készlet (negatív nélkül): 3  |  Negatív készletű termékek: 1",
                )
                save.side_effect = OSError("hiba")
                checkboxes["Nulla készletű termékek megjelenítése"].toggle()
                self.assertEqual(len(values(tables[0])), 2)
                self.assertEqual(checkboxes["Nulla készletű termékek megjelenítése"].get(), 1)
                error.assert_called_once()
                error.reset_mock()
                difference.toggle()
                self.assertEqual(difference.get(), 0)
                self.assertEqual(len(values(tables[0])), 2)
                error.assert_called_once()
                save.side_effect = None
                tables[0].tk.call(tables[0].heading("Készlet", "command"))
                difference.toggle()
                menu = app.nametowidget(app.cget("menu"))
                file_menu = app.nametowidget(menu.entrycget("Fájl", "menu"))
                file_menu.invoke("Excel-fájl megnyitása")
                self.assertEqual(values(tables[0]), [("Új nulla", "0", "005")])
                difference.toggle()
                self.assertEqual(values(tables[0]), [("Új nulla", "0", "005"), ("Új", "2", "004")])
                self.assertEqual(
                    statistics.cget("text"),
                    "Összes készlet (negatív nélkül): 2  |  Negatív készletű termékek: 0",
                )
                self.assertEqual(values(tables[1]), [("Másik", "2", "004"), ("Saját", "1", "001")])
            finally:
                app.destroy()

        with (
            patch.object(main, "prepare_data_directory", return_value=Path("data")),
            patch.object(main, "SQLiteDatabaseRepository", return_value=database),
            patch.object(main, "ImportedProductRepository", return_value=imported),
            patch.object(main, "ScannedProductRepository", return_value=scanned),
            patch.object(main, "load_settings", return_value=DisplaySettings()),
            patch.object(main, "save_settings") as save,
            patch.object(main.messagebox, "showerror") as error,
            patch.object(main.filedialog, "askopenfilename", return_value="inventory.xls"),
            patch.object(main, "load_inventory", return_value=[("Új", "2", "004")]),
            patch.object(main.ctk.CTk, "mainloop", check_window),
        ):
            main.main()

        imported.replace_all.assert_called_once()
        self.assertEqual(list(imported.replace_all.call_args.args[0]), [ProductData("Új", "2", "004")])
        scanned.get_all.assert_called_once()
        database.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
