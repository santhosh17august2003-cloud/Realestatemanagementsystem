from uuid import uuid4

from django.conf import settings
from django.db import models, transaction


class Profile(models.Model):
    class Role(models.TextChoices):
        BUYER = 'buyer', 'Buyer'
        SELLER = 'seller', 'Seller'

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.BUYER, db_index=True)
    phone = models.CharField(max_length=30, blank=True)

    def __str__(self):
        return f'{self.user.username} ({self.role})'


class Property(models.Model):
    class PropertyType(models.TextChoices):
        LAND = 'land', 'Land'
        BUILDING = 'building', 'Building'
        APARTMENT = 'apartment', 'Apartment'
        COMMERCIAL = 'commercial', 'Commercial'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'
        SOLD = 'sold', 'Sold'

    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='properties',
    )
    property_code = models.CharField(
        max_length=32,
        unique=True,
        editable=False,
    )
    title = models.CharField(max_length=160)
    description = models.TextField()
    property_type = models.CharField(max_length=20, choices=PropertyType.choices)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    area = models.DecimalField(max_digits=10, decimal_places=2)
    area_unit = models.CharField(max_length=30, default='sq ft')
    bedrooms = models.PositiveSmallIntegerField(null=True, blank=True)
    bathrooms = models.PositiveSmallIntegerField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    rejection_reason = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['seller', '-created_at'], name='property_seller_created_idx'),
            models.Index(fields=['status', '-created_at'], name='property_status_created_idx'),
        ]

    def __str__(self):
        return self.title

    @transaction.atomic
    def save(self, *args, **kwargs):
        is_new = self._state.adding
        if is_new:
            self.property_code = uuid4().hex
        super().save(*args, **kwargs)
        if is_new:
            self.property_code = f'HAVEN{self.pk:03d}'
            super().save(update_fields=['property_code'])


class PropertyMedia(models.Model):
    class MediaType(models.TextChoices):
        IMAGE = 'image', 'Image'
        DOCUMENT = 'document', 'Document'

    property = models.ForeignKey(
        Property,
        on_delete=models.CASCADE,
        related_name='media',
    )
    file_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=150)
    blob = models.BinaryField()
    media_type = models.CharField(max_length=10, choices=MediaType.choices)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['property', 'media_type'], name='media_property_type_idx'),
        ]


class Favorite(models.Model):
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='favorites',
    )
    property = models.ForeignKey(
        Property,
        on_delete=models.CASCADE,
        related_name='favorited_by',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['buyer', 'property'], name='unique_buyer_favorite'),
        ]
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['buyer', '-created_at'], name='favorite_buyer_created_idx'),
        ]


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='bookings',
    )
    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name='bookings',
    )
    message = models.TextField(max_length=2000, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_bookings',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['-created_at'], name='booking_created_idx'),
            models.Index(fields=['buyer', '-created_at'], name='booking_buyer_created_idx'),
            models.Index(fields=['property', 'status'], name='booking_property_status_idx'),
            models.Index(fields=['status', '-created_at'], name='booking_status_created_idx'),
        ]


class Notification(models.Model):
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='notifications',
    )
    property = models.ForeignKey(
        Property,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='notifications',
    )
    message = models.CharField(max_length=500)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', '-created_at'], name='notify_recipient_created_idx'),
            models.Index(fields=['recipient', 'read_at'], name='notify_recipient_read_idx'),
        ]
