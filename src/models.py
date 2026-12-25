from dataclasses import dataclass


@dataclass(frozen=True)
class ProductData:
    name: str
    stock: str
    code: str


@dataclass(frozen=True)
class Product:
    id: int
    name: str
    stock: str
    code: str
