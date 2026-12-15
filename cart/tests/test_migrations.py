from datetime import timedelta

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils.timezone import now

BEFORE = [("cart", "0004_order_orderitem")]
AFTER = [("cart", "0005_copy_paid_carts_to_orders")]


class CopyPaidCartsToOrdersMigrationTest(TransactionTestCase):
    """Tests for the data migration turning paid carts into paid orders"""

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate(BEFORE)
        old_apps = executor.loader.project_state(BEFORE).apps
        Cart = old_apps.get_model("cart", "Cart")
        CartItem = old_apps.get_model("cart", "CartItem")
        Product = old_apps.get_model("catalog", "Product")
        LegalDocument = old_apps.get_model("legal", "LegalDocument")

        self.paid_at = now() - timedelta(days=30)
        self.terms = LegalDocument.objects.create(
            document_type="terms", version="2024-01-01"
        )
        self.product = Product.objects.create(
            name="Sac", name_fr="Sac", price=80.0, discount=10.0
        )
        self.paid_cart = Cart.objects.create(
            id=42,
            session_id="paid",
            paid=True,
            paid_at=self.paid_at,
            cart_expires_at=self.paid_at + timedelta(days=3650),
            cgv_accepted=self.terms,
            cgv_accepted_at=self.paid_at,
            cgv_expires_at=self.paid_at + timedelta(days=1825),
        )
        CartItem.objects.create(cart=self.paid_cart, product=self.product)
        # Edited after the sale: a discount above the price must not block the deploy
        self.over_discounted = Product.objects.create(
            name="Bracelet", name_fr="Bracelet", price=10.0, discount=15.0
        )
        CartItem.objects.create(cart=self.paid_cart, product=self.over_discounted)
        self.open_cart = Cart.objects.create(id=43, session_id="open")

        executor = MigrationExecutor(connection)
        executor.migrate(AFTER)
        self.apps = executor.loader.project_state(AFTER).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_paid_cart_becomes_paid_order_with_same_id_and_uuid(self):
        """Should keep the number and UUID customers and Stripe already know"""
        order = self.apps.get_model("cart", "Order").objects.get()

        self.assertEqual(order.id, 42)
        self.assertEqual(order.uuid, self.paid_cart.uuid)
        self.assertEqual(order.status, "paid")
        self.assertIsNone(order.total_centimes)
        self.assertEqual(order.stripe_session_id, "")

    def test_order_copies_cgv_acceptance_and_dates(self):
        """Should carry over payment, retention and CGV proof"""
        order = self.apps.get_model("cart", "Order").objects.get()

        self.assertEqual(order.paid_at, self.paid_at)
        self.assertEqual(order.created_at, self.paid_cart.created_at)
        self.assertEqual(order.retention_expires_at, self.paid_cart.cart_expires_at)
        self.assertEqual(order.cgv_accepted_id, self.terms.id)
        self.assertEqual(order.cgv_accepted_at, self.paid_cart.cgv_accepted_at)
        self.assertEqual(order.cgv_expires_at, self.paid_cart.cgv_expires_at)

    def test_order_lines_copy_name_and_current_price(self):
        """Should copy each cart item at the product's current price"""
        item = self.apps.get_model("cart", "OrderItem").objects.get(
            product_id=self.product.id
        )

        self.assertEqual(item.name, "Sac")
        self.assertEqual(item.unit_price_centimes, 7000)
        self.assertEqual(item.product_id, self.product.id)
        self.assertEqual(item.image_url, "")

    def test_unpaid_carts_are_kept_and_paid_carts_deleted(self):
        """Should delete only the carts turned into orders"""
        Cart = self.apps.get_model("cart", "Cart")

        self.assertEqual(list(Cart.objects.values_list("id", flat=True)), [43])

    def test_next_order_id_is_above_migrated_ids(self):
        """Should number new orders after the migrated ones"""
        Order = self.apps.get_model("cart", "Order")

        self.assertGreater(Order.objects.create().id, 42)

    def test_line_price_never_negative(self):
        """Should store 0 when a product's discount now exceeds its price"""
        item = self.apps.get_model("cart", "OrderItem").objects.get(
            product_id=self.over_discounted.id
        )

        self.assertEqual(item.unit_price_centimes, 0)
