from django.apps import AppConfig
from django.conf import settings
from django.db import close_old_connections
import logging
import os
import sys
from threading import Thread
from time import sleep


logger = logging.getLogger(__name__)


class RealestateConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'realestate'

    def ready(self):
        command = sys.argv[1] if len(sys.argv) > 1 else ''
        if command in {
            'check', 'makemigrations', 'migrate', 'test', 'shell',
            'showmigrations', 'collectstatic', 'send_bond_reminders',
            'archive_old_sold_properties',
        }:
            return
        if not getattr(settings, 'BOND_REMINDER_SCHEDULER_ENABLED', True):
            return
        if (
            command == 'runserver'
            and os.environ.get('RUN_MAIN') != 'true'
            and '--noreload' not in sys.argv
        ):
            return
        Thread(
            target=self._run_bond_reminder_scheduler,
            name='haven-bond-reminder-scheduler',
            daemon=True,
        ).start()

    @staticmethod
    def _run_bond_reminder_scheduler():
        interval = getattr(settings, 'BOND_REMINDER_CHECK_INTERVAL_SECONDS', 900)
        while True:
            close_old_connections()
            try:
                from .bond_services import send_due_bond_reminders

                sent = send_due_bond_reminders()
                if sent:
                    logger.info('Sent %s due seller commission bond reminder(s).', sent)
            except Exception:
                logger.exception('The seller commission bond reminder check failed.')
            finally:
                close_old_connections()
            sleep(interval)
