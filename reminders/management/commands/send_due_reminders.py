from datetime import datetime
from django.core.management.base import BaseCommand
from reminders.services.reminder_engine import ReminderEngine


class Command(BaseCommand):
    help = "Checks all active app reminders and dispatches Email and WhatsApp notifications for 30d, 15d, 7d, and 1d milestones."

    def add_arguments(self, parser):
        parser.add_argument(
            '--date',
            type=str,
            help='Simulate checking for a specific reference date (format: YYYY-MM-DD)',
        )

    def handle(self, *args, **options):
        date_str = options.get('date')
        ref_date = None
        if date_str:
            try:
                ref_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                self.stdout.write(self.style.WARNING(f"Running reminder check for simulated date: {ref_date}"))
            except ValueError:
                self.stderr.write(self.style.ERROR("Invalid date format. Please use YYYY-MM-DD."))
                return

        engine = ReminderEngine(reference_date=ref_date)
        summary = engine.process_all_reminders()

        self.stdout.write(self.style.SUCCESS("=" * 60))
        self.stdout.write(self.style.SUCCESS(f"Reminder Processing Run Finished ({summary['run_date']})"))
        self.stdout.write(self.style.SUCCESS(f"Total Active Checked: {summary['total_active_checked']}"))
        self.stdout.write(self.style.SUCCESS(f"Milestones Triggered: {summary['milestones_triggered']}"))
        self.stdout.write(self.style.SUCCESS(f"Emails Sent:         {summary['emails_sent']}"))
        self.stdout.write(self.style.SUCCESS(f"WhatsApp Sent:       {summary['whatsapp_sent']}"))
        if summary['errors']:
            self.stdout.write(self.style.ERROR(f"Errors encountered: {len(summary['errors'])}"))
            for err in summary['errors']:
                self.stderr.write(self.style.ERROR(f" - {err}"))
        self.stdout.write(self.style.SUCCESS("=" * 60))
