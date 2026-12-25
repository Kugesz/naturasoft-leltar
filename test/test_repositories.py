import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from models import Product, ProductData
from repositories import ImportedProductRepository, ScannedProductRepository, SQLiteDatabaseRepository


class RepositoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.path = Path(cls.temp_dir.name) / "inventory.sqlite3"
        cls.database = SQLiteDatabaseRepository(cls.path)
        cls.imported = ImportedProductRepository(cls.database)
        cls.scanned = ScannedProductRepository(cls.database)

    @classmethod
    def tearDownClass(cls):
        cls.database.close()
        cls.temp_dir.cleanup()

    def setUp(self):
        for repository in (self.imported, self.scanned):
            for product in repository.get_all():
                repository.delete(product.id)

    def test_crud_and_separate_collections(self):
        original = ProductData("Első", "0", "00123")
        for repository in (self.imported, self.scanned):
            created = repository.create(original)
            self.assertEqual(repository.get(created.id), created)
            updated = Product(created.id, "Módosított", "-2", "")
            repository.update(updated)
            self.assertEqual(repository.get(created.id), updated)
        self.assertEqual(len(self.imported.get_all()), 1)
        self.assertEqual(len(self.scanned.get_all()), 1)
        self.imported.delete(self.imported.get_all()[0].id)
        self.assertEqual(len(self.scanned.get_all()), 1)
        self.assertIsNone(self.imported.get(999999))
        with self.assertRaises(LookupError):
            self.imported.delete(999999)
        with self.assertRaises(LookupError):
            self.imported.update(Product(999999, "missing", "0", ""))

    def test_replacement_is_atomic_and_does_not_change_scanned_products(self):
        self.imported.create(ProductData("Régi", "1", ""))
        scanned = self.scanned.create(ProductData("Saját", "3", ""))

        def broken_products():
            yield ProductData("Új", "0", "001")
            raise RuntimeError("Import megszakadt")

        with self.assertRaisesRegex(RuntimeError, "megszakadt"):
            self.imported.replace_all(broken_products())
        self.assertEqual([p.name for p in self.imported.get_all()], ["Régi"])

        self.imported.replace_all([
            ProductData("Új", "0", "001"),
            ProductData("Másik", "", "001"),
        ])
        self.assertEqual([p.code for p in self.imported.get_all()], ["001", "001"])
        self.assertEqual(self.scanned.get(scanned.id), scanned)
        with closing(sqlite3.connect(self.path)) as connection:
            count = connection.execute("SELECT COUNT(*) FROM imported_products").fetchone()[0]
        self.assertEqual(count, 2)

    def test_scanned_products_can_be_replaced_atomically(self):
        self.scanned.create(ProductData("Régi", "1", "001"))
        self.scanned.replace_all([
            ProductData("Új", "2", "001"),
            ProductData("Másik", "1", "002"),
        ])
        self.assertEqual(
            [(product.name, product.stock, product.code) for product in self.scanned.get_all()],
            [("Új", "2", "001"), ("Másik", "1", "002")],
        )

    def test_repositories_can_only_be_constructed_once(self):
        with self.assertRaises(RuntimeError):
            SQLiteDatabaseRepository(self.path)
        with self.assertRaises(RuntimeError):
            ImportedProductRepository(self.database)
        with self.assertRaises(RuntimeError):
            ScannedProductRepository(self.database)


if __name__ == "__main__":
    unittest.main()
