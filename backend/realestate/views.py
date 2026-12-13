from io import BytesIO
from decimal import Decimal, InvalidOperation

from django.contrib.auth import get_user_model
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.db.models import Prefetch, Q
from django.db import transaction
from django.core.mail import send_mail
from django.utils.crypto import constant_time_compare, salted_hmac
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils import timezone
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    AdminVoicePhrase,
    AuditLog,
    Booking,
    Commission,
    Favorite,
    Notification,
    Property,
    PropertyMedia,
    PropertyStatusHistory,
    PropertyTransaction,
    SellerCommissionBond,
)
from .permissions import IsAdmin, IsBuyer, IsSeller, has_role
from .sale_workflow import ADMIN_RECORDED_SALE_MESSAGE, mark_property_sold
from .serializers import (
    BookingSerializer,
    AdminRegistrationSerializer,
    FavoriteSerializer,
    NotificationSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    PropertySerializer,
    RegistrationSerializer,
    UserSerializer,
)


def notify_admins(message, *, booking=None, prop=None, event_type='general', related_url=''):
    admin_users = get_user_model().objects.filter(Q(is_staff=True) | Q(is_superuser=True))
    Notification.objects.bulk_create([
        Notification(
            recipient=admin,
            booking=booking,
            property=prop,
            message=message,
            event_type=event_type,
            related_url=related_url,
        )
        for admin in admin_users
    ])


def property_media_prefetch(lookup='media'):
    return Prefetch(
        lookup,
        queryset=PropertyMedia.objects.defer('blob'),
        to_attr='media_metadata',
    )


def admin_voice_phrase_hash(phrase):
    normalized = ' '.join(''.join(
        character.lower() if character.isalnum() else ' '
        for character in str(phrase)
    ).split())
    return salted_hmac(
        'realestate.admin_voice_phrase',
        normalized,
        algorithm='sha256',
    ).hexdigest()


class AdminVoicePhraseSetupView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        return Response({'configured': AdminVoicePhrase.objects.filter(user=request.user).exists()})

    def post(self, request):
        phrase = str(request.data.get('phrase', '')).strip()
        if len(phrase) < 3 or len(phrase) > 200:
            raise ValidationError({'phrase': 'Speak a phrase between 3 and 200 characters.'})
        AdminVoicePhrase.objects.update_or_create(
            user=request.user,
            defaults={'phrase_hash': admin_voice_phrase_hash(phrase)},
        )
        return Response({'detail': 'Your admin voice phrase has been saved.'})

    def delete(self, request):
        AdminVoicePhrase.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminVoicePhraseCheckView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = 'admin_voice_phrase_check'

    def post(self, request):
        username = str(request.data.get('username', '')).strip()
        phrase = str(request.data.get('phrase', '')).strip()
        User = get_user_model()
        user = User.objects.filter(
            username__iexact=username,
            is_active=True,
            is_staff=True,
        ).first() if username else None
        saved = AdminVoicePhrase.objects.filter(user=user).first() if user else None
        if not saved:
            return Response({'configured': False, 'matched': False})
        matched = bool(phrase) and constant_time_compare(
            saved.phrase_hash,
            admin_voice_phrase_hash(phrase),
        )
        return Response({'configured': True, 'matched': matched})


class RegisterView(generics.CreateAPIView):
    serializer_class = RegistrationSerializer
    permission_classes = [permissions.AllowAny]


class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user, context={'request': request}).data)


class AdminRegistrationView(generics.CreateAPIView):
    serializer_class = AdminRegistrationSerializer
    permission_classes = [IsAdmin]

class PropertyMediaContentView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, pk):
        try:
            media = PropertyMedia.objects.select_related(
                'property',
                'property__seller',
            ).get(pk=pk)
        except PropertyMedia.DoesNotExist:
            raise NotFound('Property media not found.')

        is_admin = has_role(request.user, 'admin')
        is_owner = has_role(request.user, 'seller') and media.property.seller_id == request.user.id
        if not is_admin and not is_owner and (
            media.property.status not in [Property.Status.APPROVED, Property.Status.SOLD]
            or media.media_type == PropertyMedia.MediaType.DOCUMENT
        ):
            raise NotFound('Property media not found.')

        response = FileResponse(
            BytesIO(bytes(media.blob)),
            as_attachment=media.media_type == PropertyMedia.MediaType.DOCUMENT,
            filename=media.file_name,
            content_type=media.content_type,
        )
        response['X-Content-Type-Options'] = 'nosniff'
        return response


class PasswordResetRequestView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = 'password_reset'

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email']
        users = get_user_model().objects.filter(
            email__iexact=email,
            is_active=True,
        )
        for user in users:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            reset_url = (
                f'{settings.FRONTEND_URL}/password-reset/confirm'
                f'?uid={uid}&token={token}'
            )
            send_mail(
                subject='Reset your Haven Properties password',
                message=(
                    f'Hello {user.first_name or user.username},\n\n'
                    f'Use this link to reset your password:\n{reset_url}\n\n'
                    'If you did not request a reset, you can ignore this email.'
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=False,
            )
        return Response({
            'detail': 'If an account exists for this email, a password reset link has been sent.',
        })


class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = 'password_reset_confirm'

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail': 'Your password has been reset. You can now sign in.'})


class PropertyViewSet(viewsets.ModelViewSet):
    serializer_class = PropertySerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['include_seller_contact'] = self.action == 'retrieve'
        return context

    def get_queryset(self):
        user = self.request.user
        queryset = Property.objects.select_related('seller').prefetch_related(
            property_media_prefetch(),
        )
        if has_role(user, 'admin'):
            queryset = queryset
        elif has_role(user, 'seller'):
            queryset = queryset.filter(seller=user)
        else:
            queryset = queryset.filter(
                status__in=[Property.Status.APPROVED, Property.Status.SOLD, Property.Status.RENTED],
            )
        return self._apply_filters(queryset)

    def _apply_filters(self, queryset):
        params = self.request.query_params
        filters = {
            'listing_type': (Property.ListingType.choices, 'listing_type'),
            'property_type': (Property.PropertyType.choices, 'property_type'),
            'furnishing': (Property.Furnishing.choices, 'furnishing'),
        }
        for parameter, (choices, field) in filters.items():
            value = params.get(parameter)
            if value:
                allowed = {choice[0] for choice in choices}
                if value not in allowed:
                    raise ValidationError({parameter: 'Choose a valid filter value.'})
                queryset = queryset.filter(**{field: value})
        for parameter, field in (
            ('city', 'city__icontains'),
            ('locality', 'locality__icontains'),
            ('pincode', 'pincode'),
        ):
            value = params.get(parameter, '').strip()
            if value:
                queryset = queryset.filter(**{field: value})
        query = params.get('q', '').strip()
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(description__icontains=query)
                | Q(address__icontains=query)
                | Q(city__icontains=query)
                | Q(locality__icontains=query)
                | Q(property_code__icontains=query)
            )
        status_filter = params.get('status')
        if status_filter:
            if status_filter not in {choice[0] for choice in Property.Status.choices}:
                raise ValidationError({'status': 'Choose a valid property status.'})
            queryset = queryset.filter(status=status_filter)
        for parameter, operator in (('min_price', 'gte'), ('max_price', 'lte'),
                                    ('min_area', 'gte'), ('max_area', 'lte')):
            value = params.get(parameter)
            if value in (None, ''):
                continue
            try:
                number = Decimal(value)
            except (InvalidOperation, TypeError):
                raise ValidationError({parameter: 'Enter a valid number.'})
            if number < 0:
                raise ValidationError({parameter: 'Value cannot be negative.'})
            field = 'price' if 'price' in parameter else 'area'
            queryset = queryset.filter(**{f'{field}__{operator}': number})
        bedrooms = params.get('bedrooms')
        if bedrooms:
            try:
                bedroom_count = int(bedrooms)
            except ValueError:
                raise ValidationError({'bedrooms': 'Enter a valid bedroom count.'})
            if bedroom_count < 0:
                raise ValidationError({'bedrooms': 'Bedroom count cannot be negative.'})
            queryset = queryset.filter(bedrooms__gte=bedroom_count) if bedroom_count >= 4 else queryset.filter(
                bedrooms=bedroom_count,
            )
        if params.get('featured') == 'true':
            queryset = queryset.filter(is_featured=True, featured_until__gt=timezone.now())
        return queryset.order_by('-is_featured', '-created_at')

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [permissions.IsAuthenticated()]
        if self.action == 'mark_sold':
            return [permissions.IsAuthenticated()]
        if self.action in ['mine', 'mark_rented']:
            return [IsSeller()]
        return [permissions.AllowAny()]

    def perform_create(self, serializer):
        if not has_role(self.request.user, 'seller'):
            raise PermissionDenied('Only seller accounts can submit properties.')
        if not SellerCommissionBond.objects.filter(
            seller=self.request.user,
            status=SellerCommissionBond.Status.ACCEPTED,
        ).exists():
            raise ValidationError({
                'commission_bond': 'Submit your signed commission bond and wait for administrator acceptance before listing a property.',
            })
        if (
            settings.REQUIRE_VERIFIED_SELLER
            and self.request.user.profile.verification_status != 'verified'
        ):
            raise ValidationError({
                'seller_verification': 'Submit your seller verification documents and wait for admin approval before listing.',
            })
        listing_fee_paid = not settings.REQUIRE_LISTING_PAYMENT
        prop = serializer.save(
            seller=self.request.user,
            listing_fee_paid=listing_fee_paid,
        )
        PropertyStatusHistory.objects.create(
            property=prop,
            status=prop.status,
            changed_by=self.request.user,
        )
        AuditLog.objects.create(
            actor=self.request.user,
            action='property_submitted',
            entity_type='property',
            entity_id=prop.pk,
            summary=f'Property {prop.property_code} submitted for review.',
        )
        notify_admins(
            f'New property submitted for review: {prop.title}',
            prop=prop,
            event_type='property_submitted',
            related_url=f'/admin/property-review/{prop.pk}',
        )

    def perform_update(self, serializer):
        prop = self.get_object()
        if not has_role(self.request.user, 'seller') or prop.seller_id != self.request.user.id:
            raise PermissionDenied('You can only edit your own property.')
        if (
            settings.REQUIRE_VERIFIED_SELLER
            and self.request.user.profile.verification_status != 'verified'
        ):
            raise ValidationError({
                'seller_verification': 'A verified seller account is required to edit listings.',
            })
        if prop.status == Property.Status.SOLD:
            raise ValidationError('Sold properties cannot be edited.')
        prop = serializer.save()
        PropertyStatusHistory.objects.create(
            property=prop,
            status=prop.status,
            changed_by=self.request.user,
        )
        AuditLog.objects.create(
            actor=self.request.user,
            action='property_updated',
            entity_type='property',
            entity_id=prop.pk,
            summary=f'Property {prop.property_code} updated and returned to review.',
        )
        notify_admins(
            f'Updated property submitted for review: {prop.title}',
            prop=prop,
            event_type='property_updated',
        )

    def perform_destroy(self, instance):
        if not has_role(self.request.user, 'seller') or instance.seller_id != self.request.user.id:
            raise PermissionDenied('You can only remove your own property.')
        if instance.status in [Property.Status.APPROVED, Property.Status.SOLD, Property.Status.ARCHIVED]:
            raise ValidationError('Approved or sold properties cannot be deleted.')
        instance.delete()

    @action(detail=False, methods=['get'], permission_classes=[IsSeller], url_path='mine')
    def mine(self, request):
        queryset = Property.objects.filter(seller=request.user).prefetch_related(
            property_media_prefetch(),
        )
        return Response(self.get_serializer(queryset, many=True).data)

    @action(detail=True, methods=['post'], url_path='mark-sold')
    @transaction.atomic
    def mark_sold(self, request, pk=None):
        prop = self.get_object()
        if not has_role(request.user, 'admin') and (
            not has_role(request.user, 'seller') or prop.seller_id != request.user.id
        ):
            raise PermissionDenied('Only the listing seller or an administrator can mark it sold.')
        if not SellerCommissionBond.objects.filter(
            seller=prop.seller,
            status=SellerCommissionBond.Status.ACCEPTED,
        ).exists():
            raise ValidationError({'commission_bond': 'An accepted seller commission bond is required before recording a sale.'})
        prop, commission = mark_property_sold(
            prop,
            request.user,
            request.data.get('sale_amount'),
        )
        payment_message = (
            f'Sale payment status for {prop.title}: buyer total INR {commission.amount_due + commission.seller_net_amount}; '
            f'commission added is INR {commission.amount_due} ({commission.rate_percent}% of your agreed amount); '
            f'your net proceeds are INR {commission.seller_net_amount}. Commission status: {commission.status}. '
            'The administrator will update you when the seller payout is settled.'
        )
        Notification.objects.create(
            recipient=prop.seller,
            property=prop,
            message=payment_message,
            event_type='sale_commission_due',
            related_url='/dashboard?tab=sales',
        )
        send_mail(
            'Haven sale and commission status',
            payment_message,
            settings.DEFAULT_FROM_EMAIL,
            [prop.seller.email] if prop.seller.email else [],
            fail_silently=True,
        )
        notify_admins(
            f'Sale recorded for {prop.property_code}. Commission due: INR {commission.amount_due} at {commission.rate_percent}%. Seller net proceeds: INR {commission.seller_net_amount}.',
            prop=prop,
            event_type='sale_commission_due',
            related_url='/dashboard?tab=sales',
        )
        AuditLog.objects.create(
            actor=request.user,
            action='property_marked_sold',
            entity_type='property',
            entity_id=prop.pk,
            summary=(
                f'Property {prop.property_code} marked sold by {request.user.username}; '
                f'{commission.rate_percent}% commission of {commission.amount_due} {commission.currency} recorded.'
            ),
        )
        return Response(self.get_serializer(prop).data)

    @action(detail=True, methods=['post'], url_path='cancel-sale')
    @transaction.atomic
    def cancel_sale(self, request, pk=None):
        if not has_role(request.user, 'admin'):
            raise PermissionDenied('Only an administrator can cancel a recorded sale.')
        prop = Property.objects.select_for_update().get(pk=pk)
        if prop.status != Property.Status.SOLD:
            raise ValidationError({'status': 'Only sold listings have a recorded sale to cancel.'})
        reason = str(request.data.get('reason', '')).strip()
        if not reason:
            raise ValidationError({'reason': 'Add a reason for cancelling the sale record.'})
        sale = PropertyTransaction.objects.select_for_update().filter(
            booking__property=prop,
            status=PropertyTransaction.Status.COMPLETED,
        ).order_by('-completed_at', '-created_at').first()
        if not sale:
            raise ValidationError({'sale': 'No completed sale record was found for this property.'})
        commission = getattr(sale, 'commission', None)
        if not commission:
            raise ValidationError({'commission': 'The sale has no commission record to cancel.'})
        if (
            commission.status == Commission.Status.PAID
            or commission.seller_payout_status == Commission.SellerPayoutStatus.PAID
        ):
            raise ValidationError({'commission': 'A commission or seller payout has already been settled; this sale cannot be cancelled here.'})
        sale.status = PropertyTransaction.Status.CANCELLED
        sale.notes = f'{sale.notes}\nSale record cancelled by admin: {reason}'.strip()
        sale.updated_by = request.user
        sale.save(update_fields=['status', 'notes', 'updated_by', 'updated_at'])
        commission.status = Commission.Status.WAIVED
        commission.seller_payout_status = Commission.SellerPayoutStatus.WAIVED
        commission.save(update_fields=['status', 'seller_payout_status'])
        if sale.booking_id:
            booking = Booking.objects.select_for_update().get(pk=sale.booking_id)
            booking.status = Booking.Status.CANCELLED
            booking.reviewed_by = request.user
            booking.reviewed_at = timezone.now()
            booking.save(update_fields=['status', 'reviewed_by', 'reviewed_at'])
        prop.status = Property.Status.ARCHIVED
        prop.save(update_fields=['status', 'updated_at'])
        PropertyStatusHistory.objects.create(
            property=prop,
            status=prop.status,
            reason=f'Sale record cancelled; listing archived. {reason}'[:500],
            changed_by=request.user,
        )
        AuditLog.objects.create(
            actor=request.user,
            action='property_sale_cancelled',
            entity_type='property',
            entity_id=prop.pk,
            summary=f'Sale record for {prop.property_code} cancelled: {reason}',
        )
        message = (
            f'The Haven sale and commission record for "{prop.title}" was cancelled by an administrator. '
            f'Reason: {reason}. The listing has been archived and is hidden from customers.'
        )
        Notification.objects.create(
            recipient=prop.seller,
            property=prop,
            message=message,
            event_type='sale_record_cancelled',
            related_url='/dashboard?tab=sales',
        )
        if sale.booking_id and booking.message != ADMIN_RECORDED_SALE_MESSAGE:
            Notification.objects.create(
                recipient=booking.buyer,
                booking=booking,
                property=prop,
                message=f'The buyer request and Haven sale for "{prop.title}" were cancelled by an administrator. Reason: {reason}',
                event_type='sale_record_cancelled',
                related_url='/dashboard',
            )
        send_mail(
            'Haven sale record cancelled', message, settings.DEFAULT_FROM_EMAIL,
            [prop.seller.email] if prop.seller.email else [], fail_silently=True,
        )
        return Response(self.get_serializer(prop).data)

    @action(detail=True, methods=['post'], url_path='mark-rented')
    def mark_rented(self, request, pk=None):
        prop = self.get_object()
        if prop.seller_id != request.user.id:
            raise PermissionDenied('You can only manage your own property.')
        if prop.listing_type != Property.ListingType.RENT:
            raise ValidationError('Only rental listings can be marked rented.')
        if prop.status != Property.Status.APPROVED:
            raise ValidationError('Only approved rental listings can be marked rented.')
        prop.status = Property.Status.RENTED
        prop.save(update_fields=['status', 'updated_at'])
        PropertyStatusHistory.objects.create(
            property=prop,
            status=prop.status,
            changed_by=request.user,
        )
        AuditLog.objects.create(
            actor=request.user,
            action='property_marked_rented',
            entity_type='property',
            entity_id=prop.pk,
            summary=f'Property {prop.property_code} marked rented by its seller.',
        )
        return Response(self.get_serializer(prop).data)


class PropertyReviewView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request, pk):
        try:
            prop = Property.objects.prefetch_related(property_media_prefetch()).get(pk=pk)
        except Property.DoesNotExist:
            return Response({'detail': 'Property not found.'}, status=status.HTTP_404_NOT_FOUND)

        decision = request.data.get('status')
        if decision not in [Property.Status.APPROVED, Property.Status.REJECTED]:
            raise ValidationError({'status': 'Choose approved or rejected.'})
        if prop.status != Property.Status.PENDING:
            raise ValidationError({'status': 'Only pending properties can be reviewed.'})
        if (
            decision == Property.Status.APPROVED
            and not SellerCommissionBond.objects.filter(
                seller=prop.seller,
                status=SellerCommissionBond.Status.ACCEPTED,
            ).exists()
        ):
            raise ValidationError({
                'commission_bond': 'The seller must submit a signed commission bond and have it accepted before the listing can be approved.',
            })
        if (
            decision == Property.Status.APPROVED
            and settings.REQUIRE_VERIFIED_SELLER
            and prop.seller.profile.verification_status != 'verified'
        ):
            raise ValidationError({
                'status': 'The seller must be verified before the listing can be approved.',
            })
        if (
            decision == Property.Status.APPROVED
            and settings.REQUIRE_LISTING_PAYMENT
            and not prop.listing_fee_paid
        ):
            raise ValidationError({
                'status': 'The listing fee must be paid before this property can be approved.',
            })
        prop.status = decision
        prop.rejection_reason = (
            str(request.data.get('reason', '')).strip()
            if decision == Property.Status.REJECTED
            else ''
        )
        prop.save(update_fields=['status', 'rejection_reason', 'updated_at'])
        PropertyStatusHistory.objects.create(
            property=prop,
            status=prop.status,
            reason=prop.rejection_reason,
            changed_by=request.user,
        )
        AuditLog.objects.create(
            actor=request.user,
            action=f'property_{decision}',
            entity_type='property',
            entity_id=prop.pk,
            summary=f'Property {prop.property_code} was {decision}.',
        )
        Notification.objects.create(
            recipient=prop.seller,
            property=prop,
            message=f'Your property "{prop.title}" was {decision}.'
            + (f' Reason: {prop.rejection_reason}' if prop.rejection_reason else ''),
            event_type=f'property_{decision}',
            related_url='/dashboard',
        )
        return Response(PropertySerializer(prop, context={'request': request}).data)


class FavoriteViewSet(viewsets.ModelViewSet):
    serializer_class = FavoriteSerializer
    permission_classes = [IsBuyer]
    http_method_names = ['get', 'post', 'delete', 'head', 'options']

    def get_queryset(self):
        collection = self.request.query_params.get('collection')
        if collection and collection not in {choice[0] for choice in Favorite.Collection.choices}:
            raise ValidationError({'collection': 'Choose a valid collection.'})
        return Favorite.objects.filter(
            buyer=self.request.user,
            property__status=Property.Status.APPROVED,
            **({'collection': collection} if collection else {}),
        ).select_related('property', 'property__seller').prefetch_related(
            property_media_prefetch('property__media'),
        )

    def perform_create(self, serializer):
        _, created = Favorite.objects.get_or_create(
            buyer=self.request.user,
            property=serializer.validated_data['property'],
        )
        if not created:
            raise ValidationError({
                'property_id': 'This property is already saved. Remove it before changing its collection.',
            })


class BookingViewSet(viewsets.ModelViewSet):
    serializer_class = BookingSerializer
    http_method_names = ['get', 'post', 'head', 'options']

    def get_queryset(self):
        user = self.request.user
        queryset = Booking.objects.select_related(
            'property', 'property__seller', 'buyer', 'reviewed_by',
        ).prefetch_related(property_media_prefetch('property__media'))
        if has_role(user, 'admin'):
            return queryset
        if has_role(user, 'seller'):
            return queryset.filter(
                property__seller=user,
                status=Booking.Status.APPROVED,
            ).exclude(message=ADMIN_RECORDED_SALE_MESSAGE)
        if has_role(user, 'buyer'):
            return queryset.filter(buyer=user)
        return queryset.none()

    def get_permissions(self):
        if self.action == 'create':
            return [IsBuyer()]
        return [permissions.IsAuthenticated()]

    @transaction.atomic
    def perform_create(self, serializer):
        property_id = serializer.validated_data['property'].pk
        prop = Property.objects.select_for_update().get(
            pk=property_id,
            status=Property.Status.APPROVED,
        )
        if Booking.objects.filter(
            buyer=self.request.user,
            property=prop,
            status__in=[Booking.Status.PENDING, Booking.Status.APPROVED],
        ).exists():
            raise ValidationError({
                'property_id': 'You already have an active request for this property.',
            })
        booking = serializer.save(buyer=self.request.user, property=prop)
        AuditLog.objects.create(
            actor=self.request.user,
            action='booking_submitted',
            entity_type='booking',
            entity_id=booking.pk,
            summary=f'Buyer submitted a request for property {prop.property_code}.',
        )
        notify_admins(
            f'New booking request for {booking.property.title}.',
            booking=booking,
            prop=booking.property,
            event_type='booking_submitted',
            related_url='/dashboard',
        )


class BookingReviewView(APIView):
    permission_classes = [IsAdmin]

    @transaction.atomic
    def post(self, request, pk):
        try:
            booking = Booking.objects.select_for_update().select_related(
                'buyer', 'property', 'property__seller',
            ).get(pk=pk)
        except Booking.DoesNotExist:
            return Response({'detail': 'Booking not found.'}, status=status.HTTP_404_NOT_FOUND)
        decision = request.data.get('status')
        if decision not in [Booking.Status.APPROVED, Booking.Status.REJECTED]:
            raise ValidationError({'status': 'Choose approved or rejected.'})
        if booking.status != Booking.Status.PENDING:
            raise ValidationError({'status': 'Only pending bookings can be reviewed.'})
        booking.status = decision
        booking.reviewed_by = request.user
        booking.reviewed_at = timezone.now()
        booking.save(update_fields=['status', 'reviewed_by', 'reviewed_at'])
        if decision == Booking.Status.APPROVED:
            PropertyTransaction.objects.get_or_create(
                booking=booking,
            )
        AuditLog.objects.create(
            actor=request.user,
            action=f'booking_{decision}',
            entity_type='booking',
            entity_id=booking.pk,
            summary=f'Booking request {booking.pk} was {decision}.',
        )
        Notification.objects.create(
            recipient=booking.buyer,
            booking=booking,
            property=booking.property,
            message=f'Your request for "{booking.property.title}" was {decision}.',
            event_type=f'booking_{decision}',
            related_url='/dashboard',
        )
        if decision == Booking.Status.APPROVED:
            Notification.objects.create(
                recipient=booking.property.seller,
                booking=booking,
                property=booking.property,
                message=f'A booking for "{booking.property.title}" was approved.',
                event_type='booking_approved',
                related_url='/dashboard',
            )
        return Response(BookingSerializer(booking, context={'request': request}).data)


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user)


class NotificationReadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        try:
            notification = Notification.objects.get(pk=pk, recipient=request.user)
        except Notification.DoesNotExist:
            return Response({'detail': 'Notification not found.'}, status=status.HTTP_404_NOT_FOUND)
        notification.read_at = timezone.now()
        notification.save(update_fields=['read_at'])
        return Response(NotificationSerializer(notification).data)
