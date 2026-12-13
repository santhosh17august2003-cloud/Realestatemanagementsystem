from django.core.management.base import BaseCommand

from realestate.bond_services import send_due_bond_reminders


class Command(BaseCommand):
    help = 'Send due English commission and payment-status reminders for accepted seller bonds.'

    def handle(self, *args, **options):
        sent = send_due_bond_reminders()
        self.stdout.write(self.style.SUCCESS(f'Sent {sent} commission bond reminder(s).'))
