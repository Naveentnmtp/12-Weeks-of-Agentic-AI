import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "hospital.db"


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def initialize_database():
    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS doctors (
                doctor_id INTEGER PRIMARY KEY,
                doctor_name TEXT NOT NULL,
                department TEXT NOT NULL,
                available_from TEXT NOT NULL,
                available_to TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS appointments (
                appointment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_name TEXT NOT NULL,
                doctor_id INTEGER NOT NULL,
                appointment_date TEXT NOT NULL,
                appointment_time TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Booked',
                FOREIGN KEY (doctor_id)
                    REFERENCES doctors(doctor_id),
                UNIQUE (
                    doctor_id,
                    appointment_date,
                    appointment_time
                )
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS tokens (
                token_id INTEGER PRIMARY KEY AUTOINCREMENT,
                appointment_id INTEGER NOT NULL UNIQUE,
                token_number TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Waiting',
                FOREIGN KEY (appointment_id)
                    REFERENCES appointments(appointment_id)
            )
        """)

        doctors = [
            (1, "Dr. Kumar", "General Medicine", "09:00", "13:00"),
            (2, "Dr. Priya", "General Medicine", "14:00", "18:00"),
            (3, "Dr. Arun", "Orthopedics", "10:00", "14:00"),
            (4, "Dr. Meena", "Dermatology", "11:00", "16:00"),
        ]

        connection.executemany("""
            INSERT OR IGNORE INTO doctors (
                doctor_id,
                doctor_name,
                department,
                available_from,
                available_to
            )
            VALUES (?, ?, ?, ?, ?)
        """, doctors)

        connection.commit()


if __name__ == "__main__":
    initialize_database()
    print("Hospital database initialized successfully!")