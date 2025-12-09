from __future__ import annotations

from typing import Optional, Dict, Any

from sqlalchemy import select

from .db import SessionLocal
from .models import User, Role


def auth_user(login: str, password: str) -> Optional[Dict[str, Any]]:
    """
    Авторизация пользователя БЕЗ хэширования пароля.
    Возвращает словарь с user_info или None.
    """

    login = (login or "").strip()
    password = (password or "").strip()

    if not login or not password:
        return None

    with SessionLocal() as session:
        stmt = (
            select(User)
            .join(Role, Role.role_id == User.role_id)
            .where(User.login == login)
            .where(User.password_hash == password)
        )
        user = session.execute(stmt).scalar_one_or_none()

        if not user:
            return None

        return {
            "user_id": user.user_id,
            "login": user.login,
            "full_name": user.full_name,
            "role": user.role.name,
        }



def normalize_role(role: str | None) -> str:
    """Приводит роли к единому формату."""
    if not role:
        return ""
    return role.strip().lower()


def is_admin(user_info: Dict[str, Any] | None) -> bool:
    r = normalize_role(user_info.get("role") if user_info else None)
    return r in ("администратор", "admin")


def is_manager(user_info: Dict[str, Any] | None) -> bool:
    r = normalize_role(user_info.get("role") if user_info else None)
    return r in ("менеджер", "manager")


def is_client(user_info: Dict[str, Any] | None) -> bool:
    r = normalize_role(user_info.get("role") if user_info else None)
    return r in ("клиент", "client")


def is_guest(user_info: Dict[str, Any] | None) -> bool:
    r = normalize_role(user_info.get("role") if user_info else None)
    return r in ("гость", "guest")
