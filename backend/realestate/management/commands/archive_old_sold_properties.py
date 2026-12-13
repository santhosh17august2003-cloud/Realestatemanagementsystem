from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from realestate.models import Property, PropertyStatusHistory


class Command(BaseCommand):
    help = 'Hide sold property listings from customers seven days after they were marked sold.'

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(days=7)
        archived_count = 0
        property_ids = Property.objects.filter(
            status=Property.Status.SOLD,
            updated_at__lte=cutoff,
        ).values_list('pk', flat=True)
        for property_id in property_ids.iterator():
            with transaction.atomic():
                prop = Property.objects.select_for_update().filter(
                    pk=property_id,
                    status=Property.Status.SOLD,
                    updated_at__lte=cutoff,
                ).first()
                if not prop:
                    continue
                prop.status = Property.Status.ARCHIVED
                prop.save(update_fields=['status', 'updated_at'])
                PropertyStatusHistory.objects.create(
                    property=prop,
                    status=prop.status,
                    reason='Automatically archived seven days after being marked sold.',
                )
                archived_count += 1
        self.stdout.write(self.style.SUCCESS(f'Archived {archived_count} sold listing(s).'))
