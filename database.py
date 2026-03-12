import sqlite3
import hashlib
import random
from datetime import datetime, timedelta

class Database:
    def __init__(self, db_file="materials_pro_v2.db"):
        self.db_file = db_file
        self.init_db()

    def get_connection(self):
        return sqlite3.connect(self.db_file)

    def init_db(self):
        with self.get_connection() as conn:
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
            
            conn.commit()
            self._seed_initial_data(cursor)

    def _seed_initial_data(self, cursor):
        # Admin Account
        if not cursor.execute("SELECT 1 FROM users WHERE username = 'admin'").fetchone():
            self._create_user(cursor, 'admin', 'admin', 'Директор')
            self._create_user(cursor, 'storekeeper', 'worker', 'Кладовщик')

        # Categories
        categories = [
            'Сыпучие материалы', 'Стеновые блоки', 'Металлопрокат', 'Отделочные материалы', 
            'Пиломатериалы', 'Инструмент', 'Электротовары', 'Сантехника', 'Кровля', 'Изоляция'
        ]
        cursor.executemany("INSERT OR IGNORE INTO categories (name) VALUES (?)", [(c,) for c in categories])

        # Warehouses
        if not cursor.execute("SELECT 1 FROM warehouses").fetchone():
            cursor.execute("INSERT INTO warehouses (name, type) VALUES ('Центральный Склад', 'Склад')")
            for i in range(1, 6):
                cursor.execute("INSERT INTO warehouses (name, type) VALUES (?, ?)", (f'Объект строительства №{i}', 'Объект'))

        # Suppliers
        if not cursor.execute("SELECT 1 FROM suppliers").fetchone():
            suppliers = [
                'ООО "СтройСнаб"', 'АО "МеталлГрупп"', 'ИП Петров (Лес)', 
                'ООО "ЕвроЦемент"', 'ТД "Петрович"', 'ЗАО "Электрика-Опт"'
            ]
            cursor.executemany("INSERT INTO suppliers (name) VALUES (?)", [(s,) for s in suppliers])

        # Materials
        if not cursor.execute("SELECT 1 FROM materials").fetchone():
            self._seed_materials(cursor)

    def _seed_materials(self, cursor):
        cursor.execute("SELECT id, name FROM categories")
        cat_map = {row[1]: row[0] for row in cursor.fetchall()}
        
        materials = [
            ('Цемент М500', 'кг', 'Сыпучие материалы'), ('Песок речной', 'м3', 'Сыпучие материалы'),
            ('Кирпич полнотелый M150', 'шт', 'Стеновые блоки'), ('Газобетон D500', 'м3', 'Стеновые блоки'),
            ('Арматура A500C 12мм', 'т', 'Металлопрокат'), ('Профиль для ГКЛ', 'м', 'Металлопрокат'),
            ('Краска фасадная', 'л', 'Отделочные материалы'), ('Грунтовка глубокого проникновения', 'л', 'Отделочные материалы'),
            ('Доска обрезная 50х150х6000', 'м3', 'Пиломатериалы'), ('Брус 100х100', 'м3', 'Пиломатериалы'),
            ('Кабель ВВГнг 3х2.5', 'м', 'Электротовары'), ('Автомат 16A Schneider', 'шт', 'Электротовары')
        ]
        
        for name, unit, cat_name in materials:
            cat_id = cat_map.get(cat_name)
            if cat_id:
                cursor.execute("INSERT INTO materials (name, unit, category_id) VALUES (?, ?, ?)", (name, unit, cat_id))

    def _create_user(self, cursor, username, password, role):
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        cursor.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)", (username, password_hash, role))

    def authenticate(self, username, password):
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        with self.get_connection() as conn:
            return conn.execute(
                "SELECT id, role FROM users WHERE username = ? AND password_hash = ?", 
                (username, password_hash)
            ).fetchone()

    def get_users(self):
        with self.get_connection() as conn:
            return conn.execute("SELECT id, username, role FROM users ORDER BY username").fetchall()

    def add_user(self, username, password, role):
        try:
            with self.get_connection() as conn:
                self._create_user(conn.cursor(), username, password, role)
                conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def get_dashboard_data(self):
        # Simplified data fetching for UI components
        with self.get_connection() as conn:
            warehouses = conn.execute("SELECT id, name, type FROM warehouses").fetchall()
            materials = conn.execute("SELECT m.id, m.name, m.unit, c.name FROM materials m LEFT JOIN categories c ON m.category_id = c.id ORDER BY m.name").fetchall()
            suppliers = conn.execute("SELECT id, name FROM suppliers ORDER BY name").fetchall()
            categories = conn.execute("SELECT id, name FROM categories ORDER BY name").fetchall()
        return warehouses, materials, suppliers, categories

    def get_stock_balance(self, warehouse_id, material_id):
        with self.get_connection() as conn:
            res = conn.execute(
                "SELECT quantity FROM stock WHERE warehouse_id = ? AND material_id = ?", 
                (warehouse_id, material_id)
            ).fetchone()
            return res[0] if res else 0.0

    def create_transaction(self, data):
        # data expected keys: type, user_id, items (list of tuples), optional: source_id, target_id, supplier_id, reason
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO documents (doc_type, user_id, source_warehouse_id, target_warehouse_id, supplier_id, reason) 
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (data['type'], data['user_id'], data.get('source_id'), data.get('target_id'), data.get('supplier_id'), data.get('reason')))
                
                doc_id = cursor.lastrowid
                
                for item in data['items']:
                    # item structure: (material_id, quantity, price[optional])
                    mat_id, qty = item[0], item[1]
                    price = item[2] if len(item) > 2 else 0
                    
                    cursor.execute("INSERT INTO doc_items (doc_id, material_id, quantity, unit_price) VALUES (?, ?, ?, ?)", (doc_id, mat_id, qty, price))
                    
                    # Update stock levels
                    if data['type'] == 'Поступление':
                        self._update_stock(cursor, data['target_id'], mat_id, qty)
                    elif data['type'] == 'Списание':
                        self._update_stock(cursor, data['source_id'], mat_id, -qty)
                    elif data['type'] == 'Перемещение':
                        self._update_stock(cursor, data['source_id'], mat_id, -qty)
                        self._update_stock(cursor, data['target_id'], mat_id, qty)
                
                conn.commit()
                return True
        except Exception as e:
            print(f"Transaction failed: {e}")
            return False

    def _update_stock(self, cursor, warehouse_id, material_id, delta):
        # Using INSERT OR REPLACE logic but carefully preserving existing record logic if needed
        # Ideally, we should check existence first to avoid overwriting unrelated fields if table grows
        cursor.execute("""
            INSERT INTO stock (warehouse_id, material_id, quantity) 
            VALUES (?, ?, ?) 
            ON CONFLICT(warehouse_id, material_id) 
            DO UPDATE SET quantity = quantity + ?, last_updated = CURRENT_TIMESTAMP
        """, (warehouse_id, material_id, delta, delta))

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
        if filter_text:
            query += " WHERE d.doc_type LIKE ? OR u.username LIKE ?"
            search_term = f"%{filter_text}%"
            params = [search_term, search_term]
            
        query += " ORDER BY d.created_at DESC"
        
        with self.get_connection() as conn:
            return conn.execute(query, params).fetchall()

    def get_report_data(self, warehouse_id=None):
        query = '''
            SELECT w.name, c.name, m.name, s.quantity, m.unit
            FROM stock s
            JOIN warehouses w ON s.warehouse_id = w.id
            JOIN materials m ON s.material_id = m.id
            LEFT JOIN categories c ON m.category_id = c.id
            WHERE s.quantity != 0
        '''
        params = []
        if warehouse_id:
            query += " AND w.id = ?"
            params.append(warehouse_id)
        
        query += " ORDER BY w.name, c.name, m.name"
        
        with self.get_connection() as conn:
            return conn.execute(query, params).fetchall()

    def get_financial_report(self, warehouse_id=None):
        # Calculates weighted average cost or uses last purchase price (simplified here to last price)
        query = '''
            SELECT w.name, c.name, m.name, s.quantity, m.unit,
                   (SELECT unit_price FROM doc_items di 
                    JOIN documents d ON di.doc_id = d.id 
                    WHERE di.material_id = m.id AND d.doc_type = 'Поступление' 
                    ORDER BY d.created_at DESC LIMIT 1) as last_price
            FROM stock s
            JOIN warehouses w ON s.warehouse_id = w.id
            JOIN materials m ON s.material_id = m.id
            LEFT JOIN categories c ON m.category_id = c.id
            WHERE s.quantity > 0
        '''
        params = []
        if warehouse_id:
            query += " AND w.id = ?"
            params.append(warehouse_id)
            
        with self.get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            
        result = []
        for row in rows:
            price = row[5] if row[5] else 0
            total_cost = row[3] * price
            result.append(row + (total_cost,))
        return result

    def delete_document(self, doc_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            try:
                doc = cursor.execute("SELECT doc_type, source_warehouse_id, target_warehouse_id FROM documents WHERE id = ?", (doc_id,)).fetchone()
                if not doc:
                    return False
                    
                doc_type, source_id, target_id = doc
                items = cursor.execute("SELECT material_id, quantity FROM doc_items WHERE doc_id = ?", (doc_id,)).fetchall()
                
                # Revert stock changes
                for mat_id, qty in items:
                    if doc_type == 'Поступление':
                        self._update_stock(cursor, target_id, mat_id, -qty)
                    elif doc_type == 'Списание':
                        self._update_stock(cursor, source_id, mat_id, qty)
                    elif doc_type == 'Перемещение':
                        self._update_stock(cursor, source_id, mat_id, qty)
                        self._update_stock(cursor, target_id, mat_id, -qty)
                        
                cursor.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
                conn.commit()
                return True
            except Exception as e:
                print(f"Delete failed: {e}")
                return False

    def add_reference_item(self, table, name):
        # Generic method for simple reference tables (categories, suppliers)
        if table not in ['categories', 'suppliers']: return False
        try:
            with self.get_connection() as conn:
                conn.execute(f"INSERT INTO {table} (name) VALUES (?)", (name,))
                conn.commit()
            return True
        except:
            return False
