import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import pandas as pd
from datetime import datetime
from database import Database

class MaterialAccountingApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("АСУ 'СтройУчёт' v2.1")
        self.geometry("1400x900")
        
        self.db = Database()
        self.current_user = None
        self.current_view_data = []
        
        self._configure_styles()
        self.show_login_screen()

    def _configure_styles(self):
        self.style = ttk.Style()
        self.style.theme_use('clam')
        
        colors = {
            'bg_main': '#f0f0f0',
            'bg_header': '#e1e1e1',
            'accent': '#0078d7',
            'text': '#333333'
        }
        
        self.configure(bg=colors['bg_main'])
        
        self.style.configure('TFrame', background=colors['bg_main'])
        self.style.configure('TLabel', background=colors['bg_main'], foreground=colors['text'], font=('Segoe UI', 10))
        self.style.configure('Header.TLabel', font=('Segoe UI', 16, 'bold'), foreground=colors['accent'])
        self.style.configure('SubHeader.TLabel', font=('Segoe UI', 12, 'bold'))
        
        self.style.configure('TButton', font=('Segoe UI', 10), padding=6)
        self.style.map('TButton', background=[('active', '#e5e5e5')])
        
        self.style.configure('Treeview', font=('Segoe UI', 10), rowheight=28, background="white")
        self.style.configure('Treeview.Heading', font=('Segoe UI', 10, 'bold'), background=colors['bg_header'])
        self.style.map('Treeview', background=[('selected', colors['accent'])], foreground=[('selected', 'white')])

    def show_login_screen(self):
        self._clear_window()
        
        login_frame = ttk.Frame(self)
        login_frame.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        
        # Logo/Header
        ttk.Label(login_frame, text="СТРОЙУЧЁТ", style='Header.TLabel').grid(row=0, column=0, columnspan=2, pady=(0, 20))
        
        # Form
        ttk.Label(login_frame, text="Логин").grid(row=1, column=0, sticky=tk.W, pady=2)
        username_entry = ttk.Entry(login_frame, font=('Segoe UI', 11), width=25)
        username_entry.grid(row=2, column=0, columnspan=2, pady=(0, 10))
        username_entry.focus()
        
        ttk.Label(login_frame, text="Пароль").grid(row=3, column=0, sticky=tk.W, pady=2)
        password_entry = ttk.Entry(login_frame, show="•", font=('Segoe UI', 11), width=25)
        password_entry.grid(row=4, column=0, columnspan=2, pady=(0, 20))
        
        def attempt_login(event=None):
            user = self.db.authenticate(username_entry.get(), password_entry.get())
            if user:
                self.current_user = {'id': user[0], 'role': user[1]}
                self.init_dashboard()
            else:
                messagebox.showerror("Ошибка доступа", "Неверные учетные данные")
                password_entry.delete(0, tk.END)

        login_btn = ttk.Button(login_frame, text="ВОЙТИ", command=attempt_login, width=20)
        login_btn.grid(row=5, column=0, columnspan=2)
        
        password_entry.bind('<Return>', attempt_login)
        username_entry.bind('<Return>', lambda e: password_entry.focus())

    def init_dashboard(self):
        self._clear_window()
        self._create_menu()
        
        # Main Layout
        main_container = ttk.Frame(self, padding=20)
        main_container.pack(fill=tk.BOTH, expand=True)
        
        # Top Bar
        top_bar = ttk.Frame(main_container)
        top_bar.pack(fill=tk.X, pady=(0, 15))
        
        ttk.Label(top_bar, text="Журнал операций", style='Header.TLabel').pack(side=tk.LEFT)
        
        user_info = f"{self.current_user['role']} | ID: {self.current_user['id']}"
        ttk.Label(top_bar, text=user_info, foreground='gray').pack(side=tk.RIGHT)

        # Toolbar
        toolbar = ttk.Frame(main_container)
        toolbar.pack(fill=tk.X, pady=(0, 15))
        
        if self.current_user['role'] in ('Директор', 'Кладовщик'):
            self._create_action_buttons(toolbar)
        
        # Search & Filters
        filter_frame = ttk.LabelFrame(main_container, text="Фильтр", padding=10)
        filter_frame.pack(fill=tk.X, pady=(0, 15))
        
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(filter_frame, textvariable=self.search_var, width=40)
        search_entry.pack(side=tk.LEFT, padx=(0, 10))
        search_entry.bind('<Return>', lambda e: self.refresh_table())
        
        ttk.Button(filter_frame, text="Найти", command=self.refresh_table).pack(side=tk.LEFT)
        
        # Reports Button (Right aligned in filter frame for compactness)
        ttk.Button(filter_frame, text="📊 Отчёт по остаткам", 
                   command=lambda: self.show_report_dialog('stock')).pack(side=tk.RIGHT)

        # Data Table
        columns = [
            ('ID', 60), ('Тип', 120), ('Дата', 140), ('Сотрудник', 150),
            ('Источник / Поставщик', 200), ('Получатель', 200), ('Основание', 150)
        ]
        
        self.tree = ttk.Treeview(main_container, columns=[c[0] for c in columns], show='headings')
        
        for col, width in columns:
            self.tree.heading(col, text=col, command=lambda c=col: self._sort_tree(c, False))
            self.tree.column(col, width=width)
            
        scrollbar = ttk.Scrollbar(main_container, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)
        
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        if self.current_user['role'] == 'Директор':
            self._bind_context_menu()
            
        self.refresh_table()

    def _create_action_buttons(self, parent):
        actions = [
            ('➕ Поступление', lambda: self.open_transaction_modal('Поступление')),
            ('🔄 Перемещение', lambda: self.open_transaction_modal('Перемещение')),
            ('➖ Списание', lambda: self.open_transaction_modal('Списание'))
        ]
        
        for text, cmd in actions:
            btn = ttk.Button(parent, text=text, command=cmd)
            btn.pack(side=tk.LEFT, padx=(0, 5))

    def _create_menu(self):
        menubar = tk.Menu(self)
        self.config(menu=menubar)
        
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Файл", menu=file_menu)
        file_menu.add_command(label="Сменить пользователя", command=self.logout)
        file_menu.add_separator()
        file_menu.add_command(label="Выход", command=self.quit)
        
        if self.current_user['role'] == 'Директор':
            admin_menu = tk.Menu(menubar, tearoff=0)
            menubar.add_cascade(label="Администрирование", menu=admin_menu)
            admin_menu.add_command(label="Пользователи", command=self.manage_users)
            admin_menu.add_separator()
            admin_menu.add_command(label="Финансовый отчет", command=lambda: self.show_report_dialog('financial'))

    def refresh_table(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
            
        docs = self.db.get_documents(self.search_var.get())
        for doc in docs:
            # doc structure: id, type, date, user, source, target, supplier, reason
            d_id, d_type, date, user, source, target, supplier, reason = doc
            
            # Format display values
            source_display = supplier if supplier else (source if source else "—")
            target_display = target if target else "—"
            reason_display = reason if reason else "—"
            
            # Parse date for cleaner display
            try:
                dt = datetime.strptime(date, '%Y-%m-%d %H:%M:%S')
                date_str = dt.strftime('%d.%m.%Y %H:%M')
            except:
                date_str = date
                
            self.tree.insert('', tk.END, values=(d_id, d_type, date_str, user, source_display, target_display, reason_display))

    def open_transaction_modal(self, doc_type):
        modal = tk.Toplevel(self)
        modal.title(f"Новый документ: {doc_type}")
        modal.geometry("900x600")
        modal.transient(self)
        modal.grab_set()
        
        # Load reference data once
        warehouses, materials, suppliers, categories = self.db.get_dashboard_data()
        wh_map = {name: pid for pid, name, _ in warehouses}
        mat_map = {name: pid for pid, name, _, _ in materials}
        sup_map = {name: pid for pid, name in suppliers}
        
        # Form Container
        form_frame = ttk.Frame(modal, padding=20)
        form_frame.pack(fill=tk.BOTH, expand=True)
        
        # Header Controls
        header_frame = ttk.LabelFrame(form_frame, text="Основные данные", padding=10)
        header_frame.pack(fill=tk.X, pady=(0, 20))
        
        controls = {}
        
        if doc_type == 'Поступление':
            self._add_combobox(header_frame, "Поставщик:", [s[1] for s in suppliers], controls, 'supplier', 0, 0)
            self._add_combobox(header_frame, "На склад:", [w[1] for w in warehouses], controls, 'target', 0, 1)
        elif doc_type == 'Перемещение':
            self._add_combobox(header_frame, "Со склада:", [w[1] for w in warehouses], controls, 'source', 0, 0)
            self._add_combobox(header_frame, "На склад:", [w[1] for w in warehouses], controls, 'target', 0, 1)
        elif doc_type == 'Списание':
            self._add_combobox(header_frame, "Со склада:", [w[1] for w in warehouses], controls, 'source', 0, 0)
            self._add_combobox(header_frame, "Причина:", ['В производство', 'Брак', 'Инвентаризация'], controls, 'reason', 0, 1)

        # Lines Items
        items_frame = ttk.LabelFrame(form_frame, text="Позиции", padding=10)
        items_frame.pack(fill=tk.BOTH, expand=True)
        
        # Canvas for scrolling items if many
        canvas = tk.Canvas(items_frame)
        scrollbar = ttk.Scrollbar(items_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)
        
        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        item_rows = []
        
        def add_row():
            row_idx = len(item_rows)
            row_frame = ttk.Frame(scrollable_frame)
            row_frame.pack(fill=tk.X, pady=2)
            
            # Material Selector
            mat_cb = ttk.Combobox(row_frame, values=[m[1] for m in materials], width=30)
            mat_cb.pack(side=tk.LEFT, padx=5)
            
            # Qty
            ttk.Label(row_frame, text="Кол-во:").pack(side=tk.LEFT, padx=5)
            qty_ent = ttk.Entry(row_frame, width=10)
            qty_ent.pack(side=tk.LEFT)
            
            # Price (only for receiving)
            price_ent = None
            if doc_type == 'Поступление':
                ttk.Label(row_frame, text="Цена:").pack(side=tk.LEFT, padx=5)
                price_ent = ttk.Entry(row_frame, width=10)
                price_ent.pack(side=tk.LEFT)
            
            # Stock Info
            stock_lbl = ttk.Label(row_frame, text="", width=15, foreground='gray')
            stock_lbl.pack(side=tk.LEFT, padx=10)
            
            # Delete Button
            del_btn = ttk.Button(row_frame, text="X", width=3, command=lambda: self._remove_row(row_frame, item_rows))
            del_btn.pack(side=tk.RIGHT, padx=5)
            
            row_data = {'frame': row_frame, 'mat': mat_cb, 'qty': qty_ent, 'price': price_ent}
            item_rows.append(row_data)
            
            # Update stock on selection
            def on_select(event):
                if doc_type == 'Поступление': return
                src_wh = controls.get('source')
                if not src_wh or not src_wh.get(): return
                
                wh_id = wh_map.get(src_wh.get())
                mat_id = mat_map.get(mat_cb.get())
                
                if wh_id and mat_id:
                    stock = self.db.get_stock_balance(wh_id, mat_id)
                    stock_lbl.config(text=f"Остаток: {stock}")
                    
            mat_cb.bind("<<ComboboxSelected>>", on_select)

        # Bottom Controls
        btn_frame = ttk.Frame(form_frame)
        btn_frame.pack(fill=tk.X, pady=10)
        
        ttk.Button(btn_frame, text="+ Добавить позицию", command=add_row).pack(side=tk.LEFT)
        
        def submit():
            # Validation & Construction
            payload = {
                'type': doc_type,
                'user_id': self.current_user['id'],
                'items': []
            }
            
            try:
                # Header validation
                if 'supplier' in controls: payload['supplier_id'] = sup_map[controls['supplier'].get()]
                if 'source' in controls: payload['source_id'] = wh_map[controls['source'].get()]
                if 'target' in controls: payload['target_id'] = wh_map[controls['target'].get()]
                if 'reason' in controls: payload['reason'] = controls['reason'].get()
                
                # Items validation
                for row in item_rows:
                    if not row['frame'].winfo_exists(): continue # Skip deleted
                    
                    mat_name = row['mat'].get()
                    if not mat_name: continue
                    
                    qty = float(row['qty'].get())
                    price = float(row['price'].get()) if row['price'] else 0
                    
                    mat_id = mat_map[mat_name]
                    
                    # Check stock for outgoing
                    if doc_type != 'Поступление':
                        current_stock = self.db.get_stock_balance(payload['source_id'], mat_id)
                        if qty > current_stock:
                            raise ValueError(f"Недостаточно товара '{mat_name}'. Доступно: {current_stock}")
                            
                    payload['items'].append((mat_id, qty, price))
                
                if not payload['items']:
                    raise ValueError("Добавьте хотя бы одну позицию")
                    
                if self.db.create_transaction(payload):
                    messagebox.showinfo("Успех", "Документ проведен")
                    modal.destroy()
                    self.refresh_table()
                else:
                    messagebox.showerror("Ошибка", "Ошибка записи в БД")
                    
            except KeyError:
                messagebox.showerror("Ошибка", "Заполните все обязательные поля (Склад/Поставщик)")
            except ValueError as e:
                messagebox.showerror("Ошибка", str(e))
            except Exception as e:
                messagebox.showerror("Критическая ошибка", str(e))

        ttk.Button(btn_frame, text="ПРОВЕСТИ ДОКУМЕНТ", command=submit, style='Accent.TButton').pack(side=tk.RIGHT)
        
        add_row() # Add first row by default

    def _add_combobox(self, parent, label, values, registry, key, row, col):
        ttk.Label(parent, text=label).grid(row=row, column=col*2, sticky=tk.W, padx=5, pady=5)
        cb = ttk.Combobox(parent, values=values, state="readonly", width=25)
        cb.grid(row=row, column=col*2+1, sticky=tk.W, padx=5, pady=5)
        registry[key] = cb

    def _remove_row(self, frame, list_ref):
        frame.destroy()
        # Note: We don't remove from list_ref immediately to avoid index issues, we check winfo_exists in submit

    def show_report_dialog(self, report_type):
        dialog = tk.Toplevel(self)
        dialog.title("Параметры отчета")
        dialog.geometry("400x200")
        
        ttk.Label(dialog, text="Выберите склад:").pack(pady=10)
        
        warehouses = [w[1] for w in self.db.get_dashboard_data()[0]]
        wh_names = ["Все склады"] + warehouses
        wh_map = {w[1]: w[0] for w in self.db.get_dashboard_data()[0]}
        
        cb = ttk.Combobox(dialog, values=wh_names, state="readonly")
        cb.pack(pady=5)
        cb.set("Все склады")
        
        def generate():
            wh_id = wh_map.get(cb.get())
            if report_type == 'stock':
                data = self.db.get_report_data(wh_id)
                cols = ['Склад', 'Категория', 'Материал', 'Количество', 'Ед. изм.']
            else:
                data = self.db.get_financial_report(wh_id)
                cols = ['Склад', 'Категория', 'Материал', 'Количество', 'Ед. изм.', 'Закуп. цена', 'Сумма']
            
            if not data:
                messagebox.showinfo("Инфо", "Нет данных для отчета")
                return
                
            file_path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")])
            if file_path:
                df = pd.DataFrame(data, columns=cols)
                df.to_excel(file_path, index=False)
                messagebox.showinfo("Успех", f"Отчет сохранен: {file_path}")
            dialog.destroy()
            
        ttk.Button(dialog, text="Экспорт в Excel", command=generate).pack(pady=20)

    def manage_users(self):
        # Simplified user management window
        win = tk.Toplevel(self)
        win.title("Пользователи")
        win.geometry("600x400")
        
        tree = ttk.Treeview(win, columns=('ID', 'Login', 'Role'), show='headings')
        for c in ('ID', 'Login', 'Role'): tree.heading(c, text=c)
        tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        def refresh():
            for i in tree.get_children(): tree.delete(i)
            for u in self.db.get_users(): tree.insert('', tk.END, values=u)
            
        refresh()
        
        # Add User Form
        f = ttk.Frame(win)
        f.pack(fill=tk.X, padx=10, pady=10)
        
        u_ent = ttk.Entry(f, width=15); u_ent.pack(side=tk.LEFT, padx=2)
        p_ent = ttk.Entry(f, width=15); p_ent.pack(side=tk.LEFT, padx=2)
        r_cb = ttk.Combobox(f, values=['Директор', 'Кладовщик', 'Менеджер'], width=10)
        r_cb.set('Кладовщик')
        r_cb.pack(side=tk.LEFT, padx=2)
        
        def add():
            if self.db.add_user(u_ent.get(), p_ent.get(), r_cb.get()):
                refresh()
                u_ent.delete(0, tk.END)
                p_ent.delete(0, tk.END)
            else:
                messagebox.showerror("Ошибка", "Пользователь существует")
                
        ttk.Button(f, text="Добавить", command=add).pack(side=tk.LEFT, padx=5)

    def logout(self):
        self.current_user = None
        self.config(menu="")
        self.show_login_screen()

    def _clear_window(self):
        for widget in self.winfo_children():
            if not isinstance(widget, tk.Menu):
                widget.destroy()
    
    def _bind_context_menu(self):
        self.context_menu = tk.Menu(self.tree, tearoff=0)
        self.context_menu.add_command(label="Удалить запись", command=self._delete_record)
        self.tree.bind("<Button-3>", lambda e: self.context_menu.post(e.x_root, e.y_root))

    def _delete_record(self):
        selected = self.tree.selection()
        if not selected: return
        
        doc_id = self.tree.item(selected[0])['values'][0]
        if messagebox.askyesno("Подтверждение", "Удалить документ и отменить движения товара?"):
            if self.db.delete_document(doc_id):
                self.refresh_table()
            else:
                messagebox.showerror("Ошибка", "Не удалось удалить документ")

    def _sort_tree(self, col, reverse):
        l = [(self.tree.set(k, col), k) for k in self.tree.get_children('')]
        
        try:
            l.sort(key=lambda t: float(t[0]), reverse=reverse)
        except ValueError:
            l.sort(reverse=reverse)

        for index, (val, k) in enumerate(l):
            self.tree.move(k, '', index)

        self.tree.heading(col, command=lambda: self._sort_tree(col, not reverse))

if __name__ == "__main__":
    app = MaterialAccountingApp()
    app.mainloop()
