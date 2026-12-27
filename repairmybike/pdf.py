from decimal import Decimal
from io import BytesIO
from pathlib import Path

from django.conf import settings
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _get_logo_path():
    p = Path(settings.BASE_DIR) / 'static' / 'images' / 'rmb_logo.png'
    return str(p) if p.exists() else None


def _get_shop_meta():
    try:
        from shop.models import ShopInfo
        shop = ShopInfo.objects.filter(is_active=True).first()
        if shop:
            return {
                'name': shop.name or 'RepairMyBike',
                'address': shop.address or 'Near Railway Station, Auto Market, Rewari, Haryana',
                'phone': shop.phone or '',
                'email': shop.email or '',
            }
    except Exception:
        pass
    return {
        'name': 'RepairMyBike',
        'address': 'Near Railway Station, Auto Market, Rewari, Haryana',
        'phone': '',
        'email': '',
    }


def _build_pdf(title_right: str, ref_no: str, status_label: str, rows_meta: list, item_headers: list, item_rows: list, footer_note: str) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    styles = getSampleStyleSheet()
    shop = _get_shop_meta()

    brand_style = ParagraphStyle('Brand', parent=styles['Heading1'], fontSize=18, textColor=colors.HexColor('#0B1220'), spaceAfter=2)
    muted_style = ParagraphStyle('Muted', parent=styles['Normal'], fontSize=9, textColor=colors.HexColor('#64748B'), leading=12)
    right_title = ParagraphStyle('RightTitle', parent=styles['Normal'], fontSize=9, textColor=colors.HexColor('#64748B'), alignment=2)
    right_ref = ParagraphStyle('RightRef', parent=styles['Heading2'], fontSize=13, textColor=colors.HexColor('#0B1220'), alignment=2, spaceAfter=2)
    right_status = ParagraphStyle('RightStatus', parent=styles['Normal'], fontSize=9, textColor=colors.HexColor('#059669'), alignment=2)
    section_hdr = ParagraphStyle('SectionHdr', parent=styles['Normal'], fontSize=9, textColor=colors.HexColor('#475569'), spaceBefore=8, spaceAfter=4)

    contact_line = ' · '.join(x for x in [shop['phone'], shop['email']] if x)
    logo_path = _get_logo_path()
    left_header = []
    if logo_path:
        left_header.append(Image(logo_path, width=22 * mm, height=22 * mm))
        left_header.append(Spacer(1, 3))
    left_header.extend([
        Paragraph(shop['name'], brand_style),
        Paragraph(shop['address'], muted_style),
    ])
    if contact_line:
        left_header.append(Paragraph(contact_line, muted_style))

    right_header = [
        Paragraph(title_right.upper(), right_title),
        Paragraph(ref_no, right_ref),
        Paragraph(f"<b>{status_label}</b>", right_status),
    ]

    hdr_table = Table([[left_header, right_header]], colWidths=[105 * mm, 69 * mm])
    hdr_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LINEBELOW', (0, 0), (-1, 0), 1, colors.HexColor('#E2E8F0')),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
    ]))

    story = [hdr_table, Spacer(1, 10)]

    if rows_meta:
        meta_table = Table(rows_meta, colWidths=[87 * mm, 87 * mm])
        meta_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E293B')),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(meta_table)
        story.append(Spacer(1, 8))

    if item_rows:
        data = [item_headers] + item_rows
        col_count = len(item_headers)
        widths = [94 * mm, 25 * mm, 25 * mm, 30 * mm] if col_count == 4 else [134 * mm, 40 * mm]
        tbl = Table(data, colWidths=widths)
        tbl.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#F1F5F9')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#475569')),
            ('FONTSIZE', (0, 0), (-1, 0), 8),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('TEXTCOLOR', (0, 1), (-1, -1), colors.HexColor('#1E293B')),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('LINEBELOW', (0, 0), (-1, -1), 0.5, colors.HexColor('#E2E8F0')),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(tbl)
        story.append(Spacer(1, 12))

    story.append(Paragraph(footer_note, ParagraphStyle('Footer', parent=styles['Normal'], fontSize=8.5, textColor=colors.HexColor('#64748B'), alignment=1)))
    doc.build(story)
    return buf.getvalue()


def generate_booking_pdf_bytes(booking, amount_collected=None) -> bytes:
    year = booking.created_at.year if booking.created_at else 2026
    ref_no = f"RMB-{year}-{booking.id:04d}"
    is_paid = booking.payment_status == 'completed'
    total = amount_collected if amount_collected is not None else booking.total_amount
    customer = getattr(booking, 'customer', None)
    vehicle = f"{booking.vehicle_model.vehicle_brand.name} {booking.vehicle_model.name}"

    rows_meta = [[
        Paragraph(f"<b>Billed To:</b><br/>{customer.name if customer else 'Customer'}<br/>{customer.phone if customer else ''}", getSampleStyleSheet()['Normal']),
        Paragraph(f"<b>Vehicle & Job:</b><br/>{vehicle}<br/>Booking #{booking.id}", getSampleStyleSheet()['Normal']),
    ]]

    item_rows = []
    for s in booking.booking_services.select_related('service').all():
        item_rows.append([s.service.name, '1', f"Rs.{s.price}", f"Rs.{s.price}"])
    for p in booking.booking_parts.select_related('spare_part').exclude(approval_status='rejected'):
        item_rows.append([f"{p.spare_part.name} (Part)", str(p.quantity), f"Rs.{p.unit_price}", f"Rs.{p.total_price}"])
    item_rows.append(['Grand Total (Cash)', '', '', f"Rs.{total}"])

    return _build_pdf(
        title_right='Cash Payment Receipt' if is_paid else 'Service Estimate',
        ref_no=ref_no,
        status_label='PAID IN CASH' if is_paid else 'PAYMENT PENDING',
        rows_meta=rows_meta,
        item_headers=['Description', 'Qty', 'Unit Price', 'Amount'],
        item_rows=item_rows,
        footer_note=f"Thank you for choosing RepairMyBike! Receipt #{ref_no}",
    )


def generate_subscription_pdf_bytes(subscription) -> bytes:
    year = subscription.created_at.year if subscription.created_at else 2026
    ref_no = f"RMB-SUB-{year}-{subscription.id:04d}"
    plan = subscription.plan
    total_visits = int(getattr(plan, 'included_visits', 0) or 0)
    used_visits = int(getattr(subscription, 'visits_consumed', 0) or 0)
    remaining = max(0, total_visits - used_visits)

    subscriber_name = (
        (subscription.user.get_full_name() or subscription.user.username)
        if subscription.user else 'Valued Customer'
    )
    start_str = subscription.start_date.strftime('%d %b %Y') if subscription.start_date else '-'
    end_str = subscription.end_date.strftime('%d %b %Y') if subscription.end_date else '-'

    rows_meta = [[
        Paragraph(f"<b>Subscriber:</b><br/>{subscriber_name}<br/>{subscription.contact_phone or ''}", getSampleStyleSheet()['Normal']),
        Paragraph(f"<b>Plan:</b> {plan.name} (Rs.{plan.price})<br/><b>Validity:</b> {start_str} to {end_str}<br/><b>Services Left:</b> {remaining} of {total_visits}", getSampleStyleSheet()['Normal']),
    ]]

    item_rows = []
    for s in plan.included_services.values_list('name', flat=True):
        item_rows.append([s, 'Included Service'])
    for b in plan.benefits_list.filter(is_active=True).values_list('text', flat=True):
        item_rows.append([b, 'Benefit'])
    if not item_rows:
        item_rows.append([f"{plan.name} Membership", f"{remaining} visits left"])

    return _build_pdf(
        title_right='Membership Confirmation',
        ref_no=ref_no,
        status_label='APPROVED & ACTIVE' if subscription.status == 'active' else str(subscription.status).upper(),
        rows_meta=rows_meta,
        item_headers=['Included Services & Benefits', 'Type'],
        item_rows=item_rows,
        footer_note=f"Confirmation #{ref_no} · {remaining} of {total_visits} service visits remaining.",
    )


def generate_order_pdf_bytes(order) -> bytes:
    year = order.created_at.year if order.created_at else 2026
    ref_no = f"RMB-ORD-{year}-{order.id:04d}"
    is_paid = order.payment_status == 'cash_paid'

    rows_meta = [[
        Paragraph(f"<b>Deliver To:</b><br/>{order.customer_name}<br/>{order.phone}<br/>{order.address}", getSampleStyleSheet()['Normal']),
        Paragraph(f"<b>Order #:</b> {order.id}<br/><b>Status:</b> {str(order.status).upper()}", getSampleStyleSheet()['Normal']),
    ]]

    item_rows = []
    for item in order.items.select_related('spare_part').all():
        line_total = item.total_price or (Decimal(item.unit_price) * item.quantity)
        item_rows.append([item.spare_part.name, str(item.quantity), f"Rs.{item.unit_price}", f"Rs.{line_total}"])
    item_rows.append(['Grand Total', '', '', f"Rs.{order.amount_total}"])

    return _build_pdf(
        title_right='Spare Parts Cash Receipt' if is_paid else 'Spare Parts Order Confirmation',
        ref_no=ref_no,
        status_label='PAID IN CASH' if is_paid else 'CASH ON DELIVERY',
        rows_meta=rows_meta,
        item_headers=['Part Name', 'Qty', 'Unit Price', 'Amount'],
        item_rows=item_rows,
        footer_note=f"Thank you for ordering from RepairMyBike! Order #{ref_no}",
    )
