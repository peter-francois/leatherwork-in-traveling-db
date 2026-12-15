from datetime import timedelta

from django.contrib.sessions.models import Session
from django.test import TestCase
from django.utils.timezone import now

from cart.models import Cart, CartItem, Order, OrderItem
from cart.tests.helpers import (
    call_management_command,
    make_cart,
    make_order,
    make_order_item,
    make_product,
    make_session,
)
from legal.tests import make_terms_document

# ── release_expiring_carts ────────────────────────────────────────────────────


class ReleaseExpiringCartsCommandTest(TestCase):
    """Tests for the release_expiring_carts management command."""

    command = "release_expiring_carts"

    def test_no_expiring_sessions(self):
        """Should report nothing to release when no sessions are expiring."""
        # Session expires in 24h — well outside the 1h threshold
        make_session(expire_delta=timedelta(hours=24))
        output = call_management_command(self.command)
        self.assertIn("Aucun panier expiré à libérer", output)

    def test_no_carts_for_expiring_session(self):
        """Should report nothing when expiring session has no associated cart."""
        make_session(expire_delta=timedelta(minutes=30))
        output = call_management_command(self.command)
        self.assertIn("Aucun panier à libérer", output)

    def test_unpaid_cart_deleted(self):
        """Should delete unpaid carts linked to expiring sessions."""
        session = make_session(expire_delta=timedelta(minutes=30))
        make_cart(session, paid=False)
        call_management_command(self.command)
        self.assertEqual(Cart.objects.count(), 0)

    def test_product_pending_in_cart_released(self):
        """Should set pending_in_cart=False for products in expiring carts."""
        session = make_session(expire_delta=timedelta(minutes=30))
        cart = make_cart(session, paid=False)
        product = make_product(pending_in_cart=True)
        CartItem.objects.create(cart=cart, product=product, quantity=1)

        call_management_command(self.command)

        product.refresh_from_db()
        self.assertFalse(product.pending_in_cart)

    def test_product_not_pending_unchanged(self):
        """Should not modify products that are not pending in cart."""
        session = make_session(expire_delta=timedelta(minutes=30))
        cart = make_cart(session, paid=False)
        product = make_product(pending_in_cart=False)
        CartItem.objects.create(cart=cart, product=product, quantity=1)

        call_management_command(self.command)

        product.refresh_from_db()
        self.assertFalse(product.pending_in_cart)

    def test_session_deleted_after_command(self):
        """Should delete expiring sessions after processing."""
        session = make_session(expire_delta=timedelta(minutes=30))
        make_cart(session, paid=False)
        call_management_command(self.command)
        self.assertFalse(
            Session.objects.filter(session_key=session.session_key).exists()
        )

    def test_output_reports_correct_counts(self):
        """Should report correct number of products liberated and carts deleted."""
        session = make_session(expire_delta=timedelta(minutes=30))
        cart = make_cart(session, paid=False)
        product1 = make_product(pending_in_cart=True)
        product2 = make_product(pending_in_cart=True)
        CartItem.objects.create(cart=cart, product=product1, quantity=1)
        CartItem.objects.create(cart=cart, product=product2, quantity=1)

        output = call_management_command(self.command)

        self.assertIn("2 produit(s) libéré(s)", output)
        self.assertIn("1 panier(s) supprimé(s)", output)


class ReleaseExpiringCarts10YearsCommandTest(TestCase):
    """Tests for the release_expiring_carts_10_years management command."""

    command = "release_expiring_carts_10_years"

    def test_no_expired_orders(self):
        """Should report nothing to delete when no order has expired."""
        make_order(retention_expires_at=now() + timedelta(days=365))
        output = call_management_command(self.command)
        self.assertIn("Aucune commande expirée à supprimer", output)
        self.assertEqual(Order.objects.count(), 1)

    def test_expired_order_deleted(self):
        """Should delete orders whose retention period is over."""
        make_order(retention_expires_at=now() - timedelta(days=1))
        output = call_management_command(self.command)
        self.assertIn("1 commande(s) supprimée(s)", output)
        self.assertEqual(Order.objects.count(), 0)

    def test_order_items_deleted_by_cascade(self):
        """Should delete the order lines along with their order."""
        order = make_order(retention_expires_at=now() - timedelta(days=1))
        make_order_item(order)

        call_management_command(self.command)

        self.assertEqual(OrderItem.objects.count(), 0)

    def test_non_expired_order_kept(self):
        """Should keep orders still within their retention period."""
        make_order(retention_expires_at=now() + timedelta(days=365))
        make_order(retention_expires_at=now() - timedelta(days=1))
        make_order()  # pending order: no retention date yet

        call_management_command(self.command)

        self.assertEqual(Order.objects.count(), 2)


# ── release_expiring_term_acceptation ────────────────────────────────────────


class ReleaseExpiringCGVCommandTest(TestCase):
    """Tests for the release_expiring_CGV_Acceptation management command."""

    command = "release_expiring_terms_acceptation"

    def test_no_expired_cgv(self):
        """Should report nothing when no CGV have expired."""
        make_order(cgv_expires_at=now() + timedelta(days=365))
        output = call_management_command(self.command)
        self.assertIn("Aucun CGV expiré à libérer", output)

    def test_expired_cgv_reset_on_order(self):
        """Should reset CGV fields for orders whose CGV proof has expired."""
        order = make_order(
            cgv_accepted=make_terms_document(),
            cgv_accepted_at=now() - timedelta(days=365),
            cgv_expires_at=now() - timedelta(days=1),
        )
        call_management_command(self.command)

        order.refresh_from_db()
        self.assertIsNone(order.cgv_accepted)
        self.assertIsNone(order.cgv_accepted_at)
        self.assertIsNone(order.cgv_expires_at)

    def test_non_expired_cgv_unchanged(self):
        """Should not modify orders whose CGV proof has not expired."""
        cgv_expires_at = now() + timedelta(days=365)
        order = make_order(cgv_expires_at=cgv_expires_at)

        call_management_command(self.command)

        order.refresh_from_db()
        self.assertEqual(order.cgv_expires_at, cgv_expires_at)

    def test_order_not_deleted_when_cgv_reset(self):
        """Should reset CGV fields but keep the order."""
        make_order(cgv_expires_at=now() - timedelta(days=1))
        call_management_command(self.command)
        self.assertEqual(Order.objects.count(), 1)

    def test_output_reports_correct_count(self):
        """Should report the correct number of orders reset."""
        for i in range(3):
            make_order(cgv_expires_at=now() - timedelta(days=i + 1))

        output = call_management_command(self.command)

        self.assertIn("pour 3 commande(s)", output)
