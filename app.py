
import os

from flask import Flask, redirect, url_for, session, request

# Import existing blueprints
from backend.auth_routes import auth_bp
from backend.patient_routes import patient_bp
from backend.sample_routes import sample_bp
from backend.report_routes import report_bp
from backend.qr_routes import qr_bp
from backend.home_routes import home_bp
from backend.notification_routes import notification_bp


# ==========================================
# CREATE FLASK APPLICATION
# ==========================================

app = Flask(
    __name__,
    template_folder="frontend/templates",
    static_folder="frontend/static"
)

app.secret_key = os.getenv(
    "SECRET_KEY",
    "change-this-to-a-long-random-secret-key"
)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=False  # Use True after HTTPS deployment
)


# ==========================================
# REGISTER BLUEPRINTS
# ==========================================

app.register_blueprint(auth_bp)
app.register_blueprint(patient_bp)
app.register_blueprint(sample_bp)
app.register_blueprint(report_bp)
app.register_blueprint(qr_bp)
app.register_blueprint(home_bp)
app.register_blueprint(notification_bp)


# ==========================================
# LOGIN PROTECTION
# ==========================================

@app.before_request
def require_login():

    # Login page and static files are public.
    if request.endpoint in ("auth.login", "static"):
        return None

    # Let Flask handle unknown URLs normally.
    if request.endpoint is None:
        return None

    # All other registered routes require login.
    if not session.get("user_id"):
        return redirect(
            url_for(
                "auth.login",
                next=request.path
            )
        )


# ==========================================
# PREVENT BROWSER PAGE CACHING
# ==========================================

@app.after_request
def prevent_page_caching(response):

    response.headers["Cache-Control"] = (
        "no-store, no-cache, must-revalidate, max-age=0"
    )
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"

    return response


# ==========================================
# ROOT URL
# ==========================================

@app.route("/")
def home():

    if session.get("user_id"):
        return redirect(url_for("home.dashboard"))

    return redirect(url_for("auth.login"))


# ==========================================
# LOGIN REDIRECT ENDPOINT
# Used by auth_routes.py if it redirects to
# url_for("dashboard")
# ==========================================

@app.route("/dashboard-entry")
def dashboard():

    return redirect(url_for("home.dashboard"))


# ==========================================
# RUN APPLICATION
# ==========================================

if __name__ == "__main__":
    app.run(debug=True)
