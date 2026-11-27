
from getpass import getpass
from backend.db import get_db_connection
from werkzeug.security import generate_password_hash


def create_admin():

    username = input("Enter admin username: ").strip()
    full_name = input("Enter admin full name: ").strip()

    if not username:
        print("Username cannot be empty.")
        return

    password = getpass("Enter admin password (minimum 8 characters): ")
    confirm_password = getpass("Confirm admin password: ")

    if len(password) < 8:
        print("Password must contain at least 8 characters.")
        return

    if password != confirm_password:
        print("Passwords do not match.")
        return

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO users
                (username, password_hash, full_name, role, is_active)
            VALUES (%s, %s, %s, %s, 1)
        """, (
            username,
            generate_password_hash(password),
            full_name or username,
            "admin"
        ))

        conn.commit()

        print("Administrator account created successfully.")

    except Exception as e:
        if conn:
            conn.rollback()

        print("ADMIN CREATION ERROR:", e)

    finally:
        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()


if __name__ == "__main__":
    create_admin()
