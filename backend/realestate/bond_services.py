from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import Commission, Notification, SellerCommissionBond


def send_bond_email(subject, message, recipient_list):
    recipients = [email for email in recipient_list if email]
    if recipients:
        send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            recipients,
            fail_silently=True,
        )


def send_due_bond_reminders(now=None, seller_id=None):
    """Send an English payment-status reminder every two days for accepted bonds."""
    now = now or timezone.now()
    sent = 0
    queryset = SellerCommissionBond.objects.filter(
        status=SellerCommissionBond.Status.ACCEPTED,
        next_reminder_at__lte=now,
    )
    if seller_id is not None:
        queryset = queryset.filter(seller_id=seller_id)
    due_ids = queryset.values_list('pk', flat=True)
    for bond_id in due_ids.iterator():
        with transaction.atomic():
            bond = SellerCommissionBond.objects.select_for_update().select_related(
                'seller',
            ).filter(
                pk=bond_id,
                status=SellerCommissionBond.Status.ACCEPTED,
                next_reminder_at__lte=now,
            ).first()
            if not bond:
                continue
            commissions = Commission.objects.filter(
                transaction__booking__property__seller=bond.seller,
            )
            due = commissions.filter(status=Commission.Status.DUE).aggregate(total=Sum('amount_due'))['total'] or 0
            paid = commissions.filter(status=Commission.Status.PAID).aggregate(total=Sum('amount_due'))['total'] or 0
            if due:
                payment_status = f'Outstanding marketplace commission: INR {due}.'
            elif paid:
                payment_status = f'All recorded marketplace commissions are paid. Total paid: INR {paid}.'
            else:
                payment_status = 'No commission payment is due until a facilitated property sale is completed.'
            message = (
                f'Commission bond reminder: your accepted rate is {bond.commission_rate_percent}%. '
                f'{payment_status} View your accepted bond in the seller dashboard.'
            )
            Notification.objects.create(
                recipient=bond.seller,
                message=message,
                event_type='commission_bond_payment_reminder',
                related_url='/dashboard?tab=bond',
            )
            send_bond_email('Haven commission and payment status', message, [bond.seller.email])
            bond.last_reminder_at = now
            bond.next_reminder_at = now + timedelta(days=2)
            bond.save(update_fields=['last_reminder_at', 'next_reminder_at'])
            sent += 1
    return sent
