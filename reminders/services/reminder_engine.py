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

    # Brackets for catch-up in case server was offline on the exact milestone day:
    # (min_days_exclusive, max_days_inclusive, milestone_code, display_name)
    MILESTONE_BRACKETS = [
        (15, 30, ReminderNotificationLog.MILESTONE_30_DAYS, '30 Days (1 Month)'),
        (7, 15, ReminderNotificationLog.MILESTONE_15_DAYS, '15 Days'),
        (1, 7, ReminderNotificationLog.MILESTONE_7_DAYS, '7 Days (1 Week)'),
        (0, 1, ReminderNotificationLog.MILESTONE_1_DAY, '1 Day'),
    ]

    def __init__(self, reference_date=None):
        """
        :param reference_date: Optional datetime.date to simulate/test against. Defaults to today.
        """
        self.today = reference_date or timezone.localdate()

    def get_milestone_for_days(self, days_left, force_send=False):
        """
        Determines the appropriate milestone identifier and label for a given number of days remaining.
        If force_send is True and days_left does not land on an exact scheduled milestone, returns MILESTONE_MANUAL.
        """
        if days_left in self.MILESTONES:
            return self.MILESTONES[days_left]

        if force_send:
            if days_left < 0:
                return (ReminderNotificationLog.MILESTONE_MANUAL, f'Manual Alert (Expired {abs(days_left)}d ago)')
            elif days_left == 0:
                return (ReminderNotificationLog.MILESTONE_MANUAL, 'Manual Alert (Expires Today)')
            else:
                return (ReminderNotificationLog.MILESTONE_MANUAL, f'Manual Alert ({days_left}d Left)')

        if days_left <= 0:
            return (ReminderNotificationLog.MILESTONE_EXPIRED, 'On / After Expiry')

        for min_d, max_d, code, label in self.MILESTONE_BRACKETS:
            if min_d < days_left <= max_d:
                return (code, f'{label} ({days_left}d Left)')

        return (ReminderNotificationLog.MILESTONE_MANUAL, f'{days_left} Day(s) Left')

    def check_and_send_if_milestone(self, reminder):
        """
        Checks if a reminder's days_left lands on an exact milestone (30, 15, 7, 1 days).
        If it is a milestone and hasn't been sent yet for this expiry cycle, dispatches the notification.
        """
        if not reminder.is_active or not reminder.user:
            return None

        days_left = (reminder.expiry_date - self.today).days
        if days_left in self.MILESTONES:
            milestone_code, milestone_label = self.MILESTONES[days_left]
            return self.process_single_reminder(
                reminder,
                force_send=False,
                override_milestone_code=milestone_code,
                override_milestone_label=milestone_label
            )
        return None

    def process_single_reminder(self, reminder, force_send=False, override_milestone_code=None, override_milestone_label=None):
        """
        Processes a single AppReminder instance and dispatches Email + WhatsApp notifications.
        If force_send is True, sends the notification even if previously logged.
        Failed notifications are automatically eligible for retry.
        """
        if not reminder.is_active or not reminder.user:
            return {
                'success': False,
                'email_status': 'SKIPPED (Reminder or User Inactive)',
                'whatsapp_status': 'SKIPPED (Reminder or User Inactive)',
            }

        user = reminder.user
        days_left = (reminder.expiry_date - self.today).days

        if override_milestone_code and override_milestone_label:
            milestone_code, milestone_label = override_milestone_code, override_milestone_label
        else:
            milestone_code, milestone_label = self.get_milestone_for_days(days_left, force_send=force_send)

        result = {
            'success': True,
            'days_left': days_left,
            'milestone': milestone_label,
            'email_status': None,
            'whatsapp_status': None,
            'errors': []
        }

        # 1. Send Email Notification
        # Check if already successfully sent for this specific reminder expiry date
        email_success_exists = ReminderNotificationLog.objects.filter(
            app_reminder=reminder,
            milestone=milestone_code,
            channel=ReminderNotificationLog.CHANNEL_EMAIL,
            reminder_expiry_date=reminder.expiry_date,
            status=ReminderNotificationLog.STATUS_SUCCESS
        ).exists()

        if force_send or not email_success_exists:
            success, resp = send_expiry_email(user, reminder, milestone_label, days_left)
            ReminderNotificationLog.objects.update_or_create(
                app_reminder=reminder,
                milestone=milestone_code,
                channel=ReminderNotificationLog.CHANNEL_EMAIL,
                reminder_expiry_date=reminder.expiry_date,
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
        whatsapp_success_exists = ReminderNotificationLog.objects.filter(
            app_reminder=reminder,
            milestone=milestone_code,
            channel=ReminderNotificationLog.CHANNEL_WHATSAPP,
            reminder_expiry_date=reminder.expiry_date,
            status=ReminderNotificationLog.STATUS_SUCCESS
        ).exists()

        if force_send or not whatsapp_success_exists:
            success, resp = send_expiry_whatsapp(user, reminder, milestone_label, days_left)
            ReminderNotificationLog.objects.update_or_create(
                app_reminder=reminder,
                milestone=milestone_code,
                channel=ReminderNotificationLog.CHANNEL_WHATSAPP,
                reminder_expiry_date=reminder.expiry_date,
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

    def get_due_milestone_for_scan(self, reminder):
        """
        Determines if any milestone is currently due for this reminder today,
        including exact day hits or catch-up if a milestone was missed.
        """
        days_left = (reminder.expiry_date - self.today).days

        # 1. Exact milestone day
        if days_left in self.MILESTONES:
            code, label = self.MILESTONES[days_left]
            return code, label

        # 2. Catch-up check: find the active milestone bracket
        for min_d, max_d, code, label in self.MILESTONE_BRACKETS:
            if min_d < days_left <= max_d:
                # Check if this milestone has already succeeded
                has_succeeded = ReminderNotificationLog.objects.filter(
                    app_reminder=reminder,
                    milestone=code,
                    reminder_expiry_date=reminder.expiry_date,
                    status=ReminderNotificationLog.STATUS_SUCCESS
                ).exists()
                if not has_succeeded:
                    return code, label
                break

        return None, None

    def process_all_reminders(self):
        """
        Evaluates all active AppReminder instances and dispatches notifications
        to assigned users if a milestone threshold is reached or due today.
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
            user = reminder.user
            if not user or not user.is_active:
                continue

            days_left = (reminder.expiry_date - self.today).days
            milestone_code, milestone_label = self.get_due_milestone_for_scan(reminder)

            if not milestone_code:
                continue

            summary['milestones_triggered'] += 1
            res = self.process_single_reminder(
                reminder,
                force_send=False,
                override_milestone_code=milestone_code,
                override_milestone_label=milestone_label
            )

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
