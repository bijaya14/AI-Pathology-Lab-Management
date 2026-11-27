
from flask import Blueprint, render_template, request, redirect, url_for, flash
from backend.db import get_db_connection

home_bp = Blueprint("home", __name__)

DELAY_THRESHOLD_MINUTES = 120


# --------------------------------------------------
# COMMON DATABASE CLEANUP
# --------------------------------------------------
def close_db(cursor, conn):
    if cursor:
        cursor.close()

    if conn:
        try:
            if conn.is_connected():
                conn.close()
        except Exception:
            pass


# --------------------------------------------------
# MAIN DASHBOARD
# URL: /dashboard
# --------------------------------------------------
@home_bp.route("/dashboard")
def dashboard():

    conn = None
    cursor = None

    stats = {
        "patients": 0,
        "samples": 0,
        "reports": 0,
        "bookings": 0,
        "unread_notifications": 0,
        "delayed_samples": 0,
        "pending_samples": 0
    }

    recent_activity = []
    recent_notifications = []
    delayed_sample_list = []
    database_error = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Dashboard statistics
        queries = {
            "patients": "SELECT COUNT(*) AS total FROM patients",
            "samples": "SELECT COUNT(*) AS total FROM samples",
            "reports": "SELECT COUNT(*) AS total FROM reports",
            "bookings": "SELECT COUNT(*) AS total FROM bookings",

            "unread_notifications": """
                SELECT COUNT(*) AS total
                FROM notifications
                WHERE is_read = 0
            """,

            "pending_samples": """
                SELECT COUNT(*) AS total
                FROM samples
                WHERE status NOT IN (
                    'Reported',
                    'Testing Completed'
                )
            """
        }

        for key, sql in queries.items():
            cursor.execute(sql)
            result = cursor.fetchone()
            stats[key] = result["total"] if result else 0

        # Delayed sample count
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM (
                SELECT
                    s.id,
                    MAX(sh.event_time) AS last_movement
                FROM samples s
                LEFT JOIN sample_history sh
                    ON sh.sample_id = s.id
                WHERE s.status NOT IN (
                    'Reported',
                    'Testing Completed'
                )
                GROUP BY s.id
                HAVING last_movement IS NOT NULL
                   AND TIMESTAMPDIFF(
                       MINUTE,
                       last_movement,
                       NOW()
                   ) > %s
            ) AS delayed_records
        """, (DELAY_THRESHOLD_MINUTES,))

        result = cursor.fetchone()
        stats["delayed_samples"] = result["total"] if result else 0

        # Recent sample movement
        cursor.execute("""
            SELECT
                s.sample_code,
                p.full_name,
                sh.department,
                sh.status,
                sh.remarks,
                sh.event_time
            FROM sample_history sh
            JOIN samples s
                ON s.id = sh.sample_id
            JOIN patients p
                ON p.id = s.patient_id
            ORDER BY sh.event_time DESC, sh.id DESC
            LIMIT 8
        """)

        recent_activity = cursor.fetchall()

        # Recent notifications
        cursor.execute("""
            SELECT
                n.id,
                n.message,
                n.sent_at,
                n.is_read,
                p.patient_code,
                p.full_name
            FROM notifications n
            LEFT JOIN patients p
                ON p.id = n.patient_id
            ORDER BY n.sent_at DESC, n.id DESC
            LIMIT 8
        """)

        recent_notifications = cursor.fetchall()

        # Delayed sample details
        cursor.execute("""
            SELECT
                s.id AS sample_id,
                s.sample_code,
                p.full_name,
                s.sample_type,
                s.current_department,
                s.status,
                MAX(sh.event_time) AS last_movement,
                TIMESTAMPDIFF(
                    MINUTE,
                    MAX(sh.event_time),
                    NOW()
                ) AS waiting_minutes
            FROM samples s
            JOIN patients p
                ON p.id = s.patient_id
            JOIN sample_history sh
                ON sh.sample_id = s.id
            WHERE s.status NOT IN (
                'Reported',
                'Testing Completed'
            )
            GROUP BY
                s.id,
                s.sample_code,
                p.full_name,
                s.sample_type,
                s.current_department,
                s.status
            HAVING TIMESTAMPDIFF(
                MINUTE,
                MAX(sh.event_time),
                NOW()
            ) > %s
            ORDER BY waiting_minutes DESC
            LIMIT 5
        """, (DELAY_THRESHOLD_MINUTES,))

        delayed_sample_list = cursor.fetchall()

    except Exception as e:
        database_error = str(e)
        print("Dashboard Database Error:", e)

    finally:
        close_db(cursor, conn)

    # IMPORTANT:
    # Pass both stats dictionary and individual count variables.
    # The dashboard.html uses the individual variables.
    return render_template(
        "dashboard.html",

        stats=stats,

        total_patients=stats["patients"],
        total_samples=stats["samples"],
        total_reports=stats["reports"],
        total_bookings=stats["bookings"],

        recent_activity=recent_activity,
        recent_notifications=recent_notifications,
        delayed_sample_list=delayed_sample_list,

        delay_threshold=DELAY_THRESHOLD_MINUTES,
        database_error=database_error
    )


# --------------------------------------------------
# HOME SAMPLE COLLECTION BOOKING
# URL: /home-booking
# GET: Display booking form
# POST: Save booking and assign technician
# --------------------------------------------------
@home_bp.route("/home-booking", methods=["GET", "POST"])
def home_booking():

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        if request.method == "POST":

            patient_id = request.form.get(
                "patient_id", ""
            ).strip()

            address = request.form.get(
                "address", ""
            ).strip()

            area = request.form.get(
                "area", ""
            ).strip()

            appointment_time = request.form.get(
                "appointment_time", ""
            ).strip()

            if not all([
                patient_id,
                address,
                area,
                appointment_time
            ]):
                flash(
                    "Please fill in all booking details.",
                    "error"
                )
                return redirect(url_for("home.home_booking"))

            # Check whether patient exists
            cursor.execute("""
                SELECT id
                FROM patients
                WHERE id = %s
            """, (patient_id,))

            patient = cursor.fetchone()

            if not patient:
                flash(
                    "Selected patient was not found.",
                    "error"
                )
                return redirect(url_for("home.home_booking"))

            # Find an available technician in the selected area
            cursor.execute("""
                SELECT id, full_name
                FROM technicians
                WHERE available = 1
                  AND LOWER(TRIM(service_area)) = LOWER(TRIM(%s))
                ORDER BY id
                LIMIT 1
            """, (area,))

            technician = cursor.fetchone()

            if technician:
                technician_id = technician["id"]
                booking_status = "Assigned"
            else:
                technician_id = None
                booking_status = "Pending"

            # Convert HTML datetime-local format to MySQL format
            appointment_time = appointment_time.replace("T", " ")

            # Insert booking
            cursor.execute("""
                INSERT INTO bookings (
                    patient_id,
                    address,
                    area,
                    appointment_time,
                    technician_id,
                    booking_status
                )
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                patient_id,
                address,
                area,
                appointment_time,
                technician_id,
                booking_status
            ))

            booking_id = cursor.lastrowid

            # Create notification for patient
            if technician:
                message = (
                    "Your home collection booking is confirmed. "
                    "Technician assigned: "
                    + technician["full_name"]
                )
            else:
                message = (
                    "Your home collection booking has been received. "
                    "Technician assignment is pending."
                )

            cursor.execute("""
                INSERT INTO notifications (
                    patient_id,
                    message,
                    is_read
                )
                VALUES (%s, %s, 0)
            """, (patient_id, message))

            conn.commit()

            if technician:
                flash(
                    "Booking created successfully. Technician "
                    + technician["full_name"]
                    + " assigned. Booking ID: "
                    + str(booking_id),
                    "success"
                )
            else:
                flash(
                    "Booking created successfully, but no available "
                    "technician was found for this area. "
                    "Booking is Pending.",
                    "warning"
                )

            return redirect(url_for("home.home_bookings"))

        # Load patients for the booking form
        cursor.execute("""
            SELECT id, patient_code, full_name, phone
            FROM patients
            ORDER BY full_name
        """)

        patients = cursor.fetchall()

        # Load technician information
        cursor.execute("""
            SELECT id, full_name, service_area, available
            FROM technicians
            ORDER BY full_name
        """)

        technicians = cursor.fetchall()

        return render_template(
            "home_booking.html",
            patients=patients,
            technicians=technicians
        )

    except Exception as e:
        if conn:
            conn.rollback()

        print("Home Booking Error:", e)

        flash(
            "Unable to process booking: " + str(e),
            "error"
        )

        return redirect(url_for("home.home_booking"))

    finally:
        close_db(cursor, conn)


# --------------------------------------------------
# HOME BOOKING MANAGEMENT
# URL: /home-bookings
# --------------------------------------------------
@home_bp.route("/home-bookings")
def home_bookings():

    conn = None
    cursor = None
    bookings = []

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                b.id,
                b.patient_id,
                p.patient_code,
                p.full_name,
                p.phone,
                b.address,
                b.area,
                b.appointment_time,
                b.booking_status,
                b.technician_id,
                t.full_name AS technician_name,
                t.phone AS technician_phone,
                b.created_at
            FROM bookings b
            JOIN patients p
                ON p.id = b.patient_id
            LEFT JOIN technicians t
                ON t.id = b.technician_id
            ORDER BY b.appointment_time DESC, b.id DESC
        """)

        bookings = cursor.fetchall()

    except Exception as e:
        print("Home Booking List Error:", e)

        flash(
            "Unable to load bookings: " + str(e),
            "error"
        )

    finally:
        close_db(cursor, conn)

    return render_template(
        "booking_list.html",
        bookings=bookings
    )


# --------------------------------------------------
# UPDATE HOME BOOKING STATUS
# URL: /home-bookings/update/<booking_id>
# --------------------------------------------------
@home_bp.route(
    "/home-bookings/update/<int:booking_id>",
    methods=["POST"],
    endpoint="update_booking_status"
)
def update_home_booking(booking_id):

    conn = None
    cursor = None

    allowed_statuses = [
        "Pending",
        "Assigned",
        "Collected",
        "Completed",
        "Cancelled"
    ]

    try:
        new_status = request.form.get(
            "booking_status", ""
        ).strip()

        if new_status not in allowed_statuses:
            flash(
                "Invalid booking status.",
                "error"
            )
            return redirect(url_for("home.home_bookings"))

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT id
            FROM bookings
            WHERE id = %s
        """, (booking_id,))

        booking = cursor.fetchone()

        if not booking:
            flash(
                "Booking not found.",
                "error"
            )
            return redirect(url_for("home.home_bookings"))

        cursor.execute("""
            UPDATE bookings
            SET booking_status = %s
            WHERE id = %s
        """, (new_status, booking_id))

        conn.commit()

        flash(
            "Booking status updated successfully.",
            "success"
        )

    except Exception as e:
        if conn:
            conn.rollback()

        print("Booking Status Update Error:", e)

        flash(
            "Unable to update booking: " + str(e),
            "error"
        )

    finally:
        close_db(cursor, conn)

    return redirect(url_for("home.home_bookings"))


# --------------------------------------------------
# SAMPLE DELAY ALERTS
# URL: /sample-delay-alerts
# --------------------------------------------------
@home_bp.route("/sample-delay-alerts")
def sample_delay_alerts():

    conn = None
    cursor = None
    delayed_samples = []

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                s.id AS sample_id,
                s.sample_code,
                p.patient_code,
                p.full_name,
                s.sample_type,
                s.current_department,
                s.status,
                MAX(sh.event_time) AS last_movement,
                TIMESTAMPDIFF(
                    MINUTE,
                    MAX(sh.event_time),
                    NOW()
                ) AS waiting_minutes
            FROM samples s
            JOIN patients p
                ON p.id = s.patient_id
            JOIN sample_history sh
                ON sh.sample_id = s.id
            WHERE s.status NOT IN (
                'Reported',
                'Testing Completed'
            )
            GROUP BY
                s.id,
                s.sample_code,
                p.patient_code,
                p.full_name,
                s.sample_type,
                s.current_department,
                s.status
            HAVING TIMESTAMPDIFF(
                MINUTE,
                MAX(sh.event_time),
                NOW()
            ) > %s
            ORDER BY waiting_minutes DESC
        """, (DELAY_THRESHOLD_MINUTES,))

        delayed_samples = cursor.fetchall()

    except Exception as e:
        print("SAMPLE DELAY ALERT ERROR:", e)

        flash(
            "Unable to load sample delay alerts.",
            "error"
        )

    finally:
        close_db(cursor, conn)

    return render_template(
        "sample_delay_alerts.html",
        delayed_samples=delayed_samples,
        delayed_sample_list=delayed_samples,
        delay_threshold=DELAY_THRESHOLD_MINUTES
    )
