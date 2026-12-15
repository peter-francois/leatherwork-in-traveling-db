from datetime import timedelta

from django.db import transaction
from django.utils.timezone import now

from cart.choices import OrderStatus
from cart.constants import (
    CGV_EXPIRATION_DAYS,
    HOME_DELIVERY_SHIPPING_COST,
    ORDER_RETENTION_DAYS,
    STANDARD_SHIPPING_COST,
)
from cart.models import Cart, CartItem, Order, OrderItem
from cart.services.email_services import send_email_to_owner
from cart.services.pricing_services import (
    calculate_insurance_cost_centimes,
    calculate_total_centimes,
    convert_euros_to_centimes,
)
from catalog.models import Product


def create_pending_order(
    cart, accepted_terms, is_optional_insurance: bool, is_home_delivery: bool
) -> Order:
    cart_items = list(cart.cartitem_set.select_related("product"))
    # Same rounding as the front end (sum, then round), so the verified total is the charged one
    total_articles_centimes = convert_euros_to_centimes(
        sum(item.product.final_price * item.quantity for item in cart_items)
    )
    total_centimes = calculate_total_centimes(
        total_articles_centimes, is_optional_insurance, is_home_delivery
    )
    insurance_centimes = calculate_insurance_cost_centimes(
        total_articles_centimes, is_optional_insurance
    )
    shipping_centimes = (
        HOME_DELIVERY_SHIPPING_COST if is_home_delivery else STANDARD_SHIPPING_COST
    )
    accepted_at = now()

    with transaction.atomic():
        order = Order.objects.create(
            is_optional_insurance=is_optional_insurance,
            is_home_delivery=is_home_delivery,
            total_articles_centimes=total_articles_centimes,
            insurance_centimes=insurance_centimes,
            shipping_centimes=shipping_centimes,
            total_centimes=total_centimes,
            cgv_accepted=accepted_terms,
            cgv_accepted_at=accepted_at,
            cgv_expires_at=accepted_at + timedelta(days=CGV_EXPIRATION_DAYS),
        )
        OrderItem.objects.bulk_create(
            OrderItem(
                order=order,
                product=item.product,
                # The owner reads French, whatever the customer's language
                name=item.product.name_fr or item.product.name,
                unit_price_centimes=convert_euros_to_centimes(item.product.final_price),
                image_url=(item.product.image_urls or [""])[0],
                quantity=item.quantity,
            )
            for item in cart_items
        )
    return order


def mark_order_paid(order) -> None:
    """Call inside a transaction: marks the order paid and its products sold."""
    order.status = OrderStatus.PAID
    order.paid_at = now()
    order.retention_expires_at = order.paid_at + timedelta(days=ORDER_RETENTION_DAYS)
    order.save(update_fields=["status", "paid_at", "retention_expires_at"])

    product_ids = list(
        order.items.exclude(product=None).values_list("product_id", flat=True)
    )
    Product.objects.filter(id__in=product_ids).update(
        available=False, pending_in_cart=False, on_demand=True
    )

    # Each product is unique, so it is removed from whichever cart still holds it
    sold_items = CartItem.objects.filter(product_id__in=product_ids)
    cart_ids = list(sold_items.values_list("cart_id", flat=True))
    sold_items.delete()
    Cart.objects.filter(id__in=cart_ids, cartitem__isnull=True).delete()


def mark_order_expired(order) -> None:
    if order.status == OrderStatus.PENDING:
        order.status = OrderStatus.EXPIRED
        order.save(update_fields=["status"])


def notify_owner(order, customer: dict) -> None:
    if send_email_to_owner(order, customer):
        order.owner_notified_at = now()
        order.save(update_fields=["owner_notified_at"])
