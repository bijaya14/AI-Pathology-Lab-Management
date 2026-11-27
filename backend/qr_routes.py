
from flask import Blueprint, render_template, request, jsonify
from backend.db import get_db_connection

# Create QR Scanner Blueprint
qr_bp = Blueprint("qr", __name__)


# ------------------------------------------
# 1. DISPLAY QR SCANNER PAGE
# ------------------------------------------

@qr_bp.route("/qr-scanner")
def scan_page():

    return render_template("qr_scanner.html")


# ------------------------------------------
# 2. RETRIEVE SAMPLE DETAILS USING QR CODE
# ------------------------------------------

@qr_bp.route("/qr-lookup", methods=["POST"])
def lookup_sample():

    conn = None
    cursor = None

    try:

        data = request.get_json(silent=True) or {}

        sample_code = str(
            data.get("sample_code") or ""
        ).strip()

        if not sample_code:

            return jsonify({
                "success": False,
                "message": "Sample code is required."
            }), 400

        # Connect to MySQL
        conn = get_db_connection()

        cursor = conn.cursor(dictionary=True)

        # Retrieve sample and patient details
        cursor.execute("""
            SELECT
                p.patient_code,
                p.full_name,
                s.sample_code,
                s.sample_type,
                s.current_department,
                s.status

            FROM samples s

            JOIN patients p
                ON s.patient_id = p.id

            WHERE s.sample_code = %s
        """, (sample_code,))

        sample = cursor.fetchone()

        # Check whether sample exists
        if not sample:

            return jsonify({
                "success": False,
                "message": "Sample not found."
            }), 404

        # Return sample information
        return jsonify({
            "success": True,
            "message": "Sample details retrieved successfully!",
            "sample": sample
        })

    except Exception as e:

        print("QR Lookup Error:", e)

        return jsonify({
            "success": False,
            "message": "Unable to retrieve sample details."
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()
