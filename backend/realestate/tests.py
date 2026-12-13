from io import BytesIO, StringIO
import re
from datetime import timedelta
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase
from PIL import Image, ImageDraw

from .models import (
    Booking,
    Commission,
    Invoice,
    ListingPlan,
    Notification,
    PaymentRecord,
    Profile,
    Property,
    PropertyEnquiry,
    PropertyTransaction,
    PropertyMedia,
    SellerVerificationDocument,
    SiteVisit,
    SellerCommissionBond,
)

User = get_user_model()


def test_signature_png():
    image = Image.new('RGBA', (320, 100), (255, 255, 255, 0))
    ImageDraw.Draw(image).line([(20, 70), (55, 35), (85, 72), (128, 24), (170, 67), (210, 36), (285, 64)], fill=(20, 50, 35, 255), width=5)
    output = BytesIO()
    image.save(output, format='PNG')
    return output.getvalue()


class RealEstateWorkflowTests(APITestCase):
    def setUp(self):
        self.buyer = User.objects.create_user(
            username='buyer-one',
            email='buyer@example.com',
            password='BuyerStrong!428',
        )
        Profile.objects.create(user=self.buyer, role=Profile.Role.BUYER, phone='555-0101')
        self.seller = User.objects.create_user(
            username='seller-one',
            email='seller@example.com',
            password='SellerStrong!428',
        )
        Profile.objects.create(
            user=self.seller,
            role=Profile.Role.SELLER,
            verification_status=Profile.VerificationStatus.VERIFIED,
        )
        self.other_seller = User.objects.create_user(
            username='seller-two',
            email='other@example.com',
            password='SellerStrong!428',
        )
        Profile.objects.create(
            user=self.other_seller,
            role=Profile.Role.SELLER,
            verification_status=Profile.VerificationStatus.VERIFIED,
        )
        signature = test_signature_png()
        for seller in [self.seller, self.other_seller]:
            SellerCommissionBond.objects.create(
                seller=seller,
                commission_rate_percent='1.00',
                signature_image=signature,
                signature_file_name='signature.png',
                status=SellerCommissionBond.Status.ACCEPTED,
                accepted_at=timezone.now(),
                next_reminder_at=timezone.now() + timedelta(days=2),
            )
        self.admin = User.objects.create_user(
            username='admin-one',
            email='admin@example.com',
            password='AdminStrong!428',
            is_staff=True,
        )
        self.property = Property.objects.create(
            seller=self.seller,
            title='Garden home',
            description='A bright home with a garden.',
            property_type=Property.PropertyType.BUILDING,
            address='12 Garden Road',
            city='Springfield',
            price='275000.00',
            area='1400.00',
            status=Property.Status.APPROVED,
        )
        self.pending_property = Property.objects.create(
            seller=self.other_seller,
            title='Pending land',
            description='A parcel awaiting review.',
            property_type=Property.PropertyType.LAND,
            address='5 Meadow Lane',
            city='Springfield',
            price='90000.00',
            area='7000.00',
        )

    def test_public_property_list_only_includes_approved_listings(self):
        response = self.client.get(reverse('property-list'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.data], [self.property.id])
        self.assertEqual(
            response.data[0]['property_code'],
            f'HAVEN{self.property.pk:03d}',
        )
        self.assertEqual(
            self.client.get(reverse('property-detail', args=[self.pending_property.id])).status_code,
            404,
        )

    def test_admin_property_list_includes_sold_listings_for_separate_register(self):
        self.property.status = Property.Status.SOLD
        self.property.save(update_fields=['status', 'updated_at'])
        self.client.force_authenticate(self.admin)

        response = self.client.get(reverse('property-list'))

        self.assertEqual(response.status_code, 200)
        statuses_by_id = {item['id']: item['status'] for item in response.data}
        self.assertEqual(statuses_by_id[self.property.id], Property.Status.SOLD)
        self.assertEqual(statuses_by_id[self.pending_property.id], Property.Status.PENDING)

    def test_seller_can_only_list_and_update_own_properties(self):
        self.client.force_authenticate(self.seller)
        for index in range(5):
            PropertyMedia.objects.create(
                property=self.property,
                file_name=f'garden-{index + 1}.jpg',
                content_type='image/jpeg',
                blob=b'image-data',
                media_type=PropertyMedia.MediaType.IMAGE,
            )
        PropertyMedia.objects.create(
            property=self.property,
            file_name='garden-patta.pdf',
            content_type='application/pdf',
            blob=b'%PDF test patta',
            media_type=PropertyMedia.MediaType.DOCUMENT,
        )

        listing = self.client.get(reverse('property-mine'))
        self.assertEqual([item['id'] for item in listing.data], [self.property.id])
        self.assertEqual(
            self.client.patch(
                reverse('property-detail', args=[self.pending_property.id]),
                {'title': 'Attempted edit'},
            ).status_code,
            404,
        )
        response = self.client.patch(
            reverse('property-detail', args=[self.property.id]),
            {'title': 'Updated garden home'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], Property.Status.PENDING)
        self.assertEqual(response.data['property_code'], self.property.property_code)

    def test_seller_can_mark_own_approved_property_sold_and_public_buyers_cannot_request_it(self):
        image = PropertyMedia.objects.create(
            property=self.property,
            file_name='garden.jpg',
            content_type='image/jpeg',
            blob=b'image-data',
            media_type=PropertyMedia.MediaType.IMAGE,
        )

        self.client.force_authenticate(self.other_seller)
        self.assertEqual(
            self.client.post(reverse('property-mark-sold', args=[self.pending_property.id])).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(reverse('property-mark-sold', args=[self.property.id])).status_code,
            404,
        )

        self.client.force_authenticate(self.seller)
        needs_approved_booking = self.client.post(
            reverse('property-mark-sold', args=[self.property.id]),
        )
        self.assertEqual(needs_approved_booking.status_code, 400)
        self.assertEqual(self.property.status, Property.Status.APPROVED)
        Booking.objects.create(
            buyer=self.buyer,
            property=self.property,
            status=Booking.Status.APPROVED,
            reviewed_by=self.admin,
            reviewed_at=timezone.now(),
        )
        response = self.client.post(
            reverse('property-mark-sold', args=[self.property.id]),
            {'sale_amount': '275000'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['status'], Property.Status.SOLD)
        self.property.refresh_from_db()
        self.assertEqual(self.property.status, Property.Status.SOLD)
        commission = Commission.objects.get(transaction__booking__property=self.property)
        self.assertEqual(str(commission.rate_percent), '1.00')
        self.assertEqual(str(commission.amount_due), '2750.00')
        self.assertEqual(str(commission.seller_net_amount), '275000.00')

        self.client.force_authenticate(None)
        public_list = self.client.get(reverse('property-list'))
        self.assertEqual([item['property_code'] for item in public_list.data], [self.property.property_code])
        self.assertEqual(
            self.client.get(reverse('property-detail', args=[self.property.id])).data['status'],
            Property.Status.SOLD,
        )
        image_response = self.client.get(reverse('property-media-content', args=[image.pk]))
        self.assertEqual(image_response.status_code, 200)
        self.assertEqual(b''.join(image_response.streaming_content), image.blob)

        self.client.force_authenticate(self.buyer)
        self.assertEqual(
            self.client.post(
                reverse('booking-list'),
                {'property_id': self.property.id},
            ).status_code,
            400,
        )

    def test_admin_can_mark_listing_sold_and_commission_uses_final_sale_amount(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            reverse('property-mark-sold', args=[self.property.pk]),
            {'sale_amount': '300000'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['status'], Property.Status.SOLD)
        commission = Commission.objects.get(transaction__booking__property=self.property)
        self.assertEqual(str(commission.amount_due), '3000.00')
        self.assertEqual(str(commission.seller_net_amount), '300000.00')

    def test_buyer_can_start_selling_without_losing_existing_purchase_records(self):
        booking = Booking.objects.create(
            buyer=self.buyer,
            property=self.property,
            status=Booking.Status.APPROVED,
            reviewed_by=self.admin,
            reviewed_at=timezone.now(),
        )
        self.client.force_authenticate(self.buyer)
        response = self.client.post(reverse('seller-activate'))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['role'], Profile.Role.SELLER)
        self.buyer.profile.refresh_from_db()
        self.assertEqual(self.buyer.profile.verification_status, Profile.VerificationStatus.UNVERIFIED)
        self.assertTrue(Booking.objects.filter(pk=booking.pk, buyer=self.buyer).exists())

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_signed_commission_bond_requires_admin_acceptance_and_downloads_as_pdf(self):
        seller = User.objects.create_user(
            username='bond-seller', email='bond-seller@example.com', password='SellerStrong!428',
        )
        Profile.objects.create(
            user=seller,
            role=Profile.Role.SELLER,
            verification_status=Profile.VerificationStatus.VERIFIED,
        )
        pending_property = Property.objects.create(
            seller=seller,
            title='Bond-gated land',
            description='A test land listing.',
            property_type=Property.PropertyType.LAND,
            address='77 Bond Road',
            city='Springfield',
            price='120000.00',
            area='900.00',
        )
        self.client.force_authenticate(self.admin)
        denied = self.client.post(
            reverse('property-review', args=[pending_property.pk]),
            {'status': Property.Status.APPROVED},
        )
        self.assertEqual(denied.status_code, 400)
        self.assertIn('commission_bond', denied.data)

        self.client.force_authenticate(seller)
        missing_ack_upload = SimpleUploadedFile('seller-signature.png', test_signature_png(), content_type='image/png')
        missing_ack = self.client.post(
            reverse('seller-commission-bond'),
            {'signature_image': missing_ack_upload},
            format='multipart',
        )
        self.assertEqual(missing_ack.status_code, 400)
        self.assertIn('has_read_agreed', missing_ack.data)
        upload = SimpleUploadedFile('seller-signature.png', test_signature_png(), content_type='image/png')
        submitted = self.client.post(
            reverse('seller-commission-bond'),
            {'signature_image': upload, 'has_read_agreed': 'true'},
            format='multipart',
        )
        self.assertEqual(submitted.status_code, 201, submitted.data)
        self.assertEqual(submitted.data['status'], SellerCommissionBond.Status.PENDING)
        self.assertIsNotNone(submitted.data['terms_accepted_at'])
        bond_id = submitted.data['id']
        self.assertTrue(Notification.objects.filter(
            recipient=self.admin, event_type='commission_bond_submitted',
        ).exists())

        self.client.force_authenticate(self.admin)
        admin_pdf = self.client.get(reverse('admin-commission-bond-document', args=[bond_id]))
        self.assertEqual(admin_pdf.status_code, 200)
        self.assertEqual(admin_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(b''.join(admin_pdf.streaming_content).startswith(b'%PDF'))
        accepted = self.client.post(
            reverse('admin-commission-bond-review', args=[bond_id]),
            {'status': SellerCommissionBond.Status.ACCEPTED},
        )
        self.assertEqual(accepted.status_code, 200, accepted.data)
        acceptance_notice = Notification.objects.get(
            recipient=seller, event_type='commission_bond_accepted',
        )
        self.assertIn('commission rate is 1.00%', acceptance_notice.message)

        approved = self.client.post(
            reverse('property-review', args=[pending_property.pk]),
            {'status': Property.Status.APPROVED},
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        self.client.force_authenticate(seller)
        seller_pdf = self.client.get(reverse('seller-commission-bond-document'))
        self.assertEqual(seller_pdf.status_code, 200)
        self.assertTrue(b''.join(seller_pdf.streaming_content).startswith(b'%PDF'))
        self.assertTrue(Notification.objects.filter(
            recipient=seller, event_type='commission_bond_accepted',
        ).exists())

    def test_accepted_bond_generates_english_payment_status_reminder_every_two_days(self):
        bond = SellerCommissionBond.objects.get(seller=self.seller)
        bond.next_reminder_at = timezone.now() - timedelta(minutes=1)
        bond.save(update_fields=['next_reminder_at'])
        self.client.force_authenticate(self.seller)
        response = self.client.post(reverse('seller-commission-bond-reminders'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['sent'], 1)
        reminder = Notification.objects.get(
            recipient=self.seller, event_type='commission_bond_payment_reminder',
        )
        self.assertIn('No commission payment is due', reminder.message)
        self.assertIn('accepted rate is 1.00%', reminder.message)
        bond.refresh_from_db()
        self.assertGreater(bond.next_reminder_at, timezone.now() + timedelta(hours=47))
        response = self.client.post(reverse('seller-commission-bond-reminders'))
        self.assertEqual(response.data['sent'], 0)

    def test_admin_payment_register_contains_buyer_seller_and_payer_details(self):
        plan = ListingPlan.objects.create(
            name='Contact access',
            plan_type=ListingPlan.PlanType.CONTACT,
            amount='129.00',
        )
        PaymentRecord.objects.create(
            user=self.buyer,
            plan=plan,
            property=self.property,
            amount='129.00',
            status=PaymentRecord.Status.PAID,
            gateway_order_id='order_payment_register',
            gateway_payment_id='pay_payment_register',
            receipt='receipt_payment_register',
        )
        self.client.force_authenticate(self.admin)
        response = self.client.get(reverse('payment-list'))
        self.assertEqual(response.status_code, 200)
        payment = response.data[0]
        self.assertEqual(payment['payer']['username'], self.buyer.username)
        self.assertEqual(payment['buyer']['username'], self.buyer.username)
        self.assertEqual(payment['seller']['username'], self.seller.username)
        self.assertEqual(payment['property']['property_code'], self.property.property_code)
        self.client.force_authenticate(self.buyer)
        buyer_history = self.client.get(reverse('payment-list'))
        self.assertEqual(buyer_history.status_code, 200)
        self.assertEqual(buyer_history.data[0]['seller']['email'], self.seller.email)

    def test_admin_review_approves_property_and_notifies_seller(self):
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            reverse('property-review', args=[self.pending_property.id]),
            {'status': Property.Status.APPROVED},
        )

        self.assertEqual(response.status_code, 200)
        self.pending_property.refresh_from_db()
        self.assertEqual(self.pending_property.status, Property.Status.APPROVED)
        self.assertTrue(Notification.objects.filter(
            recipient=self.other_seller,
            property=self.pending_property,
        ).exists())

    def test_booking_contact_is_released_to_seller_only_after_admin_approval(self):
        self.client.force_authenticate(self.buyer)
        request = self.client.post(
            reverse('booking-list'),
            {'property_id': self.property.id, 'message': 'Could I visit this weekend?'},
        )

        self.assertEqual(request.status_code, 201)
        booking_id = request.data['id']
        self.assertIsNone(request.data['buyer_contact'])
        self.assertTrue(Notification.objects.filter(
            recipient=self.admin,
            booking_id=booking_id,
        ).exists())

        self.client.force_authenticate(self.admin)
        approved = self.client.post(
            reverse('booking-review', args=[booking_id]),
            {'status': Booking.Status.APPROVED},
        )
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(approved.data['buyer_contact']['email'], self.buyer.email)
        self.assertTrue(Notification.objects.filter(
            recipient=self.seller,
            booking_id=booking_id,
        ).exists())

        self.client.force_authenticate(self.seller)
        seller_bookings = self.client.get(reverse('booking-list'))
        self.assertEqual(len(seller_bookings.data), 1)
        self.assertEqual(seller_bookings.data[0]['buyer_contact']['email'], self.buyer.email)

    def test_buyer_cannot_request_a_pending_property(self):
        self.client.force_authenticate(self.buyer)

        response = self.client.post(
            reverse('booking-list'),
            {'property_id': self.pending_property.id},
        )

        self.assertEqual(response.status_code, 400)

    def test_registration_creates_buyer_or_seller_profiles_without_admin_access(self):
        response = self.client.post(
            reverse('register'),
            {
                'username': 'new-seller',
                'email': 'new-seller@example.com',
                'password': 'SafePassword!982',
                'role': 'seller',
                'phone': '555-0199',
            },
        )

        self.assertEqual(response.status_code, 201)
        new_user = User.objects.get(username='new-seller')
        self.assertTrue(new_user.check_password('SafePassword!982'))
        self.assertEqual(new_user.profile.role, Profile.Role.SELLER)
        self.assertFalse(new_user.is_staff)
        self.assertEqual(new_user.profile.phone, '555-0199')

    def test_only_admins_can_register_additional_admin_accounts(self):
        payload = {
            'username': 'new-admin',
            'email': 'new-admin@example.com',
            'first_name': 'New',
            'last_name': 'Admin',
            'password': 'StrongAdminPassword!823',
        }
        self.client.force_authenticate(self.buyer)
        denied = self.client.post(reverse('admin-user-register'), payload)
        self.assertEqual(denied.status_code, 403)

        self.client.force_authenticate(self.admin)
        response = self.client.post(reverse('admin-user-register'), payload)

        self.assertEqual(response.status_code, 201, response.data)
        new_admin = User.objects.get(username='new-admin')
        self.assertTrue(new_admin.is_staff)
        self.assertFalse(new_admin.is_superuser)
        self.assertTrue(new_admin.check_password(payload['password']))

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
        FRONTEND_URL='http://frontend.test',
    )
    def test_password_reset_email_works_and_response_does_not_reveal_account_existence(self):
        request_url = reverse('password-reset')
        response = self.client.post(request_url, {'email': self.buyer.email})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.buyer.email])
        link = re.search(r'http://frontend\.test/password-reset/confirm\?\S+', mail.outbox[0].body).group(0)
        parameters = parse_qs(urlparse(link).query)
        reset = self.client.post(
            reverse('password-reset-confirm'),
            {
                'uid': parameters['uid'][0],
                'token': parameters['token'][0],
                'new_password': 'New-Strong!Password-6482',
            },
        )
        self.assertEqual(reset.status_code, 200, reset.data)
        self.buyer.refresh_from_db()
        self.assertTrue(self.buyer.check_password('New-Strong!Password-6482'))

        unknown = self.client.post(request_url, {'email': 'unknown@example.com'})
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(unknown.data, response.data)
        self.assertEqual(len(mail.outbox), 1)

    def test_seller_uploads_images_and_documents_but_public_listing_hides_documents(self):
        self.client.force_authenticate(self.seller)
        response = self.client.post(
            reverse('property-list'),
            {
                'title': 'New build',
                'description': 'A newly completed property.',
                'property_type': 'building',
                'address': '42 Pine Street',
                'city': 'Springfield',
                'price': '310000',
                'area': '1650',
                'area_unit': 'sq ft',
                'property_code': 'SELLER-CHOSEN',
                'uploaded_files': [
                    SimpleUploadedFile(f'front-{index}.jpg', f'image-data-{index}'.encode(), content_type='image/jpeg')
                    for index in range(5)
                ] + [SimpleUploadedFile('title-deed.pdf', b'pdf-data', content_type='application/pdf')],
                'media_types': ['image'] * 5 + ['document'],
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(
            response.data['property_code'],
            f'HAVEN{response.data["id"]:03d}',
        )
        self.assertNotEqual(response.data['property_code'], 'SELLER-CHOSEN')
        self.assertEqual(len(response.data['media']), 6)
        uploaded_media = [
            PropertyMedia.objects.get(pk=item['id'])
            for item in response.data['media']
        ]
        images = [item for item in uploaded_media if item.media_type == PropertyMedia.MediaType.IMAGE]
        image = images[0]
        document = next(item for item in uploaded_media if item.media_type == PropertyMedia.MediaType.DOCUMENT)
        self.assertEqual(len(images), 5)
        self.assertEqual(image.blob, b'image-data-0')
        self.assertEqual(image.file_name, 'front-0.jpg')
        self.assertEqual(document.blob, b'pdf-data')

        self.client.force_authenticate(None)
        self.assertEqual(
            self.client.get(reverse('property-media-content', args=[image.pk])).status_code,
            404,
        )
        self.client.force_authenticate(self.admin)
        admin_image = self.client.get(reverse('property-media-content', args=[image.pk]))
        self.assertEqual(admin_image.status_code, 200)
        self.assertEqual(b''.join(admin_image.streaming_content), image.blob)

        reviewed = self.client.post(
            reverse('property-review', args=[response.data['id']]),
            {'status': Property.Status.APPROVED},
        )
        self.assertEqual(reviewed.status_code, 200)
        self.assertEqual(len(reviewed.data['media']), 6)

        self.client.force_authenticate(self.buyer)
        public_listing = self.client.get(
            reverse('property-detail', args=[response.data['id']]),
        )
        self.assertEqual(public_listing.status_code, 200)
        self.assertEqual(
            [item['media_type'] for item in public_listing.data['media']],
            ['image'] * 5,
        )
        image_response = self.client.get(reverse('property-media-content', args=[image.pk]))
        self.assertEqual(image_response.status_code, 200)
        self.assertEqual(b''.join(image_response.streaming_content), image.blob)
        self.assertEqual(
            self.client.get(reverse('property-media-content', args=[document.pk])).status_code,
            404,
        )

    def test_seller_must_upload_at_least_five_property_images(self):
        self.client.force_authenticate(self.seller)
        response = self.client.post(
            reverse('property-list'),
            {
                'title': 'Too few photos',
                'description': 'This listing has fewer than five images.',
                'property_type': 'building',
                'address': '42 Pine Street',
                'city': 'Springfield',
                'price': '310000',
                'area': '1650',
                'area_unit': 'sq ft',
                'uploaded_files': [
                    SimpleUploadedFile('front.jpg', b'image-data', content_type='image/jpeg'),
                ],
                'media_types': ['image'],
            },
            format='multipart',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('at least 5 property images', response.data['uploaded_files'][0])

    def test_seller_verification_documents_are_private_and_admin_review_updates_profile(self):
        profile = self.seller.profile
        profile.verification_status = Profile.VerificationStatus.UNVERIFIED
        profile.save(update_fields=['verification_status'])
        self.client.force_authenticate(self.seller)

        submitted = self.client.patch(
            reverse('seller-profile'),
            {
                'seller_type': Profile.SellerType.AGENCY,
                'organization_name': 'Garden Realty',
                'business_address': '12 Garden Road',
                'uploaded_files': SimpleUploadedFile(
                    'business-license.pdf',
                    b'verification-document',
                    content_type='application/pdf',
                ),
            },
            format='multipart',
        )

        self.assertEqual(submitted.status_code, 200, submitted.data)
        self.assertEqual(
            submitted.data['verification_status'],
            Profile.VerificationStatus.PENDING,
        )
        document = SellerVerificationDocument.objects.get(profile=profile)
        self.client.force_authenticate(self.buyer)
        self.assertEqual(
            self.client.get(
                reverse('seller-verification-document', args=[document.pk]),
            ).status_code,
            404,
        )
        self.client.force_authenticate(self.admin)
        self.assertEqual(
            self.client.get(
                reverse('seller-verification-document', args=[document.pk]),
            ).status_code,
            200,
        )
        reviewed = self.client.post(
            reverse('seller-verification-review', args=[profile.pk]),
            {'status': Profile.VerificationStatus.VERIFIED},
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.data)
        profile.refresh_from_db()
        self.assertEqual(profile.verification_status, Profile.VerificationStatus.VERIFIED)
        self.assertTrue(Notification.objects.filter(
            recipient=self.seller,
            event_type='seller_verified',
        ).exists())

    def test_unverified_seller_cannot_submit_and_rental_details_are_filterable(self):
        self.seller.profile.verification_status = Profile.VerificationStatus.UNVERIFIED
        self.seller.profile.save(update_fields=['verification_status'])
        self.client.force_authenticate(self.seller)
        payload = {
            'title': 'Velachery rental',
            'description': 'Bright apartment close to transit.',
            'property_type': 'apartment',
            'address': '42 Lake View Road',
            'city': 'Chennai',
            'price': '32000',
            'area': '1200',
            'area_unit': 'sq ft',
            'listing_type': 'rent',
            'rent_frequency': 'monthly',
            'locality': 'Velachery',
            'state': 'Tamil Nadu',
            'pincode': '600042',
            'land_area': '1800',
            'built_up_area': '1200',
            'amenities': '["lift", "parking"]',
            'bedrooms': 2,
            'bathrooms': 2,
            'uploaded_files': [
                SimpleUploadedFile(f'front-{index}.jpg', b'image-data', content_type='image/jpeg')
                for index in range(5)
            ],
            'media_types': ['image'] * 5,
        }
        denied = self.client.post(reverse('property-list'), payload, format='multipart')
        self.assertEqual(denied.status_code, 400)
        self.assertIn('seller_verification', denied.data)

        self.seller.profile.verification_status = Profile.VerificationStatus.VERIFIED
        self.seller.profile.save(update_fields=['verification_status'])
        payload['uploaded_files'] = [
            SimpleUploadedFile(f'verified-front-{index}.jpg', b'image-data', content_type='image/jpeg')
            for index in range(5)
        ]
        created = self.client.post(reverse('property-list'), payload, format='multipart')
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data['amenities'], ['lift', 'parking'])
        self.assertEqual(created.data['currency'], 'INR')
        self.client.force_authenticate(self.admin)
        approved = self.client.post(
            reverse('property-review', args=[created.data['id']]),
            {'status': Property.Status.APPROVED},
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        self.client.force_authenticate(None)
        filtered = self.client.get(
            reverse('property-list'),
            {'listing_type': 'rent', 'locality': 'Velachery', 'min_price': '20000'},
        )
        self.assertEqual([item['id'] for item in filtered.data], [created.data['id']])
        self.assertEqual(filtered.data[0]['seller']['email'], '')
        self.assertEqual(filtered.data[0]['seller']['phone'], '')

    def test_enquiry_and_site_visit_contacts_are_released_after_seller_followup(self):
        Booking.objects.create(
            buyer=self.buyer,
            property=self.property,
            status=Booking.Status.APPROVED,
            reviewed_by=self.admin,
            reviewed_at=timezone.now(),
        )
        self.client.force_authenticate(self.buyer)
        enquiry_response = self.client.post(
            reverse('enquiry-list'),
            {'property_id': self.property.id, 'message': 'Is the home available?'},
        )
        self.assertEqual(enquiry_response.status_code, 201, enquiry_response.data)
        enquiry_id = enquiry_response.data['id']
        self.assertIsNone(enquiry_response.data['buyer_contact'])

        visit_response = self.client.post(
            reverse('site-visit-list'),
            {
                'property_id': self.property.id,
                'requested_for': (timezone.now() + timedelta(days=2)).isoformat(),
                'message': 'Saturday afternoon preferred.',
            },
        )
        self.assertEqual(visit_response.status_code, 201, visit_response.data)
        visit_id = visit_response.data['id']
        self.assertIsNone(visit_response.data['buyer_contact'])

        self.client.force_authenticate(self.seller)
        followed_up = self.client.post(
            reverse('enquiry-mark-contacted', args=[enquiry_id]),
        )
        self.assertEqual(followed_up.status_code, 200, followed_up.data)
        self.assertEqual(
            followed_up.data['buyer_contact']['email'],
            self.buyer.email,
        )
        reviewed = self.client.post(
            reverse('site-visit-review', args=[visit_id]),
            {'status': SiteVisit.Status.APPROVED},
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.data)
        self.assertEqual(
            reviewed.data['buyer_contact']['email'],
            self.buyer.email,
        )
        self.client.force_authenticate(self.other_seller)
        self.assertEqual(
            self.client.post(
                reverse('site-visit-review', args=[visit_id]),
                {'status': SiteVisit.Status.REJECTED, 'note': 'Not my listing.'},
            ).status_code,
            404,
        )

    def test_duplicate_active_booking_requests_are_rejected(self):
        self.client.force_authenticate(self.buyer)
        first = self.client.post(
            reverse('booking-list'),
            {'property_id': self.property.id},
        )
        self.assertEqual(first.status_code, 201)
        duplicate = self.client.post(
            reverse('booking-list'),
            {'property_id': self.property.id},
        )
        self.assertEqual(duplicate.status_code, 400)
        self.assertIn('property_id', duplicate.data)

    @override_settings(RAZORPAY_KEY_ID='rzp_test_example', RAZORPAY_KEY_SECRET='test-secret')
    def test_listing_payment_is_server_verified_and_creates_invoice(self):
        unpaid_property = Property.objects.create(
            seller=self.seller,
            title='Unpaid listing',
            description='Waiting for its listing fee.',
            property_type=Property.PropertyType.LAND,
            address='1 Meadow Lane',
            city='Springfield',
            price='50000',
            area='1000',
            listing_fee_paid=False,
        )
        plan = ListingPlan.objects.get(plan_type=ListingPlan.PlanType.LISTING)
        self.client.force_authenticate(self.seller)
        with patch(
            'realestate.workflow_views.create_order',
            return_value={
                'id': 'order_test1234',
                'amount': 49900,
                'currency': 'INR',
            },
        ):
            order = self.client.post(
                reverse('payment-order'),
                {'plan_id': plan.pk, 'property_id': unpaid_property.pk},
                format='json',
            )
        self.assertEqual(order.status_code, 201, order.data)
        payment_id = order.data['payment']['id']
        with patch('realestate.workflow_views.verify_checkout_signature'), patch(
            'realestate.workflow_views.fetch_payment',
            return_value={
                'order_id': 'order_test1234',
                'amount': 49900,
                'currency': 'INR',
                'status': 'captured',
            },
        ):
            verified = self.client.post(
                reverse('payment-verify'),
                {
                    'razorpay_order_id': 'order_test1234',
                    'razorpay_payment_id': 'pay_test1234',
                    'razorpay_signature': 'a' * 64,
                },
                format='json',
            )
            replay = self.client.post(
                reverse('payment-verify'),
                {
                    'razorpay_order_id': 'order_test1234',
                    'razorpay_payment_id': 'pay_test1234',
                    'razorpay_signature': 'a' * 64,
                },
                format='json',
            )
        self.assertEqual(verified.status_code, 200, verified.data)
        self.assertEqual(replay.status_code, 200, replay.data)
        self.assertEqual(verified.data['status'], PaymentRecord.Status.PAID)
        self.assertEqual(verified.data['invoice_number'], f'HVN-{timezone.now():%Y%m%d}-{payment_id:06d}')
        unpaid_property.refresh_from_db()
        self.assertTrue(unpaid_property.listing_fee_paid)
        self.assertTrue(Invoice.objects.filter(payment_id=payment_id).exists())

    def test_admin_approval_unlocks_seller_contact_without_buyer_payment(self):
        self.client.force_authenticate(self.buyer)
        detail = self.client.get(reverse('property-detail', args=[self.property.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['seller']['email'], '')
        request = self.client.post(
            reverse('booking-list'),
            {'property_id': self.property.pk, 'message': 'I would like to view this property.'},
        )
        self.assertEqual(request.status_code, 201, request.data)
        self.assertEqual(PaymentRecord.objects.filter(user=self.buyer, property=self.property).count(), 0)

        self.client.force_authenticate(self.admin)
        approved = self.client.post(
            reverse('booking-review', args=[request.data['id']]),
            {'status': Booking.Status.APPROVED},
        )
        self.assertEqual(approved.status_code, 200, approved.data)

        self.client.force_authenticate(self.buyer)
        detail_after_payment = self.client.get(
            reverse('property-detail', args=[self.property.pk]),
        )
        self.assertEqual(detail_after_payment.data['seller']['email'], self.seller.email)
        enquiry = self.client.post(
            reverse('enquiry-list'),
            {'property_id': self.property.pk, 'message': 'Is this available?'},
        )
        self.assertEqual(enquiry.status_code, 201, enquiry.data)

    @override_settings(MARKETPLACE_COMMISSION_RATE_PERCENT='2.00')
    def test_transaction_stages_complete_listing_and_create_commission(self):
        bond = SellerCommissionBond.objects.get(seller=self.seller)
        bond.commission_rate_percent = '2.00'
        bond.save(update_fields=['commission_rate_percent'])
        self.client.force_authenticate(self.buyer)
        request = self.client.post(
            reverse('booking-list'),
            {'property_id': self.property.id},
        )
        self.client.force_authenticate(self.admin)
        reviewed = self.client.post(
            reverse('booking-review', args=[request.data['id']]),
            {'status': Booking.Status.APPROVED},
        )
        self.assertEqual(reviewed.status_code, 200)
        property_transaction = PropertyTransaction.objects.get(
            booking_id=request.data['id'],
        )
        transaction_url = reverse(
            'property-transaction-advance',
            args=[property_transaction.pk],
        )
        self.client.force_authenticate(self.admin)
        for stage, payload in [
            (PropertyTransaction.Status.OFFER, {}),
            (PropertyTransaction.Status.AGREEMENT, {'agreed_amount': '250000'}),
            (PropertyTransaction.Status.DEPOSIT, {}),
            (PropertyTransaction.Status.CLOSING, {}),
        ]:
            response = self.client.post(
                transaction_url,
                {'status': stage, **payload},
                format='json',
            )
            self.assertEqual(response.status_code, 200, response.data)
        self.client.force_authenticate(self.admin)
        completed = self.client.post(
            transaction_url,
            {'status': PropertyTransaction.Status.COMPLETED},
        )
        self.assertEqual(completed.status_code, 200, completed.data)
        self.property.refresh_from_db()
        self.assertEqual(
            self.property.status,
            Property.Status.APPROVED,
            'Admin settlement completion must not mark the listing sold.',
        )
        self.client.force_authenticate(self.seller)
        marked_sold = self.client.post(
            reverse('property-mark-sold', args=[self.property.pk]),
            {'sale_amount': '250000'},
            format='json',
        )
        self.assertEqual(marked_sold.status_code, 200, marked_sold.data)
        self.property.refresh_from_db()
        self.assertEqual(self.property.status, Property.Status.SOLD)
        commission = Commission.objects.get(transaction=property_transaction)
        self.assertEqual(str(commission.amount_due), '5000.00')

    def test_admin_revenue_report_is_role_protected_and_supports_csv(self):
        self.client.force_authenticate(self.buyer)
        denied = self.client.get(reverse('admin-reports'))
        self.assertEqual(denied.status_code, 403)
        self.client.force_authenticate(self.admin)
        report = self.client.get(reverse('admin-reports'))
        self.assertEqual(report.status_code, 200)
        self.assertIn('gross_payment_amount', report.data)
        csv_report = self.client.get(reverse('admin-reports'), {'download': 'csv'})
        self.assertEqual(csv_report.status_code, 200)
        self.assertEqual(csv_report['Content-Type'], 'text/csv')
class CreateAdminCommandTests(APITestCase):
    def test_command_creates_a_regular_admin_without_superuser_access(self):
        output = StringIO()
        with patch(
            'builtins.input',
            side_effect=['first-admin', 'first-admin@example.com', 'Admin', 'One'],
        ), patch(
            'realestate.management.commands.create_admin.getpass',
            side_effect=['Cedar!River752_Moon', 'Cedar!River752_Moon'],
        ):
            call_command('create_admin', stdout=output)

        admin = User.objects.get(username='first-admin')
        self.assertTrue(admin.is_staff)
        self.assertFalse(admin.is_superuser)
        self.assertTrue(admin.check_password('Cedar!River752_Moon'))
        self.assertIn('Administrator "first-admin" created.', output.getvalue())
