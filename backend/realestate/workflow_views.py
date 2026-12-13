import csv
import uuid
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from io import BytesIO

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Count, Sum
from django.db.models import Prefetch
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    AuditLog,
    Booking,
    Commission,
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
    SellerCommissionBond,
)
from .payment_gateway import (
    PaymentGatewayError,
    create_order,
    create_refund,
    fetch_payment,
    verify_checkout_signature,
)
from .permissions import IsAdmin, IsBuyer, IsSeller, has_role, has_seller_contact_access
from .serializers import (
    AuditLogSerializer,
    CommissionSerializer,
    InvoiceSerializer,
    ListingPlanSerializer,
    PaymentRecordSerializer,
    PropertyEnquirySerializer,
    PropertyTransactionSerializer,
    SellerProfileSerializer,
    SellerSubscriptionSerializer,
    SiteVisitSerializer,
    UserSerializer,
)
from .views import notify_admins


class SellerProfileView(APIView):
    permission_classes = [IsSeller]

    def get(self, request):
        profile = request.user.profile
        return Response(SellerProfileSerializer(
            profile,
            context={'request': request},
        ).data)

    def patch(self, request):
        profile = request.user.profile
        serializer = SellerProfileSerializer(
            profile,
            data=request.data,
            partial=True,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        profile = serializer.save()
        if request.FILES:
            notify_admins(
                f'Seller verification documents submitted by {request.user.username}.',
                event_type='seller_verification_submitted',
                related_url='/admin/sellers',
            )
            AuditLog.objects.create(
                actor=request.user,
                action='seller_verification_submitted',
                entity_type='seller_profile',
                entity_id=profile.pk,
                summary=f'Seller {request.user.username} submitted verification documents.',
            )
        return Response(SellerProfileSerializer(
            profile,
            context={'request': request},
        ).data)


class SellerActivationView(APIView):
    permission_classes = [IsBuyer]

    @transaction.atomic
    def post(self, request):
        profile = Profile.objects.select_for_update().get(user=request.user)
        if profile.role != Profile.Role.BUYER:
            raise ValidationError({'role': 'This account is already set up as a seller.'})
        profile.role = Profile.Role.SELLER
        profile.verification_status = Profile.VerificationStatus.UNVERIFIED
        profile.verification_submitted_at = None
        profile.verification_reviewed_at = None
        profile.verification_notes = ''
        profile.save(update_fields=[
            'role', 'verification_status', 'verification_submitted_at',
            'verification_reviewed_at', 'verification_notes',
        ])
        request.user.profile = profile
        AuditLog.objects.create(
            actor=request.user,
            action='buyer_became_seller',
            entity_type='seller_profile',
            entity_id=profile.pk,
            summary=f'Buyer {request.user.username} started seller verification.',
        )
        return Response(UserSerializer(request.user, context={'request': request}).data)

class SellerVerificationDocumentContentView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        document = get_object_or_404(
            SellerVerificationDocument.objects.select_related('profile__user'),
            pk=pk,
        )
        if not (
            has_role(request.user, 'admin')
            or document.profile.user_id == request.user.id
        ):
            from rest_framework.exceptions import NotFound
            raise NotFound('Verification document not found.')
        response = FileResponse(
            BytesIO(bytes(document.blob)),
            as_attachment=True,
            filename=document.file_name,
            content_type=document.content_type,
        )
        response['X-Content-Type-Options'] = 'nosniff'
        response['Cache-Control'] = 'private, no-store'
        return response


class AdminSellerListView(generics.ListAPIView):
    serializer_class = SellerProfileSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        queryset = Profile.objects.filter(role=Profile.Role.SELLER).select_related(
            'user',
        ).prefetch_related(Prefetch(
            'verification_documents',
            queryset=SellerVerificationDocument.objects.defer('blob'),
        ))
        verification_status = self.request.query_params.get('status')
        if verification_status:
            if verification_status not in {
                choice[0] for choice in Profile.VerificationStatus.choices
            }:
                raise ValidationError({'status': 'Choose a valid verification status.'})
            queryset = queryset.filter(verification_status=verification_status)
        return queryset


class SellerVerificationReviewView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request, pk):
        profile = get_object_or_404(
            Profile.objects.select_related('user'),
            pk=pk,
            role=Profile.Role.SELLER,
        )
        decision = request.data.get('status')
        if decision not in [
            Profile.VerificationStatus.VERIFIED,
            Profile.VerificationStatus.REJECTED,
        ]:
            raise ValidationError({'status': 'Choose verified or rejected.'})
        if profile.verification_status != Profile.VerificationStatus.PENDING:
            raise ValidationError({'status': 'Only pending seller verifications can be reviewed.'})
        reason = str(request.data.get('reason', '')).strip()
        if decision == Profile.VerificationStatus.REJECTED and not reason:
            raise ValidationError({'reason': 'Add a reason when rejecting seller verification.'})
        profile.verification_status = decision
        profile.verification_notes = reason if decision == Profile.VerificationStatus.REJECTED else ''
        profile.verification_reviewed_at = timezone.now()
        profile.save(update_fields=[
            'verification_status',
            'verification_notes',
            'verification_reviewed_at',
        ])
        AuditLog.objects.create(
            actor=request.user,
            action=f'seller_{decision}',
            entity_type='seller_profile',
            entity_id=profile.pk,
            summary=f'Seller verification for {profile.user.username} was {decision}.',
        )
        Notification.objects.create(
            recipient=profile.user,
            message=f'Your seller verification was {decision}.'
            + (f' Reason: {reason}' if reason else ''),
            event_type=f'seller_{decision}',
            related_url='/dashboard',
        )
        return Response(SellerProfileSerializer(
            profile,
            context={'request': request},
        ).data)


class PropertyEnquiryViewSet(viewsets.ModelViewSet):
    serializer_class = PropertyEnquirySerializer
    http_method_names = ['get', 'post', 'head', 'options']

    def get_queryset(self):
        user = self.request.user
        queryset = PropertyEnquiry.objects.select_related(
            'buyer',
            'buyer__profile',
            'property',
            'property__seller',
        )
        if has_role(user, 'admin'):
            return queryset
        if has_role(user, 'seller'):
            return queryset.filter(property__seller=user)
        if has_role(user, 'buyer'):
            return queryset.filter(buyer=user)
        return queryset.none()

    def get_permissions(self):
        if self.action == 'create':
            return [IsBuyer()]
        return [permissions.IsAuthenticated()]

    @transaction.atomic
    def perform_create(self, serializer):
        prop = Property.objects.select_for_update().get(
            pk=serializer.validated_data['property'].pk,
            status=Property.Status.APPROVED,
        )
        if not has_seller_contact_access(self.request.user, prop):
            raise PermissionDenied('An administrator-approved buyer request is required before contacting this seller.')
        enquiry = serializer.save(buyer=self.request.user, property=prop)
        AuditLog.objects.create(
            actor=self.request.user,
            action='enquiry_submitted',
            entity_type='enquiry',
            entity_id=enquiry.pk,
            summary=f'Buyer enquired about property {prop.property_code}.',
        )
        Notification.objects.create(
            recipient=prop.seller,
            property=prop,
            message=f'New buyer enquiry for "{prop.title}".',
            event_type='property_enquiry',
            related_url='/dashboard',
        )
        notify_admins(
            f'New buyer enquiry for "{prop.title}".',
            prop=prop,
            event_type='property_enquiry',
        )

    @action(detail=True, methods=['post'], url_path='mark-contacted')
    def mark_contacted(self, request, pk=None):
        if not has_role(request.user, 'seller'):
            raise PermissionDenied('Only the listing seller can update this enquiry.')
        enquiry = self.get_object()
        if enquiry.property.seller_id != request.user.id:
            raise PermissionDenied('You can only manage enquiries for your own properties.')
        if enquiry.status != PropertyEnquiry.Status.NEW:
            raise ValidationError({'status': 'Only new enquiries can be marked contacted.'})
        enquiry.status = PropertyEnquiry.Status.CONTACTED
        enquiry.save(update_fields=['status', 'updated_at'])
        Notification.objects.create(
            recipient=enquiry.buyer,
            property=enquiry.property,
            message=f'The seller has followed up about your enquiry for "{enquiry.property.title}".',
            event_type='enquiry_contacted',
            related_url='/dashboard',
        )
        return Response(self.get_serializer(enquiry).data)


class SiteVisitViewSet(viewsets.ModelViewSet):
    serializer_class = SiteVisitSerializer
    http_method_names = ['get', 'post', 'head', 'options']

    def get_queryset(self):
        user = self.request.user
        queryset = SiteVisit.objects.select_related(
            'buyer',
            'buyer__profile',
            'property',
            'property__seller',
            'reviewed_by',
        )
        if has_role(user, 'admin'):
            return queryset
        if has_role(user, 'seller'):
            return queryset.filter(property__seller=user)
        if has_role(user, 'buyer'):
            return queryset.filter(buyer=user)
        return queryset.none()

    def get_permissions(self):
        if self.action == 'create':
            return [IsBuyer()]
        return [permissions.IsAuthenticated()]

    @transaction.atomic
    def perform_create(self, serializer):
        prop = Property.objects.select_for_update().get(
            pk=serializer.validated_data['property'].pk,
            status=Property.Status.APPROVED,
        )
        if not has_seller_contact_access(self.request.user, prop):
            raise PermissionDenied('An administrator-approved buyer request is required before requesting a site visit.')
        requested_for = serializer.validated_data['requested_for']
        if SiteVisit.objects.filter(
            buyer=self.request.user,
            property=prop,
            requested_for=requested_for,
        ).exists():
            raise ValidationError({'requested_for': 'You already requested this visit time.'})
        try:
            visit = serializer.save(buyer=self.request.user, property=prop)
        except IntegrityError:
            raise ValidationError({'requested_for': 'You already requested this visit time.'})
        AuditLog.objects.create(
            actor=self.request.user,
            action='site_visit_requested',
            entity_type='site_visit',
            entity_id=visit.pk,
            summary=f'Site visit requested for property {prop.property_code}.',
        )
        Notification.objects.create(
            recipient=prop.seller,
            property=prop,
            message=f'A buyer requested a site visit for "{prop.title}".',
            event_type='site_visit_requested',
            related_url='/dashboard',
        )
        notify_admins(
            f'A buyer requested a site visit for "{prop.title}".',
            prop=prop,
            event_type='site_visit_requested',
        )

    @action(detail=True, methods=['post'], url_path='review')
    def review(self, request, pk=None):
        visit = self.get_object()
        if not (
            has_role(request.user, 'admin')
            or (
                has_role(request.user, 'seller')
                and visit.property.seller_id == request.user.id
            )
        ):
            raise PermissionDenied('Only the listing seller or an administrator can review this visit.')
        decision = request.data.get('status')
        if decision not in [SiteVisit.Status.APPROVED, SiteVisit.Status.REJECTED]:
            raise ValidationError({'status': 'Choose approved or rejected.'})
        if visit.status != SiteVisit.Status.PENDING:
            raise ValidationError({'status': 'Only pending site visits can be reviewed.'})
        note = str(request.data.get('note', '')).strip()
        if decision == SiteVisit.Status.REJECTED and not note:
            raise ValidationError({'note': 'Add a reason when rejecting a site visit.'})
        visit.status = decision
        visit.reviewed_by = request.user
        visit.review_note = note
        visit.reviewed_at = timezone.now()
        visit.save(update_fields=[
            'status', 'reviewed_by', 'review_note', 'reviewed_at',
        ])
        AuditLog.objects.create(
            actor=request.user,
            action=f'site_visit_{decision}',
            entity_type='site_visit',
            entity_id=visit.pk,
            summary=f'Site visit {visit.pk} was {decision}.',
        )
        Notification.objects.create(
            recipient=visit.buyer,
            property=visit.property,
            message=f'Your site visit for "{visit.property.title}" was {decision}.'
            + (f' Note: {note}' if note else ''),
            event_type=f'site_visit_{decision}',
            related_url='/dashboard',
        )
        return Response(self.get_serializer(visit).data)


class ListingPlanViewSet(viewsets.ModelViewSet):
    serializer_class = ListingPlanSerializer
    queryset = ListingPlan.objects.all()

    def get_queryset(self):
        queryset = ListingPlan.objects.all()
        if not has_role(self.request.user, 'admin'):
            queryset = queryset.filter(is_active=True).exclude(
                plan_type=ListingPlan.PlanType.SUBSCRIPTION,
            )
        return queryset

    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [permissions.AllowAny()]
        return [IsAdmin()]

    def perform_create(self, serializer):
        plan = serializer.save()
        AuditLog.objects.create(
            actor=self.request.user,
            action='listing_plan_created',
            entity_type='listing_plan',
            entity_id=plan.pk,
            summary=f'Listing plan "{plan.name}" created.',
        )


class BillingOrderView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        try:
            plan_id = int(request.data.get('plan_id'))
        except (TypeError, ValueError):
            raise ValidationError({'plan_id': 'Choose a valid plan.'})
        plan = get_object_or_404(ListingPlan, pk=plan_id, is_active=True)
        if plan.currency != 'INR' or plan.amount <= 0:
            raise ValidationError({'plan': 'Only positive INR plans can be checked out.'})
        if plan.plan_type == ListingPlan.PlanType.SUBSCRIPTION:
            raise ValidationError({
                'plan': 'Monthly seller subscriptions are no longer available. A commission is recorded after a sale is confirmed.',
            })
        if plan.plan_type == ListingPlan.PlanType.CONTACT:
            raise ValidationError({
                'plan': 'Seller contact is unlocked after an administrator approves the buyer request. No payment is required.',
            })
        property_id = request.data.get('property_id')
        prop = None
        if plan.plan_type in [ListingPlan.PlanType.LISTING, ListingPlan.PlanType.FEATURED]:
            if not has_role(request.user, 'seller'):
                raise PermissionDenied('Only seller accounts can purchase listing or featured plans.')
            if not property_id:
                raise ValidationError({'property_id': 'Choose a property for this plan.'})
            prop = get_object_or_404(Property, pk=property_id, seller=request.user)
            if plan.plan_type == ListingPlan.PlanType.LISTING:
                if prop.status in [Property.Status.SOLD, Property.Status.RENTED]:
                    raise ValidationError({'property_id': 'Sold or rented properties cannot be charged.'})
                if prop.listing_fee_paid:
                    raise ValidationError({'property_id': 'The listing fee has already been paid.'})
            elif prop.status != Property.Status.APPROVED:
                raise ValidationError({
                    'property_id': 'Only approved active listings can be featured.',
                })
        else:
            if not has_role(request.user, 'seller'):
                raise PermissionDenied('Only seller accounts can purchase seller subscriptions.')
            if property_id:
                raise ValidationError({'property_id': 'Subscriptions are purchased for the seller account.'})
        if plan.plan_type in [ListingPlan.PlanType.SUBSCRIPTION, ListingPlan.PlanType.FEATURED] and not plan.duration_days:
            raise ValidationError({'plan': 'This plan must include a positive duration.'})
        receipt = uuid.uuid4().hex
        amount_minor = int((plan.amount * Decimal('100')).quantize(
            Decimal('1'),
            rounding=ROUND_HALF_UP,
        ))
        order = create_order(
            amount_minor=amount_minor,
            currency=plan.currency,
            receipt=receipt,
        )
        if (
            not order.get('id')
            or order.get('amount') != amount_minor
            or order.get('currency') != plan.currency
        ):
            from .payment_gateway import PaymentGatewayError
            raise PaymentGatewayError('The payment provider returned an invalid order.')
        payment = PaymentRecord.objects.create(
            user=request.user,
            plan=plan,
            property=prop,
            amount=plan.amount,
            currency=plan.currency,
            gateway_order_id=order['id'],
            receipt=receipt,
        )
        AuditLog.objects.create(
            actor=request.user,
            action='payment_order_created',
            entity_type='payment',
            entity_id=payment.pk,
            summary=f'Payment order created for plan "{plan.name}".',
        )
        return Response({
            'payment': PaymentRecordSerializer(payment).data,
            'key_id': settings.RAZORPAY_KEY_ID,
            'order_id': order['id'],
            'amount': amount_minor,
            'currency': plan.currency,
            'name': 'Haven Properties',
            'description': plan.name,
            'prefill': {
                'name': request.user.get_full_name(),
                'email': request.user.email,
            },
        }, status=status.HTTP_201_CREATED)


class PaymentVerifyView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        order_id = str(request.data.get('razorpay_order_id', '')).strip()
        payment_id = str(request.data.get('razorpay_payment_id', '')).strip()
        signature = str(request.data.get('razorpay_signature', '')).strip()
        payment = get_object_or_404(
            PaymentRecord.objects.select_related('plan', 'property'),
            gateway_order_id=order_id,
            user=request.user,
        )
        if payment.plan.plan_type == ListingPlan.PlanType.CONTACT:
            if not has_role(request.user, 'buyer'):
                raise PermissionDenied('Only the purchasing buyer can verify contact access.')
        elif not has_role(request.user, 'seller'):
            raise PermissionDenied('Only seller accounts can verify seller plan payments.')
        if payment.status == PaymentRecord.Status.PAID:
            if payment.gateway_payment_id == payment_id:
                return Response(PaymentRecordSerializer(payment).data)
            raise ValidationError({'payment': 'This order has already been settled.'})
        verify_checkout_signature(
            order_id=order_id,
            payment_id=payment_id,
            signature=signature,
        )
        gateway_payment = fetch_payment(payment_id)
        expected_amount = int((payment.amount * Decimal('100')).quantize(
            Decimal('1'),
            rounding=ROUND_HALF_UP,
        ))
        if (
            gateway_payment.get('order_id') != order_id
            or gateway_payment.get('amount') != expected_amount
            or gateway_payment.get('currency') != payment.currency
        ):
            raise ValidationError({'payment': 'Payment details do not match this order.'})
        if gateway_payment.get('status') != 'captured':
            raise ValidationError({
                'payment': 'The provider has not captured this payment yet.',
            })
        with transaction.atomic():
            payment = PaymentRecord.objects.select_for_update().select_related(
                'plan',
                'property',
            ).get(pk=payment.pk)
            if payment.status == PaymentRecord.Status.PAID:
                if payment.gateway_payment_id == payment_id:
                    return Response(PaymentRecordSerializer(payment).data)
                raise ValidationError({'payment': 'This order has already been settled.'})
            payment.status = PaymentRecord.Status.PAID
            payment.gateway_payment_id = payment_id
            payment.paid_at = timezone.now()
            payment.save(update_fields=[
                'status', 'gateway_payment_id', 'paid_at',
            ])
            Invoice.objects.create(
                payment=payment,
                invoice_number=f'HVN-{timezone.now():%Y%m%d}-{payment.pk:06d}',
                amount=payment.amount,
                currency=payment.currency,
            )
            self._apply_plan(payment)
            AuditLog.objects.create(
                actor=request.user,
                action='payment_captured',
                entity_type='payment',
                entity_id=payment.pk,
                summary=f'Payment for plan "{payment.plan.name}" was verified and captured.',
            )
            Notification.objects.create(
                recipient=request.user,
                property=payment.property,
                message=f'Payment status: PAID. Payment received for "{payment.plan.name}". Your invoice is ready.',
                event_type='payment_captured',
                related_url='/dashboard',
            )
            if request.user.email:
                send_mail(
                    'Haven payment status: paid',
                    f'Your payment of {payment.amount} {payment.currency} for "{payment.plan.name}" was captured successfully. Invoice: HVN-{timezone.now():%Y%m%d}-{payment.pk:06d}.',
                    settings.DEFAULT_FROM_EMAIL,
                    [request.user.email],
                    fail_silently=True,
                )
            if payment.plan.plan_type == ListingPlan.PlanType.CONTACT and payment.property:
                Notification.objects.create(
                    recipient=payment.property.seller,
                    property=payment.property,
                    message=f'A buyer unlocked contact access for your listing "{payment.property.title}".',
                    event_type='seller_contact_unlocked',
                    related_url='/dashboard',
                )
            notify_admins(
                f'Payment captured for plan "{payment.plan.name}".',
                prop=payment.property,
                event_type='payment_captured',
            )
        return Response(PaymentRecordSerializer(
            payment,
            context={'request': request},
        ).data)

    @staticmethod
    def _apply_plan(payment):
        now = timezone.now()
        plan = payment.plan
        if plan.plan_type == ListingPlan.PlanType.LISTING:
            prop = payment.property
            if prop is None:
                raise ValidationError({'payment': 'The listing payment has no property.'})
            prop.listing_fee_paid = True
            prop.save(update_fields=['listing_fee_paid', 'updated_at'])
        elif plan.plan_type == ListingPlan.PlanType.FEATURED:
            prop = payment.property
            if prop is None:
                raise ValidationError({'payment': 'The featured payment has no property.'})
            prop.is_featured = True
            prop.featured_until = now + timedelta(days=plan.duration_days)
            prop.save(update_fields=['is_featured', 'featured_until', 'updated_at'])
        elif plan.plan_type == ListingPlan.PlanType.SUBSCRIPTION:
            SellerSubscription.objects.create(
                seller=payment.user,
                plan=plan,
                payment=payment,
                starts_at=now,
                ends_at=now + timedelta(days=plan.duration_days),
            )


class PaymentRecordViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PaymentRecordSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = PaymentRecord.objects.select_related(
            'plan',
            'property',
            'property__seller',
            'property__seller__profile',
            'user',
            'user__profile',
        ).prefetch_related('invoice')
        if has_role(self.request.user, 'admin'):
            return queryset
        return queryset.filter(user=self.request.user)

    @action(detail=True, methods=['post'], url_path='refund')
    @transaction.atomic
    def refund(self, request, pk=None):
        if not has_role(request.user, 'admin'):
            raise PermissionDenied('Only an administrator can issue a payment refund.')
        payment = PaymentRecord.objects.select_for_update().select_related(
            'plan',
        ).get(pk=self.get_object().pk)
        if payment.status != PaymentRecord.Status.PAID:
            raise ValidationError({'status': 'Only captured payments can be refunded.'})
        reason = str(request.data.get('reason', '')).strip()
        if not reason:
            raise ValidationError({'reason': 'Provide a refund reason.'})
        amount_minor = int((payment.amount * Decimal('100')).quantize(
            Decimal('1'),
            rounding=ROUND_HALF_UP,
        ))
        refund = create_refund(payment.gateway_payment_id, amount_minor, reason)
        if (
            not refund.get('id')
            or refund.get('payment_id') != payment.gateway_payment_id
            or refund.get('amount') != amount_minor
            or refund.get('status') not in ['processed', 'pending']
        ):
            raise PaymentGatewayError('The payment provider returned an invalid refund response.')
        payment.gateway_refund_id = refund['id']
        payment.refund_reason = reason[:500]
        payment.status = (
            PaymentRecord.Status.REFUNDED
            if refund['status'] == 'processed'
            else PaymentRecord.Status.REFUND_PENDING
        )
        payment.save(update_fields=[
            'gateway_refund_id', 'refund_reason', 'status',
        ])
        AuditLog.objects.create(
            actor=request.user,
            action='payment_refund_requested',
            entity_type='payment',
            entity_id=payment.pk,
            summary=f'Refund requested for payment #{payment.pk}.',
        )
        Notification.objects.create(
            recipient=payment.user,
            message=f'A refund was initiated for "{payment.plan.name}".',
            event_type='payment_refund',
            related_url='/dashboard',
        )
        return Response(PaymentRecordSerializer(payment).data)


class SellerSubscriptionViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsSeller]
    serializer_class = SellerSubscriptionSerializer

    def get_queryset(self):
        return SellerSubscription.objects.filter(
            seller=self.request.user,
        ).select_related('plan', 'payment')


class InvoiceViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = InvoiceSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = Invoice.objects.select_related('payment', 'payment__user')
        if has_role(self.request.user, 'admin'):
            return queryset
        return queryset.filter(payment__user=self.request.user)


class PropertyTransactionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PropertyTransactionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = PropertyTransaction.objects.select_related(
            'commission',
            'booking',
            'booking__buyer',
            'booking__property',
            'booking__property__seller',
        )
        user = self.request.user
        if has_role(user, 'admin'):
            return queryset
        if has_role(user, 'seller'):
            return queryset.filter(booking__property__seller=user)
        if has_role(user, 'buyer'):
            return queryset.filter(booking__buyer=user)
        return queryset.none()

    @action(detail=True, methods=['post'], url_path='advance')
    @transaction.atomic
    def advance(self, request, pk=None):
        item = self.get_object()
        booking = item.booking
        is_admin = has_role(request.user, 'admin')
        is_seller = has_role(request.user, 'seller') and booking.property.seller_id == request.user.id
        is_buyer = bool(booking) and has_role(request.user, 'buyer') and booking.buyer_id == request.user.id
        if not (is_admin or is_seller or is_buyer):
            raise PermissionDenied('You are not part of this property transaction.')
        next_status = request.data.get('status')
        transitions = {
            PropertyTransaction.Status.INTEREST: [PropertyTransaction.Status.OFFER, PropertyTransaction.Status.CANCELLED],
            PropertyTransaction.Status.OFFER: [PropertyTransaction.Status.AGREEMENT, PropertyTransaction.Status.CANCELLED],
            PropertyTransaction.Status.AGREEMENT: [PropertyTransaction.Status.DEPOSIT, PropertyTransaction.Status.CANCELLED],
            PropertyTransaction.Status.DEPOSIT: [PropertyTransaction.Status.CLOSING, PropertyTransaction.Status.CANCELLED],
            PropertyTransaction.Status.CLOSING: [PropertyTransaction.Status.COMPLETED, PropertyTransaction.Status.CANCELLED],
        }
        if next_status not in transitions.get(item.status, []):
            raise ValidationError({'status': 'This transaction stage transition is not allowed.'})
        if (is_buyer or is_seller) and next_status != PropertyTransaction.Status.CANCELLED:
            raise PermissionDenied('Only an administrator can advance the sale and settlement stages.')
        agreed_amount = request.data.get('agreed_amount')
        if agreed_amount is not None:
            try:
                agreed_amount = Decimal(str(agreed_amount))
            except InvalidOperation:
                raise ValidationError({'agreed_amount': 'Enter a valid agreed amount.'})
            if agreed_amount <= 0:
                raise ValidationError({'agreed_amount': 'Agreed amount must be greater than zero.'})
            item.agreed_amount = agreed_amount
        if next_status == PropertyTransaction.Status.COMPLETED and not item.agreed_amount:
            raise ValidationError({
                'agreed_amount': 'Record the seller-agreed amount before completing the transaction.',
            })
        note = str(request.data.get('notes', '')).strip()
        if note:
            item.notes = f'{item.notes}\n{note}'.strip()
        item.status = next_status
        item.updated_by = request.user
        if next_status == PropertyTransaction.Status.COMPLETED:
            item.completed_at = timezone.now()
        item.save()
        if next_status == PropertyTransaction.Status.COMPLETED:
            prop = booking.property
            final_status = (
                Property.Status.RENTED
                if prop.listing_type == Property.ListingType.RENT
                else Property.Status.SOLD
            )
            # Completing the admin's settlement records commission and payout
            # amounts. The seller alone confirms the public listing is sold or
            # rented via the property action after the deal is actually done.
            if prop.status not in [Property.Status.APPROVED, final_status]:
                raise ValidationError({
                    'status': 'Only an approved, available property can complete a transaction.',
                })
            bond = SellerCommissionBond.objects.filter(
                seller=prop.seller,
                status=SellerCommissionBond.Status.ACCEPTED,
            ).first()
            if not bond:
                raise ValidationError({'commission_bond': 'An accepted seller commission bond is required before completing this sale.'})
            if prop.status == final_status:
                rate = Decimal(str(bond.commission_rate_percent))
                if rate < 0 or rate > 100:
                    raise ValidationError({'commission': 'The marketplace commission rate must be between 0 and 100 percent.'})
                seller_amount = item.agreed_amount
                commission_amount = (
                    seller_amount * rate / Decimal('100')
                ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                buyer_total = seller_amount + commission_amount
                item.agreed_amount = buyer_total
                item.save(update_fields=['agreed_amount', 'updated_at'])
                Commission.objects.get_or_create(
                    transaction=item,
                    defaults={
                        'rate_percent': rate,
                        'amount_due': commission_amount,
                        'seller_net_amount': seller_amount,
                        'currency': prop.currency,
                    },
                )
        AuditLog.objects.create(
            actor=request.user,
            action=f'transaction_{next_status}',
            entity_type='transaction',
            entity_id=item.pk,
            summary=f'Property transaction #{item.pk} moved to {next_status}.',
        )
        for recipient in [booking.buyer, booking.property.seller]:
            Notification.objects.create(
                recipient=recipient,
                booking=booking,
                property=booking.property,
                message=f'The transaction for "{booking.property.title}" moved to {next_status}.',
                event_type=f'transaction_{next_status}',
                related_url='/dashboard',
            )
        return Response(self.get_serializer(item).data)


class CommissionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CommissionSerializer
    permission_classes = [IsAdmin]
    queryset = Commission.objects.select_related(
        'transaction',
        'transaction__booking',
        'transaction__booking__property',
        'transaction__booking__buyer',
    )

    @action(detail=True, methods=['post'], url_path='settle')
    def settle(self, request, pk=None):
        commission = self.get_object()
        if commission.status != Commission.Status.DUE:
            raise ValidationError({'status': 'Only due commissions can be settled.'})
        commission.status = Commission.Status.PAID
        commission.settled_at = timezone.now()
        commission.save(update_fields=['status', 'settled_at'])
        AuditLog.objects.create(
            actor=request.user,
            action='commission_settled',
            entity_type='commission',
            entity_id=commission.pk,
            summary=f'Commission for transaction #{commission.transaction_id} marked settled.',
        )
        return Response(self.get_serializer(commission).data)

    @action(detail=True, methods=['post'], url_path='seller-payout')
    @transaction.atomic
    def seller_payout(self, request, pk=None):
        commission = Commission.objects.select_for_update().select_related(
            'transaction__booking__property',
        ).get(pk=self.get_object().pk)
        if commission.transaction.status != PropertyTransaction.Status.COMPLETED:
            raise ValidationError({'status': 'Complete the sale before marking the seller payout.'})
        if commission.seller_payout_status != Commission.SellerPayoutStatus.DUE:
            raise ValidationError({'status': 'The seller payout has already been marked paid.'})
        commission.seller_payout_status = Commission.SellerPayoutStatus.PAID
        commission.seller_paid_at = timezone.now()
        commission.status = Commission.Status.PAID
        commission.settled_at = commission.seller_paid_at
        commission.save(update_fields=[
            'seller_payout_status', 'seller_paid_at', 'status', 'settled_at',
        ])
        prop = commission.transaction.booking.property
        Notification.objects.create(
            recipient=prop.seller,
            property=prop,
            message=(
                f'Sale payment status for "{prop.title}": marketplace commission of '
                f'{commission.amount_due} {commission.currency} at {commission.rate_percent}% was added to your agreed seller amount. '
                f'Your net proceeds of {commission.seller_net_amount} {commission.currency} were paid. '
                'Seller payout status: PAID.'
            ),
            event_type='seller_payout_paid',
            related_url='/dashboard',
        )
        if prop.seller.email:
            send_mail(
                'Haven sale payment status: paid',
                f'Sale payment status for "{prop.title}": marketplace commission of {commission.amount_due} {commission.currency} at {commission.rate_percent}% was added to your agreed seller amount. Your seller net payout of {commission.seller_net_amount} {commission.currency} was marked PAID.',
                settings.DEFAULT_FROM_EMAIL,
                [prop.seller.email],
                fail_silently=True,
            )
        AuditLog.objects.create(
            actor=request.user,
            action='seller_payout_settled',
            entity_type='commission',
            entity_id=commission.pk,
            summary=f'Seller payout of {commission.seller_net_amount} {commission.currency} marked paid for transaction #{commission.transaction_id}.',
        )
        return Response(self.get_serializer(commission).data)


class AdminReportView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        start = self._date_parameter(request, 'from')
        end = self._date_parameter(request, 'to')
        if start and end and start > end:
            raise ValidationError({'from': 'Start date must not be after end date.'})
        payments = PaymentRecord.objects.filter(status=PaymentRecord.Status.PAID)
        commissions = Commission.objects.all()
        if start:
            payments = payments.filter(paid_at__date__gte=start)
            commissions = commissions.filter(created_at__date__gte=start)
        if end:
            payments = payments.filter(paid_at__date__lte=end)
            commissions = commissions.filter(created_at__date__lte=end)
        metrics = {
            'property_counts': dict(
                Property.objects.values_list('status').annotate(count=Count('id')),
            ),
            'seller_verification_counts': dict(
                Profile.objects.filter(role=Profile.Role.SELLER)
                .values_list('verification_status')
                .annotate(count=Count('id')),
            ),
            'booking_counts': dict(
                Booking.objects.values_list('status').annotate(count=Count('id')),
            ),
            'paid_payment_count': payments.count(),
            'gross_payment_amount': payments.aggregate(total=Sum('amount'))['total'] or Decimal('0.00'),
            'commission_total': commissions.exclude(status=Commission.Status.WAIVED)
            .aggregate(total=Sum('amount_due'))['total'] or Decimal('0.00'),
            'commission_due': commissions.filter(status=Commission.Status.DUE)
            .aggregate(total=Sum('amount_due'))['total'] or Decimal('0.00'),
            'commission_paid': commissions.filter(status=Commission.Status.PAID)
            .aggregate(total=Sum('amount_due'))['total'] or Decimal('0.00'),
            'seller_payout_due': commissions.filter(
                seller_payout_status=Commission.SellerPayoutStatus.DUE,
            ).aggregate(total=Sum('seller_net_amount'))['total'] or Decimal('0.00'),
        }
        if request.query_params.get('download') == 'csv':
            response = HttpResponse(content_type='text/csv')
            response['Content-Disposition'] = 'attachment; filename="haven-marketplace-report.csv"'
            writer = csv.writer(response)
            writer.writerow(['Metric', 'Value'])
            for key, value in metrics.items():
                if isinstance(value, dict):
                    for label, count in value.items():
                        writer.writerow([f'{key}.{label}', count])
                else:
                    writer.writerow([key, value])
            return response
        return Response(metrics)

    @staticmethod
    def _date_parameter(request, key):
        value = request.query_params.get(key)
        if not value:
            return None
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise ValidationError({key: 'Use an ISO date in YYYY-MM-DD format.'})


class AuditLogListView(generics.ListAPIView):
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdmin]
    queryset = AuditLog.objects.select_related('actor')

    def get_queryset(self):
        queryset = super().get_queryset()
        entity_type = self.request.query_params.get('entity_type')
        if entity_type:
            queryset = queryset.filter(entity_type=entity_type)
        return queryset[:500]
