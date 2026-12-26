"""
Create a Campus AI Copilot administrator account.

Interactive:      python scripts/create_admin.py
                  If the email already has an account, you can promote it to
                  admin and set a new password (handy if you forgot it).
Non-interactive:  set ADMIN_NAME, ADMIN_EMAIL, ADMIN_PASSWORD environment
                  variables (used by Docker); does nothing if that email
                  already exists.
"""

import getpass
import os
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app_core.auth import create_user, hash_password, normalize_email  # noqa: E402
from app_core.database import create_all_tables, get_session_factory  # noqa: E402
from app_core.models import User, UserRole  # noqa: E402


def _ask_password() -> str:
    password = getpass.getpass("Password (minimum 10 characters, typing is hidden): ")
    if getpass.getpass("Confirm password: ") != password:
        raise SystemExit("Passwords do not match. Nothing was changed.")
    return password


def _find_user(session, email: str) -> User | None:
    return session.scalar(select(User).where(User.email == normalize_email(email)))


def main() -> None:
    create_all_tables()
    session = get_session_factory()()
    try:
        env_email = os.getenv("ADMIN_EMAIL")
        env_password = os.getenv("ADMIN_PASSWORD")
        if env_email and env_password:
            if _find_user(session, env_email):
                print(f"Account {env_email} already exists - nothing to do.")
                return
            admin = create_user(session, full_name=os.getenv("ADMIN_NAME", "Administrator"),
                                email=env_email, password=env_password, role=UserRole.ADMIN)
            print(f"Administrator account created for {admin.email}.")
            return

        print("Create a Campus AI Copilot administrator.")
        email = input("Email: ").strip()
        existing = _find_user(session, email)

        if existing:
            role = "an administrator" if existing.role == UserRole.ADMIN else "a student"
            print(f"An account for {existing.email} ({existing.full_name}) already exists "
                  f"and is {role}.")
            answer = input("Make it an administrator and set a new password? [y/N]: ").strip().lower()
            if answer not in {"y", "yes"}:
                print("Nothing was changed. Sign in with your existing password.")
                return
            existing.password_hash = hash_password(_ask_password())
            existing.role = UserRole.ADMIN
            existing.is_active = True
            session.commit()
            print(f"{existing.email} is now an administrator with the new password.")
            return

        full_name = input("Full name: ").strip()
        password = _ask_password()
        admin = create_user(session, full_name=full_name, email=email,
                            password=password, role=UserRole.ADMIN)
        print(f"Administrator account created for {admin.email}.")
    except ValueError as error:
        raise SystemExit(f"Nothing was changed: {error}") from error
    finally:
        session.close()


if __name__ == "__main__":
    main()
