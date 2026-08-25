import logging
import threading
import time

logger = logging.getLogger(__name__)

_scheduler_thread = None
_stop_event = threading.Event()


def run_reminder_scan():
    """
    Background job function that evaluates all active reminders
    and dispatches milestone notifications (30d, 15d, 7d, 1d) automatically.
    """
    try:
        from reminders.services.reminder_engine import ReminderEngine
        engine = ReminderEngine()
        summary = engine.process_all_reminders()
        logger.info(
            f"[Auto-Scheduler] Reminder scan complete. "
            f"Checked: {summary['total_active_checked']}, "
            f"Milestones Triggered: {summary['milestones_triggered']}, "
            f"Emails Sent: {summary['emails_sent']}, "
            f"WhatsApp Sent: {summary['whatsapp_sent']}"
        )
    except Exception as e:
        logger.error(f"[Auto-Scheduler] Error during automatic reminder scan: {e}", exc_info=True)


def _scheduler_loop(interval_seconds=3600):
    """
    Loop running in a daemon thread that executes run_reminder_scan periodically.
    """
    logger.info("[Auto-Scheduler] Daemon background thread started.")
    # Run immediate initial scan on boot
    run_reminder_scan()

    while not _stop_event.is_set():
        # Wait for interval_seconds, checking stop_event every second
        for _ in range(interval_seconds):
            if _stop_event.is_set():
                break
            time.sleep(1)

        if not _stop_event.is_set():
            run_reminder_scan()


def start_scheduler():
    """
    Starts the in-app background daemon thread.
    Automatically checks and dispatches due reminders in the background
    without needing any external packages, cron jobs, or manual commands.
    """
    global _scheduler_thread
    if _scheduler_thread is not None and _scheduler_thread.is_alive():
        return

    _stop_event.clear()
    _scheduler_thread = threading.Thread(
        target=_scheduler_loop,
        daemon=True,
        name="ReminderAutoScheduler"
    )
    _scheduler_thread.start()
    logger.info("[Auto-Scheduler] Background reminder daemon thread launched successfully.")
