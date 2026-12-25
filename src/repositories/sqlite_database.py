from pathlib import Path
import sqlite3
from typing import Iterable

from models import Product, ProductData
from .base import DatabaseRepository, ProductCollection, SingleInstance, StorageError


class SQLiteDatabaseRepository(DatabaseRepository, metaclass=SingleInstance):
    def __init__(self, path: str | Path):
        try:
            self._connection = sqlite3.connect(path)
            try:
                with self._connection:
                    for collection in ProductCollection:
                        self._connection.execute(
                            f"CREATE TABLE IF NOT EXISTS {collection.value} ("
                            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                            "name TEXT NOT NULL, stock TEXT NOT NULL, code TEXT NOT NULL)"
                        )
            except sqlite3.Error:
                self._connection.close()
                raise
        except sqlite3.Error as exc:
            raise StorageError(f"Nem sikerült megnyitni az adatbázist: {exc}") from exc

    def create(self, collection: ProductCollection, data: ProductData) -> Product:
        try:
            with self._connection:
                cursor = self._connection.execute(
                    f"INSERT INTO {collection.value} (name, stock, code) VALUES (?, ?, ?)",
                    (data.name, data.stock, data.code),
                )
                product_id = cursor.lastrowid
                if product_id is None:
                    raise StorageError("Az adatbázis nem adott vissza azonosítót.")
                return Product(product_id, data.name, data.stock, data.code)
        except sqlite3.Error as exc:
            raise StorageError(f"Nem sikerült menteni a terméket: {exc}") from exc

    def get(self, collection: ProductCollection, product_id: int) -> Product | None:
        try:
            row = self._connection.execute(
                f"SELECT id, name, stock, code FROM {collection.value} WHERE id = ?", (product_id,)
            ).fetchone()
            return Product(*row) if row is not None else None
        except sqlite3.Error as exc:
            raise StorageError(f"Nem sikerült lekérni a terméket: {exc}") from exc

    def get_all(self, collection: ProductCollection) -> list[Product]:
        try:
            rows = self._connection.execute(
                f"SELECT id, name, stock, code FROM {collection.value} ORDER BY id"
            ).fetchall()
            return [Product(*row) for row in rows]
        except sqlite3.Error as exc:
            raise StorageError(f"Nem sikerült lekérni a termékeket: {exc}") from exc

    def update(self, collection: ProductCollection, product: Product) -> None:
        try:
            with self._connection:
                cursor = self._connection.execute(
                    f"UPDATE {collection.value} SET name = ?, stock = ?, code = ? WHERE id = ?",
                    (product.name, product.stock, product.code, product.id),
                )
                if cursor.rowcount == 0:
                    raise LookupError(f"Nem található termék ezzel az azonosítóval: {product.id}")
        except sqlite3.Error as exc:
            raise StorageError(f"Nem sikerült módosítani a terméket: {exc}") from exc

    def delete(self, collection: ProductCollection, product_id: int) -> None:
        try:
            with self._connection:
                cursor = self._connection.execute(
                    f"DELETE FROM {collection.value} WHERE id = ?", (product_id,)
                )
                if cursor.rowcount == 0:
                    raise LookupError(f"Nem található termék ezzel az azonosítóval: {product_id}")
        except sqlite3.Error as exc:
            raise StorageError(f"Nem sikerült törölni a terméket: {exc}") from exc

    def replace_all(self, collection: ProductCollection, products: Iterable[ProductData]) -> None:
        try:
            with self._connection:
                self._connection.execute(f"DELETE FROM {collection.value}")
                self._connection.executemany(
                    f"INSERT INTO {collection.value} (name, stock, code) VALUES (?, ?, ?)",
                    ((item.name, item.stock, item.code) for item in products),
                )
        except sqlite3.Error as exc:
            raise StorageError(f"Nem sikerült lecserélni a termékeket: {exc}") from exc

    def close(self) -> None:
        try:
            self._connection.close()
        except sqlite3.Error as exc:
            raise StorageError(f"Nem sikerült bezárni az adatbázist: {exc}") from exc
