import os
from datetime import date, timedelta

import requests
import streamlit as st


# ==========================================
# CONFIGURATION
# ==========================================

API_URL = os.getenv(
    "API_URL",
    "http://127.0.0.1:8001"
)

TIMEOUT = 120

st.set_page_config(
    page_title="Hospital OPD AI Assistant",
    page_icon="🏥",
    layout="wide",
)


# ==========================================
# SESSION STATE
# ==========================================

if "session_id" not in st.session_state:
    st.session_state.session_id = None

if "messages" not in st.session_state:
    st.session_state.messages = []

if "pending_booking" not in st.session_state:
    st.session_state.pending_booking = None

if "last_booking" not in st.session_state:
    st.session_state.last_booking = None


# ==========================================
# API HELPER
# ==========================================

def api_request(method, endpoint, payload=None):

    try:
        response = requests.request(
            method=method,
            url=f"{API_URL}{endpoint}",
            json=payload,
            timeout=TIMEOUT,
        )

        response.raise_for_status()

        return response.json()

    except requests.exceptions.RequestException as error:

        detail = str(error)

        if (
            error.response is not None
        ):
            try:
                detail = str(
                    error.response.json().get(
                        "detail",
                        detail
                    )
                )
            except ValueError:
                pass

        st.error(f"API Error: {detail}")

        return None


# ==========================================
# CREATE CHAT SESSION
# ==========================================

def ensure_session():

    if st.session_state.session_id:
        return True

    result = api_request(
        "POST",
        "/agent/chat",
        {
            "session_id": None,
            "message": "Hello",
        },
    )

    if result:
        st.session_state.session_id = (
            result["session_id"]
        )
        return True

    return False


# ==========================================
# HEADER
# ==========================================

st.title("🏥 Hospital OPD AI Assistant")

st.caption(
    "Week 01 | 12 Weeks of Agentic AI | "
    "Python + LangGraph + Ollama + FastAPI"
)

st.info(
    "Learning demonstration only. "
    "All doctors and patients are fictional. "
    "Do not enter real patient information."
)


# ==========================================
# SIDEBAR
# ==========================================

with st.sidebar:

    st.header("Hospital Services")

    page = st.radio(
        "Select Service",
        [
            "AI Chat Assistant",
            "Book Appointment",
            "View Doctors",
            "My Booking",
        ],
    )

    st.divider()

    st.subheader("Session Information")

    if st.session_state.session_id:
        st.caption(
            st.session_state.session_id
        )
    else:
        st.caption("No session started")

    if st.button("Start New Session"):

        st.session_state.session_id = None
        st.session_state.messages = []
        st.session_state.pending_booking = None
        st.session_state.last_booking = None

        st.rerun()


# ==========================================
# AI CHAT ASSISTANT
# ==========================================

if page == "AI Chat Assistant":

    st.header("Chat With Hospital AI")

    st.write(
        "Ask about doctors or appointment availability."
    )

    for message in st.session_state.messages:

        with st.chat_message(message["role"]):
            st.write(message["content"])

    prompt = st.chat_input(
        "Example: Is Dr. Kumar available tomorrow at 11 AM?"
    )

    if prompt:

        st.session_state.messages.append({
            "role": "user",
            "content": prompt,
        })

        with st.chat_message("user"):
            st.write(prompt)

        with st.chat_message("assistant"):

            with st.spinner(
                "Checking hospital information..."
            ):

                result = api_request(
                    "POST",
                    "/agent/chat",
                    {
                        "session_id": (
                            st.session_state.session_id
                        ),
                        "message": prompt,
                    },
                )

            if result:

                st.session_state.session_id = (
                    result["session_id"]
                )

                answer = result["response"]

                st.write(answer)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer,
                })

                if (
                    result.get("source")
                    == "verified_database"
                ):
                    st.success(
                        "Availability verified using hospital database"
                    )

            else:
                st.warning(
                    "Unable to retrieve the AI response."
                )


# ==========================================
# VIEW DOCTORS
# ==========================================

elif page == "View Doctors":

    st.header("Available Hospital Doctors")

    result = api_request(
        "GET",
        "/agent/doctors"
    )

    if result:

        doctors = result.get("doctors", [])

        if doctors:

            st.dataframe(
                doctors,
                use_container_width=True,
                hide_index=True,
            )

        else:
            st.info("No doctors available.")


# ==========================================
# BOOK APPOINTMENT
# ==========================================

elif page == "Book Appointment":

    st.header("Book Hospital Appointment")

    if ensure_session():

        result = api_request(
            "GET",
            "/agent/doctors"
        )

        doctors = (
            result.get("doctors", [])
            if result else []
        )

        if doctors:

            doctor_options = {
                (
                    f"{doctor['doctor_name']} "
                    f"({doctor['department']})"
                ): doctor
                for doctor in doctors
            }

            with st.form("appointment_form"):

                patient_name = st.text_input(
                    "Patient Name",
                    placeholder="Enter fictional patient name"
                )

                selected_doctor = st.selectbox(
                    "Select Doctor",
                    list(doctor_options.keys()),
                )

                appointment_date = st.date_input(
                    "Appointment Date",
                    value=(
                        date.today()
                        + timedelta(days=1)
                    ),
                    min_value=date.today(),
                )

                appointment_time = st.selectbox(
                    "Preferred Time",
                    [
                        f"{hour:02d}:{minute:02d}"
                        for hour in range(8, 19)
                        for minute in (0, 30)
                    ],
                )

                submitted = st.form_submit_button(
                    "Check and Prepare Booking",
                    type="primary",
                )

            if submitted:

                doctor = doctor_options[
                    selected_doctor
                ]

                if not patient_name.strip():

                    st.warning(
                        "Please enter a patient name."
                    )

                else:

                    payload = {
                        "session_id": (
                            st.session_state.session_id
                        ),
                        "patient_name": (
                            patient_name.strip()
                        ),
                        "doctor_id": (
                            doctor["doctor_id"]
                        ),
                        "appointment_date": (
                            appointment_date.isoformat()
                        ),
                        "appointment_time": (
                            appointment_time
                        ),
                    }

                    booking = api_request(
                        "POST",
                        "/agent/prepare-booking",
                        payload,
                    )

                    if booking:

                        st.session_state.pending_booking = (
                            booking["result"]
                        )

                        st.session_state.last_booking = None

        # ==================================
        # PATIENT CONFIRMATION
        # ==================================

        pending = st.session_state.pending_booking

        if pending:

            st.divider()

            st.subheader("Confirm Appointment")

            appointment = pending.get(
                "appointment",
                {}
            )

            st.write(
                "**Patient:**",
                appointment.get("patient_name")
            )

            st.write(
                "**Doctor:**",
                appointment.get("doctor_name")
            )

            st.write(
                "**Date:**",
                appointment.get("appointment_date")
            )

            st.write(
                "**Time:**",
                appointment.get("appointment_time")
            )

            st.warning(
                "Please verify all details before confirming."
            )

            col1, col2 = st.columns(2)

            with col1:

                if st.button(
                    "Confirm Booking",
                    type="primary"
                ):

                    result = api_request(
                        "POST",
                        "/agent/confirm-booking",
                        {
                            "session_id": (
                                st.session_state.session_id
                            ),
                            "confirmation": "YES",
                        },
                    )

                    if result:

                        booking_result = result["result"]

                        st.session_state.pending_booking = None

                        if booking_result.get("success"):

                            st.session_state.last_booking = (
                                booking_result
                            )

                            st.success(
                                "Appointment booked successfully!"
                            )

                            st.rerun()

                        else:

                            st.error(
                                booking_result.get(
                                    "error",
                                    "Booking failed."
                                )
                            )

            with col2:

                if st.button("Cancel Booking"):

                    result = api_request(
                        "POST",
                        "/agent/confirm-booking",
                        {
                            "session_id": (
                                st.session_state.session_id
                            ),
                            "confirmation": "NO",
                        },
                    )

                    if result:

                        st.session_state.pending_booking = None

                        st.info(
                            "Booking request cancelled."
                        )

                        st.rerun()


# ==========================================
# MY BOOKING
# ==========================================

elif page == "My Booking":

    st.header("My Appointment Details")

    booking = st.session_state.last_booking

    if booking:

        st.success("Appointment Confirmed")

        st.metric(
            "OPD Token Number",
            booking["token_number"]
        )

        st.write(
            "**Appointment ID:**",
            booking["appointment_id"]
        )

        st.write(
            "**Patient:**",
            booking["patient_name"]
        )

        st.write(
            "**Doctor ID:**",
            booking["doctor_id"]
        )

        st.write(
            "**Date:**",
            booking["appointment_date"]
        )

        st.write(
            "**Time:**",
            booking["appointment_time"]
        )

        st.write(
            "**Status:**",
            booking["status"]
        )

    else:

        st.info(
            "No confirmed booking in this browser session."
        )


# ==========================================
# DISPLAY LAST BOOKING
# ==========================================

if st.session_state.last_booking:

    with st.sidebar:

        st.divider()

        st.success("Latest Booking")

        st.metric(
            "Token",
            st.session_state.last_booking[
                "token_number"
            ]
        )


# ==========================================
# FOOTER
# ==========================================

st.divider()

st.caption(
    "Developed as part of the "
    "12 Weeks of Agentic AI Challenge. "
    "Demonstration application only."
)