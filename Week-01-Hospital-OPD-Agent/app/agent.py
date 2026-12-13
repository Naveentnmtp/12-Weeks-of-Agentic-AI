from datetime import date, timedelta

from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_ollama import ChatOllama

from app.database import initialize_database
from app.tools import (
    list_doctors,
    check_doctor_availability,
    book_appointment,
    get_appointment,
)


# ==========================================
# TOOL 1: SEARCH DOCTORS
# ==========================================

@tool
def search_doctors(department: str) -> list:
    """Search doctors by hospital department."""

    doctors = list_doctors()

    return [
        doctor
        for doctor in doctors
        if doctor["department"].strip().lower()
        == department.strip().lower()
    ]


# ==========================================
# TOOL 2: CHECK APPOINTMENT SLOTS
# ==========================================

@tool
def check_appointment_slots(
    doctor_id: int,
    appointment_date: str
) -> dict:
    """Check available appointment slots.

    Args:
        doctor_id: Doctor ID.
        appointment_date: Date in YYYY-MM-DD format.
    """

    return check_doctor_availability(
        doctor_id=doctor_id,
        appointment_date=appointment_date,
    )


# ==========================================
# INITIALIZE AI MODEL
# ==========================================

model = ChatOllama(
    model="qwen2.5:1.5b",
    temperature=0,
)


# ==========================================
# CREATE AGENT
# ==========================================

agent = create_agent(
    model=model,
    tools=[
        search_doctors,
        check_appointment_slots,
    ],
    system_prompt="""
You are a Hospital OPD Appointment Assistant.

Your responsibilities:

1. Help patients find doctors.
2. Check appointment availability.
3. Explain available appointment slots.
4. Use tools for actual hospital information.
5. Never invent doctors or available slots.
6. Never claim an appointment is booked.
7. Never provide medical diagnoses.

Booking is handled separately by Python
after explicit patient confirmation.
""",
)


# ==========================================
# PATIENT CONFIRMATION WORKFLOW
# ==========================================

class HospitalBookingSession:

    def __init__(self):
        self.pending_appointment = None
        self.last_booking = None

    def prepare_booking(
        self,
        patient_name,
        doctor_id,
        appointment_date,
        appointment_time
    ):

        if not isinstance(patient_name, str) or not patient_name.strip():
            return {"error": "Patient name is required."}

        availability = check_doctor_availability(
            doctor_id=doctor_id,
            appointment_date=appointment_date,
        )

        if "error" in availability:
            return availability

        if appointment_time not in availability["available_slots"]:
            return {
                "error": "Selected appointment slot is unavailable."
            }

        self.pending_appointment = {
            "patient_name": patient_name.strip(),
            "doctor_id": doctor_id,
            "doctor_name": availability["doctor_name"],
            "appointment_date": appointment_date,
            "appointment_time": appointment_time,
        }

        return {
            "status": "Awaiting confirmation",
            "appointment": self.pending_appointment,
        }

    def confirm_booking(self, patient_response):

        if self.pending_appointment is None:
            return {
                "error": "No appointment is awaiting confirmation."
            }

        response = patient_response.strip().upper()

        if response in ("NO", "CANCEL"):
            self.pending_appointment = None

            return {
                "status": "Cancelled",
                "message": "Booking request cancelled."
            }

        if response not in ("YES", "CONFIRM"):
            return {
                "status": "Awaiting confirmation",
                "message": "Please type YES or NO."
            }

        appointment = self.pending_appointment

        # Consume the pending request before attempting
        # booking to prevent repeated confirmations.
        self.pending_appointment = None

        result = book_appointment(
            patient_name=appointment["patient_name"],
            doctor_id=appointment["doctor_id"],
            appointment_date=appointment["appointment_date"],
            appointment_time=appointment["appointment_time"],
            confirmed=True,
        )

        if result.get("success"):
            self.last_booking = result

        return result


# ==========================================
# DISPLAY AI MESSAGES
# ==========================================

def run_agent(question):

    response = agent.invoke({
        "messages": [
            {
                "role": "user",
                "content": question,
            }
        ]
    })

    executed_tools = []

    for message in response["messages"]:

        if message.type == "tool":
            executed_tools.append(message.name)

        if message.type == "ai" and message.content:
            print("\nAI:", message.content)

    print("\nExecuted tools:", executed_tools)

    return response


# ==========================================
# TEST COMPLETE BOOKING WORKFLOW
# ==========================================

if __name__ == "__main__":

    initialize_database()

    session = HospitalBookingSession()

    tomorrow = (
        date.today() + timedelta(days=1)
    ).isoformat()

    print("\n================================")
    print("HOSPITAL OPD AI BOOKING DEMO")
    print("================================")

    question = (
        f"Check appointment availability for "
        f"Dr. Kumar, doctor ID 1, on {tomorrow}. "
        f"I want an appointment at 10:00 AM."
    )

    print("\nPATIENT:", question)

    run_agent(question)

    print("\n=== PREPARE BOOKING ===")

    pending = session.prepare_booking(
        patient_name="Raj Kumar",
        doctor_id=1,
        appointment_date=tomorrow,
        appointment_time="10:00",
    )

    print(pending)

    if "error" in pending:
        print("\nBooking cannot proceed.")

    else:
        print("\n=== PATIENT CONFIRMATION ===")

        print(
            "Patient: Raj Kumar\n"
            "Doctor: Dr. Kumar\n"
            f"Date: {tomorrow}\n"
            "Time: 10:00 AM"
        )

        confirmation = input(
            "\nType YES to confirm or NO to cancel: "
        )

        result = session.confirm_booking(
            confirmation
        )

        print("\n=== BOOKING RESULT ===")
        print(result)

        if result.get("success"):

            appointment_id = result["appointment_id"]

            print("\n=== SAVED APPOINTMENT ===")

            print(
                get_appointment(appointment_id)
            )

            print("\nBOOKING SUCCESSFUL!")
            print(
                "Token Number:",
                result["token_number"]
            )