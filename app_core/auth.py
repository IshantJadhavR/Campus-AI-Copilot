"""Password and user-account helpers for Campus AI Copilot."""

import re

import bcrypt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app_core.models import User, UserRole

MIN_PASSWORD_LENGTH = 10
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{2,30}$")


def normalize_email(email: str) -> str:
    return email.strip().lower()


def normalize_student_id(student_id: str | None) -> str | None:
    """'' / None -> None; otherwise validated and upper-cased (e.g. 'stu001' -> 'STU001')."""
    if student_id is None or not student_id.strip():
        return None
    clean = student_id.strip().upper()
    if not STUDENT_ID_PATTERN.fullmatch(clean):
        raise ValueError("Student ID may only contain letters, numbers, '-' and '_'.")
    return clean


def validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must contain at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password is too long. bcrypt accepts a maximum of 72 UTF-8 bytes.")


def hash_password(password: str) -> str:
    validate_password(password)
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_user(
    session: Session,
    *,
    full_name: str,
    email: str,
    password: str,
    role: UserRole = UserRole.USER,
    student_id: str | None = None,
) -> User:
    """Create an account after validating input and hashing its password."""
    clean_name = full_name.strip()
    clean_email = normalize_email(email)
    if not clean_name:
        raise ValueError("Full name is required.")
    if not EMAIL_PATTERN.fullmatch(clean_email):
        raise ValueError("Enter a valid email address.")
    if session.scalar(select(User).where(User.email == clean_email)):
        raise ValueError("An account already exists for this email address.")

    user = User(
        full_name=clean_name,
        email=clean_email,
        password_hash=hash_password(password),
        role=role,
        student_id=normalize_student_id(student_id),
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def authenticate_user(session: Session, email: str, password: str) -> User | None:
    """Return an active user only when the supplied password is correct."""
    user = session.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        return None
    return user


def change_password(session: Session, user: User, new_password: str) -> None:
    user.password_hash = hash_password(new_password)
    session.commit()
