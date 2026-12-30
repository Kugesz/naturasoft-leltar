from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from tkinter import BooleanVar, Event, Menu, Tk, Toplevel, messagebox, ttk

import customtkinter as ctk

from config import DisplaySettings
from inventory import (
    HEADERS, calculate_stock_statistics, filter_imported_products, filter_matching_products, parse_stock,
)
from models import Product
from phone_view import PhoneState, WARNING_TEXT, WARNING_TITLE
from scan_sound import play_scan_sound
from table_sort import TableSorter


class InventoryView:
    NAME_SUGGESTION_LIMIT = 8

    def __init__(
        self,
        app: ctk.CTk,
        settings: DisplaySettings,
        on_open_inventory: Callable[[], None],
        on_settings_changed: Callable[[], None],
        on_scan: Callable[[str, Decimal], str | None] | None = None,
        on_export_scanned: Callable[[], None] | None = None,
        on_export_adjustments: Callable[[], None] | None = None,
        on_reset_scans: Callable[[], None] | None = None,
        phone_state: PhoneState | None = None,
        on_toggle_phone: Callable[[], None] | None = None,
    ):
        self.phone_state = phone_state if phone_state is not None else PhoneState()
        self._app = app
        self._warning_window: ctk.CTkToplevel | None = None
        self._warning_id: int | None = None
        self._name_products: list[Product] = []
        self._selected_name_product: Product | None = None
        self._name_matches: list[Product] = []
        self._name_query = ""
        self.scanned_codes: set[str] = set()
        self.last_scanned_code: str | None = None
        menu = Menu(app)
        file_menu = Menu(menu, tearoff=False)
        file_menu.add_command(label="Excel-fájl megnyitása", command=on_open_inventory)
        file_menu.add_command(label="Beszkennelt leltár exportálása", command=on_export_scanned)
        file_menu.add_command(label="Készletmódosítás exportálása", command=on_export_adjustments)
        menu.add_cascade(label="Fájl", menu=file_menu)
        inventory_menu = Menu(menu, tearoff=False)
        inventory_menu.add_command(label="Beolvasások törlése", command=on_reset_scans)
        menu.add_cascade(label="Leltár", menu=inventory_menu)
        self.phone_menu = Menu(menu, tearoff=False)
        self.phone_menu.add_command(label="Telefonos nézet indítása", command=on_toggle_phone or "")
        menu.add_cascade(label="Telefonos nézet", menu=self.phone_menu)
        app.configure(menu=menu)
        self._phone_poll_after_id = app.after(100, lambda: self._poll_phone_acknowledgements(app))
        app.bind("<Destroy>", self._cancel_phone_poll, add="+")
        content = ctk.CTkFrame(app)
        content.pack(expand=True, fill="both", padx=32, pady=4)

        ctk.CTkLabel(
            content, text="Naturasoft Leltár", font=ctk.CTkFont(size=32, weight="bold")
        ).pack(pady=(4, 4))

        self.statistics = ctk.CTkLabel(content, text="")
        self.statistics.pack(pady=(0, 4))

        panels = ctk.CTkFrame(content, fg_color="transparent")
        panels.pack(expand=True, fill="both", padx=12, pady=8)
        panels.grid_columnconfigure((0, 1), weight=1, uniform="panels")
        panels.grid_rowconfigure(0, weight=1)

        imported_panel, imported_header, self.imported_table, self.imported_status = self._create_panel(
            panels, "Fájlból beolvasott termékek", 0
        )
        scanned_panel, scanned_header, self.scanned_table, self.scanned_status = self._create_panel(
            panels, "Beszkennelt termékek", 1
        )
        self.imported_sorter = TableSorter(self.imported_table)
        self.scanned_sorter = TableSorter(self.scanned_table)
        self.imported_menu = Menu(self.imported_table, tearoff=False)
        self.imported_menu.add_command(label="Cella másolása", command=self.copy_imported_cell)
        self.imported_copy_value = ""
        self.scanned_menu = Menu(self.scanned_table, tearoff=False)
        self.scanned_menu.add_command(label="Cella másolása", command=self.copy_scanned_cell)
        self.scanned_menu.add_command(label="Keresés leltárban", command=self.find_scanned_in_inventory)
        self.scanned_copy_value = ""
        self.imported_table.bind("<Button-3>", self.show_imported_menu)
        self.scanned_table.bind("<Button-3>", self.show_scanned_menu)

        scan_frame = ctk.CTkFrame(scanned_panel, fg_color="transparent")
        scan_frame.grid(row=3, column=0, sticky="ew", pady=(0, 12), padx=8)
        scan_frame.grid_columnconfigure(0, weight=1)
        self.last_scanned_label = ctk.CTkLabel(
            scanned_header, text="Előző beolvasott termék: -"
        )
        self.last_scanned_label.pack(anchor="w", padx=8)
        self.name_entry = ctk.CTkEntry(
            scan_frame,
            placeholder_text="Termék neve",
        )
        self.name_entry.grid(row=0, column=0, columnspan=3, sticky="ew", padx=(0, 8))
        self.name_entry.bind("<KeyRelease>", self._update_name_suggestions)
        self.name_entry.bind("<Down>", lambda _event: self._move_name_highlight(1))
        self.name_entry.bind("<Up>", lambda _event: self._move_name_highlight(-1))
        self.name_entry.bind("<Return>", lambda _event: self._on_name_return(on_scan))
        self.name_entry.bind("<Escape>", lambda _event: self._hide_name_suggestions())
        self.name_entry.bind("<FocusOut>", lambda _event: self._hide_name_suggestions())
        # A child of the main window, not a popup window: screen coordinates are unreliable on Wayland.
        self.name_suggestions = ttk.Treeview(
            app, columns=("name", "code"), show="", selectmode="browse"
        )
        self.name_suggestions.column("name", width=120)
        self.name_suggestions.column("code", width=145, stretch=False)
        self.name_suggestions.bind("<Button-1>", self._click_name_suggestion)
        ctk.CTkButton(
            scan_frame,
            text="+ Név",
            width=85,
            command=lambda: self.submit_named_scan(on_scan),
        ).grid(row=0, column=3)
        self.scan_entry = ctk.CTkEntry(
            scan_frame,
            width=120,
            placeholder_text="Vonalkód",
        )
        self.scan_entry.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        ctk.CTkLabel(scan_frame, text="Menny.:", width=45).grid(row=1, column=1)
        self.quantity_entry = ctk.CTkEntry(scan_frame, width=55)
        self.quantity_entry.insert(0, "1")
        self.quantity_entry.grid(row=1, column=2, padx=(0, 8))
        ctk.CTkButton(
            scan_frame,
            text="Hozzáadás",
            width=85,
            command=lambda: self.submit_scan(on_scan),
        ).grid(row=1, column=3)
        imported_panel.grid_rowconfigure(3, minsize=72)
        scanned_panel.grid_rowconfigure(3, minsize=72)
        self.scan_entry.bind("<Return>", lambda _event: self.submit_scan(on_scan))
        self.quantity_entry.bind("<Return>", lambda _event: self.scan_entry.focus_set())
        self.scan_entry.focus_set()

        self.show_zero = BooleanVar(master=app, value=settings.show_zero_stock)
        self.show_without_code = BooleanVar(master=app, value=settings.show_without_code)
        self.show_only_differences = BooleanVar(master=app, value=settings.show_only_differences)
        ctk.CTkCheckBox(
            imported_header, text="Nulla készletű termékek megjelenítése",
            variable=self.show_zero, command=on_settings_changed,
        ).pack(anchor="w", padx=8, pady=(0, 2))
        ctk.CTkCheckBox(
            imported_header, text="Termékkód nélküli termékek megjelenítése",
            variable=self.show_without_code, command=on_settings_changed,
        ).pack(anchor="w", padx=8, pady=(0, 2))
        ctk.CTkCheckBox(
            imported_header, text="Csak az eltérő termékek megjelenítése",
            variable=self.show_only_differences, command=on_settings_changed,
        ).pack(anchor="w", padx=8, pady=(0, 4))

    @staticmethod
    def _create_panel(
        panels: ctk.CTkFrame, title: str, column: int
    ) -> tuple[ctk.CTkFrame, ctk.CTkFrame, ttk.Treeview, ctk.CTkLabel]:
        panel = ctk.CTkFrame(panels)
        panel.grid(row=0, column=column, sticky="nsew", padx=6)
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(0, minsize=120)
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_rowconfigure(3, minsize=40)
        header_frame = ctk.CTkFrame(panel, fg_color="transparent")
        header_frame.grid(row=0, column=0, sticky="new")
        ctk.CTkLabel(header_frame, text=title, font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(8, 4))

        table_frame = ctk.CTkFrame(panel)
        table_frame.grid(row=1, column=0, sticky="nsew", padx=8)
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)
        table = ttk.Treeview(table_frame, columns=HEADERS, show="headings")
        for header in HEADERS:
            table.heading(header, text=header)
            width = {"Megnevezés": 220, "Készlet": 80, "Termékkód": 100}[header]
            minwidth = 120 if header == "Megnevezés" else 50
            table.column(header, width=width, minwidth=minwidth)
        vertical = ttk.Scrollbar(table_frame, orient="vertical", command=table.yview)
        horizontal = ttk.Scrollbar(table_frame, orient="horizontal", command=table.xview)
        table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        table.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        status = ctk.CTkLabel(panel, text="")
        status.grid(row=2, column=0, pady=8)
        return panel, header_frame, table, status

    def get_settings(self) -> DisplaySettings:
        return DisplaySettings(
            self.show_zero.get(), self.show_without_code.get(), self.show_only_differences.get()
        )

    def set_settings(self, settings: DisplaySettings) -> None:
        self.show_zero.set(settings.show_zero_stock)
        self.show_without_code.set(settings.show_without_code)
        self.show_only_differences.set(settings.show_only_differences)

    def set_phone_enabled(self, enabled: bool) -> None:
        label = "Telefonos nézet leállítása" if enabled else "Telefonos nézet indítása"
        self.phone_menu.entryconfigure(0, label=label)

    def _poll_phone_acknowledgements(self, app: ctk.CTk) -> None:
        while (warning_id := self.phone_state.next_acknowledgement()) is not None:
            if warning_id == self._warning_id and self._warning_window is not None:
                self._warning_window.destroy()
        self._phone_poll_after_id = app.after(100, lambda: self._poll_phone_acknowledgements(app))

    def _cancel_phone_poll(self, event: Event) -> None:
        if event.widget is self._app:
            event.widget.after_cancel(self._phone_poll_after_id)

    def _show_scan_warning(self, parent: Tk | Toplevel) -> None:
        window = ctk.CTkToplevel(parent)
        window.title(WARNING_TITLE)
        window.transient(parent)
        window.resizable(False, False)
        ctk.CTkLabel(window, text=WARNING_TEXT, wraplength=420, justify="left").pack(padx=24, pady=20)
        button = ctk.CTkButton(window, text="OK", command=window.destroy)
        button.pack(pady=(0, 20))
        window.bind("<Return>", lambda _event: window.destroy())
        window.bind("<Escape>", lambda _event: window.destroy())
        window.protocol("WM_DELETE_WINDOW", window.destroy)
        self._warning_window = window
        self._warning_id = self.phone_state.open_warning()
        warning_id = self._warning_id
        try:
            window.grab_set()
            button.focus_set()
            parent.after(150, lambda: play_scan_sound(parent, "warning"))
            parent.wait_window(window)
        finally:
            self.phone_state.close_warning(warning_id)
            self._warning_id = None
            self._warning_window = None

    def show_scanned_menu(self, event: Event) -> None:
        row = self.scanned_table.identify_row(event.y)
        column = self.scanned_table.identify_column(event.x)
        if not row or not column:
            return
        self.scanned_table.selection_set(row)
        self.scanned_table.focus(row)
        self.scanned_copy_value = self._get_clicked_cell_value(
            self.scanned_table, row, column
        )
        self.scanned_menu.tk_popup(event.x_root, event.y_root)

    def show_imported_menu(self, event: Event) -> None:
        row = self.imported_table.identify_row(event.y)
        column = self.imported_table.identify_column(event.x)
        if not row or not column:
            return
        self.imported_table.selection_set(row)
        self.imported_table.focus(row)
        self.imported_copy_value = self._get_clicked_cell_value(
            self.imported_table, row, column
        )
        self.imported_menu.tk_popup(event.x_root, event.y_root)

    @staticmethod
    def _get_clicked_cell_value(table: ttk.Treeview, row: str, column: str) -> str:
        column_index = int(column.removeprefix("#")) - 1
        if 0 <= column_index < len(HEADERS):
            return str(table.set(row, HEADERS[column_index]) or "")
        return ""

    def copy_imported_cell(self) -> None:
        self._copy_to_clipboard(self.imported_table, self.imported_copy_value)

    def copy_scanned_cell(self) -> None:
        self._copy_to_clipboard(self.scanned_table, self.scanned_copy_value)

    @staticmethod
    def _copy_to_clipboard(table: ttk.Treeview, value: str) -> None:
        if not value:
            return
        table.clipboard_clear()
        table.clipboard_append(value)

    @classmethod
    def _filter_name_products(cls, products: list[Product], query: str) -> list[Product]:
        normalized_query = query.casefold().strip()
        if not normalized_query:
            return []
        matches = (
            product for product in products
            if product.code.strip() and normalized_query in product.name.casefold()
        )
        return sorted(matches, key=lambda product: (product.name.casefold(), product.code))[
            :cls.NAME_SUGGESTION_LIMIT
        ]

    def _update_name_suggestions(self, _event: Event) -> None:
        query = self.name_entry.get()
        # Navigation and modifier keys must not reopen the list or drop the selection.
        if query == self._name_query:
            return
        self._name_query = query
        self._selected_name_product = None
        self._name_matches = self._filter_name_products(self._name_products, query)
        table = self.name_suggestions
        table.delete(*table.get_children())
        if not self._name_matches:
            self._hide_name_suggestions()
            return

        for index, product in enumerate(self._name_matches):
            table.insert("", "end", iid=str(index), values=(product.name, product.code.strip()))
        table.configure(height=len(self._name_matches))
        table.selection_set("0")
        frame = self.name_entry.master
        table.place(
            in_=frame, x=0, y=self.name_entry.winfo_y() - 2,
            width=frame.winfo_width(), anchor="sw",
        )
        table.lift()

    def _move_name_highlight(self, step: int) -> None:
        selection = self.name_suggestions.selection()
        if self.name_suggestions.winfo_manager() and selection:
            index = (int(selection[0]) + step) % len(self._name_matches)
            self.name_suggestions.selection_set(str(index))

    def _click_name_suggestion(self, event: Event) -> str:
        row = self.name_suggestions.identify_row(event.y)
        if row:
            self._select_name_product(self._name_matches[int(row)])
        # Keeps the focus in the entry, so that Enter can add the chosen product.
        return "break"

    def _on_name_return(self, on_scan: Callable[[str, Decimal], str | None] | None) -> None:
        selection = self.name_suggestions.selection()
        if self.name_suggestions.winfo_manager() and selection:
            self._select_name_product(self._name_matches[int(selection[0])])
        else:
            self.submit_named_scan(on_scan)

    def _select_name_product(self, product: Product) -> None:
        self._selected_name_product = product
        self._name_query = product.name
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, product.name)
        self._hide_name_suggestions()

    def _hide_name_suggestions(self) -> None:
        self.name_suggestions.place_forget()

    def submit_named_scan(self, on_scan: Callable[[str, Decimal], str | None] | None) -> None:
        product = self._selected_name_product
        if product is None:
            self.scanned_status.configure(text="Válasszon egy terméket a név szerinti listából.")
            self.name_entry.focus_set()
            return
        if self.submit_scan(on_scan, product.code):
            self.name_entry.delete(0, "end")
            self._name_query = ""
            self._selected_name_product = None

    def find_scanned_in_inventory(self) -> None:
        selection = self.scanned_table.selection()
        if not selection:
            return
        code = self.scanned_table.set(selection[0], "Termékkód").strip()
        for row in self.imported_table.get_children():
            if code and self.imported_table.set(row, "Termékkód").strip() == code:
                self.imported_table.selection_set(row)
                self.imported_table.focus(row)
                self.imported_table.see(row)
                return
        messagebox.showerror(
            "A termék nem látható",
            "A termék nem látható a leltárban. Módosítsa a megjelenítési beállításokat, "
            "vagy ellenőrizze, hogy a termék szerepel-e az importált leltárban.",
            parent=self.imported_table,
        )

    def submit_scan(
        self,
        on_scan: Callable[[str, Decimal], str | None] | None,
        code: str | None = None,
    ) -> bool:
        code = (self.scan_entry.get() if code is None else code).strip()
        quantity_text = self.quantity_entry.get().strip()
        if not code:
            error = "Adjon meg egy vonalkódot."
            self.phone_state.set_scan(code, quantity_text, "", error)
            self.scanned_status.configure(text=error)
            self.scan_entry.focus_set()
            return False
        if on_scan is None:
            error = "A beszkennelés nincs bekötve."
            self.phone_state.set_scan(code, quantity_text, "", error)
            self.scanned_status.configure(text=error)
            return False
        try:
            quantity = parse_stock(quantity_text)
            if quantity <= 0:
                raise InvalidOperation
        except InvalidOperation:
            error = "Adjon meg egy pozitív mennyiséget."
            self.phone_state.set_scan(code, quantity_text, "", error)
            self.scanned_status.configure(text=error)
            self.quantity_entry.focus_set()
            return False
        error = on_scan(code, quantity)
        if error is not None:
            self.phone_state.set_scan(code, quantity_text, "", error)
            self.scanned_status.configure(text=error)
            play_scan_sound(self.scan_entry.winfo_toplevel(), "error")
            success = False
        else:
            self.scan_entry.delete(0, "end")
            self.quantity_entry.delete(0, "end")
            self.quantity_entry.insert(0, "1")
            returned_to_product = code in self.scanned_codes and code != self.last_scanned_code
            self.scanned_codes.add(code)
            self.last_scanned_code = code
            name = ""
            for row in self.scanned_table.get_children():
                if self.scanned_table.set(row, "Termékkód").strip() == code:
                    name = self.scanned_table.set(row, "Megnevezés")
                    self.last_scanned_label.configure(
                        text=f"Előző beolvasott termék: {name}"
                    )
                    break
            self.phone_state.set_scan(code, quantity_text, name, "Sikeres beolvasás.")
            if returned_to_product:
                parent = self.scan_entry.winfo_toplevel()
                self._show_scan_warning(parent)
            else:
                play_scan_sound(self.scan_entry.winfo_toplevel(), "success")
            success = True
        self.scan_entry.focus_set()
        return success

    def show_imported(
        self, products: list[Product], scanned_products: list[Product], settings: DisplaySettings
    ) -> None:
        self._name_products = list(products)
        summary = calculate_stock_statistics(products)
        total = format(summary.positive_stock, "f")
        if "." in total:
            total = total.rstrip("0").rstrip(".")
        text = (
            f"Összes készlet (negatív nélkül): {total.replace('.', ',')}"
            f"  |  Negatív készletű termékek: {summary.negative_products}"
        )
        if summary.missing_stocks or summary.invalid_stocks:
            text += f"\nHiányzó készlet: {summary.missing_stocks}  |  Érvénytelen: {summary.invalid_stocks}"
        self.statistics.configure(text=text)
        visible, invalid_stocks = filter_imported_products(
            products, settings.show_zero_stock, settings.show_without_code
        )
        if settings.show_only_differences:
            visible = filter_matching_products(products, scanned_products, visible)
        self._show_products(self.imported_table, self.imported_status, visible, self.imported_sorter)
        if invalid_stocks:
            self.imported_status.configure(
                text=f"{len(visible)} termék; {invalid_stocks} érvénytelen készletérték"
            )

    def show_scanned(self, products: list[Product]) -> None:
        self._show_products(self.scanned_table, self.scanned_status, products, self.scanned_sorter)

    def reset_scan_history(self) -> None:
        self.phone_state.clear_scan()
        self.scanned_codes.clear()
        self.last_scanned_code = None
        self.last_scanned_label.configure(text="Előző beolvasott termék: -")
        self.scan_entry.delete(0, "end")
        self.scan_entry.focus_set()

    @staticmethod
    def _show_products(
        table: ttk.Treeview, status: ctk.CTkLabel, products: list[Product], sorter: TableSorter
    ) -> None:
        table.delete(*table.get_children())
        for product in products:
            table.insert("", "end", values=(product.name, product.stock, product.code))
        sorter.apply()
        status.configure(text=f"{len(products)} termék")
