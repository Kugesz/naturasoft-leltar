from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

import xlrd
import xlwt

from models import Product


HEADERS = ("Megnevezés", "Készlet", "Termékkód")


@dataclass(frozen=True)
class StockStatistics:
    positive_stock: Decimal
    negative_products: int
    missing_stocks: int
    invalid_stocks: int


def calculate_stock_statistics(products: list[Product]) -> StockStatistics:
    positive_stock = Decimal(0)
    negative_products = 0
    missing_stocks = 0
    invalid_stocks = 0
    for product in products:
        if not product.stock.strip():
            missing_stocks += 1
            continue
        try:
            quantity = parse_stock(product.stock)
        except InvalidOperation:
            invalid_stocks += 1
            continue
        if quantity > 0:
            positive_stock += quantity
        elif quantity < 0:
            negative_products += 1
    return StockStatistics(positive_stock, negative_products, missing_stocks, invalid_stocks)


def load_inventory(path: str | Path, remove_zero_stock: bool = False) -> list[tuple[str, str, str]]:
    workbook = xlrd.open_workbook(str(path))
    if workbook.nsheets == 0:
        raise ValueError("A fájl nem tartalmaz munkalapot.")
    sheet = workbook.sheet_by_index(0)
    if sheet.nrows == 0:
        raise ValueError("A táblázat üres.")

    headers = [str(value).strip().casefold() for value in sheet.row_values(0)]
    columns = []
    for header in HEADERS:
        matches = [index for index, value in enumerate(headers) if value == header.casefold()]
        if len(matches) != 1:
            raise ValueError(f"A(z) {header} oszlop hiányzik vagy többször szerepel.")
        columns.append(matches[0])

    items = []
    for row_index in range(1, sheet.nrows):
        name, stock, code = (sheet.cell_value(row_index, col) for col in columns)
        if all(value == "" for value in (name, stock, code)):
            continue
        if remove_zero_stock and stock != "":
            try:
                quantity = parse_stock(stock)
            except InvalidOperation as exc:
                raise ValueError(f"Érvénytelen készletérték a(z) {row_index + 1}. sorban.") from exc
            if quantity == 0:
                continue
        items.append((_display(name), _display(stock), _display(code)))
    return items


def filter_imported_products(
    products: list[Product], show_zero_stock: bool, show_without_code: bool
) -> tuple[list[Product], int]:
    visible = []
    invalid_stocks = 0
    for product in products:
        is_zero = False
        if not show_zero_stock and product.stock.strip():
            try:
                is_zero = parse_stock(product.stock) == 0
            except InvalidOperation:
                invalid_stocks += 1
        if is_zero or (not show_without_code and not product.code.strip()):
            continue
        visible.append(product)
    return visible, invalid_stocks


def filter_matching_products(
    products: list[Product], scanned_products: list[Product], visible: list[Product]
) -> list[Product]:
    def totals(items: list[Product]) -> dict[str, Decimal | None]:
        result: dict[str, Decimal | None] = {}
        for product in items:
            code = product.code.strip()
            if not code:
                continue
            try:
                quantity = parse_stock(product.stock)
            except InvalidOperation:
                result[code] = None
                continue
            if code not in result:
                result[code] = quantity
            else:
                previous = result[code]
                if previous is not None:
                    result[code] = previous + quantity
        return result

    imported_totals = totals(products)
    scanned_totals = totals(scanned_products)
    matching_codes = {
        code for code, total in imported_totals.items()
        if total is not None and code in scanned_totals and total == scanned_totals[code]
    }
    return [product for product in visible if product.code.strip() not in matching_codes]


def parse_stock(stock: object) -> Decimal:
    quantity = Decimal(str(stock).strip().replace(",", "."))
    if not quantity.is_finite():
        raise InvalidOperation
    return quantity


def export_scanned_inventory(path: str | Path, products: list[Product]) -> None:
    _write_xls(path, HEADERS, [(p.name, p.stock, p.code) for p in products])


def export_stock_adjustments(
    path: str | Path, imported: list[Product], scanned: list[Product]
) -> None:
    scanned_totals: dict[str, Decimal] = {}
    names: dict[str, str] = {}
    for product in scanned:
        code = product.code.strip()
        if not code:
            raise ValueError("A beszkennelt tételek között termékkód nélküli tétel van.")
        try:
            scanned_totals[code] = scanned_totals.get(code, Decimal(0)) + parse_stock(product.stock)
        except InvalidOperation as exc:
            raise ValueError(f"Érvénytelen beszkennelt mennyiség: {code}") from exc
        names.setdefault(code, product.name)

    imported_totals: dict[str, Decimal] = {}
    for product in imported:
        code = product.code.strip()
        if code not in scanned_totals:
            continue
        try:
            imported_totals[code] = imported_totals.get(code, Decimal(0)) + parse_stock(product.stock)
        except InvalidOperation as exc:
            raise ValueError(f"Érvénytelen importált készlet: {code}") from exc

    missing = scanned_totals.keys() - imported_totals.keys()
    if missing:
        raise ValueError(f"A beszkennelt termék nem található az importált leltárban: {', '.join(sorted(missing))}")

    rows = [
        (
            names[code], code, format(imported_totals[code], "f"),
            format(quantity, "f"), format(quantity - imported_totals[code], "f"),
        )
        for code, quantity in scanned_totals.items()
    ]
    _write_xls(
        path, ("Megnevezés", "Termékkód", "Importált készlet", "Beszkennelt készlet", "Módosítás"),
        rows,
    )


def _write_xls(path: str | Path, headers: tuple[str, ...], rows: list[tuple[str, ...]]) -> None:
    if len(rows) > 65535:
        raise ValueError("Az XLS formátumba legfeljebb 65535 termék exportálható.")
    workbook = xlwt.Workbook()
    sheet = workbook.add_sheet("Leltár")
    for row_index, row in enumerate([headers, *rows]):
        for column_index, value in enumerate(row):
            if len(value.encode("utf-16-le")) // 2 > 32767:
                raise ValueError(f"Túl hosszú szöveg a(z) {row_index + 1}. sorban az XLS formátumhoz.")
            sheet.write(row_index, column_index, value)
    workbook.save(str(path))


def _display(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)
