from decimal import Decimal, InvalidOperation
from tkinter import ttk

from inventory import HEADERS, parse_stock


class TableSorter:
    def __init__(self, table: ttk.Treeview):
        self.table = table
        self.column: str | None = None
        self.descending = False
        for column in HEADERS:
            table.heading(column, text=column, command=lambda selected=column: self.select(selected))

    def select(self, column: str) -> None:
        self.descending = not self.descending if self.column == column else False
        self.column = column
        for header in HEADERS:
            indicator = (" ▼" if self.descending else " ▲") if header == column else ""
            self.table.heading(header, text=header + indicator)
        self.apply()

    def apply(self) -> None:
        if self.column is None:
            return
        missing = []
        if self.column == "Készlet":
            numeric: list[tuple[Decimal, str]] = []
            for item in self.table.get_children():
                value = self.table.set(item, self.column).strip()
                try:
                    quantity = parse_stock(value)
                except InvalidOperation:
                    missing.append(item)
                else:
                    numeric.append((quantity, item))
            numeric.sort(key=lambda pair: pair[0], reverse=self.descending)
            ordered = [item for _, item in numeric]
        else:
            text = []
            for item in self.table.get_children():
                value = self.table.set(item, self.column).strip()
                if value:
                    text.append((value.casefold(), item))
                else:
                    missing.append(item)
            text.sort(key=lambda pair: pair[0], reverse=self.descending)
            ordered = [item for _, item in text]
        self.table.set_children("", *(ordered + missing))
