import csv
import hashlib
from pathlib import Path
from datetime import datetime

from app.db import SessionLocal
from app.models import (
    Role,
    User,
    Unit,
    Category,
    Supplier,
    Manufacturer,
    Product,
    PickupPoint,
    OrderStatus,
    Order,
    OrderItem,
)
from sqlalchemy import select, delete



# -------- НАСТРОЙКА ПУТЕЙ -------- #

BASE_DIR = Path(__file__).resolve().parent
CSV_DIR = BASE_DIR / "IMPORT_CSV"          # папка с CSV

TOVAR_CSV = CSV_DIR / "Tovar.csv"
USERS_CSV = CSV_DIR / "user_import.csv"
ORDERS_CSV = CSV_DIR / "Заказ_import.csv"
PICKUP_POINTS_CSV = CSV_DIR / "Пункты выдачи_import.csv"


# -------- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ -------- #

def hash_password(password: str) -> str:
    return password



def parse_date(value: str):
    """Пробуем несколько форматов дат, включая M.D.YYYY."""
    value = (value or "").strip()
    if not value:
        return None

    formats = [
        "%m.%d.%Y",
        "%d.%m.%Y",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%Y-%m-%d",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Не удалось распарсить дату: {value}")


# -------- ПОЛНАЯ ОЧИСТКА ВСЕХ ДАННЫХ -------- #

def clear_all_data():
    """
    Полностью очищает ВСЕ таблицы от данных.
    Схему (таблицы, связи) НЕ трогаем.
    Порядок важен: сначала "дочерние" таблицы, потом "родительские".
    """
    with SessionLocal() as session:
        session.execute(delete(OrderItem))
        session.execute(delete(Order))
        session.execute(delete(Product))
        session.execute(delete(PickupPoint))
        session.execute(delete(User))
        session.execute(delete(Role))
        session.execute(delete(OrderStatus))
        session.execute(delete(Supplier))
        session.execute(delete(Manufacturer))
        session.execute(delete(Category))
        session.execute(delete(Unit))

        session.commit()
        print("Все данные в БД очищены.")


# -------- ИМПОРТ ПУНКТОВ ВЫДАЧИ -------- #

def import_pickup_points():
    """Импорт пунктов выдачи: каждая строка = один адрес."""
    with SessionLocal() as session, PICKUP_POINTS_CSV.open("r", encoding="utf-8-sig") as f:
        for line in f:
            address = line.strip()
            if not address:
                continue
            pp = PickupPoint(address=address)
            session.add(pp)

        session.commit()
        print("Импортированы пункты выдачи.")


# -------- ИМПОРТ РОЛЕЙ И ПОЛЬЗОВАТЕЛЕЙ -------- #

def import_users():
    with SessionLocal() as session, USERS_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        # ВАЖНО: разделитель ;  (как ты написал)
        reader = csv.DictReader(f, delimiter=";")

        roles_cache: dict[str, Role] = {}

        for row in reader:
            role_name = (row.get("Роль сотрудника") or "").strip()
            full_name = (row.get("ФИО") or "").strip()
            login = (row.get("Логин") or "").strip()
            password = (row.get("Пароль") or "").strip()

            if not login:
                continue

            role = roles_cache.get(role_name)
            if role is None:
                role = Role(name=role_name)
                session.add(role)
                session.flush()
                roles_cache[role_name] = role

            user = User(
                full_name=full_name or login,
                login=login,
                password_hash=hash_password(password or "12345"),
                role_id=role.role_id,
            )
            session.add(user)

        session.commit()
        print("Импортированы роли и пользователи.")


# -------- ИМПОРТ ТОВАРОВ И СПРАВОЧНИКОВ -------- #

def import_products():
    with SessionLocal() as session, TOVAR_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")

        suppliers_cache: dict[str, Supplier] = {}
        manufacturers_cache: dict[str, Manufacturer] = {}
        categories_cache: dict[str, Category] = {}
        units_cache: dict[str, Unit] = {}

        for row in reader:
            article = (row.get("Артикул") or "").strip()
            if not article:
                continue

            name = (row.get("Наименование товара") or "").strip()
            unit_name = (row.get("Единица измерения") or "").strip() or "шт"
            price_str = (row.get("Цена") or "").replace(",", ".").strip()
            supplier_name = (row.get("Поставщик") or "").strip()
            manufacturer_name = (row.get("Производитель") or "").strip()
            category_name = (row.get("Категория товара") or "").strip()
            discount_str = (row.get("Действующая скидка") or "").replace(",", ".").strip()
            stock_str = (row.get("Кол-во на складе") or "").strip()
            description = (row.get("Описание товара") or "").strip()
            photo_path = (row.get("Фото") or "").strip()

            try:
                price = float(price_str) if price_str else 0.0
            except ValueError:
                price = 0.0

            try:
                discount = float(discount_str) if discount_str else 0.0
            except ValueError:
                discount = 0.0

            try:
                stock_quantity = int(stock_str) if stock_str else 0
            except ValueError:
                stock_quantity = 0

            # Единица измерения
            unit = units_cache.get(unit_name)
            if unit is None:
                unit = Unit(name=unit_name)
                session.add(unit)
                session.flush()
                units_cache[unit_name] = unit

            # Поставщик
            supplier = suppliers_cache.get(supplier_name)
            if supplier is None:
                supplier = Supplier(name=supplier_name)
                session.add(supplier)
                session.flush()
                suppliers_cache[supplier_name] = supplier

            # Производитель
            manufacturer = manufacturers_cache.get(manufacturer_name)
            if manufacturer is None:
                manufacturer = Manufacturer(name=manufacturer_name)
                session.add(manufacturer)
                session.flush()
                manufacturers_cache[manufacturer_name] = manufacturer

            # Категория
            category = categories_cache.get(category_name)
            if category is None:
                category = Category(name=category_name)
                session.add(category)
                session.flush()
                categories_cache[category_name] = category

            product = Product(
                article=article,
                name=name,
                unit_id=unit.unit_id,
                price=price,
                supplier_id=supplier.supplier_id,
                manufacturer_id=manufacturer.manufacturer_id,
                category_id=category.category_id,
                discount=discount,
                stock_quantity=stock_quantity,
                description=description,
                photo_path=photo_path,
            )
            session.add(product)

        session.commit()
        print("Импортированы товары, категории, поставщики, производители, единицы измерения.")


# -------- ИМПОРТ ЗАКАЗОВ И ПОЗИЦИЙ -------- #

def import_orders():
    # читаем адреса ПВЗ по строкам (1-я строка = 1, 2-я = 2 и т.д.)
    pickup_addresses: list[str] = []
    with PICKUP_POINTS_CSV.open("r", encoding="utf-8-sig") as f_pp:
        for line in f_pp:
            addr = line.strip()
            if not addr:
                continue
            pickup_addresses.append(addr)

    with SessionLocal() as session, ORDERS_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")

        statuses_cache: dict[str, OrderStatus] = {}
        users_cache: dict[str, User] = {}
        pp_cache: dict[str, PickupPoint] = {}
        products_cache: dict[str, Product] = {}

        # роль "Клиент" для авто-пользователей
        client_role = session.execute(
            select(Role).where(Role.name == "Клиент")
        ).scalar_one_or_none()
        if client_role is None:
            client_role = Role(name="Клиент")
            session.add(client_role)
            session.flush()

        for row in reader:
            order_number = (row.get("Номер заказа") or "").strip()
            items_string = (row.get("Артикул заказа") or "").strip()
            order_date_raw = (row.get("Дата заказа") or "").strip()
            delivery_date_raw = (row.get("Дата доставки") or "").strip()
            pickup_idx_str = (row.get("Адрес пункта выдачи") or "").strip()
            client_full_name = (row.get("ФИО авторизированного клиента") or "").strip()
            pickup_code = (row.get("Код для получения") or "").strip()
            status_name = (row.get("Статус заказа") or "").strip()

            if not order_number:
                continue

            # --- Клиент ---
            cache_key = client_full_name or "___EMPTY_NAME___"
            user = users_cache.get(cache_key)
            if user is None:
                if client_full_name:
                    user = session.execute(
                        select(User).where(User.full_name == client_full_name)
                    ).scalar_one_or_none()
                else:
                    user = None

                if user is None:
                    # Авто-клиент, если не нашли в users
                    login_seed = client_full_name or ""
                    auto_login = "auto_" + hashlib.sha1(
                        login_seed.encode("utf-8")
                    ).hexdigest()[:10]

                    user = User(
                        full_name=client_full_name or "Неизвестный клиент",
                        login=auto_login,
                        password_hash=hash_password("12345"),
                        role_id=client_role.role_id,
                    )
                    session.add(user)
                    session.flush()

                users_cache[cache_key] = user

            # --- Пункт выдачи (индекс 1..N) ---
            pickup_address = ""
            pp = None
            if pickup_idx_str:
                try:
                    idx = int(pickup_idx_str) - 1
                    if 0 <= idx < len(pickup_addresses):
                        pickup_address = pickup_addresses[idx]
                except ValueError:
                    pass

            if pickup_address:
                pp = pp_cache.get(pickup_address)
                if pp is None:
                    pp = session.execute(
                        select(PickupPoint).where(PickupPoint.address == pickup_address)
                    ).scalar_one_or_none()
                    if pp is None:
                        pp = PickupPoint(address=pickup_address)
                        session.add(pp)
                        session.flush()
                    pp_cache[pickup_address] = pp

            # если так и не нашли ПВЗ – fallback
            if pp is None:
                pp = (
                    session.execute(
                        select(PickupPoint).order_by(PickupPoint.pickup_point_id)
                    )
                    .scalars()
                    .first()
                )
                if pp is None:
                    pp = PickupPoint(address="Неизвестный адрес")
                    session.add(pp)
                    session.flush()

            # --- Статус заказа ---
            status = statuses_cache.get(status_name)
            if status is None:
                status = session.execute(
                    select(OrderStatus).where(OrderStatus.name == status_name)
                ).scalar_one_or_none()
                if status is None:
                    status = OrderStatus(name=status_name)
                    session.add(status)
                    session.flush()
                statuses_cache[status_name] = status

            order_date = parse_date(order_date_raw)
            delivery_date = parse_date(delivery_date_raw)

            order = Order(
                order_number=order_number,
                client_id=user.user_id,
                pickup_point_id=pp.pickup_point_id,
                order_date=order_date,
                delivery_date=delivery_date,
                pickup_code=pickup_code,
                status_id=status.status_id,
            )
            session.add(order)
            session.flush()

            # --- Позиции заказа: "A112T4, 2, F635R4, 2" ---
            parts = [p.strip() for p in items_string.split(",") if p.strip()]
            for i in range(0, len(parts), 2):
                article = parts[i]
                qty = 1
                if i + 1 < len(parts):
                    try:
                        qty = int(parts[i + 1])
                    except ValueError:
                        qty = 1

                product = products_cache.get(article)
                if product is None:
                    product = session.execute(
                        select(Product).where(Product.article == article)
                    ).scalar_one_or_none()
                    if product is None:
                        print(f"ВНИМАНИЕ: товар с артикулом {article} не найден, строка заказа пропускается.")
                        continue
                    products_cache[article] = product

                item = OrderItem(
                    order_id=order.order_id,
                    product_id=product.product_id,
                    quantity=qty,
                    price=product.price,
                    discount=product.discount,
                )
                session.add(item)

        session.commit()
        print("Импортированы заказы и позиции заказов.")
if __name__ == "__main__":
    print("=== Очистка БД ===")
    clear_all_data()

    print("=== Импорт пунктов выдачи ===")
    import_pickup_points()

    print("=== Импорт пользователей ===")
    import_users()

    print("=== Импорт товаров ===")
    import_products()

    print("=== Импорт заказов ===")
    import_orders()

    print("=== ГОТОВО ===")
