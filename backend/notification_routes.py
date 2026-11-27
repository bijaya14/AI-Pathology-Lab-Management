
from flask import Blueprint, render_template, redirect, url_for, flash
from backend.db import get_db_connection

notification_bp = Blueprint("notifications", __name__)


# ---------------------------------------------
# 1. DISPLAY ALL NOTIFICATIONS
# ---------------------------------------------

@notification_bp.route("/notifications")
def notification_list():

    conn = None
    cursor = None
    notifications = []

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                n.id,
                n.patient_id,
                p.patient_code,
                p.full_name,
                n.message,
                n.sent_at,
                n.is_read
            FROM notifications n
            LEFT JOIN patients p
                ON n.patient_id = p.id
            ORDER BY n.sent_at DESC
        """)

        notifications = cursor.fetchall()

    except Exception as e:
        print("Notification Error:", e)
        flash("Unable to retrieve notifications.", "error")

    finally:
        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()

    return render_template(
        "notifications.html",
        notifications=notifications
    )


# ---------------------------------------------
# 2. MARK NOTIFICATION AS READ
# ---------------------------------------------

@notification_bp.route(
    "/notifications/read/<int:notification_id>",
    methods=["POST"]
)
def mark_as_read(notification_id):

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE notifications
            SET is_read = 1
            WHERE id = %s
        """, (notification_id,))

        conn.commit()

        if cursor.rowcount > 0:
            flash("Notification marked as read.", "success")
        else:
            flash("Notification not found.", "error")

    except Exception as e:
        if conn and conn.is_connected():
            conn.rollback()

        print("Mark Read Error:", e)
        flash("Unable to update notification.", "error")

    finally:
        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()

    return redirect(url_for("notifications.notification_list"))
