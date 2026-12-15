from django.test import TestCase

from cart.choices import OrderStatus
from cart.models import Order, OrderItem
from cart.tests.helpers import make_order, make_order_item, make_product


class OrderTest(TestCase):
    """Tests for the Order and OrderItem models"""

    def test_new_order_is_pending(self):
        """Should start in the pending status"""
        # Bypass make_order, which sets the status itself
        order = Order.objects.create()
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.PENDING)

    def test_item_survives_product_deletion(self):
        """Should keep the frozen line when its product leaves the catalog"""
        product = make_product(name="Sac")
        item = make_order_item(
            make_order(), product, name="Sac", unit_price_centimes=8000
        )

        product.delete()

        item.refresh_from_db()
        self.assertIsNone(item.product)
        self.assertEqual(item.name, "Sac")
        self.assertEqual(item.unit_price_centimes, 8000)

    def test_deleting_order_deletes_items(self):
        """Should delete the lines along with their order"""
        order = make_order()
        make_order_item(order)

        order.delete()

        self.assertEqual(OrderItem.objects.count(), 0)
