from datetime import timedelta

from django.test import TestCase

from cart.constants import CGV_EXPIRATION_DAYS
from cart.services.order_services import create_pending_order
from cart.services.pricing_services import calculate_total_centimes
from cart.tests.helpers import (
    make_cart,
    make_cart_item,
    make_product,
    make_session,
    with_cloudinary_cloud_name,
)
from legal.tests import make_terms_document


class CreatePendingOrderTest(TestCase):
    """Tests for create_pending_order service"""

    def setUp(self):
        self.cart = make_cart(make_session(timedelta(hours=1)))
        self.terms = make_terms_document()

    def _create(self, **kwargs):
        options = {"is_optional_insurance": False, "is_home_delivery": False}
        options.update(kwargs)
        return create_pending_order(self.cart, self.terms, **options)

    def test_copies_cart_items_as_frozen_lines(self):
        """Should copy each cart item as a line with name, price and product"""
        product = make_product(name="Sac", price=80.0, discount=0.0)
        make_cart_item(self.cart, product)

        order = self._create()

        item = order.items.get()
        self.assertEqual(item.name, "Sac")
        self.assertEqual(item.unit_price_centimes, 8000)
        self.assertEqual(item.product, product)

    def test_lines_survive_cart_changes(self):
        """Should keep its lines when the cart is changed or deleted afterwards"""
        cart_item = make_cart_item(
            self.cart, make_product(name="Sac", price=80.0, discount=0.0)
        )
        order = self._create()

        cart_item.delete()
        self.cart.delete()

        item = order.items.get()
        self.assertEqual(item.name, "Sac")
        self.assertEqual(item.unit_price_centimes, 8000)

    def test_amounts_match_pricing(self):
        """Should store the same amounts as the pricing service computes"""
        make_cart_item(self.cart, make_product(price=60.0, discount=0.0))

        order = self._create()

        self.assertEqual(order.total_articles_centimes, 6000)
        self.assertEqual(order.insurance_centimes, 350)
        self.assertEqual(order.shipping_centimes, 500)
        self.assertEqual(order.total_centimes, 6850)
        self.assertEqual(
            order.total_centimes, calculate_total_centimes(6000, False, False)
        )

    def test_records_cgv_acceptance(self):
        """Should record the accepted terms with a 5-year proof"""
        make_cart_item(self.cart, make_product())

        order = self._create()

        self.assertEqual(order.cgv_accepted, self.terms)
        self.assertEqual(
            order.cgv_expires_at - order.cgv_accepted_at,
            timedelta(days=CGV_EXPIRATION_DAYS),
        )

    def test_line_image_is_empty_without_image(self):
        """Should store an empty image URL when the product has no image"""
        make_cart_item(self.cart, make_product())

        order = self._create()

        self.assertEqual(order.items.get().image_url, "")

    @with_cloudinary_cloud_name
    def test_line_image_is_first_set_image(self):
        """Should store the URL of the product's first image that is set"""
        make_cart_item(self.cart, make_product(image1="", image2="products/sac"))

        order = self._create()

        self.assertIn("products/sac", order.items.get().image_url)
