import math
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from openpyxl import Workbook

from database import Database


def export_to_excel(file_path, columns, rows):
    """Write tabular report data to an .xlsx workbook."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Отчет"
    ws.append(list(columns))
    for row in rows:
        ws.append(list(row))

    # Auto-fit column widths conservatively for readability
    for col_idx, col_name in enumerate(columns, start=1):
        max_len = len(str(col_name))
        for row in rows:
            if col_idx - 1 < len(row) and row[col_idx - 1] is not None:
                max_len = max(max_len, len(str(row[col_idx - 1])))
        ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = min(
            max(max_len + 3, 12), 50
        )

    wb.save(file_path)


def parse_number(raw_value, field_name, allow_empty=False, positive=False):
    """Parse a user-entered decimal number accepting either dot or comma."""
    cleaned = (raw_value or "").strip().replace(",", ".")
    if not cleaned:
        if allow_empty:
            return 0.0
        raise ValueError(f"Укажите корректное значение для поля '{field_name}'.")
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"Поле '{field_name}' должно быть числом.") from exc
    if not math.isfinite(value):
        raise ValueError(f"Поле '{field_name}' должно быть конечным числом.")
    if positive and value <= 0:
        raise ValueError(f"Поле '{field_name}' должно быть больше нуля.")
    if not positive and value < 0:
        raise ValueError(f"Поле '{field_name}' не может быть отрицательным.")
    return value


class MaterialAccountingApp(tk.Tk):
    def __init__(self, db_file=None):
        super().__init__()
        self.title("АСУ 'СтройУчёт' v2.1")
        self.geometry("1400x900")

        self.db = Database(db_file=db_file)
        self.current_user = None

        self._configure_styles()
        self.show_login_screen()

    def _configure_styles(self):
        self.style = ttk.Style()
        self.style.theme_use("clam")

        colors = {
            "bg_main": "#f0f0f0",
            "bg_header": "#e1e1e1",
            "accent": "#0078d7",
            "accent_active": "#005a9e",
            "text": "#333333",
        }

        self.configure(bg=colors["bg_main"])

        self.style.configure("TFrame", background=colors["bg_main"])
        self.style.configure(
            "TLabel",
            background=colors["bg_main"],
            foreground=colors["text"],
            font=("Segoe UI", 10),
        )
        self.style.configure(
            "Header.TLabel",
            font=("Segoe UI", 16, "bold"),
            foreground=colors["accent"],
        )
        self.style.configure("SubHeader.TLabel", font=("Segoe UI", 12, "bold"))

        self.style.configure("TButton", font=("Segoe UI", 10), padding=6)
        self.style.map("TButton", background=[("active", "#e5e5e5")])
        self.style.configure(
            "Accent.TButton",
            font=("Segoe UI", 10, "bold"),
            padding=6,
            background=colors["accent"],
            foreground="white",
        )
        self.style.map(
            "Accent.TButton",
            background=[("active", colors["accent_active"])],
            foreground=[("active", "white")],
        )

        self.style.configure(
            "Treeview", font=("Segoe UI", 10), rowheight=28, background="white"
        )
        self.style.configure(
            "Treeview.Heading",
            font=("Segoe UI", 10, "bold"),
            background=colors["bg_header"],
        )
        self.style.map(
            "Treeview",
            background=[("selected", colors["accent"])],
            foreground=[("selected", "white")],
        )

    def show_login_screen(self):
        self._clear_window()

        login_frame = ttk.Frame(self)
        login_frame.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

        ttk.Label(login_frame, text="СТРОЙУЧЁТ", style="Header.TLabel").grid(
            row=0, column=0, columnspan=2, pady=(0, 20)
        )

        ttk.Label(login_frame, text="Логин").grid(row=1, column=0, sticky=tk.W, pady=2)
        username_entry = ttk.Entry(login_frame, font=("Segoe UI", 11), width=25)
        username_entry.grid(row=2, column=0, columnspan=2, pady=(0, 10))
        username_entry.focus()

        ttk.Label(login_frame, text="Пароль").grid(row=3, column=0, sticky=tk.W, pady=2)
        password_entry = ttk.Entry(
            login_frame, show="•", font=("Segoe UI", 11), width=25
        )
        password_entry.grid(row=4, column=0, columnspan=2, pady=(0, 20))

        def attempt_login(event=None):
            username = username_entry.get().strip()
            user = self.db.authenticate(username, password_entry.get())
            if user:
                self.current_user = {
                    "id": user[0],
                    "username": username,
                    "role": user[1],
                }
                self.init_dashboard()
            else:
                messagebox.showerror("Ошибка доступа", "Неверные учетные данные")
                password_entry.delete(0, tk.END)

        login_btn = ttk.Button(
            login_frame,
            text="ВОЙТИ",
            command=attempt_login,
            width=20,
            style="Accent.TButton",
        )
        login_btn.grid(row=5, column=0, columnspan=2)

        password_entry.bind("<Return>", attempt_login)
        username_entry.bind("<Return>", lambda e: password_entry.focus())

    def init_dashboard(self):
        self._clear_window()
        self._create_menu()

        main_container = ttk.Frame(self, padding=20)
        main_container.pack(fill=tk.BOTH, expand=True)

        top_bar = ttk.Frame(main_container)
        top_bar.pack(fill=tk.X, pady=(0, 15))

        ttk.Label(top_bar, text="Журнал операций", style="Header.TLabel").pack(
            side=tk.LEFT
        )

        user_info = f"{self.current_user['username']} ({self.current_user['role']})"
        ttk.Label(top_bar, text=user_info, foreground="gray").pack(side=tk.RIGHT)

        toolbar = ttk.Frame(main_container)
        toolbar.pack(fill=tk.X, pady=(0, 15))

        if self.current_user["role"] in ("Директор", "Кладовщик"):
            self._create_action_buttons(toolbar)

        filter_frame = ttk.LabelFrame(main_container, text="Фильтр", padding=10)
        filter_frame.pack(fill=tk.X, pady=(0, 15))

        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(filter_frame, textvariable=self.search_var, width=40)
        search_entry.pack(side=tk.LEFT, padx=(0, 10))
        search_entry.bind("<Return>", lambda e: self.refresh_table())

        ttk.Button(filter_frame, text="Найти", command=self.refresh_table).pack(
            side=tk.LEFT
        )
        ttk.Button(
            filter_frame,
            text="Сброс",
            command=lambda: (self.search_var.set(""), self.refresh_table()),
        ).pack(side=tk.LEFT, padx=(5, 0))

        ttk.Button(
            filter_frame,
            text="📊 Отчёт по остаткам",
            command=lambda: self.show_report_dialog("stock"),
        ).pack(side=tk.RIGHT)

        columns = [
            ("ID", 60),
            ("Тип", 120),
            ("Дата", 140),
            ("Сотрудник", 150),
            ("Источник / Поставщик", 200),
            ("Получатель", 200),
            ("Основание", 150),
        ]

        table_frame = ttk.Frame(main_container)
        table_frame.pack(fill=tk.BOTH, expand=True)

        self.tree = ttk.Treeview(
            table_frame, columns=[c[0] for c in columns], show="headings"
        )

        for col, width in columns:
            self.tree.heading(
                col, text=col, command=lambda c=col: self._sort_tree(c, False)
            )
            self.tree.column(col, width=width)

        scrollbar = ttk.Scrollbar(
            table_frame, orient=tk.VERTICAL, command=self.tree.yview
        )
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        if self.current_user["role"] == "Директор":
            self._bind_context_menu()

        self.refresh_table()

    def _create_action_buttons(self, parent):
        actions = [
            ("➕ Поступление", lambda: self.open_transaction_modal("Поступление")),
            ("🔄 Перемещение", lambda: self.open_transaction_modal("Перемещение")),
            ("➖ Списание", lambda: self.open_transaction_modal("Списание")),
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
        file_menu.add_command(label="Выход", command=self.destroy)

        if self.current_user["role"] == "Директор":
            admin_menu = tk.Menu(menubar, tearoff=0)
            menubar.add_cascade(label="Администрирование", menu=admin_menu)
            admin_menu.add_command(label="Пользователи", command=self.manage_users)
            admin_menu.add_separator()
            admin_menu.add_command(
                label="Финансовый отчет",
                command=lambda: self.show_report_dialog("financial"),
            )

    def refresh_table(self):
        for item in self.tree.get_children():
            self.tree.delete(item)

        docs = self.db.get_documents(self.search_var.get())
        for doc in docs:
            d_id, d_type, date, user, source, target, supplier, reason = doc

            user_display = user if user else "—"
            source_display = supplier if supplier else (source if source else "—")
            target_display = target if target else "—"
            reason_display = reason if reason else "—"

            try:
                dt = datetime.strptime(date, "%Y-%m-%d %H:%M:%S")
                date_str = dt.strftime("%d.%m.%Y %H:%M")
            except (ValueError, TypeError):
                date_str = str(date) if date else "—"

            self.tree.insert(
                "",
                tk.END,
                values=(
                    d_id,
                    d_type,
                    date_str,
                    user_display,
                    source_display,
                    target_display,
                    reason_display,
                ),
            )

    def open_transaction_modal(self, doc_type):
        modal = tk.Toplevel(self)
        modal.title(f"Новый документ: {doc_type}")
        modal.geometry("920x620")
        modal.transient(self)
        modal.grab_set()

        warehouses, materials, suppliers, _ = self.db.get_dashboard_data()
        wh_map = {name: pid for pid, name, _ in warehouses}
        mat_map = {name: pid for pid, name, _, _ in materials}
        mat_unit_map = {name: unit for _, name, unit, _ in materials}
        sup_map = {name: pid for pid, name in suppliers}

        form_frame = ttk.Frame(modal, padding=20)
        form_frame.pack(fill=tk.BOTH, expand=True)

        header_frame = ttk.LabelFrame(form_frame, text="Основные данные", padding=10)
        header_frame.pack(fill=tk.X, pady=(0, 20))

        controls = {}

        if doc_type == "Поступление":
            self._add_combobox(
                header_frame, "Поставщик:", [s[1] for s in suppliers], controls, "supplier", 0, 0
            )
            self._add_combobox(
                header_frame, "На склад:", [w[1] for w in warehouses], controls, "target", 0, 1
            )
        elif doc_type == "Перемещение":
            self._add_combobox(
                header_frame, "Со склада:", [w[1] for w in warehouses], controls, "source", 0, 0
            )
            self._add_combobox(
                header_frame, "На склад:", [w[1] for w in warehouses], controls, "target", 0, 1
            )
        elif doc_type == "Списание":
            self._add_combobox(
                header_frame, "Со склада:", [w[1] for w in warehouses], controls, "source", 0, 0
            )
            self._add_combobox(
                header_frame,
                "Причина:",
                ["В производство", "Брак", "Инвентаризация"],
                controls,
                "reason",
                0,
                1,
            )

        items_frame = ttk.LabelFrame(form_frame, text="Позиции", padding=10)
        items_frame.pack(fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(items_frame, highlightthickness=0)
        scrollbar = ttk.Scrollbar(items_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        item_rows = []

        def update_row_stock(row_data):
            if doc_type == "Поступление" or not row_data["frame"].winfo_exists():
                return
            src_wh = controls.get("source")
            stock_lbl = row_data["stock_lbl"]
            if not src_wh or not src_wh.get():
                stock_lbl.config(text="")
                return

            wh_id = wh_map.get(src_wh.get())
            mat_name = row_data["mat"].get()
            mat_id = mat_map.get(mat_name)
            if wh_id is not None and mat_id is not None:
                stock = self.db.get_stock_balance(wh_id, mat_id)
                unit = mat_unit_map.get(mat_name, "")
                stock_lbl.config(text=f"Остаток: {stock:g} {unit}")
            else:
                stock_lbl.config(text="")

        def refresh_all_stock_labels(event=None):
            for row_data in item_rows:
                update_row_stock(row_data)

        if "source" in controls:
            controls["source"].bind("<<ComboboxSelected>>", refresh_all_stock_labels)

        def add_row():
            row_frame = ttk.Frame(scrollable_frame)
            row_frame.pack(fill=tk.X, pady=2)

            mat_cb = ttk.Combobox(
                row_frame, values=[m[1] for m in materials], state="readonly", width=32
            )
            mat_cb.pack(side=tk.LEFT, padx=5)

            ttk.Label(row_frame, text="Кол-во:").pack(side=tk.LEFT, padx=5)
            qty_ent = ttk.Entry(row_frame, width=10)
            qty_ent.pack(side=tk.LEFT)

            price_ent = None
            if doc_type == "Поступление":
                ttk.Label(row_frame, text="Цена:").pack(side=tk.LEFT, padx=5)
                price_ent = ttk.Entry(row_frame, width=10)
                price_ent.pack(side=tk.LEFT)

            stock_lbl = ttk.Label(row_frame, text="", width=18, foreground="gray")
            stock_lbl.pack(side=tk.LEFT, padx=10)

            del_btn = ttk.Button(
                row_frame,
                text="X",
                width=3,
                command=lambda rf=row_frame: self._remove_row(rf),
            )
            del_btn.pack(side=tk.RIGHT, padx=5)

            row_data = {
                "frame": row_frame,
                "mat": mat_cb,
                "qty": qty_ent,
                "price": price_ent,
                "stock_lbl": stock_lbl,
            }
            item_rows.append(row_data)
            mat_cb.bind("<<ComboboxSelected>>", lambda e, rd=row_data: update_row_stock(rd))

        btn_frame = ttk.Frame(form_frame)
        btn_frame.pack(fill=tk.X, pady=10)

        ttk.Button(btn_frame, text="+ Добавить позицию", command=add_row).pack(
            side=tk.LEFT
        )

        def submit():
            payload = {
                "type": doc_type,
                "user_id": self.current_user["id"],
                "items": [],
            }

            try:
                if "supplier" in controls:
                    sup_name = controls["supplier"].get()
                    if sup_name not in sup_map:
                        raise ValueError("Выберите поставщика.")
                    payload["supplier_id"] = sup_map[sup_name]
                if "source" in controls:
                    src_name = controls["source"].get()
                    if src_name not in wh_map:
                        raise ValueError("Выберите склад-источник.")
                    payload["source_id"] = wh_map[src_name]
                if "target" in controls:
                    tgt_name = controls["target"].get()
                    if tgt_name not in wh_map:
                        raise ValueError("Выберите склад-получатель.")
                    payload["target_id"] = wh_map[tgt_name]
                if "reason" in controls:
                    reason = controls["reason"].get().strip()
                    if not reason:
                        raise ValueError("Выберите причину списания.")
                    payload["reason"] = reason

                if (
                    doc_type == "Перемещение"
                    and payload["source_id"] == payload["target_id"]
                ):
                    raise ValueError(
                        "Склад-источник и склад-получатель не могут совпадать."
                    )

                outgoing_totals = {}
                for row in item_rows:
                    if not row["frame"].winfo_exists():
                        continue

                    mat_name = row["mat"].get()
                    if not mat_name:
                        continue
                    if mat_name not in mat_map:
                        raise ValueError(f"Неизвестный материал: {mat_name}")

                    qty = parse_number(row["qty"].get(), "Кол-во", positive=True)
                    price = (
                        parse_number(row["price"].get(), "Цена", allow_empty=True)
                        if row["price"]
                        else 0.0
                    )

                    mat_id = mat_map[mat_name]
                    if doc_type != "Поступление":
                        outgoing_totals[mat_id] = outgoing_totals.get(mat_id, 0.0) + qty
                        current_stock = self.db.get_stock_balance(
                            payload["source_id"], mat_id
                        )
                        if outgoing_totals[mat_id] > current_stock + 1e-9:
                            raise ValueError(
                                f"Недостаточно товара '{mat_name}'. Доступно: {current_stock:g}"
                            )

                    payload["items"].append((mat_id, qty, price))

                if not payload["items"]:
                    raise ValueError("Добавьте хотя бы одну позицию.")

                if self.db.create_transaction(payload):
                    messagebox.showinfo("Успех", "Документ проведен")
                    modal.destroy()
                    self.refresh_table()
                else:
                    detail = self.db.last_error or "Ошибка записи в БД"
                    messagebox.showerror("Ошибка", detail)

            except ValueError as exc:
                messagebox.showerror("Ошибка", str(exc))
            except Exception as exc:
                messagebox.showerror("Критическая ошибка", str(exc))

        ttk.Button(
            btn_frame,
            text="ПРОВЕСТИ ДОКУМЕНТ",
            command=submit,
            style="Accent.TButton",
        ).pack(side=tk.RIGHT)

        add_row()

    def _add_combobox(self, parent, label, values, registry, key, row, col):
        ttk.Label(parent, text=label).grid(
            row=row, column=col * 2, sticky=tk.W, padx=5, pady=5
        )
        cb = ttk.Combobox(parent, values=values, state="readonly", width=25)
        cb.grid(row=row, column=col * 2 + 1, sticky=tk.W, padx=5, pady=5)
        registry[key] = cb

    def _remove_row(self, frame):
        frame.destroy()

    def show_report_dialog(self, report_type):
        dialog = tk.Toplevel(self)
        dialog.title("Параметры отчета")
        dialog.geometry("400x200")
        dialog.transient(self)
        dialog.grab_set()

        ttk.Label(dialog, text="Выберите склад:").pack(pady=10)

        warehouses = self.db.get_dashboard_data()[0]
        wh_names = ["Все склады"] + [w[1] for w in warehouses]
        wh_map = {w[1]: w[0] for w in warehouses}

        cb = ttk.Combobox(dialog, values=wh_names, state="readonly", width=30)
        cb.pack(pady=5)
        cb.set("Все склады")

        def generate():
            wh_id = wh_map.get(cb.get())
            if report_type == "stock":
                data = self.db.get_report_data(wh_id)
                cols = ["Склад", "Категория", "Материал", "Количество", "Ед. изм."]
            else:
                data = self.db.get_financial_report(wh_id)
                cols = [
                    "Склад",
                    "Категория",
                    "Материал",
                    "Количество",
                    "Ед. изм.",
                    "Закуп. цена",
                    "Сумма",
                ]

            if not data:
                messagebox.showinfo("Инфо", "Нет данных для отчета")
                return

            file_path = filedialog.asksaveasfilename(
                defaultextension=".xlsx",
                filetypes=[("Excel", "*.xlsx")],
            )
            if file_path:
                try:
                    export_to_excel(file_path, cols, data)
                    messagebox.showinfo("Успех", f"Отчет сохранен: {file_path}")
                    dialog.destroy()
                except Exception as exc:
                    messagebox.showerror(
                        "Ошибка экспорта", f"Не удалось сохранить отчет:\n{exc}"
                    )

        ttk.Button(dialog, text="Экспорт в Excel", command=generate).pack(pady=20)

    def manage_users(self):
        win = tk.Toplevel(self)
        win.title("Пользователи")
        win.geometry("640x430")
        win.transient(self)
        win.grab_set()

        columns = (("ID", 60), ("Логин", 220), ("Роль", 180))
        tree = ttk.Treeview(win, columns=[c[0] for c in columns], show="headings")
        for col, width in columns:
            tree.heading(col, text=col)
            tree.column(col, width=width)
        tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        def refresh():
            for item in tree.get_children():
                tree.delete(item)
            for user in self.db.get_users():
                tree.insert("", tk.END, values=user)

        refresh()

        form = ttk.LabelFrame(win, text="Новый пользователь", padding=10)
        form.pack(fill=tk.X, padx=10, pady=(0, 10))

        ttk.Label(form, text="Логин:").pack(side=tk.LEFT, padx=(0, 4))
        u_ent = ttk.Entry(form, width=16)
        u_ent.pack(side=tk.LEFT, padx=(0, 8))

        ttk.Label(form, text="Пароль:").pack(side=tk.LEFT, padx=(0, 4))
        p_ent = ttk.Entry(form, width=16, show="•")
        p_ent.pack(side=tk.LEFT, padx=(0, 8))

        ttk.Label(form, text="Роль:").pack(side=tk.LEFT, padx=(0, 4))
        r_cb = ttk.Combobox(
            form,
            values=list(Database.VALID_ROLES),
            state="readonly",
            width=12,
        )
        r_cb.set("Кладовщик")
        r_cb.pack(side=tk.LEFT, padx=(0, 8))

        def add():
            if self.db.add_user(u_ent.get(), p_ent.get(), r_cb.get()):
                refresh()
                u_ent.delete(0, tk.END)
                p_ent.delete(0, tk.END)
            else:
                detail = self.db.last_error or "Не удалось добавить пользователя."
                messagebox.showerror("Ошибка", detail)

        ttk.Button(form, text="Добавить", command=add).pack(side=tk.LEFT)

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
        self.context_menu.add_command(
            label="Удалить запись", command=self._delete_record
        )
        self.tree.bind("<Button-3>", self._show_context_menu)

    def _show_context_menu(self, event):
        item = self.tree.identify_row(event.y)
        if not item:
            return
        self.tree.selection_set(item)
        self.context_menu.post(event.x_root, event.y_root)

    def _delete_record(self):
        selected = self.tree.selection()
        if not selected:
            return

        doc_id = int(self.tree.item(selected[0])["values"][0])
        if messagebox.askyesno(
            "Подтверждение", "Удалить документ и отменить движения товара?"
        ):
            if self.db.delete_document(doc_id):
                self.refresh_table()
            else:
                detail = self.db.last_error or "Не удалось удалить документ."
                messagebox.showerror("Ошибка", detail)

    def _sort_tree(self, col, reverse):
        rows = [(self.tree.set(k, col), k) for k in self.tree.get_children("")]

        def sort_key(item):
            val = item[0]
            if col == "Дата":
                try:
                    return (0, datetime.strptime(val, "%d.%m.%Y %H:%M"))
                except ValueError:
                    return (1, datetime.min)
            try:
                return (0, float(val))
            except ValueError:
                return (1, val.lower())

        rows.sort(key=sort_key, reverse=reverse)

        for index, (_, k) in enumerate(rows):
            self.tree.move(k, "", index)

        self.tree.heading(col, command=lambda: self._sort_tree(col, not reverse))


if __name__ == "__main__":
    app = MaterialAccountingApp()
    app.mainloop()
