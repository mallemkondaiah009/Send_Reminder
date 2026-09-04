from django.db import models
from django.utils import timezone


class CustomUser(models.Model):
    """
    Pure custom User model built from scratch with models.Model (no auth inheritance).
    Stores username, email, and whatsapp_number for reminder notifications.
    """
    username = models.CharField(max_length=150, unique=True, db_index=True)
    email = models.EmailField(unique=True, db_index=True)
    whatsapp_number = models.CharField(
        max_length=25,
        help_text="WhatsApp phone number with country code (e.g. +919876543210 or +1234567890)"
    )
    is_active = models.BooleanField(default=True, help_text="Designates whether this user receives reminders")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Reminder Recipient'
        verbose_name_plural = 'Reminder Recipients'
        ordering = ['-created_at']

    def __str__(self):
        return self.username


class AppReminder(models.Model):
    """
    Model representing an Application subscription or service reminder.
    """
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='app_reminders'
    )
    app_name = models.CharField(max_length=150, db_index=True)
    expiry_date = models.DateField(db_index=True)
    notes = models.TextField(blank=True, null=True, help_text="Additional notes or description")
    is_active = models.BooleanField(default=True, help_text="Set to false to disable reminder alerts")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'App Reminder'
        verbose_name_plural = 'App Reminders'
        ordering = ['expiry_date']

    def __str__(self):
        return f"{self.app_name} - Expiry: {self.expiry_date} (User: {self.user.username})"

    @property
    def days_until_expiry(self):
        today = timezone.localdate()
        return (self.expiry_date - today).days

    @property
    def is_expired(self):
        return self.days_until_expiry < 0


class ReminderNotificationLog(models.Model):
    """
    Log of reminder alerts dispatched to ensure milestone alerts (30d, 15d, 7d, 1d)
    are sent exactly once per recipient, channel, and expiry cycle.
    """
    MILESTONE_30_DAYS = '30_DAYS'
    MILESTONE_15_DAYS = '15_DAYS'
    MILESTONE_7_DAYS = '7_DAYS'
    MILESTONE_1_DAY = '1_DAY'
    MILESTONE_EXPIRED = 'EXPIRED'
    MILESTONE_MANUAL = 'MANUAL'

    MILESTONE_CHOICES = [
        (MILESTONE_30_DAYS, '30 Days (1 Month) Before Expiry'),
        (MILESTONE_15_DAYS, '15 Days Before Expiry'),
        (MILESTONE_7_DAYS, '7 Days Before Expiry'),
        (MILESTONE_1_DAY, '1 Day Before Expiry'),
        (MILESTONE_EXPIRED, 'On / After Expiry Date'),
        (MILESTONE_MANUAL, 'Manual / Instant Alert'),
    ]

    CHANNEL_EMAIL = 'EMAIL'
    CHANNEL_WHATSAPP = 'WHATSAPP'

    CHANNEL_CHOICES = [
        (CHANNEL_EMAIL, 'Email'),
        (CHANNEL_WHATSAPP, 'WhatsApp'),
    ]

    STATUS_SUCCESS = 'SUCCESS'
    STATUS_FAILED = 'FAILED'

    STATUS_CHOICES = [
        (STATUS_SUCCESS, 'Success'),
        (STATUS_FAILED, 'Failed'),
    ]

    app_reminder = models.ForeignKey(
        AppReminder,
        on_delete=models.CASCADE,
        related_name='notification_logs'
    )
    milestone = models.CharField(max_length=20, choices=MILESTONE_CHOICES)
    channel = models.CharField(max_length=20, choices=CHANNEL_CHOICES)
    recipient = models.CharField(max_length=255, help_text="Email address or WhatsApp phone number")
    reminder_expiry_date = models.DateField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Expiry date for which this milestone was triggered"
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_SUCCESS)
    response_details = models.TextField(blank=True, null=True, help_text="API response or error details")
    sent_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Reminder Notification Log'
        verbose_name_plural = 'Reminder Notification Logs'
        ordering = ['-sent_at']
        unique_together = ('app_reminder', 'milestone', 'channel', 'reminder_expiry_date')

    def __str__(self):
        return f"{self.channel} | {self.milestone} | {self.app_reminder.app_name} -> {self.recipient} ({self.status})"


from django.db.models.signals import post_save
from django.dispatch import receiver

@receiver(post_save, sender=AppReminder)
def check_milestone_on_app_reminder_save(sender, instance, created, **kwargs):
    """
    When an AppReminder is created or saved:
    Check if days_left lands on a milestone (30, 15, 7, or 1 days).
    If it is a milestone and hasn't been sent yet, dispatch notification immediately.
    If it's not a milestone (e.g. 300 days), do nothing.
    """
    if kwargs.get('raw', False):
        return
    try:
        from reminders.services.reminder_engine import ReminderEngine
        engine = ReminderEngine()
        engine.check_and_send_if_milestone(instance)
    except Exception as exc:
        import logging
        logging.getLogger(__name__).error(f"Error in post_save milestone check for {instance.id}: {exc}")


