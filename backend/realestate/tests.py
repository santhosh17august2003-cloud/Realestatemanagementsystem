from io import StringIO
import re
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from .models import Booking, Notification, Profile, Property, PropertyMedia

User = get_user_model()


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
        Profile.objects.create(user=self.seller, role=Profile.Role.SELLER)
        self.other_seller = User.objects.create_user(
            username='seller-two',
            email='other@example.com',
            password='SellerStrong!428',
        )
        Profile.objects.create(user=self.other_seller, role=Profile.Role.SELLER)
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

    def test_seller_can_only_list_and_update_own_properties(self):
        self.client.force_authenticate(self.seller)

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
        response = self.client.post(reverse('property-mark-sold', args=[self.property.id]))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['status'], Property.Status.SOLD)
        self.property.refresh_from_db()
        self.assertEqual(self.property.status, Property.Status.SOLD)

        self.client.force_authenticate(None)
        public_list = self.client.get(reverse('property-list'))
        self.assertEqual([item['property_code'] for item in public_list.data], [self.property.property_code])
        self.assertEqual(
            self.client.get(reverse('property-detail', args=[self.property.id])).data['status'],
            Property.Status.SOLD,
        )
        image_response = self.client.get(reverse('property-media-content', args=[image.pk]))
        self.assertEqual(image_response.status_code, 200)
        self.assertEqual(b''.join(image_response.streaming_content), b'image-data')

        self.client.force_authenticate(self.buyer)
        self.assertEqual(
            self.client.post(
                reverse('booking-list'),
                {'property_id': self.property.id},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                reverse('favorite-list'),
                {'property_id': self.property.id},
            ).status_code,
            400,
        )

        self.client.force_authenticate(self.seller)
        self.assertEqual(
            self.client.patch(
                reverse('property-detail', args=[self.property.id]),
                {'title': 'Relisted property'},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.delete(reverse('property-detail', args=[self.property.id])).status_code,
            400,
        )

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
                    SimpleUploadedFile('front.jpg', b'image-data', content_type='image/jpeg'),
                    SimpleUploadedFile('title-deed.pdf', b'pdf-data', content_type='application/pdf'),
                ],
                'media_types': ['image', 'document'],
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(
            response.data['property_code'],
            f'HAVEN{response.data["id"]:03d}',
        )
        self.assertNotEqual(response.data['property_code'], 'SELLER-CHOSEN')
        self.assertEqual(len(response.data['media']), 2)
        image, document = [
            PropertyMedia.objects.get(pk=item['id'])
            for item in response.data['media']
        ]
        self.assertEqual(image.blob, b'image-data')
        self.assertEqual(image.file_name, 'front.jpg')
        self.assertEqual(document.blob, b'pdf-data')

        self.client.force_authenticate(None)
        self.assertEqual(
            self.client.get(reverse('property-media-content', args=[image.pk])).status_code,
            404,
        )
        self.client.force_authenticate(self.admin)
        admin_image = self.client.get(reverse('property-media-content', args=[image.pk]))
        self.assertEqual(admin_image.status_code, 200)
        self.assertEqual(b''.join(admin_image.streaming_content), b'image-data')

        reviewed = self.client.post(
            reverse('property-review', args=[response.data['id']]),
            {'status': Property.Status.APPROVED},
        )
        self.assertEqual(reviewed.status_code, 200)
        self.assertEqual(len(reviewed.data['media']), 2)

        self.client.force_authenticate(self.buyer)
        public_listing = self.client.get(
            reverse('property-detail', args=[response.data['id']]),
        )
        self.assertEqual(public_listing.status_code, 200)
        self.assertEqual(
            [item['media_type'] for item in public_listing.data['media']],
            ['image'],
        )
        image_response = self.client.get(reverse('property-media-content', args=[image.pk]))
        self.assertEqual(image_response.status_code, 200)
        self.assertEqual(b''.join(image_response.streaming_content), b'image-data')
        self.assertEqual(
            self.client.get(reverse('property-media-content', args=[document.pk])).status_code,
            404,
        )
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
