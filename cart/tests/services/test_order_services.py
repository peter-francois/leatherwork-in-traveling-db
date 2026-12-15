from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import translation

from cart.choices import OrderStatus
from cart.constants import CGV_EXPIRATION_DAYS, ORDER_RETENTION_DAYS
from cart.models import Cart, CartItem
from cart.services.order_services import (
    create_pending_order,
    mark_order_expired,
    mark_order_paid,
    notify_owner,
)
from cart.services.pricing_services import calculate_total_centimes
from cart.tests.helpers import (
    make_cart,
    make_cart_item,
    make_order,
    make_order_item,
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

    def test_freezes_french_name_whatever_the_customer_language(self):
        """Should store the French product name even for an English checkout"""
        make_cart_item(self.cart, make_product(name_fr="Sac", name_en="Bag"))

        with translation.override("en"):
            order = self._create()

        self.assertEqual(order.items.get().name, "Sac")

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


class MarkOrderPaidTest(TestCase):
    """Tests for mark_order_paid service"""

    def setUp(self):
        self.cart = make_cart(make_session(timedelta(hours=1)))
        self.product = make_product(pending_in_cart=True)
        make_cart_item(self.cart, self.product)
        self.order = make_order()
        make_order_item(self.order, self.product)

    def test_mark_paid_sets_status_and_dates(self):
        """Should mark the order paid and keep it for 10 years"""
        mark_order_paid(self.order)

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PAID)
        self.assertEqual(
            self.order.retention_expires_at - self.order.paid_at,
            timedelta(days=ORDER_RETENTION_DAYS),
        )

    def test_mark_paid_marks_products_sold(self):
        """Should take the ordered products off sale"""
        mark_order_paid(self.order)

        self.product.refresh_from_db()
        self.assertFalse(self.product.available)
        self.assertFalse(self.product.pending_in_cart)
        self.assertTrue(self.product.on_demand)

    def test_mark_paid_keeps_other_cart_items(self):
        """Should leave items added to the cart after checkout"""
        other = make_product()
        make_cart_item(self.cart, other)

        mark_order_paid(self.order)

        self.assertEqual(
            list(
                CartItem.objects.filter(cart=self.cart).values_list(
                    "product", flat=True
                )
            ),
            [other.id],
        )

    def test_mark_paid_deletes_emptied_cart(self):
        """Should delete a cart left with no item"""
        mark_order_paid(self.order)

        self.assertFalse(Cart.objects.filter(id=self.cart.id).exists())

    def test_mark_paid_removes_product_from_other_carts(self):
        """Should remove a sold product from any other cart holding it"""
        other_cart = make_cart(make_session(timedelta(hours=1)))
        make_cart_item(other_cart, self.product)
        make_cart_item(other_cart, make_product())

        mark_order_paid(self.order)

        self.assertFalse(
            CartItem.objects.filter(cart=other_cart, product=self.product).exists()
        )

    def test_mark_paid_ignores_deleted_product(self):
        """Should accept lines whose product left the catalog"""
        make_order_item(self.order, product=None, name="Ancien sac")

        mark_order_paid(self.order)

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PAID)


class MarkOrderExpiredTest(TestCase):
    """Tests for mark_order_expired service"""

    def test_mark_expired_only_from_pending(self):
        """Should expire a pending order and leave a paid one alone"""
        pending = make_order()
        paid = make_order(status=OrderStatus.PAID)

        mark_order_expired(pending)
        mark_order_expired(paid)

        pending.refresh_from_db()
        paid.refresh_from_db()
        self.assertEqual(pending.status, OrderStatus.EXPIRED)
        self.assertEqual(paid.status, OrderStatus.PAID)


class NotifyOwnerTest(TestCase):
    """Tests for notify_owner service"""

    def setUp(self):
        self.order = make_order(status=OrderStatus.PAID)

    def test_notify_owner_sets_notified_at_on_success(self):
        """Should record when the owner was notified"""
        with patch(
            "cart.services.order_services.send_email_to_owner", return_value=True
        ):
            notify_owner(self.order, {})

        self.order.refresh_from_db()
        self.assertIsNotNone(self.order.owner_notified_at)

    def test_notify_owner_leaves_notified_at_empty_on_failure(self):
        """Should leave the order unnotified when the mail fails"""
        with patch(
            "cart.services.order_services.send_email_to_owner", return_value=False
        ):
            notify_owner(self.order, {})

        self.order.refresh_from_db()
        self.assertIsNone(self.order.owner_notified_at)
