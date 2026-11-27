
from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash
)

from backend.db import get_db_connection
import math


report_bp = Blueprint("reports", __name__)


# ==========================================
# REPORT ENTRY AND VALIDATION
# URL: /reports
# ==========================================

@report_bp.route("/reports", methods=["GET", "POST"])
def report_entry():

    conn = None
    cursor = None
    error = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        if request.method == "POST":

            sample_id = request.form.get("sample_id", type=int)
            test_name = request.form.get("test_name", "").strip()
            unit = request.form.get("unit", "").strip()

            result_value = request.form.get("result_value", type=float)
            reference_min = request.form.get("reference_min", type=float)
            reference_max = request.form.get("reference_max", type=float)

            critical_min = request.form.get("critical_min", type=float)
            critical_max = request.form.get("critical_max", type=float)

            # ----------------------------------
            # 1. Mandatory field validation
            # ----------------------------------

            if (
                not sample_id
                or not test_name
                or result_value is None
                or reference_min is None
                or reference_max is None
            ):
                error = "Please complete all mandatory fields."

            # ----------------------------------
            # 2. Numeric validation
            # ----------------------------------

            elif not all(math.isfinite(value) for value in [
                result_value,
                reference_min,
                reference_max
            ]):
                error = "Result and reference values must be valid finite numbers."

            elif reference_min > reference_max:
                error = "Reference minimum cannot exceed reference maximum."

            elif (
                critical_min is not None
                and not math.isfinite(critical_min)
            ):
                error = "Critical minimum must be a valid number."

            elif (
                critical_max is not None
                and not math.isfinite(critical_max)
            ):
                error = "Critical maximum must be a valid number."

            elif (
                critical_min is not None
                and critical_max is not None
                and critical_min > critical_max
            ):
                error = "Critical minimum cannot exceed critical maximum."

            else:

                # ----------------------------------
                # 3. Verify sample
                # ----------------------------------

                cursor.execute("""
                    SELECT id, sample_code
                    FROM samples
                    WHERE id = %s
                """, (sample_id,))

                sample = cursor.fetchone()

                if not sample:
                    error = "Selected sample does not exist."

                else:

                    # ----------------------------------
                    # 4. Retrieve previous result
                    # for the same sample and test
                    # ----------------------------------

                    cursor.execute("""
                        SELECT result_value, unit
                        FROM reports
                        WHERE sample_id = %s
                          AND LOWER(TRIM(test_name)) =
                              LOWER(TRIM(%s))
                        ORDER BY id DESC
                        LIMIT 1
                    """, (sample_id, test_name))

                    previous_report = cursor.fetchone()

                    # ----------------------------------
                    # 5. Reference range validation
                    # ----------------------------------

                    flags = []

                    if (
                        result_value < reference_min
                        or result_value > reference_max
                    ):
                        flags.append(
                            "Outside configured reference range"
                        )

                    # ----------------------------------
                    # 6. Critical value validation
                    # ----------------------------------

                    if (
                        critical_min is not None
                        and result_value < critical_min
                    ):
                        flags.append(
                            "Below configured critical limit"
                        )

                    if (
                        critical_max is not None
                        and result_value > critical_max
                    ):
                        flags.append(
                            "Above configured critical limit"
                        )

                    validation_flags = (
                        "; ".join(flags) if flags else None
                    )

                    report_status = (
                        "Needs Review"
                        if flags
                        else "Pending Approval"
                    )

                    # ----------------------------------
                    # 7. Insert report
                    # ----------------------------------

                    cursor.execute("""
                        INSERT INTO reports (
                            sample_id,
                            test_name,
                            result_value,
                            unit,
                            reference_min,
                            reference_max,
                            critical_min,
                            critical_max,
                            validation_flags,
                            report_status
                        )
                        VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s
                        )
                    """, (
                        sample_id,
                        test_name,
                        result_value,
                        unit or None,
                        reference_min,
                        reference_max,
                        critical_min,
                        critical_max,
                        validation_flags,
                        report_status
                    ))

                    conn.commit()

                    flash(
                        "Report saved successfully for sample "
                        + sample["sample_code"]
                        + ". Status: "
                        + report_status,
                        "success"
                    )

                    return redirect(
                        url_for("reports.report_entry")
                    )

        # ----------------------------------
        # 8. Load samples for dropdown
        # ----------------------------------

        cursor.execute("""
            SELECT id, sample_code
            FROM samples
            ORDER BY id DESC
        """)

        samples = cursor.fetchall()

        # ----------------------------------
        # 9. Load all reports
        # ----------------------------------

        cursor.execute("""
            SELECT
                r.id,
                r.sample_id,
                s.sample_code,
                r.test_name,
                r.result_value,
                r.unit,
                r.reference_min,
                r.reference_max,
                r.critical_min,
                r.critical_max,
                r.validation_flags,
                r.report_status,
                r.approved_by,
                r.approved_at
            FROM reports r
            JOIN samples s
                ON s.id = r.sample_id
            ORDER BY r.id DESC
        """)

        reports = cursor.fetchall()

        # ----------------------------------
        # 10. Add historical comparison
        # ----------------------------------

        for report in reports:

            cursor.execute("""
                SELECT result_value, unit
                FROM reports
                WHERE sample_id = %s
                  AND LOWER(TRIM(test_name)) =
                      LOWER(TRIM(%s))
                  AND id < %s
                ORDER BY id DESC
                LIMIT 1
            """, (
                report["sample_id"],
                report["test_name"],
                report["id"]
            ))

            previous = cursor.fetchone()

            report["previous_result"] = (
                previous["result_value"] if previous else None
            )

            report["previous_unit"] = (
                previous["unit"] if previous else None
            )

        return render_template(
            "report.html",
            samples=samples,
            reports=reports,
            error=error
        )

    except Exception as e:

        if conn and conn.is_connected():
            conn.rollback()

        print("REPORT ENTRY ERROR:", e)

        return (
            "Unable to process report. "
            "Check the VS Code terminal for the error.",
            500
        )

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()


# ==========================================
# APPROVE REPORT
# URL: /reports/approve/<report_id>
# ==========================================

@report_bp.route(
    "/reports/approve/<int:report_id>",
    methods=["POST"]
)
def approve_report(report_id):

    conn = None
    cursor = None

    try:

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # ----------------------------------
        # 1. Retrieve report and patient
        # ----------------------------------

        cursor.execute("""
            SELECT
                r.id,
                r.validation_flags,
                r.report_status,
                s.patient_id,
                s.sample_code
            FROM reports r
            JOIN samples s
                ON s.id = r.sample_id
            WHERE r.id = %s
        """, (report_id,))

        report = cursor.fetchone()

        if not report:

            flash("Report not found.", "error")

            return redirect(
                url_for("reports.report_entry")
            )

        # ----------------------------------
        # 2. Check validation flags
        # ----------------------------------

        if report["validation_flags"]:

            flash(
                "This report has validation flags. "
                "Qualified laboratory review is required.",
                "error"
            )

            return redirect(
                url_for("reports.report_entry")
            )

        # ----------------------------------
        # 3. Check approval status
        # ----------------------------------

        if report["report_status"] != "Pending Approval":

            flash(
                "This report is not awaiting approval.",
                "error"
            )

            return redirect(
                url_for("reports.report_entry")
            )

        # ----------------------------------
        # 4. Approve report
        # ----------------------------------

        cursor.execute("""
            UPDATE reports
            SET
                report_status = 'Approved',
                approved_by = %s,
                approved_at = NOW()
            WHERE id = %s
              AND report_status = 'Pending Approval'
        """, (
            "Lab Staff (Demo)",
            report_id
        ))

        if cursor.rowcount != 1:

            conn.rollback()

            flash(
                "Report approval could not be completed.",
                "error"
            )

            return redirect(
                url_for("reports.report_entry")
            )

        # ----------------------------------
        # 5. Create patient notification
        # ----------------------------------

        cursor.execute("""
            INSERT INTO notifications (
                patient_id,
                message,
                is_read
            )
            VALUES (%s, %s, 0)
        """, (
            report["patient_id"],
            "Your laboratory report for sample "
            + report["sample_code"]
            + " is ready after approval."
        ))

        conn.commit()

        flash(
            "Report approved successfully. "
            "Report-ready notification created.",
            "success"
        )

        return redirect(
            url_for("reports.report_entry")
        )

    except Exception as e:

        if conn and conn.is_connected():
            conn.rollback()

        print("REPORT APPROVAL ERROR:", e)

        flash(
            "Unable to approve report. Check the terminal.",
            "error"
        )

        return redirect(
            url_for("reports.report_entry")
        )

    finally:

        if cursor:
            cursor.close()

        if conn and conn.is_connected():
            conn.close()
