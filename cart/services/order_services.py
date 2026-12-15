from datetime import timedelta

from django.db import transaction
from django.utils.timezone import now

from cart.constants import (
    CGV_EXPIRATION_DAYS,
    HOME_DELIVERY_SHIPPING_COST,
    STANDARD_SHIPPING_COST,
)
from cart.models import Order, OrderItem
from cart.services.pricing_services import (
    calculate_insurance_cost_centimes,
    convert_euros_to_centimes,
)


def create_pending_order(
    cart, accepted_terms, is_optional_insurance: bool, is_home_delivery: bool
) -> Order:
    cart_items = cart.cartitem_set.select_related("product")
    total_articles_centimes = sum(
        convert_euros_to_centimes(item.product.final_price) * item.quantity
        for item in cart_items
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
            total_centimes=total_articles_centimes
            + insurance_centimes
            + shipping_centimes,
            cgv_accepted=accepted_terms,
            cgv_accepted_at=accepted_at,
            cgv_expires_at=accepted_at + timedelta(days=CGV_EXPIRATION_DAYS),
        )
        OrderItem.objects.bulk_create(
            OrderItem(
                order=order,
                product=item.product,
                name=item.product.name,
                unit_price_centimes=convert_euros_to_centimes(item.product.final_price),
                image_url=(item.product.image_urls or [""])[0],
                quantity=item.quantity,
            )
            for item in cart_items
        )
    return order
