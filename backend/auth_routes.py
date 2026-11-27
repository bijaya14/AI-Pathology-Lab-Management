
from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session
)

from backend.db import get_db_connection
from werkzeug.security import check_password_hash


auth_bp = Blueprint("auth", __name__)


# ==========================================
# LOGIN
# URL: /login
# ==========================================

@auth_bp.route("/login", methods=["GET", "POST"])
def login():

    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Please enter username and password.", "error")
            return render_template("login.html")

        conn = None
        cursor = None

        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("""
                SELECT
                    id,
                    username,
                    password_hash,
                    full_name,
                    role,
                    is_active
                FROM users
                WHERE username = %s
                LIMIT 1
            """, (username,))

            user = cursor.fetchone()

            if (
                user
                and user["is_active"] == 1
                and check_password_hash(user["password_hash"], password)
            ):
                session.clear()
                session["user_id"] = user["id"]
                session["username"] = user["username"]
                session["full_name"] = user["full_name"] or user["username"]
                session["role"] = user["role"] or "admin"

                flash("Login successful.", "success")

                next_page = request.args.get("next", "")

                # Only allow local application paths.
                if next_page.startswith("/") and not next_page.startswith("//"):
                    return redirect(next_page)

                return redirect(url_for("dashboard"))

            flash("Invalid username or password, or account is inactive.", "error")

        except Exception as e:
            print("LOGIN ERROR:", e)
            flash("Unable to log in. Check the server terminal.", "error")

        finally:
            if cursor:
                cursor.close()

            if conn and conn.is_connected():
                conn.close()

    return render_template("login.html")


# ==========================================
# LOGOUT
# URL: /logout
# ==========================================

@auth_bp.route("/logout", methods=["POST"])
def logout():

    session.clear()

    flash("You have been logged out successfully.", "success")

    return redirect(url_for("auth.login"))
