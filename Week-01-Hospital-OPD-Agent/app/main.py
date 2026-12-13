from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from app.database import initialize_database
from app.tools import (
    list_doctors,
    check_doctor_availability,
    book_appointment,
    get_appointment,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="Hospital OPD Token Management API",
    description="Week 1 - 12 Weeks of Agentic AI",
    version="1.0.0",
    lifespan=lifespan,
)


class AppointmentRequest(BaseModel):
    patient_name: str = Field(min_length=1)
    doctor_id: int = Field(gt=0)
    appointment_date: date
    appointment_time: str = Field(
        pattern=r"^([01]\d|2[0-3]):[0-5]\d$"
    )
    confirmed: bool = False


@app.get("/")
def home():
    return {
        "message": "Hospital OPD API is running",
        "documentation": "/docs",
    }


@app.get("/doctors")
def get_doctors():
    return {"doctors": list_doctors()}


@app.get("/availability")
def get_availability(
    doctor_id: int = Query(gt=0),
    appointment_date: date = Query(),
):
    result = check_doctor_availability(
        doctor_id,
        appointment_date.isoformat(),
    )

    if "error" in result:
        raise HTTPException(
            status_code=400,
            detail=result["error"],
        )

    return result


@app.post("/appointments")
def create_appointment(request: AppointmentRequest):

    result = book_appointment(
        patient_name=request.patient_name,
        doctor_id=request.doctor_id,
        appointment_date=request.appointment_date.isoformat(),
        appointment_time=request.appointment_time,
        confirmed=request.confirmed,
    )

    if "error" in result:
        raise HTTPException(
            status_code=400,
            detail=result["error"],
        )

    return result


@app.get("/appointments/{appointment_id}")
def appointment_details(appointment_id: int):

    result = get_appointment(appointment_id)

    if "error" in result:
        raise HTTPException(
            status_code=404,
            detail=result["error"],
        )

    return result