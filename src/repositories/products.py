from typing import Iterable

from models import Product, ProductData
from .base import DatabaseRepository, ProductCollection, SingleInstance


class _ProductRepository:
    def __init__(self, database: DatabaseRepository, collection: ProductCollection):
        self._database = database
        self._collection = collection

    def create(self, data: ProductData) -> Product:
        return self._database.create(self._collection, data)

    def get(self, product_id: int) -> Product | None:
        return self._database.get(self._collection, product_id)

    def get_all(self) -> list[Product]:
        return self._database.get_all(self._collection)

    def update(self, product: Product) -> None:
        self._database.update(self._collection, product)

    def delete(self, product_id: int) -> None:
        self._database.delete(self._collection, product_id)


class ImportedProductRepository(_ProductRepository, metaclass=SingleInstance):
    def __init__(self, database: DatabaseRepository):
        super().__init__(database, ProductCollection.IMPORTED)

    def replace_all(self, products: Iterable[ProductData]) -> None:
        self._database.replace_all(self._collection, products)


class ScannedProductRepository(_ProductRepository, metaclass=SingleInstance):
    def __init__(self, database: DatabaseRepository):
        super().__init__(database, ProductCollection.SCANNED)

    def replace_all(self, products: Iterable[ProductData]) -> None:
        self._database.replace_all(self._collection, products)
