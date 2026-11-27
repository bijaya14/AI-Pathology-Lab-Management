from flask import Blueprint, render_template, request, redirect, url_for, flash
from backend.db import get_db_connection
from datetime import datetime



from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash
)

from backend.db import get_db_connection
from datetime import datetime


# Create Patient Blueprint
patient_bp = Blueprint("patients", __name__)


# ==========================================
# 1. PATIENT REGISTRATION
# URL: /patients
# ==========================================

@patient_bp.route("/patients", methods=["GET", "POST"])
def register_patient():

    if request.method == "POST":

        # Read patient details from HTML form
        # Supports old and new HTML field names
        patient_name = (
            request.form.get("patient_name")
            or request.form.get("full_name")
            or request.form.get("name")
            or ""
        ).strip()

        phone = request.form.get("phone", "").strip()

        # Validate patient name
        if not patient_name:
            flash("Patient name is required.", "error")
            return redirect(url_for("patients.register_patient"))

        # Validate phone number
        if not phone.isdigit() or len(phone) != 10:
            flash("Please enter a valid 10-digit phone number.", "error")
            return redirect(url_for("patients.register_patient"))

        conn = None
        cursor = None

        try:
            conn = get_db_connection()
            cursor = conn.cursor()

            # Generate unique patient code
            patient_code = "PAT" + datetime.now().strftime(
                "%Y%m%d%H%M%S%f"
            )

            # Insert patient into MySQL
            sql = """
                INSERT INTO patients
                (patient_code, full_name, phone)
                VALUES (%s, %s, %s)
            """

            values = (
                patient_code,
                patient_name,
                phone
            )

            cursor.execute(sql, values)

            # Save changes
            conn.commit()

            flash(
                f"Patient registered successfully! Patient Code: {patient_code}",
                "success"
            )

        except Exception as e:

            if conn:
                conn.rollback()

            print("PATIENT REGISTRATION ERROR:", e)

            flash(
                "Unable to register patient. Please check the server terminal.",
                "error"
            )

        finally:

            if cursor:
                cursor.close()

            if conn and conn.is_connected():
                conn.close()

        return redirect(url_for("patients.register_patient"))

    return render_template("patient.html")


# ==========================================
# 2. VIEW ALL REGISTERED PATIENTS
# URL: /patient-list
# URL: /patients/list
# ==========================================

@patient_bp.route("/patient-list", methods=["GET"])
@patient_bp.route("/patients/list", methods=["GET"])
def view_patients():

    conn = None
    cursor = None

    try:
        conn = get_db_connection()

        cursor = conn.cursor(dictionary=True)

        sql = """
            SELECT
                id,
                patient_code,
                full_name,
                phone,
                created_at
            FROM patients
            ORDER BY id DESC
        """

        cursor.execute(sql)

        patients = cursor.fetchall()

        return render_template(
            "patient_list.html",
            patients=patients
        )

    except Exception as e:

        print("PATIENT LIST ERROR:", e)

        flash("Unable to retrieve patient records.", "error")

        return redirect(url_for("patients.register_patient"))

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()
