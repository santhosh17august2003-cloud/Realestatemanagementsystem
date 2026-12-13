from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import (
    Booking,
    Commission,
    Property,
    PropertyTransaction,
    PropertyStatusHistory,
    SellerCommissionBond,
)
from .permissions import has_role


ADMIN_RECORDED_SALE_MESSAGE = '[HAVEN_ADMIN_RECORDED_SALE]'


@transaction.atomic
def mark_property_sold(prop, actor, sale_amount):
    """Record seller's base amount, add the bond commission to buyer total, and track seller proceeds."""
    prop = Property.objects.select_for_update().get(pk=prop.pk)
    if prop.status != Property.Status.APPROVED:
        raise ValidationError({'status': 'Only approved listings can be marked as sold.'})

    booking = Booking.objects.select_for_update().filter(
        property=prop,
        status=Booking.Status.APPROVED,
    ).order_by('-reviewed_at', '-created_at').first()
    if not booking:
        if not has_role(actor, 'admin'):
            raise ValidationError({
                'status': 'An administrator-approved buyer request is required before marking this listing as sold.',
            })
        booking = Booking.objects.create(
            buyer=actor,
            property=prop,
            message=ADMIN_RECORDED_SALE_MESSAGE,
            status=Booking.Status.APPROVED,
            reviewed_by=actor,
            reviewed_at=timezone.now(),
        )

    try:
        agreed_amount = Decimal(str(sale_amount))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({'sale_amount': 'Enter the final agreed sale amount in INR.'})
    if not agreed_amount.is_finite() or agreed_amount <= 0:
        raise ValidationError({'sale_amount': 'The agreed seller amount must be greater than zero.'})

    bond = SellerCommissionBond.objects.filter(
        seller=prop.seller,
        status=SellerCommissionBond.Status.ACCEPTED,
    ).first()
    if not bond:
        raise ValidationError({'commission_bond': 'An accepted seller commission bond is required before recording the sale.'})
    try:
        rate = Decimal(str(bond.commission_rate_percent))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({'commission': 'The seller commission bond rate is invalid.'})
    if not rate.is_finite() or rate < 0 or rate > 100:
        raise ValidationError({'commission': 'The marketplace commission rate must be between 0 and 100 percent.'})

    commission_amount = (agreed_amount * rate / Decimal('100')).quantize(
        Decimal('0.01'), rounding=ROUND_HALF_UP,
    )
    buyer_total_amount = agreed_amount + commission_amount
    sale, _ = PropertyTransaction.objects.select_for_update().get_or_create(
        booking=booking,
    )
    sale.agreed_amount = buyer_total_amount
    sale.status = PropertyTransaction.Status.COMPLETED
    sale.completed_at = sale.completed_at or timezone.now()
    sale.updated_by = actor
    sale.save(update_fields=['agreed_amount', 'status', 'completed_at', 'updated_by', 'updated_at'])

    commission, created = Commission.objects.get_or_create(
        transaction=sale,
        defaults={
            'rate_percent': rate,
            'amount_due': commission_amount,
            'seller_net_amount': agreed_amount,
            'currency': prop.currency,
        },
    )
    if not created:
        if commission.status == Commission.Status.PAID or commission.seller_payout_status == Commission.SellerPayoutStatus.PAID:
            raise ValidationError({'commission': 'A settled sale cannot be changed.'})
        commission.rate_percent = rate
        commission.amount_due = commission_amount
        commission.seller_net_amount = agreed_amount
        commission.currency = prop.currency
        commission.save(update_fields=[
            'rate_percent', 'amount_due', 'seller_net_amount', 'currency',
        ])

    prop.status = Property.Status.SOLD
    prop.save(update_fields=['status', 'updated_at'])
    PropertyStatusHistory.objects.create(
        property=prop,
        status=prop.status,
        reason=f'Seller amount INR {agreed_amount}; buyer total INR {buyer_total_amount}; commission {rate}% recorded.',
        changed_by=actor,
    )
    return prop, commission
