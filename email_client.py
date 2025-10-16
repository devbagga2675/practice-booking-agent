# email_client.py
import os
import smtplib
from email.message import EmailMessage

SENDER_EMAIL = os.environ.get("SENDER_EMAIL")
SENDER_APP_PASSWORD = os.environ.get("SENDER_APP_PASSWORD")

def send_confirmation_email(recipient_email: str, user_name: str, date: str, time: str, purpose: str):
    """Sends a booking confirmation email to the user with an HTML body."""
    if not SENDER_EMAIL or not SENDER_APP_PASSWORD:
        print("Email credentials not set in .env file. Skipping email.")
        return

    # Create the email message
    msg = EmailMessage()
    msg['Subject'] = f"Booking Confirmation: {purpose}"
    msg['From'] = SENDER_EMAIL
    msg['To'] = recipient_email

    # Set the plain text body (for fallback)
    plain_text_body = f"""
    Hello {user_name},

    This is a confirmation that your booking has been scheduled successfully.

    Details:
    - Purpose: {purpose}
    - Date: {date}
    - Time: {time}

    We look forward to speaking with you.

    Best regards,
    The Booking Agent
    """
    msg.set_content(plain_text_body)

    # Set the HTML body (for modern email clients)
    html_body = f"""
    <html>
      <head></head>
      <body style="font-family: Arial, sans-serif; line-height: 1.6;">
        <h2>Booking Confirmation</h2>
        <p>Hello {user_name},</p>
        <p>This is a confirmation that your booking has been scheduled successfully.</p>
        <hr>
        <h3>Details:</h3>
        <ul>
          <li><strong>Purpose:</strong> {purpose}</li>
          <li><strong>Date:</strong> {date}</li>
          <li><strong>Time:</strong> {time}</li>
        </ul>
        <hr>
        <p>We look forward to speaking with you.</p>
        <p>Best regards,<br>The Booking Agent</p>
      </body>
    </html>
    """
    msg.add_alternative(html_body, subtype='html')

    # Send the email
    try:
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
            smtp.login(SENDER_EMAIL, SENDER_APP_PASSWORD)
            smtp.send_message(msg)
            print(f"Confirmation email sent to {recipient_email}")
    except Exception as e:
        print(f"Error sending email: {e}")