import sqlite3
from datetime import date, datetime, timedelta

from app.database import get_connection, initialize_database


SLOT_MINUTES = 30


def list_doctors():
    """Return all available doctors."""

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT
                doctor_id,
                doctor_name,
                department,
                available_from,
                available_to
            FROM doctors
            ORDER BY department, doctor_name
        """).fetchall()

    return [dict(row) for row in rows]


def check_doctor_availability(doctor_id, appointment_date):
    """Return available appointment slots for a doctor."""

    try:
        requested_date = date.fromisoformat(appointment_date)
    except (ValueError, TypeError):
        return {"error": "Invalid date. Use YYYY-MM-DD."}

    if requested_date < date.today():
        return {"error": "Cannot book appointments in the past."}

    with get_connection() as connection:

        doctor = connection.execute("""
            SELECT *
            FROM doctors
            WHERE doctor_id = ?
        """, (doctor_id,)).fetchone()

        if doctor is None:
            return {"error": "Doctor not found."}

        booked_rows = connection.execute("""
            SELECT appointment_time
            FROM appointments
            WHERE doctor_id = ?
              AND appointment_date = ?
              AND status = 'Booked'
        """, (doctor_id, appointment_date)).fetchall()

    booked_times = {
        row["appointment_time"]
        for row in booked_rows
    }

    start_time = datetime.strptime(
        doctor["available_from"], "%H:%M"
    )

    end_time = datetime.strptime(
        doctor["available_to"], "%H:%M"
    )

    available_slots = []

    current_time = start_time

    while current_time + timedelta(minutes=SLOT_MINUTES) <= end_time:

        slot = current_time.strftime("%H:%M")

        if slot not in booked_times:
            available_slots.append(slot)

        current_time += timedelta(minutes=SLOT_MINUTES)

    return {
        "doctor_id": doctor_id,
        "doctor_name": doctor["doctor_name"],
        "appointment_date": appointment_date,
        "available_slots": available_slots
    }


def book_appointment(
    patient_name,
    doctor_id,
    appointment_date,
    appointment_time,
    confirmed=False
):
    """Book an appointment after explicit confirmation."""

    if not confirmed:
        return {
            "error": "Patient confirmation is required before booking."
        }

    if not isinstance(patient_name, str) or not patient_name.strip():
        return {"error": "Patient name is required."}

    patient_name = patient_name.strip()

    availability = check_doctor_availability(
        doctor_id,
        appointment_date
    )

    if "error" in availability:
        return availability

    if appointment_time not in availability["available_slots"]:
        return {
            "error": "Selected appointment slot is unavailable."
        }

    with get_connection() as connection:

        try:
            connection.execute("BEGIN IMMEDIATE")

            # Recheck within the write transaction.
            existing = connection.execute("""
                SELECT appointment_id
                FROM appointments
                WHERE doctor_id = ?
                  AND appointment_date = ?
                  AND appointment_time = ?
            """, (
                doctor_id,
                appointment_date,
                appointment_time
            )).fetchone()

            if existing:
                return {
                    "error": "This appointment slot is already reserved."
                }

            cursor = connection.execute("""
                INSERT INTO appointments (
                    patient_name,
                    doctor_id,
                    appointment_date,
                    appointment_time,
                    status
                )
                VALUES (?, ?, ?, ?, 'Booked')
            """, (
                patient_name,
                doctor_id,
                appointment_date,
                appointment_time
            ))

            appointment_id = cursor.lastrowid

            token_number = f"OPD-{appointment_id:04d}"

            connection.execute("""
                INSERT INTO tokens (
                    appointment_id,
                    token_number,
                    status
                )
                VALUES (?, ?, 'Waiting')
            """, (
                appointment_id,
                token_number
            ))

            connection.commit()

        except sqlite3.IntegrityError:
            connection.rollback()
            return {
                "error": "Appointment could not be booked. Slot may be taken."
            }

    return {
        "success": True,
        "appointment_id": appointment_id,
        "patient_name": patient_name,
        "doctor_id": doctor_id,
        "appointment_date": appointment_date,
        "appointment_time": appointment_time,
        "token_number": token_number,
        "status": "Booked"
    }


def get_appointment(appointment_id):
    """Retrieve appointment and token details."""

    with get_connection() as connection:

        row = connection.execute("""
            SELECT
                a.appointment_id,
                a.patient_name,
                d.doctor_name,
                d.department,
                a.appointment_date,
                a.appointment_time,
                a.status AS appointment_status,
                t.token_number,
                t.status AS token_status
            FROM appointments a
            JOIN doctors d
                ON a.doctor_id = d.doctor_id
            LEFT JOIN tokens t
                ON a.appointment_id = t.appointment_id
            WHERE a.appointment_id = ?
        """, (appointment_id,)).fetchone()

    if row is None:
        return {"error": "Appointment not found."}

    return dict(row)


if __name__ == "__main__":

    initialize_database()

    print("\n=== AVAILABLE DOCTORS ===")

    for doctor in list_doctors():
        print(doctor)

    print("\n=== APPOINTMENT AVAILABILITY ===")

    tomorrow = (
        date.today() + timedelta(days=1)
    ).isoformat()

    availability = check_doctor_availability(
        doctor_id=1,
        appointment_date=tomorrow
    )

    print(availability)