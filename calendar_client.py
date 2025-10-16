import os
from datetime import datetime, time, date, timezone, timedelta
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
import pytz

# --- Configuration from .env ---
CREDS_FILE = "credentials.json"
CALENDAR_ID = os.environ.get("CALENDAR_ID")
USER_TIMEZONE_STR = os.environ.get("USER_TIMEZONE", "UTC")
USER_TIMEZONE = pytz.timezone(USER_TIMEZONE_STR)
SCOPES = ['https://www.googleapis.com/auth/calendar']

class GoogleCalendarClient:
    def __init__(self, creds_path: str, calendar_id: str):
        if not calendar_id:
            raise ValueError("CALENDAR_ID not found in .env file.")
        self.calendar_id = calendar_id
        try:
            creds = Credentials.from_service_account_file(creds_path, scopes=SCOPES)
            self.service = build('calendar', 'v3', credentials=creds)
        except FileNotFoundError:
            print(f"Error: Credentials file not found at '{creds_path}'.")
            raise

    def add_event(self, summary: str, description: str, start_dt_local: datetime, end_dt_local: datetime) -> str:
        """Adds an event with a description to the calendar. Returns a confirmation string."""
        event = {
            'summary': summary,
            'description': description,
            'start': {'dateTime': start_dt_local.astimezone(timezone.utc).isoformat(), 'timeZone': 'UTC'},
            'end': {'dateTime': end_dt_local.astimezone(timezone.utc).isoformat(), 'timeZone': 'UTC'},
        }
        try:
            self.service.events().insert(calendarId=self.calendar_id, body=event).execute()
            return "Event created successfully."
        except Exception as e:
            return f"Error creating calendar event: {e}"

    def get_busy_slots_as_strings(self, on_date: date) -> list[str]:
        """Returns a list of busy start times as strings."""
        start_of_day = USER_TIMEZONE.localize(datetime.combine(on_date, time.min))
        end_of_day = USER_TIMEZONE.localize(datetime.combine(on_date, time.max))
        
        events_result = self.service.events().list(
            calendarId=self.calendar_id, 
            timeMin=start_of_day.astimezone(timezone.utc).isoformat(),
            timeMax=end_of_day.astimezone(timezone.utc).isoformat(),
            singleEvents=True, orderBy='startTime'
        ).execute()
        events = events_result.get('items', [])
        
        return [
            datetime.fromisoformat(event['start'].get('dateTime')).astimezone(USER_TIMEZONE).strftime("%H:%M")
            for event in events
        ]

    def delete_event(self, start_dt_local: datetime) -> str:
        """Finds and deletes an event. Returns a confirmation string."""
        start_dt_utc = start_dt_local.astimezone(timezone.utc)
        time_min = start_dt_utc.isoformat()
        time_max = (start_dt_utc + timedelta(minutes=1)).isoformat()

        try:
            events_result = self.service.events().list(
                calendarId=self.calendar_id, timeMin=time_min, timeMax=time_max,
                singleEvents=True, maxResults=1).execute()
            events = events_result.get('items', [])

            if not events: return "Could not find an event at that specific time to delete."
            
            event_id = events[0]['id']
            self.service.events().delete(calendarId=self.calendar_id, eventId=event_id).execute()
            return f"Event {event_id} deleted successfully."
        except Exception as e:
            return f"Error deleting event: {e}"

calendar_client = GoogleCalendarClient(creds_path=CREDS_FILE, calendar_id=CALENDAR_ID)