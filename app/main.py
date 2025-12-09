import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import tkinter.font as tkfont
from pathlib import Path
from datetime import date

from PIL import Image, ImageTk
from sqlalchemy import select, func, or_

from .auth import auth_user, is_admin, is_manager, is_client, is_guest
from .db import SessionLocal
from .models import (
    Product, Category, Order, OrderItem, PickupPoint,
    OrderStatus, User, Role, Supplier, Manufacturer, Unit
)
from .ui_style import (
    APP_TITLE, FONT_FAMILY, COLOR_BG_MAIN,
    COLOR_DISCOUNT, COLOR_NO_STOCK,
    DISCOUNT_HIGHLIGHT_THRESHOLD, PLACEHOLDER_IMAGE
)

HEADER_BG = "#7FFF00"
BASE_DIR = Path(__file__).resolve().parent.parent
IMAGES_DIR = BASE_DIR / "images"


# ========================= ОКНО ЛОГИНА =========================

class LoginWindow(tk.Tk):
    def __init__(self):
        super().__init__()

        style = ttk.Style(self)
        style.configure("Accent.TButton", background="#00FA9A", foreground="black")

        self.title("Авторизация")
        self.configure(bg=COLOR_BG_MAIN)
        self.geometry("400x350")
        self.resizable(False, False)

        self.current_user = None
        self.logo_image = None

        self.try_set_icon()
        self.create_widgets()
        self.center_window()

    def try_set_icon(self):
        icon_path = IMAGES_DIR / "icon.png"
        if icon_path.exists():
            try:
                img = Image.open(icon_path).resize((64, 64), Image.LANCZOS)
                icon = ImageTk.PhotoImage(img)
                self.iconphoto(False, icon)
                self.logo_image = icon
            except Exception:
                pass

    def center_window(self):
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (w // 2)
        y = (self.winfo_screenheight() // 2) - (h // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

    def create_widgets(self):
        # шапка
        header = tk.Frame(self, bg=HEADER_BG, padx=10, pady=5)
        header.pack(side="top", fill="x")

        tk.Label(
            header,
            text="Авторизация",
            bg=HEADER_BG,
            font=(FONT_FAMILY, 18, "bold")
        ).pack(side="left")

        # основная часть
        frame = ttk.Frame(self, padding=20)
        frame.pack(expand=True)

        row = 0

        # Логотип
        logo_path = IMAGES_DIR / "icon.png"
        if logo_path.exists():
            img = Image.open(logo_path).resize((90, 90), Image.LANCZOS)
            self.logo_image = ImageTk.PhotoImage(img)
            logo = ttk.Label(frame, image=self.logo_image)
            logo.grid(row=row, column=0, columnspan=2, pady=10)
            row += 1

        # Email
        ttk.Label(frame, text="Email:", font=(FONT_FAMILY, 12)).grid(
            row=row, column=0, pady=5, sticky="e"
        )
        self.login_entry = ttk.Entry(frame, width=28)
        self.login_entry.grid(row=row, column=1, pady=5)
        row += 1

        # Пароль
        ttk.Label(frame, text="Пароль:", font=(FONT_FAMILY, 12)).grid(
            row=row, column=0, pady=5, sticky="e"
        )
        self.password_entry = ttk.Entry(frame, width=28, show="*")
        self.password_entry.grid(row=row, column=1, pady=5)
        row += 1

        # Кнопки
        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=row, column=0, columnspan=2, pady=15)

        ttk.Button(
            btn_frame,
            text="Войти",
            command=self.on_login_click,
            style="Accent.TButton"
        ).pack(side="left", padx=5)

        ttk.Button(
            btn_frame,
            text="Гость",
            command=self.enter_as_guest,
            style="Accent.TButton"
        ).pack(side="left", padx=5)

        self.bind("<Return>", lambda e: self.on_login_click())

    def on_login_click(self):
        login = self.login_entry.get().strip()
        password = self.password_entry.get().strip()

        if not login or not password:
            messagebox.showwarning("Ошибка", "Введите логин и пароль.")
            return

        user_info = auth_user(login, password)
        if not user_info:
            messagebox.showerror("Ошибка", "Неверный логин или пароль.")
            return

        self.current_user = user_info
        self.open_main_window()

    def enter_as_guest(self):
        self.current_user = {
            "user_id": None,
            "login": "guest",
            "full_name": "Гость",
            "role": "Гость"
        }
        self.open_main_window()

    def open_main_window(self):
        self.destroy()
        from .main import MainWindow
        MainWindow(self.current_user).mainloop()


# ========================= ГЛАВНОЕ ОКНО =========================

class MainWindow(tk.Tk):
    def __init__(self, user_info):
        super().__init__()
        self.user_info = user_info

        style = ttk.Style(self)
        style.configure("Accent.TButton", background="#00FA9A", foreground="black")

        self.is_admin = is_admin(user_info)
        self.is_manager = is_manager(user_info)
        self.is_client = is_client(user_info)
        self.is_guest = is_guest(user_info)

        self.can_edit_products = self.is_admin
        self.can_manage_orders = self.is_admin
        self.can_view_orders = self.is_admin or self.is_manager

        self.title(APP_TITLE)
        self.configure(bg=COLOR_BG_MAIN)
        self.geometry("1300x750")

        self.category_map = {}
        self.supplier_map = {}
        self.only_with_discount = tk.BooleanVar(value=False)

        self.card_images = []
        self.product_window = None

        # для удаления по выбору карточки
        self.selected_product_article: str | None = None
        self.selected_product_card: tk.Frame | None = None

        self.title_font = tkfont.Font(family=FONT_FAMILY, size=14, weight="bold")
        self.price_old_font = tkfont.Font(family=FONT_FAMILY, size=12)
        self.price_old_font.configure(overstrike=1)
        self.price_new_font = tkfont.Font(family=FONT_FAMILY, size=12, weight="bold")

        self.create_widgets()
        self.load_categories()
        self.load_suppliers()
        self.load_products()

    def create_widgets(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)

        # тонкая зелёная шапка
        top_frame = tk.Frame(self, bg=HEADER_BG, padx=10, pady=5)
        top_frame.grid(row=0, column=0, sticky="ew")

        title_label = tk.Label(
            top_frame,
            text="Каталог товаров",
            font=(FONT_FAMILY, 20, "bold"),
            bg=HEADER_BG
        )
        title_label.pack(side="left")

        user_label = tk.Label(
            top_frame,
            text=f"{self.user_info['full_name']}",
            font=(FONT_FAMILY, 12),
            bg=HEADER_BG
        )
        user_label.pack(side="right", padx=10)

        ttk.Button(
            top_frame,
            text="Выход",
            command=self.logout,
            style="Accent.TButton"
        ).pack(side="right")

        # блок фильтров (фон обычный, не зелёный)
        filter_frame = tk.Frame(self, bg=COLOR_BG_MAIN, padx=10, pady=10)
        filter_frame.grid(row=1, column=0, sticky="ew")

        tk.Label(filter_frame, text="Поиск:", bg=COLOR_BG_MAIN,
                 font=(FONT_FAMILY, 12)).pack(side="left")
        self.search_entry = ttk.Entry(filter_frame, width=30)
        self.search_entry.pack(side="left", padx=5)
        self.search_entry.bind("<KeyRelease>", lambda e: self.load_products())

        tk.Label(filter_frame, text="Поставщик:", bg=COLOR_BG_MAIN,
                 font=(FONT_FAMILY, 12)).pack(side="left", padx=(10, 0))
        self.supplier_combo = ttk.Combobox(filter_frame, state="readonly", width=20)
        self.supplier_combo.pack(side="left", padx=5)
        self.supplier_combo.bind("<<ComboboxSelected>>", lambda e: self.load_products())

        tk.Label(filter_frame, text="Категория:", bg=COLOR_BG_MAIN,
                 font=(FONT_FAMILY, 12)).pack(side="left", padx=(10, 0))
        self.category_combo = ttk.Combobox(filter_frame, state="readonly", width=20)
        self.category_combo.pack(side="left", padx=5)
        self.category_combo.bind("<<ComboboxSelected>>", lambda e: self.load_products())

        self.discount_check = ttk.Checkbutton(
            filter_frame,
            text="Только со скидкой",
            variable=self.only_with_discount,
            command=self.load_products
        )
        self.discount_check.pack(side="left", padx=15)

        tk.Label(filter_frame, text="Сортировка:", bg=COLOR_BG_MAIN,
                 font=(FONT_FAMILY, 12)).pack(side="left", padx=(10, 0))

        self.sort_combo = ttk.Combobox(
            filter_frame,
            state="readonly",
            width=20,
            values=("Без сортировки", "Остаток (по возрастанию)", "Остаток (по убыванию)")
        )
        self.sort_combo.set("Без сортировки")
        self.sort_combo.pack(side="left", padx=5)
        self.sort_combo.bind("<<ComboboxSelected>>", lambda e: self.load_products())

        if not (self.is_admin or self.is_manager):
            self.search_entry.configure(state="disabled")
            self.supplier_combo.configure(state="disabled")
            self.category_combo.configure(state="disabled")
            self.sort_combo.configure(state="disabled")
            self.discount_check.configure(state="disabled")

        # панель кнопок
        btn_frame = tk.Frame(self, bg=COLOR_BG_MAIN, padx=10, pady=10)
        btn_frame.grid(row=2, column=0, sticky="ew")

        if self.is_admin:
            ttk.Button(
                btn_frame, text="Добавить товар",
                command=self.add_product,
                style="Accent.TButton"
            ).pack(side="left", padx=5)

            ttk.Button(
                btn_frame, text="Удалить товар",
                command=self.delete_product,
                style="Accent.TButton"
            ).pack(side="left", padx=5)

            ttk.Button(
                btn_frame, text="Заказы",
                command=self.open_orders_window,
                style="Accent.TButton"
            ).pack(side="left", padx=5)

        elif self.is_manager:
            ttk.Button(
                btn_frame, text="Заказы",
                command=self.open_orders_window,
                style="Accent.TButton"
            ).pack(side="left", padx=5)

        # область с карточками
        main_frame = ttk.Frame(self, padding=10)
        main_frame.grid(row=3, column=0, sticky="nsew")
        self.rowconfigure(3, weight=1)

        self.canvas = tk.Canvas(main_frame, bg=COLOR_BG_MAIN, highlightthickness=0)
        scrollbar = ttk.Scrollbar(main_frame, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.products_frame = tk.Frame(self.canvas, bg=COLOR_BG_MAIN)
        self.products_window_id = self.canvas.create_window(
            (0, 0), window=self.products_frame, anchor="nw"
        )

        self.products_frame.bind(
            "<Configure>", lambda e: self.canvas.configure(
                scrollregion=self.canvas.bbox("all")
            )
        )

        def on_canvas_resize(event):
            self.canvas.itemconfig(self.products_window_id, width=event.width)

        self.canvas.bind("<Configure>", on_canvas_resize)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    # ------------------------------------------------------------------
    # Загрузка справочников
    # ------------------------------------------------------------------
    def load_categories(self):
        with SessionLocal() as db:
            cats = db.execute(select(Category).order_by(Category.name)).scalars().all()

        self.category_map.clear()
        values = ["(Все категории)"]

        for c in cats:
            values.append(c.name)
            self.category_map[c.name] = c.category_id

        self.category_combo["values"] = values
        self.category_combo.set("(Все категории)")

    def load_suppliers(self):
        with SessionLocal() as db:
            sups = db.execute(select(Supplier).order_by(Supplier.name)).scalars().all()

        self.supplier_map.clear()
        values = ["(Все поставщики)"]

        for s in sups:
            values.append(s.name)
            self.supplier_map[s.name] = s.supplier_id

        self.supplier_combo["values"] = values
        self.supplier_combo.set("(Все поставщики)")

    def get_card_image(self, photo_path):
        if photo_path:
            img_path = IMAGES_DIR / photo_path
            if not img_path.exists():
                img_path = IMAGES_DIR / PLACEHOLDER_IMAGE
        else:
            img_path = IMAGES_DIR / PLACEHOLDER_IMAGE

        try:
            img = Image.open(img_path).resize((150, 120), Image.LANCZOS)
        except Exception:
            img = Image.new("RGB", (150, 120), "gray")

        ph = ImageTk.PhotoImage(img)
        self.card_images.append(ph)
        return ph

    # ------------------------------------------------------------------
    # Загрузка и отображение товаров
    # ------------------------------------------------------------------
    def load_products(self):
        search_text = self.search_entry.get().strip().lower()
        selected_category = self.category_combo.get()
        selected_supplier = self.supplier_combo.get()
        only_discount = self.only_with_discount.get()
        sort_mode = self.sort_combo.get()

        with SessionLocal() as db:
            stmt = (
                select(Product, Category, Supplier, Manufacturer, Unit)
                .join(Category, Product.category_id == Category.category_id)
                .join(Supplier, Product.supplier_id == Supplier.supplier_id)
                .join(Manufacturer, Product.manufacturer_id == Manufacturer.manufacturer_id)
                .join(Unit, Product.unit_id == Unit.unit_id)
            )

            if self.is_admin or self.is_manager:
                if search_text:
                    stmt = stmt.where(
                        or_(
                            func.lower(Product.name).like(f"%{search_text}%"),
                            func.lower(Product.article).like(f"%{search_text}%"),
                            func.lower(Category.name).like(f"%{search_text}%"),
                            func.lower(Supplier.name).like(f"%{search_text}%"),
                            func.lower(Manufacturer.name).like(f"%{search_text}%"),
                            func.lower(Product.description).like(f"%{search_text}%")
                        )
                    )

                if selected_category != "(Все категории)":
                    cid = self.category_map.get(selected_category)
                    if cid:
                        stmt = stmt.where(Product.category_id == cid)

                if selected_supplier != "(Все поставщики)":
                    sid = self.supplier_map.get(selected_supplier)
                    if sid:
                        stmt = stmt.where(Product.supplier_id == sid)

                if only_discount:
                    stmt = stmt.where(Product.discount > 0)

                if sort_mode == "Остаток (по возрастанию)":
                    stmt = stmt.order_by(Product.stock_quantity.asc())
                elif sort_mode == "Остаток (по убыванию)":
                    stmt = stmt.order_by(Product.stock_quantity.desc())
                else:
                    stmt = stmt.order_by(Product.name)

            else:
                stmt = stmt.order_by(Product.name)

            rows = db.execute(stmt).all()

        # Очищаем старые карточки
        for w in self.products_frame.winfo_children():
            w.destroy()
        self.card_images.clear()
        # сбрасываем выделение
        self.selected_product_article = None
        self.selected_product_card = None

        # Добавляем карточки
        for product, category, supplier, manufacturer, unit in rows:
            self.add_product_card(product, category, supplier, manufacturer, unit)

    # ------------------------------------------------------------------
    # Карточка товара
    # ------------------------------------------------------------------
    def add_product_card(self, product, category, supplier, manufacturer, unit):
        stock = product.stock_quantity or 0
        disc = float(product.discount or 0)

        if stock <= 0:
            bg = COLOR_NO_STOCK
        elif disc > DISCOUNT_HIGHLIGHT_THRESHOLD:
            bg = COLOR_DISCOUNT
        else:
            bg = "white"

        card = tk.Frame(self.products_frame, bg=bg, bd=1, relief="solid")
        card.pack(fill="x", pady=5)

        # базовый фон карточки для снятия выделения
        card._base_bg = bg

        # IMG
        img = self.get_card_image(product.photo_path)
        tk.Label(card, image=img, bg=bg).pack(side="left", padx=10, pady=5)

        # TEXT
        center = tk.Frame(card, bg=bg)
        center.pack(side="left", fill="both", expand=True, padx=10)

        tk.Label(
            center,
            text=f"{category.name} | {product.name}",
            bg=bg,
            font=self.title_font
        ).pack(anchor="w")

        price = float(product.price)
        if disc > 0:
            tk.Label(center, text=f"{price:.0f} руб.", fg="red",
                     bg=bg, font=self.price_old_font).pack(anchor="w")
            final_price = price * (100 - disc) / 100
        else:
            final_price = price

        tk.Label(
            center,
            text=f"{final_price:.0f} руб.",
            bg=bg,
            font=self.price_new_font
        ).pack(anchor="w", pady=(0, 5))

        details = [
            f"Производитель: {manufacturer.name}",
            f"Поставщик: {supplier.name}",
            f"Ед. изм.: {unit.name}",
            f"Остаток: {stock}"
        ]
        if product.description:
            details.append(f"Описание: {product.description}")

        tk.Label(center, text="\n".join(details),
                 bg=bg, justify="left").pack(anchor="w")

        # DISCOUNT BLOCK
        right = tk.Frame(card, bg="white", width=80, bd=1, relief="solid")
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        tk.Label(
            right, text=f"Скидка\n{disc:.0f}%",
            bg="white", fg="red",
            font=(FONT_FAMILY, 12, "bold"),
            justify="center"
        ).pack(expand=True, fill="both")

        # выбор карточки (одинарный клик)
        def on_click(event, art=product.article, card_widget=card):
            self.select_product_card(art, card_widget)

        # редактирование по двойному клику
        def on_double_click(event, art=product.article):
            if self.is_admin:
                self.edit_product_by_article(art)

        def bind_all(w):
            w.bind("<Button-1>", on_click)
            w.bind("<Double-1>", on_double_click)
            for c in w.winfo_children():
                bind_all(c)

        bind_all(card)

    # ------------------------------------------------------------------
    # Товары — добавить / редактировать / удалить
    # ------------------------------------------------------------------
    def add_product(self):
        if not self.is_admin:
            messagebox.showwarning("Ошибка", "Доступ запрещён")
            return
        from .main import EditProductWindow
        EditProductWindow(self, None)

    def edit_product_by_article(self, article):
        if not self.is_admin:
            return
        from .main import EditProductWindow
        EditProductWindow(self, article)

    def delete_product(self):
        if not self.is_admin:
            messagebox.showwarning("Ошибка", "Удалять товар может только администратор")
            return

        if not self.selected_product_article:
            messagebox.showwarning(
                "Выбор",
                "Сначала выберите товар (щёлкните по карточке товара).",
            )
            return

        article = self.selected_product_article

        if not messagebox.askyesno(
            "Подтверждение",
            f"Удалить товар с артикулом {article}?"
        ):
            return

        with SessionLocal() as db:
            product = db.execute(
                select(Product).where(Product.article == article)
            ).scalar_one_or_none()

            if not product:
                messagebox.showerror("Ошибка", "Товар не найден.")
                return

            used_count = db.execute(
                select(func.count()).where(OrderItem.product_id == product.product_id)
            ).scalar()

            if used_count > 0:
                messagebox.showwarning(
                    "Нельзя удалить",
                    "Товар присутствует в заказах и не может быть удалён.",
                )
                return

            if product.photo_path:
                p = IMAGES_DIR / product.photo_path
                if p.exists():
                    try:
                        p.unlink()
                    except Exception:
                        pass

            db.delete(product)
            db.commit()

        self.selected_product_article = None
        self.selected_product_card = None

        self.load_products()
        messagebox.showinfo("Успех", "Товар удалён")

    def select_product_card(self, article: str, card_widget: tk.Frame):
        """Выделить карточку товара и запомнить её артикул для удаления."""
        if self.selected_product_card is not None:
            old = self.selected_product_card
            try:
                base_bg = getattr(old, "_base_bg", "white")
                old.config(bd=1, highlightthickness=0, highlightbackground=base_bg)
            except tk.TclError:
                pass

        self.selected_product_article = article
        self.selected_product_card = card_widget
        card_widget.config(bd=3, highlightthickness=2, highlightbackground="blue")

    # ------------------------------------------------------------------
    # Окно заказов / выход
    # ------------------------------------------------------------------
    def open_orders_window(self):
        if not self.can_view_orders:
            messagebox.showwarning("Ошибка", "Нет доступа к заказам")
            return
        from .main import OrdersWindow
        OrdersWindow(self, self.user_info)

    def logout(self):
        self.destroy()
        LoginWindow().mainloop()


# ========================= ОКНО РЕДАКТИРОВАНИЯ ТОВАРА =========================

class EditProductWindow(tk.Toplevel):
    def __init__(self, parent: MainWindow, article: str | None):
        super().__init__(parent)
        self.parent = parent
        self.article = article  # если None — добавление, иначе редактирование

        self.title("Редактирование товара" if article else "Добавление товара")
        self.geometry("650x630")
        self.resizable(False, False)

        self.current_photo_source: Path | None = None

        self.category_map: dict[str, int] = {}
        self.supplier_map: dict[str, int] = {}
        self.manufacturer_map: dict[str, int] = {}
        self.unit_map: dict[str, int] = {}

        self.create_widgets()
        self.load_reference_data()

        if self.article:
            self.load_product_data()

        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def on_close(self):
        if hasattr(self.parent, "product_window"):
            self.parent.product_window = None
        self.destroy()

    def create_widgets(self):
        # шапка
        header = tk.Frame(self, bg=HEADER_BG, padx=10, pady=5)
        header.pack(side="top", fill="x")

        tk.Label(
            header,
            text="Редактирование товара" if self.article else "Добавление товара",
            bg=HEADER_BG,
            font=(FONT_FAMILY, 14, "bold")
        ).pack(side="left")

        ttk.Button(
            header,
            text="Закрыть",
            command=self.on_close,
            style="Accent.TButton"
        ).pack(side="right")

        # основная часть
        frame = ttk.Frame(self, padding=10)
        frame.pack(expand=True, fill="both")

        row = 0

        # Артикул
        ttk.Label(frame, text="Артикул:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.article_entry = ttk.Entry(frame, width=30)
        self.article_entry.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        # Наименование
        ttk.Label(frame, text="Наименование:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.name_entry = ttk.Entry(frame, width=45)
        self.name_entry.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Категория:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.category_combo = ttk.Combobox(frame, state="readonly", width=43)
        self.category_combo.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Производитель:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.manufacturer_combo = ttk.Combobox(frame, state="readonly", width=43)
        self.manufacturer_combo.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Поставщик:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.supplier_combo = ttk.Combobox(frame, state="readonly", width=43)
        self.supplier_combo.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Ед. измерения:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.unit_combo = ttk.Combobox(frame, state="readonly", width=43)
        self.unit_combo.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Цена:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.price_entry = ttk.Entry(frame, width=20)
        self.price_entry.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Скидка (%):", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.discount_entry = ttk.Entry(frame, width=20)
        self.discount_entry.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Остаток:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.stock_entry = ttk.Entry(frame, width=20)
        self.stock_entry.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Описание:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="ne", pady=5
        )
        self.desc_text = tk.Text(frame, width=45, height=6, wrap="word")
        self.desc_text.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Фото:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        photo_frame = ttk.Frame(frame)
        photo_frame.grid(row=row, column=1, pady=5, sticky="w")

        self.photo_label = ttk.Label(photo_frame, text="(не выбрано)")
        self.photo_label.pack(side="left")

        choose_btn = ttk.Button(
            photo_frame,
            text="Выбрать...",
            command=self.choose_photo,
            style="Accent.TButton",
        )
        choose_btn.pack(side="left", padx=5)
        row += 1

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=row, column=0, columnspan=2, pady=15)

        save_btn = ttk.Button(
            btn_frame,
            text="Сохранить",
            command=self.save_product,
            style="Accent.TButton",
        )
        save_btn.pack(side="left", padx=5)

        cancel_btn = ttk.Button(
            btn_frame,
            text="Отмена",
            command=self.on_close,
            style="Accent.TButton",
        )
        cancel_btn.pack(side="left", padx=5)

    def load_reference_data(self):
        with SessionLocal() as db:
            cats = db.execute(select(Category).order_by(Category.name)).scalars().all()
            mans = db.execute(select(Manufacturer).order_by(Manufacturer.name)).scalars().all()
            sups = db.execute(select(Supplier).order_by(Supplier.name)).scalars().all()
            units = db.execute(select(Unit).order_by(Unit.name)).scalars().all()

        self.category_map.clear()
        cat_names = []
        for c in cats:
            cat_names.append(c.name)
            self.category_map[c.name] = c.category_id
        self.category_combo["values"] = cat_names
        if cat_names:
            self.category_combo.set(cat_names[0])

        self.manufacturer_map.clear()
        man_names = []
        for m in mans:
            man_names.append(m.name)
            self.manufacturer_map[m.name] = m.manufacturer_id
        self.manufacturer_combo["values"] = man_names
        if man_names:
            self.manufacturer_combo.set(man_names[0])

        self.supplier_map.clear()
        sup_names = []
        for s in sups:
            sup_names.append(s.name)
            self.supplier_map[s.name] = s.supplier_id
        self.supplier_combo["values"] = sup_names
        if sup_names:
            self.supplier_combo.set(sup_names[0])

        self.unit_map.clear()
        unit_names = []
        for u in units:
            unit_names.append(u.name)
            self.unit_map[u.name] = u.unit_id
        self.unit_combo["values"] = unit_names
        if unit_names:
            self.unit_combo.set(unit_names[0])

    def load_product_data(self):
        with SessionLocal() as db:
            stmt = (
                select(Product, Category, Supplier, Manufacturer, Unit)
                .outerjoin(Category, Product.category_id == Category.category_id)
                .outerjoin(Supplier, Product.supplier_id == Supplier.supplier_id)
                .outerjoin(Manufacturer, Product.manufacturer_id == Manufacturer.manufacturer_id)
                .outerjoin(Unit, Product.unit_id == Unit.unit_id)
                .where(Product.article == self.article)
            )
            row = db.execute(stmt).first()

        if row is None:
            messagebox.showerror("Ошибка", "Товар не найден.")
            self.on_close()
            return

        product, category, supplier, manufacturer, unit = row

        # артикул показываем, но не даём менять
        self.article_entry.insert(0, product.article)
        self.article_entry.configure(state="disabled")

        self.name_entry.insert(0, product.name)
        if category:
            self.category_combo.set(category.name)
        if manufacturer:
            self.manufacturer_combo.set(manufacturer.name)
        if supplier:
            self.supplier_combo.set(supplier.name)
        if unit:
            self.unit_combo.set(unit.name)

        self.price_entry.insert(0, str(float(product.price)))
        self.discount_entry.insert(0, str(float(product.discount or 0)))
        self.stock_entry.insert(0, str(product.stock_quantity or 0))

        if product.description:
            self.desc_text.insert("1.0", product.description)

        if product.photo_path:
            self.photo_label.config(text=product.photo_path)

    def choose_photo(self):
        file_path = filedialog.askopenfilename(
            title="Выберите изображение товара",
            filetypes=[("Изображения", "*.jpg;*.jpeg;*.png;*.gif;*.bmp")],
        )
        if not file_path:
            return
        self.current_photo_source = Path(file_path)
        self.photo_label.config(text=self.current_photo_source.name)

    def save_product(self):
        # ----- Сбор данных -----
        article_text = self.article_entry.get().strip()
        name = self.name_entry.get().strip()
        price_text = self.price_entry.get().strip()
        disc_text = self.discount_entry.get().strip()
        stock_text = self.stock_entry.get().strip()
        category_name = self.category_combo.get()
        manufacturer_name = self.manufacturer_combo.get()
        supplier_name = self.supplier_combo.get()
        unit_name = self.unit_combo.get()
        desc = self.desc_text.get("1.0", "end").strip()

        # ----- Валидация -----
        if self.article is None:  # только при добавлении можно менять артикул
            if not article_text:
                messagebox.showwarning("Ошибка", "Заполните артикул.")
                return

        if not name:
            messagebox.showwarning("Ошибка", "Заполните наименование.")
            return

        if not price_text:
            messagebox.showwarning("Ошибка", "Заполните цену.")
            return

        try:
            price = float(price_text)
            if price < 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("Ошибка", "Цена должна быть неотрицательным числом.")
            return

        discount = 0.0
        if disc_text:
            try:
                discount = float(disc_text)
                if discount < 0 or discount > 90:
                    messagebox.showwarning(
                        "Ошибка", "Скидка должна быть в диапазоне от 0 до 90%."
                    )
                    return
            except ValueError:
                messagebox.showwarning("Ошибка", "Скидка должна быть числом.")
                return

        stock = 0
        if stock_text:
            try:
                stock = int(stock_text)
                if stock < 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning(
                    "Ошибка", "Остаток должен быть неотрицательным целым числом."
                )
                return

        with SessionLocal() as db:
            cat_id = self.category_map.get(category_name)
            man_id = self.manufacturer_map.get(manufacturer_name)
            sup_id = self.supplier_map.get(supplier_name)
            unit_id = self.unit_map.get(unit_name)

            if cat_id is None or man_id is None or sup_id is None or unit_id is None:
                messagebox.showerror("Ошибка", "Не найдены значения справочников.")
                return

            # ----- Добавление / редактирование -----
            if self.article is None:
                # проверка, что такого артикула ещё нет
                existing = db.execute(
                    select(Product).where(Product.article == article_text)
                ).scalar_one_or_none()
                if existing:
                    messagebox.showwarning(
                        "Ошибка", "Товар с таким артикулом уже существует."
                    )
                    return

                product = Product(
                    article=article_text,
                    name=name,
                    price=price,
                    discount=discount,
                    stock_quantity=stock,
                    description=desc,
                    category_id=cat_id,
                    manufacturer_id=man_id,
                    supplier_id=sup_id,
                    unit_id=unit_id,
                )
                db.add(product)
                db.flush()
                self.article = article_text

            else:
                product = db.execute(
                    select(Product).where(Product.article == self.article)
                ).scalar_one_or_none()
                if product is None:
                    messagebox.showerror("Ошибка", "Товар не найден.")
                    return

                product.name = name
                product.price = price
                product.discount = discount
                product.stock_quantity = stock
                product.description = desc
                product.category_id = cat_id
                product.manufacturer_id = man_id
                product.supplier_id = sup_id
                product.unit_id = unit_id

            # ----- Фото -----
            if self.current_photo_source is not None:
                src = self.current_photo_source
                if src.exists():
                    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
                    ext = src.suffix.lower()
                    out_name = f"{self.article}{ext}"
                    out_path = IMAGES_DIR / out_name

                    if product.photo_path and product.photo_path != out_name:
                        old_path = IMAGES_DIR / product.photo_path
                        if old_path.exists():
                            try:
                                old_path.unlink()
                            except Exception:
                                pass

                    img = Image.open(src)
                    img = img.resize((300, 200), Image.LANCZOS)
                    img.save(out_path)

                    product.photo_path = out_name

            db.commit()

        self.parent.load_products()
        messagebox.showinfo("Сохранено", "Изменения сохранены.")
        self.on_close()


# ========================= ОКНО ЗАКАЗОВ =========================

class OrdersWindow(tk.Toplevel):
    def __init__(self, parent: MainWindow, user_info: dict):
        super().__init__(parent)
        self.parent = parent
        self.user_info = user_info

        self.can_edit = is_admin(user_info)  # только админ может изменять/удалять

        self.title("Список заказов")
        self.geometry("950x500")
        self.resizable(True, True)

        self.create_widgets()
        self.load_orders()

    def create_widgets(self):
        # шапка
        header = tk.Frame(self, bg=HEADER_BG, padx=10, pady=5)
        header.pack(side="top", fill="x")

        tk.Label(
            header,
            text="Список заказов",
            font=(FONT_FAMILY, 14, "bold"),
            bg=HEADER_BG,
        ).pack(side="left")

        ttk.Button(
            header,
            text="Закрыть",
            command=self.destroy,
            style="Accent.TButton"
        ).pack(side="right")

        # Кнопки управления
        btn_frame = ttk.Frame(self, padding=5)
        btn_frame.pack(side="top", fill="x")

        self.add_btn = ttk.Button(
            btn_frame,
            text="Добавить заказ",
            command=self.add_order,
            style="Accent.TButton"
        )
        self.del_btn = ttk.Button(
            btn_frame,
            text="Удалить заказ",
            command=self.delete_order,
            style="Accent.TButton"
        )

        if self.can_edit:
            self.add_btn.pack(side="left", padx=5)
            self.del_btn.pack(side="left", padx=5)

        # Таблица заказов
        main_frame = ttk.Frame(self, padding=10)
        main_frame.pack(expand=True, fill="both")

        columns = (
            "id",
            "number",
            "client",
            "status",
            "pickup",
            "order_date",
            "delivery_date",
            "items",
        )

        self.tree = ttk.Treeview(main_frame, columns=columns, show="headings")

        self.tree.heading("id", text="ID")
        self.tree.heading("number", text="Номер")
        self.tree.heading("client", text="Клиент")
        self.tree.heading("status", text="Статус")
        self.tree.heading("pickup", text="Пункт выдачи")
        self.tree.heading("order_date", text="Дата заказа")
        self.tree.heading("delivery_date", text="Дата выдачи")
        self.tree.heading("items", text="Товары (артикул x кол-во)")

        self.tree.column("id", width=40, anchor="w")
        self.tree.column("number", width=70, anchor="w")
        self.tree.column("client", width=200, anchor="w")
        self.tree.column("status", width=100, anchor="w")
        self.tree.column("pickup", width=220, anchor="w")
        self.tree.column("order_date", width=90, anchor="w")
        self.tree.column("delivery_date", width=90, anchor="w")
        self.tree.column("items", width=260, anchor="w")

        self.tree.pack(expand=True, fill="both")

        # Двойной клик — редактирование (только админ)
        self.tree.bind("<Double-1>", self.on_order_double_click)

    def load_orders(self):
        for r in self.tree.get_children():
            self.tree.delete(r)

        with SessionLocal() as db:
            stmt = (
                select(Order, User, OrderStatus, PickupPoint)
                .join(User, Order.client_id == User.user_id)
                .join(OrderStatus, Order.status_id == OrderStatus.status_id)
                .join(PickupPoint, Order.pickup_point_id == PickupPoint.pickup_point_id)
                .order_by(Order.order_date.desc())
            )
            rows = db.execute(stmt).all()

            for order, user, status, pickup in rows:
                items_rows = db.execute(
                    select(OrderItem, Product)
                    .join(Product, OrderItem.product_id == Product.product_id)
                    .where(OrderItem.order_id == order.order_id)
                ).all()

                if items_rows:
                    items_str = ", ".join(
                        f"{product.article} x{item.quantity}"
                        for item, product in items_rows
                    )
                else:
                    items_str = "—"

                self.tree.insert(
                    "",
                    "end",
                    values=(
                        order.order_id,
                        order.order_number,
                        user.full_name,
                        status.name,
                        pickup.address,
                        order.order_date.strftime("%d.%m.%Y") if order.order_date else "",
                        order.delivery_date.strftime("%d.%m.%Y") if order.delivery_date else "",
                        items_str,
                    ),
                )

    def on_order_double_click(self, event):
        if not self.can_edit:
            return
        sel = self.tree.selection()
        if not sel:
            return
        item = self.tree.item(sel[0])
        order_id = int(item["values"][0])
        EditOrderWindow(self, order_id)

    def add_order(self):
        if not self.can_edit:
            return
        EditOrderWindow(self, None)

    def delete_order(self):
        if not self.can_edit:
            return
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Выбор", "Выберите заказ для удаления.")
            return

        item = self.tree.item(sel[0])
        order_id = int(item["values"][0])

        if not messagebox.askyesno("Подтверждение", "Удалить выбранный заказ?"):
            return

        with SessionLocal() as db:
            order = db.execute(
                select(Order).where(Order.order_id == order_id)
            ).scalar_one_or_none()
            if order is None:
                messagebox.showerror("Ошибка", "Заказ не найден.")
                return

            db.delete(order)  # order_items удалятся каскадно
            db.commit()

        self.load_orders()
        messagebox.showinfo("Успех", "Заказ удалён.")


# ========================= ОКНО РЕДАКТИРОВАНИЯ ЗАКАЗА =========================

class EditOrderWindow(tk.Toplevel):
    def __init__(self, parent: OrdersWindow, order_id: int | None):
        super().__init__(parent)
        self.parent = parent
        self.order_id = order_id  # None = новый заказ

        self.title("Редактирование заказа" if order_id else "Добавление заказа")
        self.geometry("750x550")
        self.resizable(True, True)

        self.client_map: dict[str, int] = {}
        self.status_map: dict[str, int] = {}
        self.pickup_map: dict[str, int] = {}
        self.products_map: dict[str, int] = {}

        # текущие позиции заказа
        self.current_items: list[dict] = []

        self.create_widgets()
        self.load_reference_data()

        if self.order_id is not None:
            self.load_order()

    def create_widgets(self):
        # шапка
        header = tk.Frame(self, bg=HEADER_BG, padx=10, pady=5)
        header.pack(side="top", fill="x")

        tk.Label(
            header,
            text="Редактирование заказа" if self.order_id else "Добавление заказа",
            bg=HEADER_BG,
            font=(FONT_FAMILY, 14, "bold")
        ).pack(side="left")

        ttk.Button(
            header,
            text="Закрыть",
            command=self.destroy,
            style="Accent.TButton"
        ).pack(side="right")

        # тело
        frame = ttk.Frame(self, padding=10)
        frame.pack(expand=True, fill="both")

        row = 0

        ttk.Label(frame, text="Клиент:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.client_combo = ttk.Combobox(frame, state="readonly", width=40)
        self.client_combo.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Статус:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.status_combo = ttk.Combobox(frame, state="readonly", width=40)
        self.status_combo.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Пункт выдачи:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.pickup_combo = ttk.Combobox(frame, state="readonly", width=40)
        self.pickup_combo.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Дата заказа (ДД.ММ.ГГГГ):", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.order_date_entry = ttk.Entry(frame, width=20)
        self.order_date_entry.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Дата выдачи (ДД.ММ.ГГГГ):", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.delivery_date_entry = ttk.Entry(frame, width=20)
        self.delivery_date_entry.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        ttk.Label(frame, text="Код выдачи:", font=(FONT_FAMILY, 11)).grid(
            row=row, column=0, sticky="e", pady=5
        )
        self.code_entry = ttk.Entry(frame, width=20)
        self.code_entry.grid(row=row, column=1, pady=5, sticky="w")
        row += 1

        # ---- Блок товаров ----
        items_frame = ttk.LabelFrame(frame, text="Товары в заказе", padding=10)
        items_frame.grid(row=row, column=0, columnspan=2, pady=10, sticky="nsew")
        frame.rowconfigure(row, weight=1)
        row += 1

        items_frame.columnconfigure(0, weight=1)
        items_frame.rowconfigure(1, weight=1)

        add_item_frame = ttk.Frame(items_frame)
        add_item_frame.grid(row=0, column=0, sticky="ew")

        ttk.Label(add_item_frame, text="Товар:", font=(FONT_FAMILY, 11)).pack(
            side="left"
        )
        self.product_combo = ttk.Combobox(add_item_frame, state="readonly", width=30)
        self.product_combo.pack(side="left", padx=5)

        ttk.Label(add_item_frame, text="Кол-во:", font=(FONT_FAMILY, 11)).pack(
            side="left"
        )
        self.qty_entry = ttk.Entry(add_item_frame, width=5)
        self.qty_entry.pack(side="left", padx=5)

        ttk.Button(
            add_item_frame,
            text="Добавить",
            command=self.add_item,
            style="Accent.TButton"
        ).pack(side="left", padx=5)

        self.items_tree = ttk.Treeview(
            items_frame,
            columns=("article", "name", "qty", "price", "discount"),
            show="headings",
            height=6,
        )
        self.items_tree.heading("article", text="Артикул")
        self.items_tree.heading("name", text="Наименование")
        self.items_tree.heading("qty", text="Кол-во")
        self.items_tree.heading("price", text="Цена")
        self.items_tree.heading("discount", text="Скидка, %")

        for col, w in zip(
            ("article", "name", "qty", "price", "discount"),
            (80, 220, 60, 80, 80),
        ):
            self.items_tree.column(col, width=w, anchor="w")

        self.items_tree.grid(row=1, column=0, sticky="nsew", pady=5)

        # ---- Кнопки сохранить/отмена ----
        btn2_frame = ttk.Frame(frame)
        btn2_frame.grid(row=row, column=0, columnspan=2, pady=10)

        ttk.Button(
            btn2_frame, text="Сохранить",
            command=self.save_order,
            style="Accent.TButton"
        ).pack(side="left", padx=5)

        ttk.Button(
            btn2_frame, text="Отмена",
            command=self.destroy,
            style="Accent.TButton"
        ).pack(side="left", padx=5)

    def load_reference_data(self):
        with SessionLocal() as db:
            users = (
                db.execute(select(User, Role).join(Role, User.role_id == Role.role_id))
                .all()
            )
            statuses = db.execute(select(OrderStatus)).scalars().all()
            pickups = db.execute(select(PickupPoint)).scalars().all()
            products = db.execute(select(Product)).scalars().all()

        self.client_map.clear()
        client_names: list[str] = []
        for user, role in users:
            rname = (role.name or "").strip().lower()
            if rname.startswith("клиент") or rname.startswith("client"):
                client_names.append(user.full_name)
                self.client_map[user.full_name] = user.user_id
        self.client_combo["values"] = client_names

        self.status_map.clear()
        s_names: list[str] = []
        for s in statuses:
            s_names.append(s.name)
            self.status_map[s.name] = s.status_id
        self.status_combo["values"] = s_names

        self.pickup_map.clear()
        p_names: list[str] = []
        for p in pickups:
            p_names.append(p.address)
            self.pickup_map[p.address] = p.pickup_point_id
        self.pickup_combo["values"] = p_names

        self.products_map.clear()
        pr_names: list[str] = []
        for p in products:
            caption = f"{p.article} - {p.name}"
            pr_names.append(caption)
            self.products_map[caption] = p.product_id
        self.product_combo["values"] = pr_names

    def load_order(self):
        with SessionLocal() as db:
            stmt = (
                select(Order, User, OrderStatus, PickupPoint)
                .join(User, Order.client_id == User.user_id)
                .join(OrderStatus, Order.status_id == OrderStatus.status_id)
                .join(PickupPoint, Order.pickup_point_id == PickupPoint.pickup_point_id)
                .where(Order.order_id == self.order_id)
            )
            row = db.execute(stmt).first()

            if row is None:
                messagebox.showerror("Ошибка", "Заказ не найден.")
                self.destroy()
                return

            order, user, status, pickup = row

            self.client_combo.set(user.full_name)
            self.status_combo.set(status.name)
            self.pickup_combo.set(pickup.address)

            self.order_date_entry.delete(0, tk.END)
            self.delivery_date_entry.delete(0, tk.END)
            self.code_entry.delete(0, tk.END)

            if order.order_date:
                self.order_date_entry.insert(0, order.order_date.strftime("%d.%m.%Y"))
            if order.delivery_date:
                self.delivery_date_entry.insert(0, order.delivery_date.strftime("%d.%m.%Y"))
            self.code_entry.insert(0, order.pickup_code)

            items_rows = db.execute(
                select(OrderItem, Product)
                .join(Product, OrderItem.product_id == Product.product_id)
                .where(OrderItem.order_id == order.order_id)
            ).all()

            self.current_items.clear()
            for item, product in items_rows:
                self.current_items.append(
                    {
                        "product_id": product.product_id,
                        "article": product.article,
                        "name": product.name,
                        "quantity": item.quantity,
                        "price": float(item.price),
                        "discount": float(item.discount or 0),
                    }
                )

        self.refresh_items_tree()

    def add_item(self):
        caption = self.product_combo.get()
        if not caption:
            messagebox.showwarning("Ошибка", "Выберите товар.")
            return

        qty_text = self.qty_entry.get().strip()
        if not qty_text:
            messagebox.showwarning("Ошибка", "Укажите количество.")
            return
        try:
            qty = int(qty_text)
            if qty <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("Ошибка", "Количество должно быть положительным целым.")
            return

        product_id = self.products_map.get(caption)
        if product_id is None:
            messagebox.showerror("Ошибка", "Товар не найден.")
            return

        with SessionLocal() as db:
            product = db.execute(
                select(Product).where(Product.product_id == product_id)
            ).scalar_one_or_none()

        if product is None:
            messagebox.showerror("Ошибка", "Товар не найден.")
            return

        # проверяем остаток на складе
        if product.stock_quantity is not None and qty > product.stock_quantity:
            messagebox.showwarning(
                "Недостаточно товара",
                f"На складе только {product.stock_quantity} шт.",
            )
            return

        self.current_items.append(
            {
                "product_id": product.product_id,
                "article": product.article,
                "name": product.name,
                "quantity": qty,
                "price": float(product.price),
                "discount": float(product.discount or 0),
            }
        )
        self.refresh_items_tree()

    def refresh_items_tree(self):
        for r in self.items_tree.get_children():
            self.items_tree.delete(r)

        for item in self.current_items:
            self.items_tree.insert(
                "",
                "end",
                values=(
                    item["article"],
                    item["name"],
                    item["quantity"],
                    f"{item['price']:.2f}",
                    f"{item['discount']:.0f}",
                ),
            )

    def parse_date(self, text: str) -> date | None:
        text = text.strip()
        if not text:
            return None
        try:
            d, m, y = map(int, text.split("."))
            return date(y, m, d)
        except Exception:
            return None

    def save_order(self):
        client_name = self.client_combo.get()
        status_name = self.status_combo.get()
        pickup_name = self.pickup_combo.get()
        order_date_text = self.order_date_entry.get().strip()
        delivery_date_text = self.delivery_date_entry.get().strip()
        code = self.code_entry.get().strip()

        if not client_name:
            messagebox.showwarning("Ошибка", "Выберите клиента.")
            return
        if not status_name:
            messagebox.showwarning("Ошибка", "Выберите статус.")
            return
        if not pickup_name:
            messagebox.showwarning("Ошибка", "Выберите пункт выдачи.")
            return
        if not order_date_text:
            messagebox.showwarning("Ошибка", "Укажите дату заказа.")
            return
        if not code:
            messagebox.showwarning("Ошибка", "Укажите код выдачи.")
            return

        o_date = self.parse_date(order_date_text)
        if o_date is None:
            messagebox.showwarning("Ошибка", "Неверный формат даты заказа (ДД.ММ.ГГГГ).")
            return

        d_date = None
        if delivery_date_text:
            d_date = self.parse_date(delivery_date_text)
            if d_date is None:
                messagebox.showwarning(
                    "Ошибка", "Неверный формат даты выдачи (ДД.ММ.ГГГГ)."
                )
                return
            if d_date < o_date:
                messagebox.showwarning(
                    "Ошибка", "Дата выдачи не может быть раньше даты заказа."
                )
                return

        # проверка кода — 3–6 цифр
        if not code.isdigit() or not (3 <= len(code) <= 6):
            messagebox.showwarning(
                "Ошибка",
                "Код выдачи должен содержать от 3 до 6 цифр.",
            )
            return

        if not self.current_items:
            messagebox.showwarning("Ошибка", "Добавьте хотя бы один товар в заказ.")
            return

        with SessionLocal() as db:
            client_id = self.client_map.get(client_name)
            if client_id is None:
                messagebox.showerror("Ошибка", "Клиент не найден.")
                return

            status_id = self.status_map.get(status_name)
            pickup_id = self.pickup_map.get(pickup_name)
            if status_id is None or pickup_id is None:
                messagebox.showerror("Ошибка", "Не найдены значения справочников.")
                return

            if self.order_id is None:
                max_id = db.execute(select(func.max(Order.order_id))).scalar() or 0
                order_number = str(max_id + 1)

                order = Order(
                    order_number=order_number,
                    client_id=client_id,
                    pickup_point_id=pickup_id,
                    order_date=o_date,
                    delivery_date=d_date,
                    pickup_code=code,
                    status_id=status_id,
                )
                db.add(order)
                db.flush()
                self.order_id = order.order_id
            else:
                order = db.execute(
                    select(Order).where(Order.order_id == self.order_id)
                ).scalar_one_or_none()

                if order is None:
                    messagebox.showerror("Ошибка", "Заказ не найден.")
                    return

                order.client_id = client_id
                order.status_id = status_id
                order.pickup_point_id = pickup_id
                order.order_date = o_date
                order.delivery_date = d_date
                order.pickup_code = code

                db.query(OrderItem).filter(OrderItem.order_id == order.order_id).delete()

            for item in self.current_items:
                db.add(
                    OrderItem(
                        order_id=self.order_id,
                        product_id=item["product_id"],
                        quantity=item["quantity"],
                        price=item["price"],
                        discount=item["discount"],
                    )
                )

            db.commit()

        self.parent.load_orders()
        messagebox.showinfo("Сохранено", "Заказ сохранён.")
        self.destroy()


# ========================= ТОЧКА ВХОДА =========================

if __name__ == "__main__":
    LoginWindow().mainloop()
