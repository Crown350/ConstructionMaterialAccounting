import hashlib
import hmac
import math
import os
import sqlite3
from contextlib import contextmanager

DEFAULT_DB_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "materials_pro_v2.db"
)
PBKDF2_ITERATIONS = 100_000
FLOAT_EPS = 1e-9


class Database:
    VALID_ROLES = ("Директор", "Кладовщик", "Менеджер")
    VALID_DOC_TYPES = ("Поступление", "Перемещение", "Списание")

    def __init__(self, db_file=None):
        self.db_file = DEFAULT_DB_FILE if db_file is None else db_file
        self.last_error = None
        self.init_db()

    def get_connection(self):
        conn = sqlite3.connect(self.db_file)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def _session(self):
        conn = self.get_connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self):
        with self._session() as conn:
            cursor = conn.cursor()

            # Users and Authentication
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Core Reference Data
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS suppliers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    contact_info TEXT,
                    rating INTEGER DEFAULT 5
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS warehouses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    type TEXT NOT NULL CHECK(type IN ('Склад', 'Объект'))
                )
            ''')

            # Inventory Items
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS materials (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    category_id INTEGER,
                    min_stock_level INTEGER DEFAULT 10,
                    FOREIGN KEY (category_id) REFERENCES categories(id)
                )
            ''')

            # Current Stock
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS stock (
                    warehouse_id INTEGER,
                    material_id INTEGER,
                    quantity REAL DEFAULT 0,
                    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (warehouse_id, material_id),
                    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id),
                    FOREIGN KEY (material_id) REFERENCES materials(id)
                )
            ''')

            # Documents (Header)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_type TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    user_id INTEGER,
                    source_warehouse_id INTEGER,
                    target_warehouse_id INTEGER,
                    supplier_id INTEGER,
                    reason TEXT,
                    comment TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(id),
                    FOREIGN KEY (source_warehouse_id) REFERENCES warehouses(id),
                    FOREIGN KEY (target_warehouse_id) REFERENCES warehouses(id),
                    FOREIGN KEY (supplier_id) REFERENCES suppliers(id)
                )
            ''')

            # Document Lines (Details)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS doc_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_id INTEGER,
                    material_id INTEGER,
                    quantity REAL NOT NULL CHECK(quantity > 0),
                    unit_price REAL DEFAULT 0,
                    FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE,
                    FOREIGN KEY (material_id) REFERENCES materials(id)
                )
            ''')

            self._seed_initial_data(cursor)

    def _seed_initial_data(self, cursor):
        # Demo Accounts (seeded only when users table is empty)
        if not cursor.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            self._create_user(cursor, 'admin', 'admin', 'Директор')
            self._create_user(cursor, 'storekeeper', 'worker', 'Кладовщик')

        # Categories
        categories = [
            'Сыпучие материалы', 'Стеновые блоки', 'Металлопрокат', 'Отделочные материалы',
            'Пиломатериалы', 'Инструмент', 'Электротовары', 'Сантехника', 'Кровля', 'Изоляция'
        ]
        cursor.executemany(
            "INSERT OR IGNORE INTO categories (name) VALUES (?)",
            [(c,) for c in categories],
        )

        # Warehouses
        if not cursor.execute("SELECT 1 FROM warehouses LIMIT 1").fetchone():
            cursor.execute(
                "INSERT INTO warehouses (name, type) VALUES ('Центральный Склад', 'Склад')"
            )
            for i in range(1, 6):
                cursor.execute(
                    "INSERT INTO warehouses (name, type) VALUES (?, ?)",
                    (f'Объект строительства №{i}', 'Объект'),
                )

        # Suppliers
        if not cursor.execute("SELECT 1 FROM suppliers LIMIT 1").fetchone():
            suppliers = [
                'ООО "СтройСнаб"', 'АО "МеталлГрупп"', 'ИП Петров (Лес)',
                'ООО "ЕвроЦемент"', 'ТД "Петрович"', 'ЗАО "Электрика-Опт"'
            ]
            cursor.executemany(
                "INSERT OR IGNORE INTO suppliers (name) VALUES (?)",
                [(s,) for s in suppliers],
            )

        # Materials
        if not cursor.execute("SELECT 1 FROM materials LIMIT 1").fetchone():
            self._seed_materials(cursor)

    def _seed_materials(self, cursor):
        cursor.execute("SELECT id, name FROM categories")
        cat_map = {row[1]: row[0] for row in cursor.fetchall()}

        materials = [
            ('Цемент М500', 'кг', 'Сыпучие материалы'),
            ('Песок речной', 'м3', 'Сыпучие материалы'),
            ('Кирпич полнотелый M150', 'шт', 'Стеновые блоки'),
            ('Газобетон D500', 'м3', 'Стеновые блоки'),
            ('Арматура A500C 12мм', 'т', 'Металлопрокат'),
            ('Профиль для ГКЛ', 'м', 'Металлопрокат'),
            ('Краска фасадная', 'л', 'Отделочные материалы'),
            ('Грунтовка глубокого проникновения', 'л', 'Отделочные материалы'),
            ('Доска обрезная 50х150х6000', 'м3', 'Пиломатериалы'),
            ('Брус 100х100', 'м3', 'Пиломатериалы'),
            ('Кабель ВВГнг 3х2.5', 'м', 'Электротовары'),
            ('Автомат 16A Schneider', 'шт', 'Электротовары'),
        ]

        for name, unit, cat_name in materials:
            cat_id = cat_map.get(cat_name)
            if cat_id is not None:
                cursor.execute(
                    "INSERT INTO materials (name, unit, category_id) VALUES (?, ?, ?)",
                    (name, unit, cat_id),
                )

    @staticmethod
    def _hash_password(password):
        salt = os.urandom(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
        )
        return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"

    @staticmethod
    def _verify_password(password, stored_hash):
        if not stored_hash:
            return False
        if stored_hash.startswith("pbkdf2_sha256$"):
            parts = stored_hash.split("$")
            if len(parts) != 4:
                return False
            try:
                iterations = int(parts[1])
                salt = bytes.fromhex(parts[2])
                expected = bytes.fromhex(parts[3])
            except ValueError:
                return False
            actual = hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), salt, iterations
            )
            return hmac.compare_digest(actual, expected)
        legacy_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
        return hmac.compare_digest(legacy_hash, stored_hash)

    def _create_user(self, cursor, username, password, role):
        password_hash = self._hash_password(password)
        cursor.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (username, password_hash, role),
        )

    def authenticate(self, username, password):
        username = (username or "").strip()
        if not username or not password:
            return None
        with self._session() as conn:
            row = conn.execute(
                "SELECT id, role, password_hash FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        if row and self._verify_password(password, row[2]):
            return (row[0], row[1])
        return None

    def get_users(self):
        with self._session() as conn:
            return conn.execute(
                "SELECT id, username, role FROM users ORDER BY username"
            ).fetchall()

    def add_user(self, username, password, role):
        self.last_error = None
        username = (username or "").strip()
        role = (role or "").strip()
        if not username:
            self.last_error = "Логин не может быть пустым."
            return False
        if not password:
            self.last_error = "Пароль не может быть пустым."
            return False
        if role not in self.VALID_ROLES:
            self.last_error = f"Недопустимая роль: {role}."
            return False
        try:
            with self._session() as conn:
                self._create_user(conn.cursor(), username, password, role)
            return True
        except sqlite3.IntegrityError:
            self.last_error = "Пользователь с таким логином уже существует."
            return False

    def get_dashboard_data(self):
        with self._session() as conn:
            warehouses = conn.execute(
                "SELECT id, name, type FROM warehouses ORDER BY id"
            ).fetchall()
            materials = conn.execute(
                "SELECT m.id, m.name, m.unit, c.name "
                "FROM materials m "
                "LEFT JOIN categories c ON m.category_id = c.id "
                "ORDER BY m.name"
            ).fetchall()
            suppliers = conn.execute(
                "SELECT id, name FROM suppliers ORDER BY name"
            ).fetchall()
            categories = conn.execute(
                "SELECT id, name FROM categories ORDER BY name"
            ).fetchall()
        return warehouses, materials, suppliers, categories

    def get_stock_balance(self, warehouse_id, material_id):
        with self._session() as conn:
            res = conn.execute(
                "SELECT quantity FROM stock WHERE warehouse_id = ? AND material_id = ?",
                (warehouse_id, material_id),
            ).fetchone()
            return res[0] if res else 0.0

    def _get_stock_balance_tx(self, cursor, warehouse_id, material_id):
        res = cursor.execute(
            "SELECT quantity FROM stock WHERE warehouse_id = ? AND material_id = ?",
            (warehouse_id, material_id),
        ).fetchone()
        return res[0] if res else 0.0

    def create_transaction(self, data):
        """Create a stock movement document and update warehouse balances atomically."""
        self.last_error = None
        try:
            doc_type = data.get("type")
            if doc_type not in self.VALID_DOC_TYPES:
                raise ValueError(f"Неизвестный тип документа: {doc_type}")

            user_id = data.get("user_id")
            if user_id is None:
                raise ValueError("Не указан пользователь.")

            raw_items = data.get("items") or []
            if not raw_items:
                raise ValueError("Добавьте хотя бы одну позицию.")

            source_id = data.get("source_id")
            target_id = data.get("target_id")
            supplier_id = data.get("supplier_id")
            reason = (data.get("reason") or "").strip() or None
            comment = (data.get("comment") or "").strip() or None

            if doc_type == "Поступление":
                if supplier_id is None or target_id is None:
                    raise ValueError("Укажите поставщика и склад-получатель.")
                source_id = None
                reason = None
            elif doc_type == "Перемещение":
                if source_id is None or target_id is None:
                    raise ValueError("Укажите склад-источник и склад-получатель.")
                if source_id == target_id:
                    raise ValueError("Склад-источник и склад-получатель не могут совпадать.")
                supplier_id = None
                reason = None
            elif doc_type == "Списание":
                if source_id is None:
                    raise ValueError("Укажите склад-источник.")
                if not reason:
                    raise ValueError("Укажите причину списания.")
                target_id = None
                supplier_id = None

            validated_items = []
            outgoing_totals = {}
            for item in raw_items:
                mat_id, qty = item[0], float(item[1])
                price = float(item[2]) if len(item) > 2 else 0.0
                if not math.isfinite(qty) or qty <= 0:
                    raise ValueError("Количество должно быть положительным числом.")
                if not math.isfinite(price) or price < 0:
                    raise ValueError("Цена не может быть отрицательной.")
                validated_items.append((mat_id, qty, price))
                if doc_type in ("Списание", "Перемещение"):
                    outgoing_totals[mat_id] = outgoing_totals.get(mat_id, 0.0) + qty

            with self._session() as conn:
                cursor = conn.cursor()

                if doc_type in ("Списание", "Перемещение"):
                    for mat_id, total_qty in outgoing_totals.items():
                        available = self._get_stock_balance_tx(cursor, source_id, mat_id)
                        if total_qty > available + FLOAT_EPS:
                            mat_row = cursor.execute(
                                "SELECT name FROM materials WHERE id = ?", (mat_id,)
                            ).fetchone()
                            mat_name = mat_row[0] if mat_row else f"ID {mat_id}"
                            raise ValueError(
                                f"Недостаточно товара '{mat_name}'. Доступно: {available:g}"
                            )

                cursor.execute(
                    '''
                    INSERT INTO documents (
                        doc_type, user_id, source_warehouse_id, target_warehouse_id,
                        supplier_id, reason, comment
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ''',
                    (doc_type, user_id, source_id, target_id, supplier_id, reason, comment),
                )
                doc_id = cursor.lastrowid

                for mat_id, qty, price in validated_items:
                    cursor.execute(
                        "INSERT INTO doc_items (doc_id, material_id, quantity, unit_price) "
                        "VALUES (?, ?, ?, ?)",
                        (doc_id, mat_id, qty, price),
                    )
                    if doc_type == "Поступление":
                        self._update_stock(cursor, target_id, mat_id, qty)
                    elif doc_type == "Списание":
                        self._update_stock(cursor, source_id, mat_id, -qty)
                    elif doc_type == "Перемещение":
                        self._update_stock(cursor, source_id, mat_id, -qty)
                        self._update_stock(cursor, target_id, mat_id, qty)

            return True
        except (ValueError, KeyError, TypeError, sqlite3.Error) as exc:
            self.last_error = str(exc)
            return False

    def _update_stock(self, cursor, warehouse_id, material_id, delta):
        current = self._get_stock_balance_tx(cursor, warehouse_id, material_id)
        new_qty = current + delta
        if abs(new_qty) < FLOAT_EPS:
            new_qty = 0.0
        cursor.execute(
            """
            INSERT INTO stock (warehouse_id, material_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(warehouse_id, material_id)
            DO UPDATE SET quantity = ?, last_updated = CURRENT_TIMESTAMP
            """,
            (warehouse_id, material_id, new_qty, new_qty),
        )

    def get_documents(self, filter_text=""):
        query = '''
            SELECT d.id, d.doc_type, d.created_at, u.username,
                   ws.name, wt.name, sup.name, d.reason
            FROM documents d
            LEFT JOIN users u ON d.user_id = u.id
            LEFT JOIN warehouses ws ON d.source_warehouse_id = ws.id
            LEFT JOIN warehouses wt ON d.target_warehouse_id = wt.id
            LEFT JOIN suppliers sup ON d.supplier_id = sup.id
        '''
        params = []
        filter_text = (filter_text or "").strip()
        if filter_text:
            query += (
                " WHERE d.doc_type LIKE ? OR u.username LIKE ? "
                "OR ws.name LIKE ? OR wt.name LIKE ? "
                "OR sup.name LIKE ? OR d.reason LIKE ?"
            )
            search_term = f"%{filter_text}%"
            params = [search_term] * 6

        query += " ORDER BY d.created_at DESC, d.id DESC"

        with self._session() as conn:
            return conn.execute(query, params).fetchall()

    def get_report_data(self, warehouse_id=None):
        query = '''
            SELECT w.name, c.name, m.name, s.quantity, m.unit
            FROM stock s
            JOIN warehouses w ON s.warehouse_id = w.id
            JOIN materials m ON s.material_id = m.id
            LEFT JOIN categories c ON m.category_id = c.id
            WHERE ABS(s.quantity) > ?
        '''
        params = [FLOAT_EPS]
        if warehouse_id is not None:
            query += " AND w.id = ?"
            params.append(warehouse_id)

        query += " ORDER BY w.name, c.name, m.name"

        with self._session() as conn:
            return conn.execute(query, params).fetchall()

    def get_financial_report(self, warehouse_id=None):
        # Evaluates current stock using the latest recorded purchase price
        query = '''
            SELECT w.name, c.name, m.name, s.quantity, m.unit,
                   (SELECT di.unit_price FROM doc_items di
                    JOIN documents d ON di.doc_id = d.id
                    WHERE di.material_id = m.id AND d.doc_type = 'Поступление'
                    ORDER BY d.created_at DESC, d.id DESC LIMIT 1) as last_price
            FROM stock s
            JOIN warehouses w ON s.warehouse_id = w.id
            JOIN materials m ON s.material_id = m.id
            LEFT JOIN categories c ON m.category_id = c.id
            WHERE s.quantity > ?
        '''
        params = [FLOAT_EPS]
        if warehouse_id is not None:
            query += " AND w.id = ?"
            params.append(warehouse_id)

        query += " ORDER BY w.name, c.name, m.name"

        with self._session() as conn:
            rows = conn.execute(query, params).fetchall()

        result = []
        for row in rows:
            price = row[5] if row[5] is not None else 0.0
            total_cost = round(row[3] * price, 2)
            result.append(row[:5] + (price, total_cost))
        return result

    def delete_document(self, doc_id):
        """Delete a document and revert its stock movements if balances remain non-negative."""
        self.last_error = None
        try:
            with self._session() as conn:
                cursor = conn.cursor()
                doc = cursor.execute(
                    "SELECT doc_type, source_warehouse_id, target_warehouse_id "
                    "FROM documents WHERE id = ?",
                    (doc_id,),
                ).fetchone()
                if not doc:
                    self.last_error = "Документ не найден."
                    return False

                doc_type, source_id, target_id = doc
                items = cursor.execute(
                    "SELECT material_id, quantity FROM doc_items WHERE doc_id = ?",
                    (doc_id,),
                ).fetchall()

                # Compute cumulative stock reversals per (warehouse, material)
                deltas = {}
                for mat_id, qty in items:
                    if doc_type == "Поступление":
                        key = (target_id, mat_id)
                        deltas[key] = deltas.get(key, 0.0) - qty
                    elif doc_type == "Списание":
                        key = (source_id, mat_id)
                        deltas[key] = deltas.get(key, 0.0) + qty
                    elif doc_type == "Перемещение":
                        src_key = (source_id, mat_id)
                        tgt_key = (target_id, mat_id)
                        deltas[src_key] = deltas.get(src_key, 0.0) + qty
                        deltas[tgt_key] = deltas.get(tgt_key, 0.0) - qty

                for (wh_id, mat_id), delta in deltas.items():
                    current = self._get_stock_balance_tx(cursor, wh_id, mat_id)
                    if current + delta < -FLOAT_EPS:
                        self.last_error = (
                            "Невозможно удалить документ: остаток на складе стал бы отрицательным."
                        )
                        return False

                for (wh_id, mat_id), delta in deltas.items():
                    self._update_stock(cursor, wh_id, mat_id, delta)

                cursor.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            return True
        except sqlite3.Error as exc:
            self.last_error = str(exc)
            return False

    def add_reference_item(self, table, name):
        """Insert an item into a simple reference table (categories or suppliers)."""
        self.last_error = None
        if table not in ("categories", "suppliers"):
            self.last_error = "Недопустимый справочник."
            return False
        name = (name or "").strip()
        if not name:
            self.last_error = "Название не может быть пустым."
            return False
        try:
            with self._session() as conn:
                conn.execute(f"INSERT INTO {table} (name) VALUES (?)", (name,))
            return True
        except sqlite3.IntegrityError:
            self.last_error = "Запись с таким названием уже существует."
            return False
