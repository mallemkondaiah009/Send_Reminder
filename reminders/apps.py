import os
import sys
from django.apps import AppConfig
from django.conf import settings


class RemindersConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'reminders'

    def ready(self):
        # Do not start scheduler during commands like migrate, test, etc.
        if any(cmd in sys.argv for cmd in ['makemigrations', 'migrate', 'test', 'collectstatic']):
            return

        # Prevent double execution under Django runserver auto-reloader
        if settings.DEBUG and os.environ.get('RUN_MAIN') != 'true':
            return

        from .scheduler import start_scheduler
        start_scheduler()

