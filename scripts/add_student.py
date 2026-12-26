"""
Create a student account (or reset a student's password) from the backend.

    python scripts/add_student.py

Students can also create their own account on the Student sign-in page.
"""

import getpass
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app_core.auth import create_user, hash_password, normalize_email  # noqa: E402
from app_core.database import create_all_tables, get_session_factory  # noqa: E402
from app_core.models import User, UserRole  # noqa: E402


def main() -> None:
    create_all_tables()
    session = get_session_factory()()
    try:
        email = input("Student email: ").strip()
        user = session.scalar(select(User).where(User.email == normalize_email(email)))
        name = None if user else input("Full name: ").strip()
        password = getpass.getpass("Password (min. 10 characters, typing is hidden): ")
        if getpass.getpass("Confirm password: ") != password:
            raise SystemExit("Passwords do not match. Nothing was changed.")
        if user:
            user.password_hash = hash_password(password)
            user.is_active = True
            session.commit()
            print(f"Password reset for {user.email}.")
        else:
            user = create_user(session, full_name=name, email=email, password=password,
                               role=UserRole.USER)
            print(f"Student account created for {user.email}.")
    except ValueError as error:
        raise SystemExit(f"Nothing was changed: {error}") from error
    finally:
        session.close()


if __name__ == "__main__":
    main()
