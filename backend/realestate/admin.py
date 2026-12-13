from django.contrib import admin

from .models import (
    AuditLog,
    Booking,
    Commission,
    Favorite,
    Invoice,
    ListingPlan,
    Notification,
    PaymentRecord,
    Profile,
    Property,
    PropertyEnquiry,
    PropertyStatusHistory,
    PropertyTransaction,
    SellerSubscription,
    SellerVerificationDocument,
    SiteVisit,
)

admin.site.register([
    AuditLog,
    Booking,
    Commission,
    Favorite,
    Invoice,
    ListingPlan,
    Notification,
    PaymentRecord,
    Profile,
    Property,
    PropertyEnquiry,
    PropertyStatusHistory,
    PropertyTransaction,
    SellerSubscription,
    SellerVerificationDocument,
    SiteVisit,
])
