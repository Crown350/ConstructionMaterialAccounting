import hashlib
import os
import sqlite3
import tempfile
import unittest

from openpyxl import load_workbook

from database import Database
from main import export_to_excel, parse_number


class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test.db")
        self.db = Database(db_file=self.db_path)
        self.warehouses, self.materials, self.suppliers, _ = self.db.get_dashboard_data()
        self.wh1 = self.warehouses[0][0]
        self.wh2 = self.warehouses[1][0]
        self.mat1 = self.materials[0][0]
        self.mat2 = self.materials[1][0]
        self.sup1 = self.suppliers[0][0]
        self.admin_id = self.db.authenticate("admin", "admin")[0]

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_seed_and_auth_pbkdf2(self):
        auth_admin = self.db.authenticate("admin", "admin")
        self.assertEqual(auth_admin[1], "Директор")
        auth_worker = self.db.authenticate("storekeeper", "worker")
        self.assertEqual(auth_worker[1], "Кладовщик")
        self.assertIsNone(self.db.authenticate("admin", "wrong"))
        self.assertIsNone(self.db.authenticate("", "admin"))

        conn = sqlite3.connect(self.db_path)
        try:
            stored = conn.execute(
                "SELECT password_hash FROM users WHERE username = 'admin'"
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertTrue(stored.startswith("pbkdf2_sha256$"))

    def test_legacy_sha256_auth_supported(self):
        legacy_hash = hashlib.sha256(b"secret123").hexdigest()
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                ("legacy_user", legacy_hash, "Менеджер"),
            )
            conn.commit()
        finally:
            conn.close()

        auth = self.db.authenticate("legacy_user", "secret123")
        self.assertIsNotNone(auth)
        self.assertEqual(auth[1], "Менеджер")

    def test_add_user_validation(self):
        self.assertFalse(self.db.add_user("", "pass", "Кладовщик"))
        self.assertFalse(self.db.add_user("user1", "", "Кладовщик"))
        self.assertFalse(self.db.add_user("user1", "pass", "Неизвестная"))
        self.assertTrue(self.db.add_user("manager1", "pass123", "Менеджер"))
        self.assertFalse(self.db.add_user("manager1", "pass123", "Менеджер"))

    def test_receipt_transfer_writeoff_and_reports(self):
        self.assertTrue(
            self.db.create_transaction(
                {
                    "type": "Поступление",
                    "user_id": self.admin_id,
                    "supplier_id": self.sup1,
                    "target_id": self.wh1,
                    "items": [(self.mat1, 100.0, 250.0)],
                }
            )
        )
        self.assertAlmostEqual(self.db.get_stock_balance(self.wh1, self.mat1), 100.0)

        # Latest receipt updates price used by financial report
        self.assertTrue(
            self.db.create_transaction(
                {
                    "type": "Поступление",
                    "user_id": self.admin_id,
                    "supplier_id": self.sup1,
                    "target_id": self.wh1,
                    "items": [(self.mat1, 20.0, 300.0)],
                }
            )
        )
        self.assertAlmostEqual(self.db.get_stock_balance(self.wh1, self.mat1), 120.0)

        self.assertTrue(
            self.db.create_transaction(
                {
                    "type": "Перемещение",
                    "user_id": self.admin_id,
                    "source_id": self.wh1,
                    "target_id": self.wh2,
                    "items": [(self.mat1, 40.0, 0.0)],
                }
            )
        )
        self.assertAlmostEqual(self.db.get_stock_balance(self.wh1, self.mat1), 80.0)
        self.assertAlmostEqual(self.db.get_stock_balance(self.wh2, self.mat1), 40.0)

        self.assertTrue(
            self.db.create_transaction(
                {
                    "type": "Списание",
                    "user_id": self.admin_id,
                    "source_id": self.wh2,
                    "reason": "В производство",
                    "items": [(self.mat1, 10.0, 0.0)],
                }
            )
        )
        self.assertAlmostEqual(self.db.get_stock_balance(self.wh2, self.mat1), 30.0)

        fin_wh1 = self.db.get_financial_report(self.wh1)
        self.assertEqual(len(fin_wh1), 1)
        self.assertAlmostEqual(fin_wh1[0][5], 300.0)
        self.assertAlmostEqual(fin_wh1[0][6], 24000.0)

        stock_all = self.db.get_report_data()
        self.assertEqual(len(stock_all), 2)

        # Search by reason and warehouse name
        self.assertEqual(len(self.db.get_documents("производство")), 1)
        self.assertGreaterEqual(len(self.db.get_documents(self.suppliers[0][1])), 2)

    def test_transaction_validation_and_duplicate_rows_stock_check(self):
        self.assertTrue(
            self.db.create_transaction(
                {
                    "type": "Поступление",
                    "user_id": self.admin_id,
                    "supplier_id": self.sup1,
                    "target_id": self.wh1,
                    "items": [(self.mat1, 10.0, 100.0)],
                }
            )
        )

        # Duplicate rows totaling 12 > available 10 must fail atomically
        self.assertFalse(
            self.db.create_transaction(
                {
                    "type": "Списание",
                    "user_id": self.admin_id,
                    "source_id": self.wh1,
                    "reason": "Брак",
                    "items": [(self.mat1, 7.0, 0.0), (self.mat1, 5.0, 0.0)],
                }
            )
        )
        self.assertAlmostEqual(self.db.get_stock_balance(self.wh1, self.mat1), 10.0)

        # Same source and target warehouse rejected
        self.assertFalse(
            self.db.create_transaction(
                {
                    "type": "Перемещение",
                    "user_id": self.admin_id,
                    "source_id": self.wh1,
                    "target_id": self.wh1,
                    "items": [(self.mat1, 1.0, 0.0)],
                }
            )
        )

        # Unknown doc type, negative price, zero qty, missing reason rejected
        self.assertFalse(
            self.db.create_transaction(
                {
                    "type": "Неизвестно",
                    "user_id": self.admin_id,
                    "items": [(self.mat1, 1.0, 0.0)],
                }
            )
        )
        self.assertFalse(
            self.db.create_transaction(
                {
                    "type": "Поступление",
                    "user_id": self.admin_id,
                    "supplier_id": self.sup1,
                    "target_id": self.wh1,
                    "items": [(self.mat1, 1.0, -5.0)],
                }
            )
        )
        self.assertFalse(
            self.db.create_transaction(
                {
                    "type": "Поступление",
                    "user_id": self.admin_id,
                    "supplier_id": self.sup1,
                    "target_id": self.wh1,
                    "items": [(self.mat1, 0.0, 10.0)],
                }
            )
        )
        self.assertFalse(
            self.db.create_transaction(
                {
                    "type": "Списание",
                    "user_id": self.admin_id,
                    "source_id": self.wh1,
                    "reason": "",
                    "items": [(self.mat1, 1.0, 0.0)],
                }
            )
        )

    def test_delete_document_cascades_and_protects_stock(self):
        self.assertTrue(
            self.db.create_transaction(
                {
                    "type": "Поступление",
                    "user_id": self.admin_id,
                    "supplier_id": self.sup1,
                    "target_id": self.wh1,
                    "items": [(self.mat1, 10.0, 50.0)],
                }
            )
        )
        receipt_id = self.db.get_documents()[0][0]

        self.assertTrue(
            self.db.create_transaction(
                {
                    "type": "Списание",
                    "user_id": self.admin_id,
                    "source_id": self.wh1,
                    "reason": "Брак",
                    "items": [(self.mat1, 6.0, 0.0)],
                }
            )
        )
        writeoff_id = self.db.get_documents()[0][0]

        # Deleting receipt while 6 units are already written off would cause negative stock
        self.assertFalse(self.db.delete_document(receipt_id))
        self.assertAlmostEqual(self.db.get_stock_balance(self.wh1, self.mat1), 4.0)

        # Delete write-off first, then receipt
        self.assertTrue(self.db.delete_document(writeoff_id))
        self.assertAlmostEqual(self.db.get_stock_balance(self.wh1, self.mat1), 10.0)
        self.assertTrue(self.db.delete_document(receipt_id))
        self.assertAlmostEqual(self.db.get_stock_balance(self.wh1, self.mat1), 0.0)

        # Verify ON DELETE CASCADE cleaned up doc_items
        conn = sqlite3.connect(self.db_path)
        try:
            count = conn.execute("SELECT COUNT(*) FROM doc_items").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(count, 0)

    def test_add_reference_item(self):
        self.assertFalse(self.db.add_reference_item("users", "hack"))
        self.assertFalse(self.db.add_reference_item("categories", "   "))
        self.assertTrue(self.db.add_reference_item("categories", "Крепеж"))
        self.assertFalse(self.db.add_reference_item("categories", "Крепеж"))

    def test_parse_number_and_excel_export(self):
        self.assertAlmostEqual(parse_number("12,5", "Кол-во", positive=True), 12.5)
        self.assertEqual(parse_number("  ", "Цена", allow_empty=True), 0.0)
        with self.assertRaises(ValueError):
            parse_number("0", "Кол-во", positive=True)
        with self.assertRaises(ValueError):
            parse_number("-1", "Цена")
        with self.assertRaises(ValueError):
            parse_number("nan", "Кол-во", positive=True)

        xlsx_path = os.path.join(self.tmpdir.name, "report.xlsx")
        cols = ["Склад", "Категория", "Материал", "Количество", "Ед. изм."]
        rows = [("Центральный Склад", "Сыпучие материалы", "Цемент М500", 50.0, "кг")]
        export_to_excel(xlsx_path, cols, rows)

        wb = load_workbook(xlsx_path)
        try:
            ws = wb.active
            self.assertEqual([c.value for c in ws[1]], cols)
            self.assertEqual([c.value for c in ws[2]], list(rows[0]))
        finally:
            wb.close()


if __name__ == "__main__":
    unittest.main()
