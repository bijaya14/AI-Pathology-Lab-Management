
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
from pathlib import Path
import qrcode


# ==========================================
# CREATE SAMPLE BLUEPRINT
# ==========================================

sample_bp = Blueprint("samples", __name__)


# ==========================================
# QR CODE DIRECTORY
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

QR_FOLDER = BASE_DIR / "frontend" / "static" / "qr"

QR_FOLDER.mkdir(parents=True, exist_ok=True)


# ==========================================
# SAMPLE STATUS WORKFLOW
# ==========================================

STATUS_WORKFLOW = {
    "Collected": {
        "next_status": "Received",
        "department": "Sample Receiving"
    },

    "Received": {
        "next_status": "In Testing",
        "department": "Hematology"
    },

    "In Testing": {
        "next_status": "Testing Completed",
        "department": "Hematology"
    },

    "Testing Completed": {
        "next_status": "Reported",
        "department": "Reporting"
    }
}


# ==========================================
# DATABASE CLEANUP
# ==========================================

def close_db(cursor, conn):

    if cursor:
        cursor.close()

    if conn:
        try:
            if conn.is_connected():
                conn.close()
        except Exception:
            pass


# ==========================================
# SAMPLE HOME
# URL: /samples
# ==========================================

@sample_bp.route("/samples")
@sample_bp.route("/samples/")
def samples_home():

    return redirect(
        url_for("samples.sample_tracking")
    )


# ==========================================
# SAMPLE REGISTRATION
# URL: /samples/register
# Supports patient_id from home booking
# ==========================================

@sample_bp.route(
    "/samples/register",
    methods=["GET", "POST"]
)
def register_sample():

    conn = None
    cursor = None

    patients = []
    message = None
    error = None
    sample_code = None
    qr_filename = None

    # Read patient ID passed from Booking Management
    preselected_patient_id = request.args.get(
        "patient_id",
        default=None,
        type=int
    )

    if request.method == "POST":

        preselected_patient_id = request.form.get(
            "patient_id",
            default=None,
            type=int
        )

    try:

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Load patients
        cursor.execute("""
            SELECT
                id,
                patient_code,
                full_name,
                phone
            FROM patients
            ORDER BY id DESC
        """)

        patients = cursor.fetchall()

        if request.method == "POST":

            patient_id = request.form.get(
                "patient_id",
                type=int
            )

            sample_type = request.form.get(
                "sample_type",
                ""
            ).strip()

            preselected_patient_id = patient_id

            # Validate input
            if not patient_id or not sample_type:

                error = "Please select a patient and sample type."

            else:

                # Verify patient exists
                cursor.execute("""
                    SELECT id
                    FROM patients
                    WHERE id = %s
                """, (patient_id,))

                patient = cursor.fetchone()

                if not patient:

                    error = "Selected patient does not exist."

                else:

                    # Generate unique sample code
                    sample_code = (
                        "SAM" +
                        datetime.now().strftime("%Y%m%d%H%M%S%f")
                    )

                    department = "Collection"
                    status = "Collected"

                    # Insert sample
                    cursor.execute("""
                        INSERT INTO samples (
                            sample_code,
                            patient_id,
                            sample_type,
                            current_department,
                            status
                        )
                        VALUES (%s, %s, %s, %s, %s)
                    """, (
                        sample_code,
                        patient_id,
                        sample_type,
                        department,
                        status
                    ))

                    sample_id = cursor.lastrowid

                    # Insert initial movement history
                    cursor.execute("""
                        INSERT INTO sample_history (
                            sample_id,
                            department,
                            status,
                            remarks,
                            event_time
                        )
                        VALUES (%s, %s, %s, %s, NOW())
                    """, (
                        sample_id,
                        department,
                        status,
                        "Sample registered and collected"
                    ))

                    # Generate QR code
                    qr = qrcode.make(sample_code)

                    qr_filename = f"{sample_code}.png"
                    qr_path = QR_FOLDER / qr_filename

                    qr.save(str(qr_path))

                    # Save database changes
                    conn.commit()

                    message = (
                        "Sample registered successfully!"
                    )

        return render_template(
            "sample.html",
            patients=patients,
            preselected_patient_id=preselected_patient_id,
            message=message,
            error=error,
            sample_code=sample_code,
            qr_filename=qr_filename
        )

    except Exception as e:

        if conn:
            conn.rollback()

        print("SAMPLE REGISTRATION ERROR:", e)

        error = (
            "Unable to register sample. "
            "Check the VS Code terminal for details."
        )

        return render_template(
            "sample.html",
            patients=patients,
            preselected_patient_id=preselected_patient_id,
            message=None,
            error=error,
            sample_code=None,
            qr_filename=None
        )

    finally:

        close_db(cursor, conn)


# ==========================================
# SAMPLE DETAILS
# URL: /samples/details/<sample_code>
# ==========================================

@sample_bp.route(
    "/samples/details/<sample_code>",
    methods=["GET"]
)
def sample_details(sample_code):

    conn = None
    cursor = None

    try:

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Retrieve sample and patient details
        cursor.execute("""
            SELECT
                s.id,
                s.sample_code,
                s.sample_type,
                s.current_department,
                s.status,
                p.patient_code,
                p.full_name,
                p.phone
            FROM samples s
            JOIN patients p
                ON p.id = s.patient_id
            WHERE s.sample_code = %s
        """, (sample_code,))

        sample = cursor.fetchone()

        if not sample:

            flash("Sample not found.", "error")

            return redirect(
                url_for("samples.sample_tracking")
            )

        # Retrieve movement history
        cursor.execute("""
            SELECT
                department,
                status,
                remarks,
                event_time
            FROM sample_history
            WHERE sample_id = %s
            ORDER BY event_time ASC, id ASC
        """, (sample["id"],))

        history = cursor.fetchall()

        return render_template(
            "sample_details.html",
            sample=sample,
            history=history
        )

    except Exception as e:

        print("SAMPLE DETAILS ERROR:", e)

        flash(
            "Unable to retrieve sample details.",
            "error"
        )

        return redirect(
            url_for("samples.sample_tracking")
        )

    finally:

        close_db(cursor, conn)


# ==========================================
# SAMPLE STATUS MANAGEMENT
# URL: /samples/status/<sample_code>
# ==========================================

@sample_bp.route(
    "/samples/status/<sample_code>",
    methods=["GET", "POST"]
)
def update_sample_status(sample_code):

    conn = None
    cursor = None

    sample = None
    statuses = []
    message = None
    error = None

    try:

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                id,
                sample_code,
                sample_type,
                current_department,
                status
            FROM samples
            WHERE sample_code = %s
        """, (sample_code,))

        sample = cursor.fetchone()

        if not sample:

            flash("Sample not found.", "error")

            return redirect(
                url_for("samples.sample_tracking")
            )

        current_status = sample["status"]
        workflow = STATUS_WORKFLOW.get(current_status)

        if workflow:
            statuses = [workflow["next_status"]]

        if request.method == "POST":

            new_status = request.form.get(
                "status",
                ""
            ).strip()

            if not workflow:

                error = (
                    "This sample has already completed "
                    "its tracking workflow."
                )

            elif new_status != workflow["next_status"]:

                error = "Invalid status transition."

            else:

                new_department = workflow["department"]

                # Update sample
                cursor.execute("""
                    UPDATE samples
                    SET
                        status = %s,
                        current_department = %s
                    WHERE id = %s
                """, (
                    new_status,
                    new_department,
                    sample["id"]
                ))

                # Insert movement history
                cursor.execute("""
                    INSERT INTO sample_history (
                        sample_id,
                        department,
                        status,
                        remarks,
                        event_time
                    )
                    VALUES (%s, %s, %s, %s, NOW())
                """, (
                    sample["id"],
                    new_department,
                    new_status,
                    f"Sample status updated to {new_status}"
                ))

                conn.commit()

                message = (
                    f"Sample status successfully updated "
                    f"to {new_status}."
                )

                sample["status"] = new_status
                sample["current_department"] = new_department

                next_workflow = STATUS_WORKFLOW.get(new_status)

                if next_workflow:
                    statuses = [
                        next_workflow["next_status"]
                    ]
                else:
                    statuses = []

        return render_template(
            "sample_status.html",
            sample=sample,
            statuses=statuses,
            message=message,
            error=error
        )

    except Exception as e:

        if conn:
            conn.rollback()

        print("SAMPLE STATUS UPDATE ERROR:", e)

        return (
            "Unable to update sample status. "
            "Check the VS Code terminal for details.",
            500
        )

    finally:

        close_db(cursor, conn)


# ==========================================
# SAMPLE TRACKING
# URL: /samples/tracking
# URL: /sample-tracking
# ==========================================

@sample_bp.route(
    "/samples/tracking",
    methods=["GET"]
)
@sample_bp.route(
    "/sample-tracking",
    methods=["GET"]
)
def sample_tracking():

    conn = None
    cursor = None

    try:

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                s.id,
                s.sample_code,
                s.sample_type,
                s.current_department,
                s.status,
                p.patient_code,
                p.full_name,
                p.phone
            FROM samples s
            JOIN patients p
                ON p.id = s.patient_id
            ORDER BY s.id DESC
        """)

        samples = cursor.fetchall()

        return render_template(
            "sample_tracking.html",
            samples=samples
        )

    except Exception as e:

        print("SAMPLE TRACKING ERROR:", e)

        flash(
            "Unable to load sample records.",
            "error"
        )

        return redirect(
            url_for("samples.register_sample")
        )

    finally:

        close_db(cursor, conn)
