import os
import gspread
from datetime import date, timedelta

# --- Configuration ---
# Update with your actual Google Sheet name
SHEET_NAME = os.environ.get("SHEET_NAME") # Read from .env
CREDS_FILE = "credentials.json"

class GoogleSheetsClient:
    """A client to interact with Google Sheets for the booking system."""

    def __init__(self, creds_path: str, sheet_name: str):
        try:
            # Authenticate using the service account
            gc = gspread.service_account(filename=creds_path)
            # Open the spreadsheet and the first worksheet
            spreadsheet = gc.open(sheet_name)
            self.worksheet = spreadsheet.sheet1
            self._setup_headers()
        except gspread.exceptions.SpreadsheetNotFound:
            print(f"Error: Spreadsheet '{sheet_name}' not found. Please check the name and sharing settings.")
            raise
        except FileNotFoundError:
            print(f"Error: Credentials file not found at '{creds_path}'.")
            raise

    def _setup_headers(self):
        """Ensures the sheet has the correct headers."""
        headers = self.worksheet.row_values(1)
        expected_headers = ["User", "Date", "Time", "Status"]
        if headers != expected_headers:
            self.worksheet.update('A1:D1', [expected_headers])
            print("Sheet headers initialized.")

    def get_all_bookings(self):
        """Returns all records from the sheet."""
        return self.worksheet.get_all_records()

    def is_slot_booked(self, booking_date: str, booking_time: str) -> bool:
        """Checks if a specific time slot is already booked."""
        records = self.get_all_bookings()
        for record in records:
            if (record.get("Date") == booking_date and
                record.get("Time") == booking_time and
                record.get("Status") == "Booked"):
                return True
        return False

    def add_booking(self, user: str, booking_date: str, booking_time: str) -> bool:
        """Adds a new booking if the slot is available."""
        if self.is_slot_booked(booking_date, booking_time):
            return False  # Slot is already taken
        
        new_row = [user, booking_date, booking_time, "Booked"]
        self.worksheet.append_row(new_row)
        return True

    def get_user_bookings(self, user: str) -> list:
        """Retrieves all 'Booked' slots for a specific user."""
        records = self.get_all_bookings()
        user_bookings = [
            record for record in records
            if record.get("User") == user and record.get("Status") == "Booked"
        ]
        return user_bookings

    def cancel_booking(self, user: str, booking_date: str, booking_time: str) -> bool:
        """Finds a booking and updates its status to 'Cancelled'."""
        # Find the cell that matches the user, date, and time
        cell = self.worksheet.find(user, in_column=1)
        if not cell:
            return False # User not found
            
        all_matches = self.worksheet.findall(user, in_column=1)
        for cell in all_matches:
            row = self.worksheet.row_values(cell.row)
            # row[1] is Date, row[2] is Time, row[3] is Status
            if row[1] == booking_date and row[2] == booking_time and row[3] == "Booked":
                # Update the 'Status' column (column 4) for this row
                self.worksheet.update_cell(cell.row, 4, "Cancelled")
                return True
        return False

# Create a singleton instance of the client to be used by the FastAPI app
sheets_client = GoogleSheetsClient(creds_path=CREDS_FILE, sheet_name=SHEET_NAME)