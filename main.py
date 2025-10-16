import os
from datetime import datetime, timedelta, date, time
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import google.generativeai as genai
from dotenv import load_dotenv
from fastapi.middleware.cors import CORSMiddleware
import pytz

# --- Load Environment Variables & Clients ---
load_dotenv()
from sheets_client import sheets_client
from calendar_client import calendar_client, USER_TIMEZONE
from email_client import send_confirmation_email

# --- Tool Definitions ---

def check_slot_availability(date: str, time: str) -> str:
    """
    Checks if a specific date and time slot is available for booking. 
    This is the FIRST step in the booking process.
    """
    booking_dt_local = parse_datetime_flexible(date, time)
    if not booking_dt_local:
        return "Invalid date or time format. Please ask the user to clarify."

    now_local = datetime.now(USER_TIMEZONE)
    if booking_dt_local < now_local:
        return "This time is in the past. Please ask the user for a future time."
    
    if not (8 <= booking_dt_local.hour < 20):
        return "This time is outside of business hours (8 AM to 8 PM). Please inform the user."

    busy_slots = calendar_client.get_busy_slots_as_strings(booking_dt_local.date())
    if booking_dt_local.strftime("%H:%M") in busy_slots:
        return f"This slot is already taken. Please inform the user and suggest they check for other available slots."
    
    return "This slot is available. Please proceed by asking the user for their name for the booking."

def confirm_and_create_booking(date: str, time: str, user_name: str, purpose: str, email: str) -> str:
    """
    Books a slot on the calendar and sends an email confirmation after all details have been collected.
    This is the FINAL step in the booking process.
    """
    booking_dt_local = parse_datetime_flexible(date, time)
    if not booking_dt_local: return "Internal error: Invalid date/time format."

    summary = f"Booking: {purpose} - {user_name}"
    description = f"Meeting scheduled with {user_name} to discuss: {purpose}."
    end_dt_local = booking_dt_local + timedelta(hours=1)
    
    result = calendar_client.add_event(summary, description, booking_dt_local, end_dt_local)
    
    if "success" in result.lower():
        sheets_client.add_booking(user_name, date, time) # Log to sheet with the collected name
        
        # --- Send the confirmation email ---
        try:
            send_confirmation_email(
                recipient_email=email,
                user_name=user_name,
                date=date,
                time=booking_dt_local.strftime("%I:%M %p"), # Format time for the email
                purpose=purpose
            )
        except Exception as e:
            # The booking was successful, but the email failed. Log it but don't fail the operation.
            print(f"Booking created for {user_name}, but failed to send confirmation email. Error: {e}")
            return f"{result} However, the confirmation email could not be sent."
        # ------------------------------------
            
    return result
def get_available_slots(date_str: str) -> str:
    """Checks the calendar and returns a list of available slots for a given day."""
    booking_date = None; now_local = datetime.now(USER_TIMEZONE); today = now_local.date()
    if date_str.lower() in ["today", ""]: booking_date = today
    elif date_str.lower() == "tomorrow": booking_date = today + timedelta(days=1)
    else:
        try: booking_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError: return "I couldn't understand that date. Please use 'today', 'tomorrow', or a date like '2025-09-20'."
    possible_times = [time(h, 0) for h in range(8, 20)]
    busy_times_str = calendar_client.get_busy_slots_as_strings(booking_date)
    busy_times = [datetime.strptime(t, "%H:%M").time() for t in busy_times_str]
    available_slots = [t.strftime("%I:%M %p").lstrip("0") for t in possible_times if t not in busy_times and not (booking_date == today and t < now_local.time())]
    if not available_slots: return f"No available slots found for {booking_date.strftime('%Y-%m-%d')}."
    return f"Available slots for {booking_date.strftime('%Y-%m-%d')} are: " + ", ".join(available_slots)

def cancel_booking(date: str, time: str, user: str) -> str:
    """Cancels a booking from the calendar."""
    booking_dt_local = parse_datetime_flexible(date, time)
    if not booking_dt_local: return "Invalid date or time format provided."
    result = calendar_client.delete_event(booking_dt_local)
    if "success" in result.lower(): sheets_client.cancel_booking(user, date, time)
    return result

def parse_datetime_flexible(date_str: str, time_str: str) -> datetime | None:
    """Tries to parse date and time from various common formats."""
    possible_time_formats = ["%H:%M", "%H", "%I %p", "%I%p", "%I:%M %p"]
    for fmt in possible_time_formats:
        try:
            combined_str = f"{date_str} {time_str}"; datetime_format = f"%Y-%m-%d {fmt}"
            return USER_TIMEZONE.localize(datetime.strptime(combined_str, datetime_format))
        except ValueError: continue
    return None

# --- FastAPI App Setup & Gemini Configuration ---
app = FastAPI(title="Conversational Booking Agent")
origins = ["*"]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

model = None
try:
    print("Configuring Gemini model...")
    api_key = os.environ.get("GOOGLE_API_KEY")
    if not api_key: raise ValueError("GOOGLE_API_KEY not found.")
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(
        'gemini-1.5-flash', 
        tools=[check_slot_availability, confirm_and_create_booking, get_available_slots, cancel_booking]
    )
    print("Gemini model configured successfully.")
except Exception as e:
    print(f"Error configuring Gemini: {e}")

conversation_chats = {} 

class ChatMessage(BaseModel):
    user: str
    message: str

@app.post("/chat", tags=["Chat"])
async def handle_chat(chat_message: ChatMessage):
    user = chat_message.user
    message = chat_message.message

    if not model:
        raise HTTPException(status_code=500, detail="Gemini model not configured.")
    
    if user not in conversation_chats:
        system_instruction = f"""You are a friendly and professional booking assistant.
        The current date is {datetime.now(USER_TIMEZONE).strftime('%Y-%m-%d')}. The user's timezone is {USER_TIMEZONE}.

        Your **only** goal is to book appointments. Follow this exact workflow:
        1. When a user wants to book a slot, your FIRST AND ONLY action is to call the `check_slot_availability` tool.
        2. Based on the tool's result:
        - If the slot is available, your next step is to ask the user for their name.
        - If the slot is unavailable, inform the user and stop.
        3. After the user provides their name, your next step is to ask for the purpose of the meeting.
        4. After getting the purpose, your next step is to ask for their email address.
        5. Once you have the date, time, user_name, purpose, and email, your FINAL action is to call the `confirm_and_create_booking` tool with all five pieces of information.
        6. The `cancel_booking` and `get_available_slots` tools should be used directly when requested.
        Do not make up information. Follow the workflow strictly."""
        
        conversation_chats[user] = model.start_chat(
            enable_automatic_function_calling=True,
            history=[
                {'role': 'user', 'parts': [system_instruction]},
                {'role': 'model', 'parts': ["Hello! I'm ready to help you book an appointment. What time works for you?"]}
            ]
        )
    
    chat = conversation_chats[user]

    try:
        response = await chat.send_message_async(message)
        return {"response": response.text}
    except Exception as e:
        print(f"Error during chat: {e}")
        raise HTTPException(status_code=500, detail="An error occurred.")