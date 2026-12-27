from decimal import Decimal, InvalidOperation
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from xlrd.biffh import XLRDError

from config import load_settings, save_settings
from data_directory import prepare_data_directory
from inventory import load_inventory, parse_stock
from inventory_view import InventoryView
from models import ProductData
from repositories import (
    ImportedProductRepository,
    ScannedProductRepository,
    SQLiteDatabaseRepository,
    StorageError,
)


def _format_stock(stock: Decimal) -> str:
    formatted = format(stock, "f")
    if "." in formatted:
        formatted = formatted.rstrip("0").rstrip(".")
    return formatted


def main() -> None:
    ctk.set_appearance_mode("system")

    app = ctk.CTk()
    app.title("Naturasoft Leltár")
    app.geometry("900x600")
    app.minsize(700, 500)
    app.state("zoomed")

    try:
        data_dir = prepare_data_directory(Path(__file__).resolve().parent.parent / "data")
        settings_path = data_dir / "settings.json"
        settings = load_settings(settings_path)
        database = SQLiteDatabaseRepository(data_dir / "db.sqlite3")
    except (OSError, StorageError, ValueError) as exc:
        messagebox.showerror("Indítási hiba", str(exc), parent=app)
        app.destroy()
        return

    try:
        try:
            imported_products = ImportedProductRepository(database)
            scanned_products = ScannedProductRepository(database)
            imported_items = imported_products.get_all()
            scanned_items = scanned_products.get_all()
        except StorageError as exc:
            messagebox.showerror("Adatbázishiba", str(exc), parent=app)
            app.destroy()
            return

        def open_inventory() -> None:
            nonlocal imported_items
            path = filedialog.askopenfilename(
                parent=app,
                title="Terméknyilvántartás kiválasztása",
                filetypes=[("Excel 97–2003 fájlok", "*.xls")],
            )
            if not path:
                return
            try:
                items = load_inventory(path)
                imported_products.replace_all(ProductData(*item) for item in items)
                imported_items = imported_products.get_all()
            except (OSError, ValueError, XLRDError, StorageError) as exc:
                messagebox.showerror("Beolvasási hiba", str(exc), parent=app)
                return
            view.show_imported(imported_items, scanned_items, settings)

        def update_settings() -> None:
            nonlocal settings
            updated = view.get_settings()
            try:
                save_settings(settings_path, updated)
            except OSError as exc:
                view.set_settings(settings)
                messagebox.showerror("Beállítási hiba", str(exc), parent=app)
                return
            settings = updated
            view.show_imported(imported_items, scanned_items, settings)

        def scan_product(code: str) -> str | None:
            nonlocal scanned_items
            normalized_code = code.strip()
            matches = [
                product for product in imported_items
                if product.code.strip() == normalized_code
            ]
            if not matches:
                return "Nem található importált termék ezzel a vonalkóddal."
            scanned_matches = [
                product for product in scanned_items
                if product.code.strip() == normalized_code
            ]
            try:
                scanned_stock = sum(
                    (parse_stock(product.stock) for product in scanned_matches),
                    Decimal(0),
                ) + 1
            except InvalidOperation:
                return "A korábban beszkennelt mennyiség érvénytelen; a beolvasás nem történt meg."

            combined_items = []
            inserted = False
            for product in scanned_items:
                if product.code.strip() == normalized_code:
                    if not inserted:
                        combined_items.append(
                            ProductData(
                                scanned_matches[0].name if scanned_matches else matches[0].name,
                                _format_stock(scanned_stock),
                                normalized_code,
                            )
                        )
                        inserted = True
                else:
                    combined_items.append(ProductData(product.name, product.stock, product.code))
            if not inserted:
                combined_items.append(
                    ProductData(matches[0].name, _format_stock(scanned_stock), normalized_code)
                )
            try:
                scanned_products.replace_all(combined_items)
                scanned_items = scanned_products.get_all()
            except StorageError as exc:
                return f"Mentési hiba: {exc}"
            view.show_scanned(scanned_items)
            view.show_imported(imported_items, scanned_items, settings)
            return None

        view = InventoryView(app, settings, open_inventory, update_settings, scan_product)
        view.show_imported(imported_items, scanned_items, settings)
        view.show_scanned(scanned_items)
        app.mainloop()
    finally:
        database.close()


if __name__ == "__main__":
    main()
