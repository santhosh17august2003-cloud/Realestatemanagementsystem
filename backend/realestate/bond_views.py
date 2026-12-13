from decimal import Decimal, InvalidOperation
from html import escape
from io import BytesIO
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from PIL import Image as PillowImage, UnidentifiedImageError
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from rest_framework import generics, permissions, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from threading import Thread
import logging

from .bond_services import send_bond_email
from .models import AuditLog, Notification, Profile, SellerCommissionBond
from .permissions import IsAdmin, IsSeller, has_role
from .serializers import SellerCommissionBondSerializer
from .views import notify_admins


MAX_SIGNATURE_BYTES = 2 * 1024 * 1024
logger = logging.getLogger(__name__)


def _queue_accepted_bond_followup(bond_id, message, seller_email):
    """Finish PDF snapshot and email work outside the administrator response."""
    def finish_acceptance():
        try:
            bond = SellerCommissionBond.objects.select_related(
                'seller', 'seller__profile', 'reviewed_by',
            ).get(pk=bond_id, status=SellerCommissionBond.Status.ACCEPTED)
            pdf = _build_bond_pdf(bond).getvalue()
            SellerCommissionBond.objects.filter(
                pk=bond.pk, status=SellerCommissionBond.Status.ACCEPTED,
            ).update(
                document_blob=pdf,
                document_file_name=f'HAVEN-BOND-{bond.pk:06d}-{bond.seller.username}.pdf',
            )
            send_bond_email('Haven commission agreement update', message, [seller_email])
        except Exception:
            logger.exception('Could not finish accepted bond PDF/email work for bond %s.', bond_id)

    Thread(
        target=finish_acceptance,
        name=f'haven-bond-acceptance-{bond_id}',
        daemon=True,
    ).start()


def _signature_png(uploaded_file):
    if uploaded_file.size > MAX_SIGNATURE_BYTES:
        raise ValidationError({'signature_image': 'The signature image must be 2 MB or smaller.'})
    try:
        with PillowImage.open(uploaded_file) as image:
            if image.format not in {'PNG', 'JPEG'}:
                raise ValidationError({'signature_image': 'Upload a PNG or JPG signature image.'})
            if image.width > 3000 or image.height > 1200 or image.width < 100 or image.height < 30:
                raise ValidationError({'signature_image': 'Use a clear signature image between 100x30 and 3000x1200 pixels.'})
            image.load()
            signature = image.convert('RGBA')
            output = BytesIO()
            signature.save(output, format='PNG', optimize=True)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, DjangoValidationError):
        raise ValidationError({'signature_image': 'The signature image could not be read. Upload a PNG or JPG file.'})


def _user_name(user):
    return user.get_full_name().strip() or user.username


def _build_bond_pdf(bond):
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=22 * mm,
        leftMargin=22 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=f'Haven Seller Commission Agreement - {_user_name(bond.seller)}',
        author='Haven Properties',
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name='BondTitle', parent=styles['Title'], fontName='Helvetica-Bold',
        fontSize=20, leading=25, textColor=colors.HexColor('#174d3a'),
        alignment=TA_CENTER, spaceAfter=6,
    ))
    styles.add(ParagraphStyle(
        name='BondSection', parent=styles['Heading2'], fontName='Helvetica-Bold',
        fontSize=11, leading=15, textColor=colors.HexColor('#174d3a'),
        spaceBefore=11, spaceAfter=5,
    ))
    styles.add(ParagraphStyle(
        name='BondBody', parent=styles['BodyText'], fontName='Helvetica',
        fontSize=9, leading=14, textColor=colors.HexColor('#26372f'),
        spaceAfter=6,
    ))
    story = [
        Paragraph('HAVEN PROPERTIES', styles['BondSection']),
        Paragraph('Seller Commission Agreement', styles['BondTitle']),
        Paragraph('Seller-signed marketplace commission terms', styles['BodyText']),
        Spacer(1, 9 * mm),
        Paragraph('Seller details', styles['BondSection']),
    ]
    seller = bond.seller
    profile = getattr(seller, 'profile', None)
    details = [
        ['Seller name', escape(_user_name(seller))],
        ['Seller username', escape(seller.username)],
        ['Email', escape(seller.email or 'Not provided')],
        ['Phone', escape(getattr(profile, 'phone', '') or 'Not provided')],
        ['Agreement reference', f'HAVEN-BOND-{bond.pk:06d}'],
        ['Submitted', timezone.localtime(bond.submitted_at).strftime('%d %B %Y, %I:%M %p %Z')],
        ['Status', bond.get_status_display()],
    ]
    table = Table(details, colWidths=[48 * mm, 112 * mm], hAlign='LEFT')
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#eef3ee')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#26372f')),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#d7e0d8')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
    ]))
    story.extend([
        table,
        Paragraph('Commission and payment terms', styles['BondSection']),
        Paragraph(
            f'The seller agrees that Haven Properties may add a commission of '
            f'<b>{bond.commission_rate_percent}% of the seller-agreed amount</b> '
            f'to calculate the buyer total for each completed property sale facilitated through this marketplace. '
            f'The seller-agreed amount remains the seller net proceeds; the commission is recorded separately. '
            f'No commission is due before a facilitated sale is completed. This agreement records the rate accepted by the seller; '
            f'any change to that rate requires a newly signed agreement accepted by the administrator.',
            styles['BondBody'],
        ),
        Paragraph('Seller declaration', styles['BondSection']),
        Paragraph(
            'I have read and agree to the commission rate and payment terms stated above. '
            'I confirm that the signature image below is my signature and that I am authorized '
            'to accept these terms for my seller account.',
            styles['BondBody'],
        ),
        Paragraph(
            f'Seller confirmed agreement on {timezone.localtime(bond.submitted_at).strftime("%d %B %Y, %I:%M %p %Z")}.',
            styles['BondBody'],
        ),
        Spacer(1, 4 * mm),
        Image(BytesIO(bytes(bond.signature_image)), width=65 * mm, height=24 * mm, kind='proportional'),
        Paragraph('Seller signature', styles['BondBody']),
    ])
    if bond.status == SellerCommissionBond.Status.ACCEPTED:
        story.extend([
            Paragraph('Administrator review', styles['BondSection']),
            Paragraph(
                f'Accepted by {escape(_user_name(bond.reviewed_by)) if bond.reviewed_by else "Haven administrator"} '
                f'on {timezone.localtime(bond.accepted_at).strftime("%d %B %Y, %I:%M %p %Z")}.',
                styles['BondBody'],
            ),
        ])
    elif bond.status == SellerCommissionBond.Status.REJECTED:
        story.append(Paragraph(
            f'Administrator review note: {escape(bond.review_note or "No reason provided.")}',
            styles['BondBody'],
        ))
    document.build(story)
    output.seek(0)
    return output


def _bond_file_response(bond):
    reference = f'HAVEN-BOND-{bond.pk:06d}'
    document = BytesIO(bytes(bond.document_blob)) if bond.document_blob else _build_bond_pdf(bond)
    return FileResponse(
        document,
        as_attachment=True,
        filename=f'{reference}-{bond.seller.username}.pdf',
        content_type='application/pdf',
    )


class SellerCommissionBondView(APIView):
    permission_classes = [IsSeller]

    def get(self, request):
        bond = SellerCommissionBond.objects.filter(seller=request.user).first()
        if not bond:
            return Response({
                'status': 'required',
                'commission_rate_percent': settings.MARKETPLACE_COMMISSION_RATE_PERCENT,
                'signature_file_name': '',
                'review_note': '',
                'document_url': '',
            })
        return Response(SellerCommissionBondSerializer(
            bond, context={'request': request},
        ).data)

    def post(self, request):
        acknowledged = request.data.get('has_read_agreed')
        if acknowledged not in [True, 'true', 'True', '1', 1, 'on']:
            raise ValidationError({'has_read_agreed': 'Read the commission agreement and confirm that you agree before uploading your signature.'})
        existing = SellerCommissionBond.objects.filter(seller=request.user).first()
        if existing and existing.status == SellerCommissionBond.Status.ACCEPTED:
            raise ValidationError({'bond': 'Your commission bond is already accepted and cannot be replaced.'})
        if existing and existing.status == SellerCommissionBond.Status.PENDING:
            raise ValidationError({'bond': 'Your signed commission bond is already awaiting administrator review.'})
        upload = request.FILES.get('signature_image')
        if not upload:
            raise ValidationError({'signature_image': 'Upload your signature image to submit the agreement.'})
        signature = _signature_png(upload)
        terms_accepted_at = timezone.now()
        try:
            rate = Decimal(str(settings.MARKETPLACE_COMMISSION_RATE_PERCENT))
        except (InvalidOperation, TypeError, ValueError):
            raise ValidationError({'commission_rate_percent': 'The marketplace commission rate is not configured correctly.'})
        if not rate.is_finite() or rate < 0 or rate > 100:
            raise ValidationError({'commission_rate_percent': 'The marketplace commission rate must be between 0 and 100 percent.'})
        bond = SellerCommissionBond.objects.create(
            seller=request.user,
            commission_rate_percent=rate,
            signature_image=signature,
            signature_file_name=upload.name[:255],
            status=SellerCommissionBond.Status.PENDING,
            submitted_at=terms_accepted_at,
        )
        message = (
            f'Signed commission agreement submitted by {_user_name(request.user)}. '
            f'Accepted rate requested: {rate}%. Review and download it in Admin > Seller bonds.'
        )
        notify_admins(
            message,
            event_type='commission_bond_submitted',
            related_url='/dashboard?tab=bonds',
        )
        admin_emails = get_user_model().objects.filter(
            Q(is_staff=True) | Q(is_superuser=True),
        ).exclude(email='').values_list('email', flat=True)
        send_bond_email('Haven seller commission bond submitted', message, admin_emails)
        AuditLog.objects.create(
            actor=request.user,
            action='commission_bond_submitted',
            entity_type='commission_bond',
            entity_id=bond.pk,
            summary=f'Seller {request.user.username} read and agreed to the commission terms and submitted the signed agreement at {rate}%.',
        )
        return Response(
            SellerCommissionBondSerializer(bond, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class AdminCommissionBondListView(generics.ListAPIView):
    serializer_class = SellerCommissionBondSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        queryset = SellerCommissionBond.objects.select_related('seller', 'seller__profile', 'reviewed_by')
        bond_status = self.request.query_params.get('status')
        if bond_status:
            if bond_status not in SellerCommissionBond.Status.values:
                raise ValidationError({'status': 'Choose a valid commission bond status.'})
            queryset = queryset.filter(status=bond_status)
        return queryset


class AdminCommissionBondReviewView(APIView):
    permission_classes = [IsAdmin]

    @transaction.atomic
    def post(self, request, pk):
        bond = get_object_or_404(
            SellerCommissionBond.objects.select_related('seller'), pk=pk,
        )
        decision = request.data.get('status')
        if decision not in [SellerCommissionBond.Status.ACCEPTED, SellerCommissionBond.Status.REJECTED]:
            raise ValidationError({'status': 'Choose accepted or rejected.'})
        if bond.status != SellerCommissionBond.Status.PENDING:
            raise ValidationError({'status': 'Only pending commission agreements can be reviewed.'})
        reason = str(request.data.get('reason', '')).strip()
        if decision == SellerCommissionBond.Status.REJECTED and not reason:
            raise ValidationError({'reason': 'Add a reason when rejecting the agreement.'})
        now = timezone.now()
        bond.status = decision
        bond.review_note = reason if decision == SellerCommissionBond.Status.REJECTED else ''
        bond.reviewed_by = request.user
        bond.reviewed_at = now
        bond.accepted_at = now if decision == SellerCommissionBond.Status.ACCEPTED else None
        bond.next_reminder_at = now + timedelta(days=2) if decision == SellerCommissionBond.Status.ACCEPTED else None
        bond.save(update_fields=[
            'status', 'review_note', 'reviewed_by', 'reviewed_at', 'accepted_at', 'next_reminder_at',
        ])
        if decision == SellerCommissionBond.Status.ACCEPTED:
            message = (
                f'Your signed commission agreement has been accepted. The agreed commission rate is '
                f'{bond.commission_rate_percent}% added to your agreed seller amount for a completed sale facilitated '
                f'through Haven. Your agreed amount is recorded as your net proceeds; no commission is due until a sale is completed. '
                f'Your accepted bond is available to view and download in the seller dashboard.'
            )
            event_type = 'commission_bond_accepted'
            action = 'commission_bond_accepted'
            transaction.on_commit(lambda: _queue_accepted_bond_followup(
                bond.pk, message, bond.seller.email,
            ))
        else:
            message = f'Your signed commission agreement was not accepted. Reason: {reason} Please upload a corrected signed agreement.'
            event_type = 'commission_bond_rejected'
            action = 'commission_bond_rejected'
        Notification.objects.create(
            recipient=bond.seller,
            message=message,
            event_type=event_type,
            related_url='/dashboard?tab=bond',
        )
        if decision != SellerCommissionBond.Status.ACCEPTED:
            send_bond_email('Haven commission agreement update', message, [bond.seller.email])
        AuditLog.objects.create(
            actor=request.user,
            action=action,
            entity_type='commission_bond',
            entity_id=bond.pk,
            summary=f'Commission bond for {bond.seller.username} was {decision}.',
        )
        return Response(SellerCommissionBondSerializer(
            bond, context={'request': request},
        ).data)


class SellerCommissionBondDocumentView(APIView):
    permission_classes = [IsSeller]

    def get(self, request):
        bond = get_object_or_404(SellerCommissionBond, seller=request.user)
        if bond.status != SellerCommissionBond.Status.ACCEPTED:
            raise PermissionDenied('The accepted bond will be available after administrator approval.')
        return _bond_file_response(bond)


class AdminCommissionBondDocumentView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request, pk):
        bond = get_object_or_404(SellerCommissionBond, pk=pk)
        return _bond_file_response(bond)


class BondReminderDueView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if not has_role(request.user, 'seller'):
            raise PermissionDenied('Only sellers can check commission bond reminders.')
        from .bond_services import send_due_bond_reminders

        return Response({'sent': send_due_bond_reminders(seller_id=request.user.pk)})
