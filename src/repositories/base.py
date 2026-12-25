from abc import ABC, ABCMeta, abstractmethod
from enum import Enum
from threading import Lock
from typing import Iterable

from models import Product, ProductData


class StorageError(Exception):
    """Az adattároló művelete nem sikerült."""


class ProductCollection(Enum):
    IMPORTED = "imported_products"
    SCANNED = "scanned_products"


class DatabaseRepository(ABC):
    @abstractmethod
    def create(self, collection: ProductCollection, data: ProductData) -> Product: ...

    @abstractmethod
    def get(self, collection: ProductCollection, product_id: int) -> Product | None: ...

    @abstractmethod
    def get_all(self, collection: ProductCollection) -> list[Product]: ...

    @abstractmethod
    def update(self, collection: ProductCollection, product: Product) -> None: ...

    @abstractmethod
    def delete(self, collection: ProductCollection, product_id: int) -> None: ...

    @abstractmethod
    def replace_all(self, collection: ProductCollection, products: Iterable[ProductData]) -> None: ...

    @abstractmethod
    def close(self) -> None: ...


class SingleInstance(ABCMeta):
    _created: set[type] = set()
    _lock = Lock()

    def __call__(cls, *args, **kwargs):
        with SingleInstance._lock:
            if cls in SingleInstance._created:
                raise RuntimeError(f"{cls.__name__} csak egyszer példányosítható.")
            instance = super().__call__(*args, **kwargs)
            SingleInstance._created.add(cls)
            return instance
