import logging
from django.core.mail import send_mail
from django.conf import settings
from django.utils.html import escape

logger = logging.getLogger(__name__)


def send_expiry_email(user, app_reminder, milestone_label, days_left):
    """
    Sends an email notification to the user regarding application expiry.
    Returns (success: bool, response_or_error: str)
    """
    if not user.email:
        return False, "User has no email address configured."

    subject = f"[Reminder] {app_reminder.app_name} expires in {days_left} day(s) on {app_reminder.expiry_date}"
    if days_left == 0:
        subject = f"[URGENT] {app_reminder.app_name} expires TODAY ({app_reminder.expiry_date})!"
    elif days_left < 0:
        subject = f"[ALERT] {app_reminder.app_name} EXPIRED on {app_reminder.expiry_date}!"

    message_body = f"""Hello {user.username},

This is an automated reminder regarding your application subscription/service:

  • Application Name: {app_reminder.app_name}
  • Expiry Date: {app_reminder.expiry_date}
  • Days Remaining: {days_left} day(s)
  • Milestone: {milestone_label}
  • Notes: {app_reminder.notes or 'N/A'}

Please renew or update your subscription promptly to avoid service disruption.

Best regards,
Reminder Service Admin
"""

    safe_username = escape(user.username)
    safe_app_name = escape(app_reminder.app_name)
    safe_milestone = escape(str(milestone_label))
    safe_notes = escape(app_reminder.notes) if app_reminder.notes else ''

    html_message = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: auto; padding: 20px; border: 1px solid #e0e0e0; border-radius: 8px;">
        <h2 style="color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px;">Subscription Expiry Reminder</h2>
        <p>Hello <strong>{safe_username}</strong>,</p>
        <p>This is a scheduled reminder regarding your registered application service:</p>
        <div style="background-color: #f8f9fa; padding: 15px; border-radius: 6px; margin: 15px 0;">
            <p style="margin: 6px 0;"><strong>Application:</strong> <span style="color: #2980b9;">{safe_app_name}</span></p>
            <p style="margin: 6px 0;"><strong>Expiry Date:</strong> <span style="color: #c0392b; font-weight: bold;">{app_reminder.expiry_date}</span></p>
            <p style="margin: 6px 0;"><strong>Days Remaining:</strong> {days_left} day(s) ({safe_milestone})</p>
            {f'<p style="margin: 6px 0;"><strong>Notes:</strong> {safe_notes}</p>' if safe_notes else ''}
        </div>
        <p>Please take appropriate renewal action before the expiry date.</p>
        <hr style="border: none; border-top: 1px solid #eee; margin: 20px 0;" />
        <p style="color: #7f8c8d; font-size: 12px;">This is an automated notification from Reminder Service.</p>
    </div>
    """

    try:
        sent_count = send_mail(
            subject=subject,
            message=message_body,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'reminders@noreply.app'),
            recipient_list=[user.email],
            html_message=html_message,
            fail_silently=False
        )
        if sent_count > 0:
            return True, f"Email sent successfully to {user.email}"
        return False, "Email sending returned 0 sent messages."
    except Exception as exc:
        logger.error(f"Failed to send email to {user.email}: {exc}")
        return False, str(exc)
