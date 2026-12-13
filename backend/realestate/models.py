from uuid import uuid4

from django.conf import settings
from django.db import models, transaction


class Profile(models.Model):
    class Role(models.TextChoices):
        BUYER = 'buyer', 'Buyer'
        SELLER = 'seller', 'Seller'

    class SellerType(models.TextChoices):
        INDIVIDUAL = 'individual', 'Individual'
        AGENCY = 'agency', 'Agency'
        DEVELOPER = 'developer', 'Developer'

    class VerificationStatus(models.TextChoices):
        UNVERIFIED = 'unverified', 'Unverified'
        PENDING = 'pending', 'Pending review'
        VERIFIED = 'verified', 'Verified'
        REJECTED = 'rejected', 'Rejected'

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.BUYER, db_index=True)
    phone = models.CharField(max_length=30, blank=True)
    seller_type = models.CharField(
        max_length=12,
        choices=SellerType.choices,
        default=SellerType.INDIVIDUAL,
    )
    organization_name = models.CharField(max_length=180, blank=True)
    business_address = models.CharField(max_length=255, blank=True)
    verification_status = models.CharField(
        max_length=12,
        choices=VerificationStatus.choices,
        default=VerificationStatus.UNVERIFIED,
        db_index=True,
    )
    verification_submitted_at = models.DateTimeField(null=True, blank=True)
    verification_reviewed_at = models.DateTimeField(null=True, blank=True)
    verification_notes = models.CharField(max_length=500, blank=True)

    def __str__(self):
        return f'{self.user.username} ({self.role})'


class AdminVoicePhrase(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='admin_voice_phrase',
    )
    phrase_hash = models.CharField(max_length=64)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Voice phrase for {self.user.username}'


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
        RENTED = 'rented', 'Rented'
        ARCHIVED = 'archived', 'Archived'

    class ListingType(models.TextChoices):
        SALE = 'sale', 'For sale'
        RENT = 'rent', 'For rent'

    class RentFrequency(models.TextChoices):
        MONTHLY = 'monthly', 'Monthly'
        QUARTERLY = 'quarterly', 'Quarterly'
        YEARLY = 'yearly', 'Yearly'

    class Furnishing(models.TextChoices):
        UNFURNISHED = 'unfurnished', 'Unfurnished'
        SEMI_FURNISHED = 'semi_furnished', 'Semi-furnished'
        FURNISHED = 'furnished', 'Furnished'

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
    currency = models.CharField(max_length=3, default='INR')
    area = models.DecimalField(max_digits=10, decimal_places=2)
    area_unit = models.CharField(max_length=30, default='sq ft')
    listing_type = models.CharField(
        max_length=8,
        choices=ListingType.choices,
        default=ListingType.SALE,
        db_index=True,
    )
    rent_frequency = models.CharField(
        max_length=10,
        choices=RentFrequency.choices,
        blank=True,
    )
    locality = models.CharField(max_length=120, blank=True, db_index=True)
    state = models.CharField(max_length=100, blank=True)
    pincode = models.CharField(max_length=20, blank=True, db_index=True)
    country = models.CharField(max_length=100, default='India')
    land_area = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    land_area_unit = models.CharField(max_length=30, default='sq ft')
    built_up_area = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    built_up_area_unit = models.CharField(max_length=30, default='sq ft')
    bedrooms = models.PositiveSmallIntegerField(null=True, blank=True)
    bathrooms = models.PositiveSmallIntegerField(null=True, blank=True)
    furnishing = models.CharField(max_length=16, choices=Furnishing.choices, blank=True)
    parking_spaces = models.PositiveSmallIntegerField(null=True, blank=True)
    possession_date = models.DateField(null=True, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    amenities = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    rejection_reason = models.CharField(max_length=500, blank=True)
    listing_fee_paid = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False, db_index=True)
    featured_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['seller', '-created_at'], name='property_seller_created_idx'),
            models.Index(fields=['status', '-created_at'], name='property_status_created_idx'),
            models.Index(fields=['listing_type', 'status', 'price'], name='property_market_search_idx'),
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
        ordering = ['id']
        indexes = [
            models.Index(fields=['property', 'media_type'], name='media_property_type_idx'),
        ]


class Favorite(models.Model):
    class Collection(models.TextChoices):
        WATCHLIST = 'watchlist', 'Watchlist'
        CART = 'cart', 'Saved for later'
        COMPARE = 'compare', 'Compare'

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
    collection = models.CharField(
        max_length=10,
        choices=Collection.choices,
        default=Collection.WATCHLIST,
        db_index=True,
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
        CANCELLED = 'cancelled', 'Cancelled'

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
    event_type = models.CharField(max_length=40, default='general', db_index=True)
    related_url = models.CharField(max_length=255, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', '-created_at'], name='notify_recipient_created_idx'),
            models.Index(fields=['recipient', 'read_at'], name='notify_recipient_read_idx'),
        ]


class SellerVerificationDocument(models.Model):
    profile = models.ForeignKey(
        Profile,
        on_delete=models.CASCADE,
        related_name='verification_documents',
    )
    file_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=150)
    blob = models.BinaryField()
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-uploaded_at']


class SellerCommissionBond(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending review'
        ACCEPTED = 'accepted', 'Accepted'
        REJECTED = 'rejected', 'Rejected'

    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='commission_bonds',
    )
    commission_rate_percent = models.DecimalField(max_digits=5, decimal_places=2)
    signature_image = models.BinaryField()
    signature_file_name = models.CharField(max_length=255)
    document_blob = models.BinaryField(null=True, blank=True)
    document_file_name = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    review_note = models.CharField(max_length=500, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_commission_bonds',
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    next_reminder_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_reminder_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-submitted_at']

    def __str__(self):
        return f'Commission bond for {self.seller.username} ({self.status})'


class PropertyStatusHistory(models.Model):
    property = models.ForeignKey(
        Property,
        on_delete=models.CASCADE,
        related_name='status_history',
    )
    status = models.CharField(max_length=10, choices=Property.Status.choices)
    reason = models.CharField(max_length=500, blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='property_status_changes',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['property', '-created_at'], name='prop_history_created_idx')]


class PropertyEnquiry(models.Model):
    class Status(models.TextChoices):
        NEW = 'new', 'New'
        CONTACTED = 'contacted', 'Contacted'
        CLOSED = 'closed', 'Closed'

    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='property_enquiries',
    )
    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name='enquiries',
    )
    message = models.TextField(max_length=2000)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['property', 'status'], name='enquiry_property_status_idx')]


class SiteVisit(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'

    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='site_visits',
    )
    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name='site_visits',
    )
    requested_for = models.DateTimeField()
    message = models.CharField(max_length=1000, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_site_visits',
    )
    review_note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['buyer', 'property', 'requested_for'],
                name='visit_buyer_property_time_uniq',
            ),
        ]
        indexes = [models.Index(fields=['property', 'requested_for'], name='visit_property_date_idx')]


class ListingPlan(models.Model):
    class PlanType(models.TextChoices):
        LISTING = 'listing', 'Listing fee'
        SUBSCRIPTION = 'subscription', 'Subscription'
        FEATURED = 'featured', 'Featured promotion'
        CONTACT = 'contact', 'Seller contact access'

    name = models.CharField(max_length=100)
    plan_type = models.CharField(max_length=12, choices=PlanType.choices, db_index=True)
    description = models.CharField(max_length=500, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default='INR')
    duration_days = models.PositiveSmallIntegerField(default=0)
    property_limit = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['plan_type', 'amount']

    def __str__(self):
        return self.name


class PaymentRecord(models.Model):
    class Status(models.TextChoices):
        CREATED = 'created', 'Created'
        PAID = 'paid', 'Paid'
        FAILED = 'failed', 'Failed'
        REFUND_PENDING = 'refund_pending', 'Refund pending'
        REFUNDED = 'refunded', 'Refunded'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='payment_records',
    )
    plan = models.ForeignKey(ListingPlan, on_delete=models.PROTECT, related_name='payments')
    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='payments',
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default='INR')
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.CREATED, db_index=True)
    gateway_order_id = models.CharField(max_length=100, unique=True)
    gateway_payment_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    gateway_refund_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    receipt = models.CharField(max_length=64, unique=True)
    failure_reason = models.CharField(max_length=500, blank=True)
    refund_reason = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', '-created_at'], name='payment_user_created_idx')]


class SellerSubscription(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        EXPIRED = 'expired', 'Expired'
        CANCELLED = 'cancelled', 'Cancelled'

    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='subscriptions',
    )
    plan = models.ForeignKey(ListingPlan, on_delete=models.PROTECT, related_name='subscriptions')
    payment = models.OneToOneField(
        PaymentRecord,
        on_delete=models.PROTECT,
        related_name='subscription',
    )
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE, db_index=True)


class Invoice(models.Model):
    payment = models.OneToOneField(
        PaymentRecord,
        on_delete=models.PROTECT,
        related_name='invoice',
    )
    invoice_number = models.CharField(max_length=32, unique=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default='INR')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class PropertyTransaction(models.Model):
    class Status(models.TextChoices):
        INTEREST = 'interest', 'Interest confirmed'
        OFFER = 'offer', 'Offer negotiation'
        AGREEMENT = 'agreement', 'Agreement pending'
        DEPOSIT = 'deposit', 'Deposit pending'
        CLOSING = 'closing', 'Closing'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'

    booking = models.OneToOneField(
        Booking,
        on_delete=models.PROTECT,
        related_name='transaction',
        null=True,
        blank=True,
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.INTEREST, db_index=True)
    agreed_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    notes = models.TextField(max_length=2000, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='updated_property_transactions',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)


class Commission(models.Model):
    class Status(models.TextChoices):
        DUE = 'due', 'Due'
        PAID = 'paid', 'Paid'
        WAIVED = 'waived', 'Waived'

    class SellerPayoutStatus(models.TextChoices):
        DUE = 'due', 'Due'
        PAID = 'paid', 'Paid'
        WAIVED = 'waived', 'Waived'

    transaction = models.OneToOneField(
        PropertyTransaction,
        on_delete=models.PROTECT,
        related_name='commission',
    )
    rate_percent = models.DecimalField(max_digits=5, decimal_places=2)
    amount_due = models.DecimalField(max_digits=12, decimal_places=2)
    seller_net_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default='INR')
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.DUE, db_index=True)
    seller_payout_status = models.CharField(
        max_length=8,
        choices=SellerPayoutStatus.choices,
        default=SellerPayoutStatus.DUE,
        db_index=True,
    )
    seller_paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    settled_at = models.DateTimeField(null=True, blank=True)


class AuditLog(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='marketplace_audit_events',
    )
    action = models.CharField(max_length=50, db_index=True)
    entity_type = models.CharField(max_length=40, db_index=True)
    entity_id = models.PositiveBigIntegerField()
    summary = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['entity_type', 'entity_id'], name='audit_entity_idx')]
