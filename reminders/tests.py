from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework import status

from reminders.models import CustomUser, AppReminder, ReminderNotificationLog
from reminders.services.reminder_engine import ReminderEngine


class CustomUserModelTests(TestCase):
    def test_create_user_successful(self):
        user = CustomUser.objects.create(
            username='johndoe',
            email='john@example.com',
            whatsapp_number='+1234567890'
        )
        self.assertEqual(user.username, 'johndoe')
        self.assertEqual(user.email, 'john@example.com')
        self.assertEqual(user.whatsapp_number, '+1234567890')
        self.assertTrue(user.is_active)


@override_settings(WHATSAPP_PROVIDER='CONSOLE_LOG')
class ReminderEngineTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create(
            username='alice',
            email='alice@example.com',
            whatsapp_number='+1555123456'
        )
        self.today = timezone.localdate()

    def test_milestone_sent_automatically_on_save(self):
        # Creating a reminder expiring tomorrow (1 day left) should trigger milestone alert on save
        reminder_1d = AppReminder.objects.create(
            user=self.user,
            app_name='Domain Name Hosting',
            expiry_date=self.today + timedelta(days=1)
        )
        # Should have created 2 notification logs (1 Email, 1 WhatsApp)
        self.assertEqual(ReminderNotificationLog.objects.filter(app_reminder=reminder_1d).count(), 2)

    def test_non_milestone_not_sent_on_save(self):
        reminder_300d = AppReminder.objects.create(
            user=self.user,
            app_name='Slack Workspace',
            expiry_date=self.today + timedelta(days=300)
        )
        self.assertEqual(ReminderNotificationLog.objects.filter(app_reminder=reminder_300d).count(), 0)

    def test_reminder_engine_dispatches_scheduled_milestones(self):
        reminder_30d = AppReminder.objects.create(
            user=self.user,
            app_name='Figma Subscription',
            expiry_date=self.today + timedelta(days=30)
        )
        # 2 logs sent on save for 30d
        self.assertEqual(ReminderNotificationLog.objects.count(), 2)

        # Engine scan on same day should skip duplicates
        engine = ReminderEngine(reference_date=self.today)
        summary = engine.process_all_reminders()
        self.assertEqual(summary['emails_sent'], 0)
        self.assertEqual(summary['whatsapp_sent'], 0)


@override_settings(WHATSAPP_PROVIDER='CONSOLE_LOG')
class ReminderAPITests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create(
            username='client1',
            email='client1@example.com',
            whatsapp_number='+1888888888'
        )

        self.reminder = AppReminder.objects.create(
            user=self.user,
            app_name='Notion Enterprise',
            expiry_date=timezone.localdate() + timedelta(days=7)
        )

    def test_create_user_api(self):
        data = {
            'username': 'newuser',
            'email': 'newuser@example.com',
            'whatsapp_number': '+1777777777',
        }
        response = self.client.post('/api/users/', data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(CustomUser.objects.filter(username='newuser').exists())

    def test_create_and_list_app_reminders(self):
        data = {
            'user': self.user.id,
            'app_name': 'Google Workspace',
            'expiry_date': str(timezone.localdate() + timedelta(days=30)),
            'notes': 'Yearly billing'
        }
        response = self.client.post('/api/reminders/', data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['app_name'], 'Google Workspace')
        self.assertEqual(response.data['user_username'], 'client1')

    def test_upcoming_and_expired_endpoints(self):
        response_upcoming = self.client.get('/api/reminders/upcoming/')
        self.assertEqual(response_upcoming.status_code, status.HTTP_200_OK)

        response_expired = self.client.get('/api/reminders/expired/')
        self.assertEqual(response_expired.status_code, status.HTTP_200_OK)

    def test_trigger_check_api_endpoint(self):
        response = self.client.post('/api/reminders/trigger-check/', {})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('total_active_checked', response.data)
        self.assertIn('milestones_triggered', response.data)

    def test_invalid_user_id_query_param_returns_empty_without_500(self):
        response = self.client.get('/api/reminders/?user_id=invalid_text')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get('results', response.data)
        self.assertEqual(len(results), 0)


@override_settings(WHATSAPP_PROVIDER='CONSOLE_LOG')
class EnhancedFixesTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create(
            username='charlie',
            email='charlie@example.com',
            whatsapp_number='+1 (555) 234-5678'
        )
        self.today = timezone.localdate()

    def test_phone_normalization_formats(self):
        from reminders.services.whatsapp_service import normalize_phone
        self.assertEqual(normalize_phone('+1 (555) 234-5678'), '15552345678')
        self.assertEqual(normalize_phone('9876543210'), '919876543210')
        self.assertEqual(normalize_phone('whatsapp:+91 98765-43210'), '919876543210')
        self.assertEqual(normalize_phone(''), '')

    def test_failed_notification_is_retried(self):
        reminder = AppReminder.objects.create(
            user=self.user,
            app_name='Billing Service',
            expiry_date=self.today + timedelta(days=15)
        )
        # Mark the existing email log as FAILED
        log = ReminderNotificationLog.objects.get(
            app_reminder=reminder,
            milestone=ReminderNotificationLog.MILESTONE_15_DAYS,
            channel=ReminderNotificationLog.CHANNEL_EMAIL
        )
        log.status = ReminderNotificationLog.STATUS_FAILED
        log.save()

        # Running engine should retry the failed notification
        engine = ReminderEngine(reference_date=self.today)
        res = engine.process_single_reminder(reminder, force_send=False)
        self.assertIn('Sent to', res['email_status'])

        # Check that log status is now SUCCESS
        log.refresh_from_db()
        self.assertEqual(log.status, ReminderNotificationLog.STATUS_SUCCESS)

    def test_subscription_renewal_allows_new_cycle_milestones(self):
        # Initial cycle expiring in 30 days
        expiry_1 = self.today + timedelta(days=30)
        reminder = AppReminder.objects.create(
            user=self.user,
            app_name='CRM Cloud',
            expiry_date=expiry_1
        )
        self.assertEqual(
            ReminderNotificationLog.objects.filter(
                app_reminder=reminder,
                reminder_expiry_date=expiry_1
            ).count(),
            2
        )

        # Renew subscription to next year
        expiry_2 = expiry_1 + timedelta(days=365)
        reminder.expiry_date = expiry_2
        reminder.save()

        # When the reminder reaches 30 days before the new expiry date:
        engine = ReminderEngine(reference_date=expiry_2 - timedelta(days=30))
        summary = engine.process_all_reminders()
        self.assertEqual(summary['milestones_triggered'], 1)
        self.assertEqual(summary['emails_sent'], 1)
        self.assertEqual(summary['whatsapp_sent'], 1)

        # Logs should exist for both cycles
        self.assertEqual(
            ReminderNotificationLog.objects.filter(
                app_reminder=reminder,
                milestone=ReminderNotificationLog.MILESTONE_30_DAYS,
                reminder_expiry_date=expiry_2
            ).count(),
            2
        )

    def test_manual_send_does_not_hijack_milestone(self):
        reminder = AppReminder.objects.create(
            user=self.user,
            app_name='Analytics Platform',
            expiry_date=self.today + timedelta(days=20)
        )
        # 20 days is not a standard milestone (30, 15, 7, 1), so no logs created on save
        self.assertEqual(ReminderNotificationLog.objects.filter(app_reminder=reminder).count(), 0)

        # Force send now on day 20
        engine = ReminderEngine(reference_date=self.today)
        res = engine.process_single_reminder(reminder, force_send=True)
        self.assertEqual(res['milestone'], 'Manual Alert (20d Left)')

        # Log must be MILESTONE_MANUAL, not MILESTONE_15_DAYS
        logs = ReminderNotificationLog.objects.filter(app_reminder=reminder)
        self.assertTrue(all(l.milestone == ReminderNotificationLog.MILESTONE_MANUAL for l in logs))

        # Now simulate reaching day 15
        engine_15 = ReminderEngine(reference_date=self.today + timedelta(days=5))
        summary = engine_15.process_all_reminders()
        self.assertEqual(summary['milestones_triggered'], 1)
        self.assertEqual(summary['emails_sent'], 1)

