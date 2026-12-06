from io import StringIO
from unittest.mock import patch

import cloudinary
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.utils.timezone import now

from cart.models import Cart, CartItem
from catalog.choices import Category, ProductType
from catalog.models import Product


def make_product(**kwargs) -> Product:
    """Create a Product with sensible defaults."""
    defaults = {
        "name": "Test product",
        "category": Category.MAROQUINERIE,
        "product_type": ProductType.BRACELET,
        "price": 50.0,
        "discount": 0.0,
        "available": True,
        "pending_in_cart": False,
        "on_demand": False,
    }
    defaults.update(kwargs)
    return Product.objects.create(**defaults)


def with_cloudinary_cloud_name(test):
    """Decorate a test so image .url works: DJANGO_ENV=test leaves Cloudinary unconfigured."""
    return patch.object(cloudinary.config(), "cloud_name", "test-cloud", create=True)(
        test
    )


def make_session(expire_delta) -> Session:
    """Create a Session expiring in expire_delta from now."""
    return Session.objects.create(
        session_key=f"test_session_{now().timestamp()}",
        session_data="{}",
        expire_date=now() + expire_delta,
    )


def make_cart(session, paid=False, **kwargs) -> Cart:
    """Create a Cart linked to a session."""
    return Cart.objects.create(
        session_id=session.session_key,
        paid=paid,
        **kwargs,
    )


def make_cart_item(cart, product, quantity=1) -> CartItem:
    """Add a product to a cart."""
    return CartItem.objects.create(cart=cart, product=product, quantity=quantity)


def call_management_command(command: str) -> str:
    """Call a management command and return stdout."""
    out = StringIO()
    call_command(command, stdout=out)
    return out.getvalue()


def make_stripe_checkout_event(cart_uuid: str) -> dict:
    """Create a fake Stripe checkout.session.completed event"""
    return {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "metadata": {
                    "cart_uuid": cart_uuid,
                    "is_optional_insurance": "False",
                    "is_home_delivery": "False",
                    "total_verified_centimes": "10500",
                    "total_articles_centimes": "10000",
                    "cgv_version": "2024-01-01",
                },
                "customer_details": {"email": "test@test.com", "name": "Test User"},
                "collected_information": {
                    "shipping_details": {
                        "address": {
                            "line1": "1 rue test",
                            "city": "Paris",
                            "postal_code": "75001",
                            "country": "FR",
                        }
                    }
                },
                "amount_total": 10500,
            }
        },
    }
