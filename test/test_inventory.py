import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from inventory import (
    StockStatistics, calculate_stock_statistics, filter_imported_products, filter_matching_products, load_inventory,
)
from models import Product


class Sheet:
    def __init__(self, rows):
        self.rows = rows
        self.nrows = len(rows)

    def row_values(self, index):
        return self.rows[index]

    def cell_value(self, row, column):
        return self.rows[row][column]


class Workbook:
    def __init__(self, rows):
        self.sheet = Sheet(rows)
        self.nsheets = 1

    def sheet_by_index(self, index):
        return self.sheet


class InventoryTests(unittest.TestCase):
    def load(self, rows, remove_zero_stock=False):
        with patch("inventory.xlrd.open_workbook", return_value=Workbook(rows)):
            return load_inventory("inventory.xls", remove_zero_stock)

    def test_selects_columns_and_preserves_codes(self):
        rows = [
            ["Termékkód", "Más", "Készlet", "Megnevezés"],
            ["00123", "ignored", 0.0, "Termék"],
            ["AB", "ignored", -2.0, "Másik"],
            ["", "", "", "Üres készlet"],
        ]
        self.assertEqual(self.load(rows), [
            ("Termék", "0", "00123"),
            ("Másik", "-2", "AB"),
            ("Üres készlet", "", ""),
        ])
        self.assertEqual(self.load(rows, True), [
            ("Másik", "-2", "AB"),
            ("Üres készlet", "", ""),
        ])

    def test_zero_text_and_invalid_stock(self):
        headers = ["Megnevezés", "Készlet", "Termékkód"]
        self.assertEqual(self.load([headers, ["A", "0,00", "1"]], True), [])
        with self.assertRaisesRegex(ValueError, "2. sorban"):
            self.load([headers, ["A", "nem szám", "1"]], True)

    def test_missing_or_duplicate_header(self):
        for headers in (["Megnevezés", "Készlet"], ["Megnevezés", "Készlet", "Termékkód", "Készlet"]):
            with self.subTest(headers=headers), self.assertRaises(ValueError):
                self.load([headers])

    def test_display_filters_preserve_other_values_and_report_invalid_stock(self):
        products = [
            Product(1, "Nulla", "0,00", "001"),
            Product(2, "Negatív", "-1", "002"),
            Product(3, "Kód nélkül", "", "  "),
            Product(4, "Hibás", "nem szám", "003"),
            Product(5, "Nullás kód", "2", "0"),
        ]
        visible, invalid = filter_imported_products(products, False, False)
        self.assertEqual([p.id for p in visible], [2, 4, 5])
        self.assertEqual(invalid, 1)
        visible, invalid = filter_imported_products(products, True, True)
        self.assertEqual(visible, products)
        self.assertEqual(invalid, 0)

    def test_statistics_sum_positive_stock_and_count_negative_rows(self):
        products = [
            Product(1, "A", "1,25", ""),
            Product(2, "B", "2.50", ""),
            Product(3, "C", "-9", ""),
            Product(4, "D", "-0,5", ""),
            Product(5, "E", "0", ""),
            Product(6, "F", "", ""),
            Product(7, "G", "NaN", ""),
            Product(8, "H", "hibás", ""),
        ]
        self.assertEqual(
            calculate_stock_statistics(products),
            StockStatistics(Decimal("3.75"), 2, 1, 2),
        )
        self.assertEqual(calculate_stock_statistics([]), StockStatistics(Decimal(0), 0, 0, 0))

    def test_matching_uses_all_rows_and_sums_quantities_by_nonempty_code(self):
        imported = [
            Product(1, "Egyező", "1,5", " 001 "),
            Product(2, "Egyező másik sor", "0,5", "001"),
            Product(3, "Eltérő", "3", "002"),
            Product(4, "Hiányzik", "0", "003"),
            Product(5, "Kód nélkül", "2", ""),
            Product(6, "Érvénytelen", "NaN", "004"),
            Product(7, "Érvénytelen mellett", "1", "004"),
            Product(8, "Beszkennelt hibás", "1", "005"),
            Product(9, "Másik kód", "2", "01"),
        ]
        scanned = [
            Product(10, "A", "1", "001"),
            Product(11, "B", "1.00", "001"),
            Product(12, "C", "4", "002"),
            Product(13, "D", "2", ""),
            Product(14, "E", "1", "004"),
            Product(15, "F", "", "005"),
            Product(16, "G", "1", "005"),
        ]
        visible, _ = filter_imported_products(imported, False, True)
        self.assertEqual(
            [p.id for p in filter_matching_products(imported, scanned, visible)],
            [3, 5, 6, 7, 8, 9],
        )
        self.assertEqual(filter_matching_products(imported, [], imported), imported)


if __name__ == "__main__":
    unittest.main()
