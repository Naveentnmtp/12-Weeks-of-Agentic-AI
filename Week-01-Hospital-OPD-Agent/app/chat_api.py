import re
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from threading import RLock
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.database import initialize_database
from app.agent import agent, HospitalBookingSession
from app.tools import (
    list_doctors,
    check_doctor_availability,
)


# ==========================================
# CONFIGURATION
# ==========================================

HOSPITAL_TIMEZONE = ZoneInfo("Asia/Kolkata")

sessions = {}
session_lock = RLock()


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="Hospital OPD AI Chat API",
    description="Week 01 - Agentic AI Hospital Demo",
    version="1.2.0",
    lifespan=lifespan,
)


# ==========================================
# REQUEST MODELS
# ==========================================

class ChatRequest(BaseModel):
    session_id: str | None = None
    message: str = Field(min_length=1, max_length=2000)


class VerifyAvailabilityRequest(BaseModel):
    doctor_id: int = Field(gt=0)
    appointment_date: date
    appointment_time: str = Field(
        pattern=r"^([01]\d|2[0-3]):[0-5]\d$"
    )


class PrepareBookingRequest(BaseModel):
    session_id: str
    patient_name: str = Field(min_length=1, max_length=100)
    doctor_id: int = Field(gt=0)
    appointment_date: date
    appointment_time: str = Field(
        pattern=r"^([01]\d|2[0-3]):[0-5]\d$"
    )


class ConfirmBookingRequest(BaseModel):
    session_id: str
    confirmation: str


# ==========================================
# SESSION MANAGEMENT
# ==========================================

def get_session(session_id=None):

    with session_lock:

        if session_id is None:
            session_id = str(uuid4())

        if session_id not in sessions:
            sessions[session_id] = {
                "booking": HospitalBookingSession(),
                "messages": [],
                "lock": RLock(),
            }

        return session_id, sessions[session_id]


def require_session(session_id):

    with session_lock:
        session = sessions.get(session_id)

    if session is None:
        raise HTTPException(
            status_code=404,
            detail="Session not found or expired."
        )

    return session


# ==========================================
# DATE EXTRACTION
# ==========================================

def extract_date(message):

    text = message.lower()

    today = datetime.now(
        HOSPITAL_TIMEZONE
    ).date()

    if re.search(r"\bday after tomorrow\b", text):
        return (today + timedelta(days=2)).isoformat()

    if re.search(r"\btomorrow\b", text):
        return (today + timedelta(days=1)).isoformat()

    if re.search(r"\btoday\b", text):
        return today.isoformat()

    match = re.search(
        r"\b\d{4}-\d{2}-\d{2}\b",
        text
    )

    if match:
        try:
            return date.fromisoformat(
                match.group()
            ).isoformat()
        except ValueError:
            return None

    return None


# ==========================================
# TIME EXTRACTION
# ==========================================

def extract_time(message):

    match = re.search(
        r"\b(1[0-2]|0?[1-9])"
        r"(?::([0-5]\d))?\s*(AM|PM)\b",
        message,
        re.IGNORECASE,
    )

    if match:

        hour = int(match.group(1))
        minute = int(match.group(2) or 0)

        period = match.group(3).upper()

        if period == "PM" and hour != 12:
            hour += 12

        if period == "AM" and hour == 12:
            hour = 0

        return f"{hour:02d}:{minute:02d}"

    match = re.search(
        r"\b([01]\d|2[0-3]):([0-5]\d)\b",
        message,
    )

    if match:
        return match.group()

    return None


# ==========================================
# DOCTOR IDENTIFICATION
# ==========================================

def identify_doctor(message):

    text = message.lower()

    doctors = list_doctors()

    for doctor in doctors:

        doctor_name = doctor["doctor_name"].lower()

        if doctor_name in text:
            return doctor

    return None


# ==========================================
# VERIFIED AVAILABILITY FUNCTION
# ==========================================

def get_verified_availability(
    doctor_id,
    appointment_date,
    appointment_time,
):

    result = check_doctor_availability(
        doctor_id=doctor_id,
        appointment_date=appointment_date,
    )

    if "error" in result:
        return result

    available_slots = result["available_slots"]

    is_available = (
        appointment_time in available_slots
    )

    if is_available:

        message = (
            f"{result['doctor_name']} is available "
            f"on {appointment_date} "
            f"at {appointment_time}. "
            "Would you like to prepare a booking?"
        )

    else:

        message = (
            f"{result['doctor_name']} is not available "
            f"on {appointment_date} "
            f"at {appointment_time}. "
            f"Available slots: "
            f"{', '.join(available_slots) or 'None'}."
        )

    return {
        "doctor_id": doctor_id,
        "doctor_name": result["doctor_name"],
        "appointment_date": appointment_date,
        "requested_time": appointment_time,
        "is_available": is_available,
        "available_slots": available_slots,
        "message": message,
    }


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/")
def home():

    return {
        "message": "Hospital OPD AI Chat API is running",
        "version": "1.2.0",
        "documentation": "/docs",
    }


# ==========================================
# AI CHAT WITH VERIFIED AVAILABILITY
# ==========================================

@app.post("/agent/chat")
def chat(request: ChatRequest):

    session_id, session = get_session(
        request.session_id
    )

    with session["lock"]:

        message = request.message

        doctor = identify_doctor(message)
        appointment_date = extract_date(message)
        appointment_time = extract_time(message)

        availability_intent = bool(
            re.search(
                r"\b(available|availability|"
                r"slot|appointment|book|booking)\b",
                message,
                re.IGNORECASE,
            )
        )

        # ----------------------------------
        # VERIFIED DATABASE RESPONSE
        # ----------------------------------

        if (
            availability_intent
            and doctor
            and appointment_date
            and appointment_time
        ):

            verified = get_verified_availability(
                doctor_id=doctor["doctor_id"],
                appointment_date=appointment_date,
                appointment_time=appointment_time,
            )

            if "error" in verified:
                raise HTTPException(
                    status_code=400,
                    detail=verified["error"],
                )

            answer = verified["message"]

            session["messages"].append({
                "role": "user",
                "content": message,
            })

            session["messages"].append({
                "role": "assistant",
                "content": answer,
            })

            return {
                "session_id": session_id,
                "response": answer,
                "source": "verified_database",
                "availability": verified,
            }

        # ----------------------------------
        # AI AGENT RESPONSE
        # ----------------------------------

        user_message = {
            "role": "user",
            "content": message,
        }

        conversation = (
            session["messages"] + [user_message]
        )

        try:

            response = agent.invoke({
                "messages": conversation
            })

            final_message = response["messages"][-1]

            answer = final_message.content

            if not isinstance(answer, str):
                answer = str(answer)

            session["messages"].append(user_message)

            session["messages"].append({
                "role": "assistant",
                "content": answer,
            })

            return {
                "session_id": session_id,
                "response": answer,
                "source": "ai_agent",
            }

        except Exception as error:

            raise HTTPException(
                status_code=500,
                detail=(
                    "Agent processing failed: "
                    f"{type(error).__name__}"
                ),
            )


# ==========================================
# DOCTOR LIST
# ==========================================

@app.get("/agent/doctors")
def doctors():

    return {
        "doctors": list_doctors()
    }


# ==========================================
# VERIFIED AVAILABILITY API
# ==========================================

@app.post("/agent/verify-availability")
def verify_appointment_availability(
    request: VerifyAvailabilityRequest
):

    result = get_verified_availability(
        doctor_id=request.doctor_id,
        appointment_date=(
            request.appointment_date.isoformat()
        ),
        appointment_time=request.appointment_time,
    )

    if "error" in result:
        raise HTTPException(
            status_code=400,
            detail=result["error"],
        )

    return result


# ==========================================
# PREPARE BOOKING
# ==========================================

@app.post("/agent/prepare-booking")
def prepare_booking(
    request: PrepareBookingRequest
):

    session = require_session(
        request.session_id
    )

    with session["lock"]:

        result = session["booking"].prepare_booking(
            patient_name=request.patient_name,
            doctor_id=request.doctor_id,
            appointment_date=(
                request.appointment_date.isoformat()
            ),
            appointment_time=request.appointment_time,
        )

        if "error" in result:
            raise HTTPException(
                status_code=400,
                detail=result["error"],
            )

        return {
            "session_id": request.session_id,
            "result": result,
        }


# ==========================================
# CONFIRM BOOKING
# ==========================================

@app.post("/agent/confirm-booking")
def confirm_booking(
    request: ConfirmBookingRequest
):

    session = require_session(
        request.session_id
    )

    with session["lock"]:

        result = session["booking"].confirm_booking(
            request.confirmation
        )

        if "error" in result:
            raise HTTPException(
                status_code=400,
                detail=result["error"],
            )

        return {
            "session_id": request.session_id,
            "result": result,
        }
    