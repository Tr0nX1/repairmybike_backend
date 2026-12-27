import logging
from decimal import Decimal
from email.mime.image import MIMEImage
from pathlib import Path

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils.html import escape

logger = logging.getLogger(__name__)


def _get_shop_meta():
    try:
        from shop.models import ShopInfo
        shop = ShopInfo.objects.filter(is_active=True).first()
        if shop:
            return {
                'name': shop.name or 'RepairMyBike',
                'address': shop.address or 'Near Railway Station, Auto Market, Rewari, Haryana',
                'phone': shop.phone or '',
            }
    except Exception:
        pass
    return {
        'name': 'RepairMyBike',
        'address': 'Near Railway Station, Auto Market, Rewari, Haryana',
        'phone': '',
    }


def _send_email(
    recipient: str,
    subject: str,
    text_body: str,
    html_body: str,
    pdf_attachment: tuple[str, bytes] | None = None,
) -> bool:
    if not recipient or '@' not in recipient:
        return False
    try:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'RepairMyBike <no-reply@repairmybike.in>'),
            to=[recipient],
        )
        msg.attach_alternative(html_body, 'text/html')
        logo_path = Path(settings.BASE_DIR) / 'static' / 'images' / 'rmb_logo.png'
        if logo_path.exists():
            img = MIMEImage(logo_path.read_bytes())
            img.add_header('Content-ID', '<rmb_logo>')
            img.add_header('Content-Disposition', 'inline', filename='rmb_logo.png')
            msg.attach(img)
        if pdf_attachment:
            filename, pdf_bytes = pdf_attachment
            msg.attach(filename, pdf_bytes, 'application/pdf')
        msg.send(fail_silently=False)
        return True
    except Exception as exc:
        logger.warning('Failed to send confirmation email to %s: %s', recipient, exc)
        return False


def send_subscription_confirmation_email(subscription) -> bool:
    """Send automated confirmation email when a subscription is approved."""
    recipient = (
        getattr(subscription, 'contact_email', None)
        or (getattr(subscription.user, 'email', None) if subscription.user else None)
    )
    if not recipient:
        return False

    shop = _get_shop_meta()
    plan = subscription.plan
    year = subscription.created_at.year if subscription.created_at else 2026
    conf_no = f"RMB-SUB-{year}-{subscription.id:04d}"

    total_visits = int(getattr(plan, 'included_visits', 0) or 0)
    used_visits = int(getattr(subscription, 'visits_consumed', 0) or 0)
    remaining_visits = max(0, total_visits - used_visits)

    services = list(plan.included_services.values_list('name', flat=True))
    if not services and isinstance(getattr(plan, 'services', None), list):
        services = [str(s) for s in plan.services if s]

    benefits = list(plan.benefits_list.filter(is_active=True).values_list('text', flat=True))
    if not benefits and isinstance(getattr(plan, 'benefits', None), dict):
        benefits = [str(v) for v in plan.benefits.values() if isinstance(v, str) and v.strip()]

    subscriber_name = (
        (subscription.user.get_full_name() or subscription.user.username)
        if subscription.user
        else 'Valued Customer'
    )
    start_str = subscription.start_date.strftime('%d %b %Y') if subscription.start_date else '—'
    end_str = subscription.end_date.strftime('%d %b %Y') if subscription.end_date else '—'

    subject = f"{shop['name']} — Subscription Confirmed ({conf_no})"

    lines = [
        f"Hi {subscriber_name},",
        "",
        f"Your {plan.name} membership is now APPROVED & ACTIVE!",
        f"Confirmation No: {conf_no}",
        f"Validity: {start_str} to {end_str}",
        f"Services Left: {remaining_visits} of {total_visits} visits remaining ({used_visits} used)",
        "",
    ]
    if services:
        lines.append("Included Services:")
        lines.extend(f"  • {s}" for s in services)
        lines.append("")
    if benefits:
        lines.append("Included Benefits:")
        lines.extend(f"  ✓ {b}" for b in benefits)
        lines.append("")
    lines.append(f"Thank you for choosing {shop['name']}!")
    if shop['phone']:
        lines.append(f"Support: {shop['phone']}")

    svc_html = ''.join(f'<li>{escape(s)}</li>' for s in services) or '<li>Standard periodic service visits</li>'
    ben_html = ''.join(f'<li>{escape(b)}</li>' for b in benefits) or '<li>All standard plan benefits apply</li>'

    html_body = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;margin:auto;border:1px solid #e2e8f0;border-radius:12px;padding:24px;color:#1e293b;">
      <div style="display:flex;align-items:center;gap:12px;margin-bottom:8px;">
        <img src="cid:rmb_logo" alt="RepairMyBike" style="height:40px;width:auto;border-radius:8px;" />
        <h2 style="margin:0;color:#0b1220;">{escape(shop['name'])}</h2>
      </div>
      <p style="margin:0 0 16px;font-size:12px;color:#64748b;">{escape(shop['address'])}</p>
      <div style="background:#ecfdf5;border:1px solid #a7f3d0;border-radius:8px;padding:14px;margin-bottom:16px;">
        <strong style="color:#065f46;">Subscription Approved &amp; Active — {escape(conf_no)}</strong><br/>
        <span style="font-size:13px;">Plan: <strong>{escape(plan.name)}</strong> (₹{plan.price}) · Valid {start_str} → {end_str}</span>
      </div>
      <div style="background:#eff6ff;border:1px solid #bfdbfe;border-radius:8px;padding:14px;margin-bottom:16px;text-align:center;">
        <div style="font-size:12px;text-transform:uppercase;color:#1d4ed8;font-weight:bold;">Services Left</div>
        <div style="font-size:24px;font-weight:900;color:#1e3a8a;">{remaining_visits} of {total_visits} visits remaining</div>
      </div>
      <h4 style="margin:12px 0 6px;">Included Services</h4>
      <ul style="margin:0 0 12px;padding-left:20px;">{svc_html}</ul>
      <h4 style="margin:12px 0 6px;">Included Benefits</h4>
      <ul style="margin:0 0 16px;padding-left:20px;">{ben_html}</ul>
      <p style="font-size:12px;color:#64748b;border-top:1px solid #e2e8f0;padding-top:12px;">
        Thank you for choosing {escape(shop['name'])}!
      </p>
    </div>
    """
    from repairmybike.pdf import generate_subscription_pdf_bytes
    pdf_bytes = generate_subscription_pdf_bytes(subscription)
    return _send_email(recipient, subject, '\n'.join(lines), html_body, (f'{conf_no}.pdf', pdf_bytes))


def send_booking_receipt_email(booking, amount_collected=None) -> bool:
    """Send automated cash payment receipt email after booking cash collection."""
    customer = getattr(booking, 'customer', None)
    recipient = getattr(customer, 'email', None) if customer else None
    if not recipient:
        return False

    shop = _get_shop_meta()
    year = booking.created_at.year if booking.created_at else 2026
    receipt_no = f"RMB-{year}-{booking.id:04d}"
    total = amount_collected if amount_collected is not None else booking.total_amount

    services = list(booking.booking_services.select_related('service').all())
    parts = list(booking.booking_parts.select_related('spare_part').exclude(approval_status='rejected'))

    subject = f"{shop['name']} — Cash Payment Receipt ({receipt_no})"

    lines = [
        f"Hi {customer.name},",
        "",
        f"Thank you! We received your cash payment of ₹{total} for Booking #{booking.id}.",
        f"Receipt No: {receipt_no}",
        f"Vehicle: {booking.vehicle_model.vehicle_brand.name} {booking.vehicle_model.name}",
        "",
        "Services:",
    ]
    for s in services:
        lines.append(f"  • {s.service.name} — ₹{s.price}")
    if parts:
        lines.append("")
        lines.append("Spare Parts:")
        for p in parts:
            lines.append(f"  • {p.spare_part.name} × {p.quantity} — ₹{p.total_price}")
    lines.extend([
        "",
        f"Total Paid in Cash: ₹{total}",
        f"Thank you for choosing {shop['name']}!",
    ])

    rows_html = ''.join(
        f"<tr><td style='padding:6px 0;border-bottom:1px solid #f1f5f9;'>{escape(s.service.name)}</td><td style='text-align:right;padding:6px 0;border-bottom:1px solid #f1f5f9;'>₹{s.price}</td></tr>"
        for s in services
    ) + ''.join(
        f"<tr><td style='padding:6px 0;border-bottom:1px solid #f1f5f9;'>{escape(p.spare_part.name)} × {p.quantity}</td><td style='text-align:right;padding:6px 0;border-bottom:1px solid #f1f5f9;'>₹{p.total_price}</td></tr>"
        for p in parts
    )

    html_body = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;margin:auto;border:1px solid #e2e8f0;border-radius:12px;padding:24px;color:#1e293b;">
      <div style="display:flex;align-items:center;gap:12px;margin-bottom:8px;">
        <img src="cid:rmb_logo" alt="RepairMyBike" style="height:40px;width:auto;border-radius:8px;" />
        <h2 style="margin:0;color:#0b1220;">{escape(shop['name'])}</h2>
      </div>
      <p style="margin:0 0 16px;font-size:12px;color:#64748b;">{escape(shop['address'])}</p>
      <div style="background:#ecfdf5;border:1px solid #a7f3d0;border-radius:8px;padding:14px;margin-bottom:16px;">
        <strong style="color:#065f46;">PAID IN CASH — {escape(receipt_no)}</strong><br/>
        <span style="font-size:13px;">Booking #{booking.id} · {escape(booking.vehicle_model.vehicle_brand.name)} {escape(booking.vehicle_model.name)}</span>
      </div>
      <table style="width:100%;border-collapse:collapse;font-size:13px;margin-bottom:16px;">
        {rows_html}
        <tr>
          <td style="padding:10px 0;font-weight:bold;">Total Paid in Cash</td>
          <td style="padding:10px 0;text-align:right;font-weight:bold;color:#1d4ed8;">₹{total}</td>
        </tr>
      </table>
      <p style="font-size:12px;color:#64748b;border-top:1px solid #e2e8f0;padding-top:12px;">
        Thank you for choosing {escape(shop['name'])}!
      </p>
    </div>
    """
    from repairmybike.pdf import generate_booking_pdf_bytes
    pdf_bytes = generate_booking_pdf_bytes(booking, amount_collected=amount_collected)
    return _send_email(recipient, subject, '\n'.join(lines), html_body, (f'{receipt_no}.pdf', pdf_bytes))


def send_order_confirmation_email(order, event_label: str = 'Confirmed') -> bool:
    """Send automated confirmation/receipt email for a spare-parts order."""
    recipient = getattr(order.user, 'email', None) if getattr(order, 'user', None) else None
    if not recipient:
        return False

    shop = _get_shop_meta()
    year = order.created_at.year if order.created_at else 2026
    conf_no = f"RMB-ORD-{year}-{order.id:04d}"
    items = list(order.items.select_related('spare_part').all())
    is_paid = order.payment_status == 'cash_paid'

    subject = f"{shop['name']} — Spare Parts Order {event_label} ({conf_no})"

    lines = [
        f"Hi {order.customer_name},",
        "",
        f"Your spare parts order #{order.id} ({conf_no}) is {event_label.upper()}.",
        f"Delivery Address: {order.address}",
        "",
        "Items:",
    ]
    for item in items:
        line_total = item.total_price or (Decimal(item.unit_price) * item.quantity)
        lines.append(f"  • {item.spare_part.name} × {item.quantity} — ₹{line_total}")
    lines.extend([
        "",
        f"Total Amount: ₹{order.amount_total}",
        f"Payment Status: {'PAID IN CASH' if is_paid else 'CASH ON DELIVERY'}",
        f"Thank you for ordering from {shop['name']}!",
    ])

    rows_html = ''.join(
        f"<tr><td style='padding:6px 0;border-bottom:1px solid #f1f5f9;'>{escape(item.spare_part.name)} × {item.quantity}</td><td style='text-align:right;padding:6px 0;border-bottom:1px solid #f1f5f9;'>₹{item.total_price or (Decimal(item.unit_price) * item.quantity)}</td></tr>"
        for item in items
    )

    html_body = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;margin:auto;border:1px solid #e2e8f0;border-radius:12px;padding:24px;color:#1e293b;">
      <div style="display:flex;align-items:center;gap:12px;margin-bottom:8px;">
        <img src="cid:rmb_logo" alt="RepairMyBike" style="height:40px;width:auto;border-radius:8px;" />
        <h2 style="margin:0;color:#0b1220;">{escape(shop['name'])}</h2>
      </div>
      <p style="margin:0 0 16px;font-size:12px;color:#64748b;">{escape(shop['address'])}</p>
      <div style="background:#eff6ff;border:1px solid #bfdbfe;border-radius:8px;padding:14px;margin-bottom:16px;">
        <strong style="color:#1e3a8a;">Order {escape(event_label)} — {escape(conf_no)}</strong><br/>
        <span style="font-size:13px;">Status: {escape(str(order.status).upper())} · {'PAID IN CASH' if is_paid else 'CASH ON DELIVERY'}</span>
      </div>
      <table style="width:100%;border-collapse:collapse;font-size:13px;margin-bottom:16px;">
        {rows_html}
        <tr>
          <td style="padding:10px 0;font-weight:bold;">Total Amount</td>
          <td style="padding:10px 0;text-align:right;font-weight:bold;color:#1d4ed8;">₹{order.amount_total}</td>
        </tr>
      </table>
      <p style="font-size:12px;color:#64748b;border-top:1px solid #e2e8f0;padding-top:12px;">
        Thank you for ordering from {escape(shop['name'])}!
      </p>
    </div>
    """
    from repairmybike.pdf import generate_order_pdf_bytes
    pdf_bytes = generate_order_pdf_bytes(order)
    return _send_email(recipient, subject, '\n'.join(lines), html_body, (f'{conf_no}.pdf', pdf_bytes))
