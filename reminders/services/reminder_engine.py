import logging
from django.utils import timezone
from reminders.models import AppReminder, ReminderNotificationLog
from .email_service import send_expiry_email
from .whatsapp_service import send_expiry_whatsapp

logger = logging.getLogger(__name__)


class ReminderEngine:
    """
    Engine that evaluates reminders and triggers milestone notifications
    (30 days, 15 days, 7 days, and 1 day before expiry) or sends instant alerts upon admin updates.
    """

    # Mapping of exact days_left -> (milestone_code, milestone_display_name)
    MILESTONES = {
        30: (ReminderNotificationLog.MILESTONE_30_DAYS, '30 Days (1 Month)'),
        15: (ReminderNotificationLog.MILESTONE_15_DAYS, '15 Days'),
        7: (ReminderNotificationLog.MILESTONE_7_DAYS, '7 Days (1 Week)'),
        1: (ReminderNotificationLog.MILESTONE_1_DAY, '1 Day'),
    }

    def __init__(self, reference_date=None):
        """
        :param reference_date: Optional datetime.date to simulate/test against. Defaults to today.
        """
        self.today = reference_date or timezone.localdate()

    def get_milestone_for_days(self, days_left):
        """
        Determines the closest milestone identifier and label for a given number of days remaining.
        """
        if days_left in self.MILESTONES:
            return self.MILESTONES[days_left]
        elif days_left <= 0:
            return (ReminderNotificationLog.MILESTONE_EXPIRED, 'On / After Expiry')
        elif days_left < 7:
            return (ReminderNotificationLog.MILESTONE_1_DAY, f'{days_left} Day(s) Left')
        elif days_left < 15:
            return (ReminderNotificationLog.MILESTONE_7_DAYS, f'{days_left} Day(s) Left')
        elif days_left < 30:
            return (ReminderNotificationLog.MILESTONE_15_DAYS, f'{days_left} Day(s) Left')
        else:
            return (ReminderNotificationLog.MILESTONE_30_DAYS, f'{days_left} Day(s) Left')

    def check_and_send_if_milestone(self, reminder):
        """
        Checks if a reminder's days_left lands on an exact milestone (30, 15, 7, 1 days).
        If it is a milestone and hasn't been sent yet today, dispatches the notification.
        """
        if not reminder.is_active or not reminder.user:
            return None

        days_left = (reminder.expiry_date - self.today).days
        if days_left in self.MILESTONES:
            return self.process_single_reminder(reminder, force_send=False)
        return None

    def process_single_reminder(self, reminder, force_send=False):
        """
        Processes a single AppReminder instance and dispatches Email + WhatsApp notifications.
        If force_send is True, sends the notification even if not on an exact milestone day or if previously logged.
        """
        if not reminder.is_active or not reminder.user:
            return {
                'success': False,
                'email_status': 'SKIPPED (Reminder or User Inactive)',
                'whatsapp_status': 'SKIPPED (Reminder or User Inactive)',
            }

        user = reminder.user
        days_left = (reminder.expiry_date - self.today).days
        milestone_code, milestone_label = self.get_milestone_for_days(days_left)

        result = {
            'success': True,
            'days_left': days_left,
            'milestone': milestone_label,
            'email_status': None,
            'whatsapp_status': None,
            'errors': []
        }

        # 1. Send Email Notification
        email_log = ReminderNotificationLog.objects.filter(
            app_reminder=reminder,
            milestone=milestone_code,
            channel=ReminderNotificationLog.CHANNEL_EMAIL
        ).first()

        if force_send or not email_log:
            success, resp = send_expiry_email(user, reminder, milestone_label, days_left)
            ReminderNotificationLog.objects.update_or_create(
                app_reminder=reminder,
                milestone=milestone_code,
                channel=ReminderNotificationLog.CHANNEL_EMAIL,
                defaults={
                    'recipient': user.email or 'N/A',
                    'status': ReminderNotificationLog.STATUS_SUCCESS if success else ReminderNotificationLog.STATUS_FAILED,
                    'response_details': resp,
                }
            )
            if success:
                result['email_status'] = f'Sent to {user.email}'
            else:
                result['email_status'] = f'Failed: {resp}'
                result['errors'].append(f'Email Error: {resp}')
        else:
            result['email_status'] = f'Already sent previously for {milestone_label}'

        # 2. Send WhatsApp Notification
        whatsapp_log = ReminderNotificationLog.objects.filter(
            app_reminder=reminder,
            milestone=milestone_code,
            channel=ReminderNotificationLog.CHANNEL_WHATSAPP
        ).first()

        if force_send or not whatsapp_log:
            success, resp = send_expiry_whatsapp(user, reminder, milestone_label, days_left)
            ReminderNotificationLog.objects.update_or_create(
                app_reminder=reminder,
                milestone=milestone_code,
                channel=ReminderNotificationLog.CHANNEL_WHATSAPP,
                defaults={
                    'recipient': user.whatsapp_number or 'N/A',
                    'status': ReminderNotificationLog.STATUS_SUCCESS if success else ReminderNotificationLog.STATUS_FAILED,
                    'response_details': resp,
                }
            )
            if success:
                result['whatsapp_status'] = f'Sent to {user.whatsapp_number}'
            else:
                result['whatsapp_status'] = f'Failed: {resp}'
                result['errors'].append(f'WhatsApp Error: {resp}')
        else:
            result['whatsapp_status'] = f'Already sent previously for {milestone_label}'

        return result

    def process_all_reminders(self):
        """
        Evaluates all active AppReminder instances and dispatches notifications
        to assigned users if a milestone threshold is reached today.
        """
        active_reminders = AppReminder.objects.filter(is_active=True).select_related('user')
        
        summary = {
            'run_date': str(self.today),
            'total_active_checked': active_reminders.count(),
            'milestones_triggered': 0,
            'emails_sent': 0,
            'whatsapp_sent': 0,
            'errors': [],
            'details': []
        }

        for reminder in active_reminders:
            days_left = (reminder.expiry_date - self.today).days

            if days_left in self.MILESTONES:
                milestone_code, milestone_label = self.MILESTONES[days_left]
                user = reminder.user

                if not user or not user.is_active:
                    continue

                summary['milestones_triggered'] += 1
                res = self.process_single_reminder(reminder, force_send=False)

                if 'Sent to' in (res.get('email_status') or ''):
                    summary['emails_sent'] += 1
                if 'Sent to' in (res.get('whatsapp_status') or ''):
                    summary['whatsapp_sent'] += 1
                if res.get('errors'):
                    summary['errors'].extend(res['errors'])

                summary['details'].append({
                    'app_name': reminder.app_name,
                    'user': user.username,
                    'expiry_date': str(reminder.expiry_date),
                    'days_left': days_left,
                    'milestone': milestone_label,
                    'email_status': res.get('email_status'),
                    'whatsapp_status': res.get('whatsapp_status'),
                })

        return summary

