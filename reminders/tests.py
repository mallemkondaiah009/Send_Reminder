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

        # Create reminders for various milestone intervals
        self.reminder_30d = AppReminder.objects.create(
            user=self.user,
            app_name='Figma Subscription',
            expiry_date=self.today + timedelta(days=30)
        )
        self.reminder_15d = AppReminder.objects.create(
            user=self.user,
            app_name='AWS Cloud',
            expiry_date=self.today + timedelta(days=15)
        )
        self.reminder_7d = AppReminder.objects.create(
            user=self.user,
            app_name='Github Copilot',
            expiry_date=self.today + timedelta(days=7)
        )
        self.reminder_1d = AppReminder.objects.create(
            user=self.user,
            app_name='Domain Name Hosting',
            expiry_date=self.today + timedelta(days=1)
        )
        self.reminder_non_milestone = AppReminder.objects.create(
            user=self.user,
            app_name='Slack Workspace',
            expiry_date=self.today + timedelta(days=10)
        )

    def test_reminder_engine_dispatches_all_milestones(self):
        engine = ReminderEngine(reference_date=self.today)
        summary = engine.process_all_reminders()

        # 4 milestones triggered (30d, 15d, 7d, 1d)
        self.assertEqual(summary['milestones_triggered'], 4)
        self.assertEqual(summary['emails_sent'], 4)
        self.assertEqual(summary['whatsapp_sent'], 4)
        self.assertEqual(len(summary['errors']), 0)

        # Check notification log records in DB: 4 milestones * 2 channels = 8 logs
        self.assertEqual(ReminderNotificationLog.objects.count(), 8)

    def test_no_duplicate_notifications_on_second_run(self):
        engine = ReminderEngine(reference_date=self.today)
        # First run
        engine.process_all_reminders()
        self.assertEqual(ReminderNotificationLog.objects.count(), 8)

        # Second run on same day
        second_summary = engine.process_all_reminders()
        self.assertEqual(second_summary['emails_sent'], 0)
        self.assertEqual(second_summary['whatsapp_sent'], 0)
        self.assertEqual(ReminderNotificationLog.objects.count(), 8)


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
