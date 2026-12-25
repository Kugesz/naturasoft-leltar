import sys
import tkinter
import unittest
from pathlib import Path
from tkinter import ttk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from inventory import HEADERS
from table_sort import TableSorter


class TableSortTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tkinter.Tk()
        except tkinter.TclError:
            self.skipTest("A grafikus felület nem érhető el.")
        self.root.withdraw()
        self.table = ttk.Treeview(self.root, columns=HEADERS, show="headings")
        self.sorter = TableSorter(self.table)
        for row in [
            ("c", "10", "10"),
            ("A", "-2", "001"),
            ("b", "1,5", "2"),
            ("D", "", ""),
            ("E", "hibás", "000"),
        ]:
            self.table.insert("", "end", values=row)

    def tearDown(self):
        self.root.destroy()

    def click(self, column):
        self.table.tk.call(self.table.heading(column, "command"))

    def names(self):
        return [self.table.set(item, "Megnevezés") for item in self.table.get_children()]

    def test_numeric_sort_handles_invalid_values_and_both_directions(self):
        self.click("Készlet")
        self.assertEqual(self.names(), ["A", "b", "c", "D", "E"])
        self.assertEqual(self.table.heading("Készlet", "text"), "Készlet ▲")
        self.click("Készlet")
        self.assertEqual(self.names(), ["c", "b", "A", "D", "E"])
        self.assertEqual(self.table.heading("Készlet", "text"), "Készlet ▼")

    def test_text_sort_and_refresh_keep_product_codes_as_text(self):
        self.click("Termékkód")
        self.assertEqual(self.names(), ["E", "A", "c", "b", "D"])
        self.click("Megnevezés")
        self.assertEqual(self.names(), ["A", "b", "c", "D", "E"])
        self.assertEqual(self.table.heading("Termékkód", "text"), "Termékkód")
        self.table.delete(*self.table.get_children())
        self.table.insert("", "end", values=("Z", "3", "1"))
        self.table.insert("", "end", values=("a", "1", "2"))
        self.sorter.apply()
        self.assertEqual(self.names(), ["a", "Z"])


if __name__ == "__main__":
    unittest.main()
