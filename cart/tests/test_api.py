import json
import uuid
from unittest.mock import Mock, patch

import stripe
from django.test import Client, TestCase
from django.urls import reverse

from cart.choices import OrderStatus
from cart.models import Cart, CartItem, Order
from cart.services.order_services import create_pending_order
from cart.tests.helpers import (
    make_cart_item,
    make_order,
    make_order_item,
    make_product,
    make_stripe_checkout_event,
    with_cloudinary_cloud_name,
)
from legal.choices import DocumentType
from legal.models import LegalDocument
from legal.tests import make_terms_document


class AddToCartTest(TestCase):
    """Tests for add_to_cart API view"""

    def setUp(self):
        self.client = Client()
        self.product = make_product(available=True)

    def test_rejects_non_post_requests(self):
        """Should reject GET requests with a 405"""
        response = self.client.get(
            reverse("cart_api:add_to_cart", args=[self.product.id])
        )
        self.assertEqual(response.status_code, 405)

    def test_adds_product_and_renders_card_when_available(self):
        """Should add the product and render the updated product card"""
        response = self.client.post(
            reverse("cart_api:add_to_cart", args=[self.product.id])
        )
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "catalog/components/_product_card.html")
        self.assertEqual(CartItem.objects.count(), 1)

    def test_marks_product_pending_on_success(self):
        """Should mark the product as pending in cart after adding it"""
        self.client.post(reverse("cart_api:add_to_cart", args=[self.product.id]))

        self.product.refresh_from_db()
        self.assertTrue(self.product.pending_in_cart)

    def test_returns_error_partial_when_product_unavailable(self):
        """Should render the error partial when the product isn't available"""
        self.product.available = False
        self.product.save()

        response = self.client.post(
            reverse("cart_api:add_to_cart", args=[self.product.id])
        )
        self.assertTemplateUsed(response, "core/components/_error.html")

    def test_returns_error_partial_when_product_pending(self):
        """Should render the error partial when the product is already pending"""
        self.product.pending_in_cart = True
        self.product.save()

        response = self.client.post(
            reverse("cart_api:add_to_cart", args=[self.product.id])
        )
        self.assertTemplateUsed(response, "core/components/_error.html")

    def test_triggers_cart_updated_event_on_success(self):
        """Should set the HX-Trigger header so the navbar count refreshes"""
        response = self.client.post(
            reverse("cart_api:add_to_cart", args=[self.product.id])
        )
        self.assertEqual(response.headers.get("HX-Trigger"), "cartUpdated")

    def test_does_not_trigger_cart_updated_on_error(self):
        """Should not set HX-Trigger when the product couldn't be added"""
        self.product.pending_in_cart = True
        self.product.save()

        response = self.client.post(
            reverse("cart_api:add_to_cart", args=[self.product.id])
        )
        self.assertIsNone(response.headers.get("HX-Trigger"))

    def test_returns_error_partial_when_product_not_found(self):
        """Should render the error partial when the product doesn't exist"""
        response = self.client.post(reverse("cart_api:add_to_cart", args=[9999]))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "core/components/_error.html")

    def test_redirects_to_catalog_when_source_is_product_detail(self):
        """Should return HX-Redirect to catalog when request comes from product_detail"""
        response = self.client.post(
            reverse("cart_api:add_to_cart", args=[self.product.id]),
            HTTP_X_SOURCE="product_detail",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers.get("HX-Redirect"),
            reverse("catalog:product_list"),
        )
        self.assertEqual(response.headers.get("HX-Trigger"), "cartUpdated")

    def test_no_redirect_when_source_is_catalog(self):
        """Should not set HX-Redirect when request comes from catalog"""
        response = self.client.post(
            reverse("cart_api:add_to_cart", args=[self.product.id]),
            HTTP_X_SOURCE="catalog",
        )
        self.assertIsNone(response.headers.get("HX-Redirect"))
        self.assertTemplateUsed(response, "catalog/components/_product_card.html")


class EmptyCartTest(TestCase):
    """Tests for empty_cart API view"""

    def setUp(self):
        self.client = Client()
        LegalDocument.objects.create(document_type=DocumentType.TERMS, version="1.0")

        session = self.client.session
        session.save()
        self.session_key = session.session_key

        self.product = make_product(pending_in_cart=True)
        self.cart = Cart.objects.create(session_id=self.session_key)
        self.cart_item = CartItem.objects.create(
            cart=self.cart, product=self.product, quantity=1
        )

    def test_rejects_non_post_requests(self):
        """Should reject GET requests with a 405"""
        response = self.client.get(reverse("cart_api:empty_cart"))
        self.assertEqual(response.status_code, 405)

    def test_returns_error_partial_when_no_session(self):
        """Should render the error partial when no session exists"""
        client = Client()  # fresh client, no session cookie at all
        response = client.post(reverse("cart_api:empty_cart"))
        self.assertTemplateUsed(response, "core/components/_error.html")

    def test_returns_error_partial_when_no_cart(self):
        """Should render the error partial when no cart exists for the session"""
        self.cart.delete()  # session exists, but its cart is gone
        response = self.client.post(reverse("cart_api:empty_cart"))
        self.assertTemplateUsed(response, "core/components/_error.html")

    def test_returns_error_partial_when_cart_already_empty(self):
        """Should render the error partial when the cart has no items"""
        self.cart_item.delete()  # cart exists, but it's empty
        response = self.client.post(reverse("cart_api:empty_cart"))
        self.assertTemplateUsed(response, "core/components/_error.html")

    def test_empties_cart_successfully(self):
        """Should delete the cart and render the updated (empty) cart content"""
        response = self.client.post(reverse("cart_api:empty_cart"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Cart.objects.filter(id=self.cart.id).count(), 0)
        self.assertTemplateUsed(response, "cart/components/_cart_content.html")

    def test_releases_product_on_success(self):
        """Should reset pending_in_cart on the product after emptying the cart"""
        self.client.post(reverse("cart_api:empty_cart"))

        self.product.refresh_from_db()
        self.assertFalse(self.product.pending_in_cart)

    def test_triggers_cart_updated_event_on_success(self):
        """Should set the HX-Trigger header so the navbar count refreshes"""
        response = self.client.post(reverse("cart_api:empty_cart"))
        self.assertEqual(response.headers.get("HX-Trigger"), "cartUpdated")

    def test_does_not_trigger_cart_updated_on_error(self):
        """Should not set HX-Trigger when there was nothing to empty"""
        self.cart_item.delete()
        response = self.client.post(reverse("cart_api:empty_cart"))
        self.assertIsNone(response.headers.get("HX-Trigger"))


class RemoveFromCartTest(TestCase):
    """Tests for remove_from_cart API view"""

    def setUp(self):
        self.client = Client()
        self.product = make_product()
        session = self.client.session
        session.save()
        self.cart = Cart.objects.create(session_id=session.session_key)
        CartItem.objects.create(cart=self.cart, product=self.product, quantity=1)
        LegalDocument.objects.create(document_type=DocumentType.TERMS, version="1.0")

    def test_rejects_non_post_requests(self):
        """Should reject GET requests with a 405"""
        response = self.client.get(
            reverse("cart_api:remove_from_cart", args=[self.product.id])
        )
        self.assertEqual(response.status_code, 405)

    def test_removes_product_successfully(self):
        """Should remove the cart item and render the updated cart content"""
        response = self.client.post(
            reverse("cart_api:remove_from_cart", args=[self.product.id])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CartItem.objects.count(), 0)
        self.assertTemplateUsed(response, "cart/components/_cart_content.html")

    def test_resets_pending_in_cart_on_product(self):
        """Should reset pending_in_cart on the product after removal"""
        self.product.pending_in_cart = True
        self.product.save()

        self.client.post(reverse("cart_api:remove_from_cart", args=[self.product.id]))

        self.product.refresh_from_db()
        self.assertFalse(self.product.pending_in_cart)

    def test_triggers_cart_updated_event(self):
        """Should set the HX-Trigger header so the navbar count refreshes"""
        response = self.client.post(
            reverse("cart_api:remove_from_cart", args=[self.product.id])
        )
        self.assertEqual(response.headers.get("HX-Trigger"), "cartUpdated")

    def test_returns_error_partial_when_no_session(self):
        """Should render the error partial when no session exists"""
        client = Client()  # fresh client without session
        response = client.post(
            reverse("cart_api:remove_from_cart", args=[self.product.id])
        )
        self.assertTemplateUsed(response, "core/components/_error.html")

    def test_returns_error_partial_when_cart_not_found(self):
        """Should render the error partial when the session has no active cart"""
        client = Client()
        session = client.session
        session.save()
        # session exists, but no Cart was ever created for it
        response = client.post(
            reverse("cart_api:remove_from_cart", args=[self.product.id])
        )
        self.assertTemplateUsed(response, "core/components/_error.html")

    def test_returns_error_partial_when_product_not_in_cart(self):
        """Should render the error partial when the product isn't in the cart"""
        response = self.client.post(reverse("cart_api:remove_from_cart", args=[9999]))
        self.assertTemplateUsed(response, "core/components/_error.html")

    def test_does_not_trigger_cart_updated_on_error(self):
        """Should not set HX-Trigger when the removal failed"""
        response = self.client.post(reverse("cart_api:remove_from_cart", args=[9999]))
        self.assertIsNone(response.headers.get("HX-Trigger"))


class CartCountTest(TestCase):
    """Tests for cart_count view"""

    def setUp(self):
        self.client = Client()

    def test_returns_zero_when_no_session(self):
        """Should return 0 when no session exists"""
        response = self.client.get(reverse("cart:cart_count"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(int(response.content), 0)

    def test_returns_correct_count(self):
        """Should return correct number of products"""
        session = self.client.session
        session.save()
        product1 = make_product(name="Product 1")
        product2 = make_product(name="Product 2")
        cart = Cart.objects.create(session_id=session.session_key)
        CartItem.objects.create(cart=cart, product=product1, quantity=1)
        CartItem.objects.create(cart=cart, product=product2, quantity=1)

        response = self.client.get(reverse("cart:cart_count"))
        self.assertEqual(int(response.content), 2)


class CheckoutTest(TestCase):
    """Tests for checkout API view"""

    def setUp(self):
        self.client = Client()
        session = self.client.session
        session.save()
        self.product = make_product(price=100.0, discount=0.0)
        self.cart = Cart.objects.create(
            session_id=session.session_key, uuid=uuid.uuid4()
        )
        CartItem.objects.create(cart=self.cart, product=self.product, quantity=1)
        self.terms = make_terms_document()

    def test_returns_error_when_no_active_cart(self):
        """Should return 400 when no unpaid cart exists for the session"""
        # Nouvelle session sans panier associé
        self.client.session.flush()

        response = self.client.get(
            reverse("cart_api:checkout"),
            {
                "front_total": "105.00",
                "insurance": "0",
                "shipping": "0",
                "acceptCGV": "1",
            },
        )
        self.assertEqual(response.status_code, 400)

    def test_returns_error_when_cgv_not_accepted(self):
        """Should return 400 when CGV not accepted"""
        response = self.client.get(
            reverse("cart_api:checkout"),
            {
                "front_total": "105.00",
                "cart_uuid": str(self.cart.uuid),
                "insurance": "0",
                "shipping": "0",
                "acceptCGV": "0",
            },
        )
        self.assertEqual(response.status_code, 400)

    def test_returns_error_when_amount_mismatch(self):
        """Should return 400 when front total doesn't match back total"""
        response = self.client.get(
            reverse("cart_api:checkout"),
            {
                "front_total": "999.00",  # wrong amount
                "cart_uuid": str(self.cart.uuid),
                "insurance": "0",
                "shipping": "0",
                "acceptCGV": "1",
            },
        )
        self.assertEqual(response.status_code, 400)

    def test_redirects_to_stripe_on_success(self):
        """Should redirect to Stripe URL on success"""
        with patch(
            "cart.api.views.create_stripe_session",
            return_value=("https://stripe.com/pay", "cs_test_1"),
        ):
            with patch("cart.api.views.verify_total"):
                response = self.client.get(
                    reverse("cart_api:checkout"),
                    {
                        "front_total": "105.00",
                        "cart_uuid": str(self.cart.uuid),
                        "insurance": "0",
                        "shipping": "0",
                        "acceptCGV": "1",
                    },
                )
                self.assertRedirects(
                    response, "https://stripe.com/pay", fetch_redirect_response=False
                )

    def _checkout(self, front_total="108.50"):
        return self.client.get(
            reverse("cart_api:checkout"),
            {
                "front_total": front_total,
                "insurance": "0",
                "shipping": "0",
                "acceptCGV": "1",
            },
        )

    @patch("cart.services.stripe_services.stripe.checkout.Session.create")
    def test_creates_pending_order_with_session_id(self, mock_create):
        """Should create a pending order linked to the Stripe session"""
        mock_create.return_value = Mock(url="https://stripe.com/pay", id="cs_test_1")

        self._checkout()

        order = Order.objects.get()
        self.assertEqual(order.status, OrderStatus.PENDING)
        self.assertEqual(order.stripe_session_id, "cs_test_1")
        self.assertEqual(order.items.count(), 1)

    @with_cloudinary_cloud_name
    @patch("cart.services.stripe_services.stripe.checkout.Session.create")
    def test_metadata_fits_stripe_limit_for_large_cart(self, mock_create):
        """Should send only the order UUID, whatever the cart size"""
        mock_create.return_value = Mock(url="https://stripe.com/pay", id="cs_test_1")
        for i in range(9):
            product = make_product(
                name=f"Sac bandoulière en cuir tressé fait main n°{i:02d}",
                image1=f"products/sac_bandouliere_cuir_tresse_fait_main_{i:02d}",
            )
            make_cart_item(self.cart, product)

        with patch("cart.api.views.verify_total"):
            self._checkout()

        metadata = mock_create.call_args.kwargs["metadata"]
        self.assertEqual(metadata, {"order_uuid": str(Order.objects.get().uuid)})
        for key, value in metadata.items():
            self.assertLessEqual(len(value), 500, f"metadata[{key!r}] too long")

    @patch("cart.services.stripe_services.stripe.checkout.Session.create")
    def test_charges_exactly_the_verified_total(self, mock_create):
        """Should charge the total that was checked against the front end"""
        mock_create.return_value = Mock(url="https://stripe.com/pay", id="cs_test_1")
        self.cart.cartitem_set.all().delete()
        # Sub-cent prices: summing then rounding gives 20.01 €, rounding each gives 20.00 €
        make_cart_item(self.cart, make_product(price=10.004))
        make_cart_item(self.cart, make_product(price=10.004))

        self._checkout(front_total="25.01")

        line_item = mock_create.call_args.kwargs["line_items"][0]
        self.assertEqual(line_item["price_data"]["unit_amount"], 2501)

    def test_does_not_create_order_for_empty_cart(self):
        """Should answer 400 and create no order when the cart is empty"""
        self.cart.cartitem_set.all().delete()

        response = self._checkout(front_total="5.00")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    @patch("cart.services.stripe_services.stripe.checkout.Session.create")
    def test_deletes_pending_order_when_stripe_fails(self, mock_create):
        """Should leave no pending order when Stripe refuses the session"""
        mock_create.side_effect = stripe.StripeError("Stripe failure")

        response = self._checkout()

        self.assertEqual(response.status_code, 500)
        self.assertEqual(Order.objects.count(), 0)

    def test_does_not_create_order_when_amount_mismatch(self):
        """Should create no order when the totals disagree"""
        response = self._checkout(front_total="999.00")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    @patch("cart.services.stripe_services.stripe.checkout.Session.create")
    def test_cart_stays_editable_after_checkout(self, mock_create):
        """Should let the customer keep editing the cart after checkout"""
        mock_create.return_value = Mock(url="https://stripe.com/pay", id="cs_test_1")
        self._checkout()

        response = self.client.post(
            reverse("cart_api:remove_from_cart", args=[self.product.id])
        )

        self.assertEqual(response.status_code, 200)


class StripeWebhookTest(TestCase):
    """Tests for stripe_webhook API view"""

    def setUp(self):
        self.client = Client()
        self.order = make_order()
        make_order_item(self.order, name="Sac")

    def test_returns_400_on_invalid_payload(self):
        """Should return 400 on invalid payload"""
        with patch("stripe.Webhook.construct_event", side_effect=ValueError):
            response = self.client.post(
                reverse("cart_api:webhook_stripe"),
                data="invalid",
                content_type="application/json",
            )
            self.assertEqual(response.status_code, 400)

    def test_returns_400_on_invalid_signature(self):
        """Should return 400 on invalid signature"""
        with patch(
            "stripe.Webhook.construct_event",
            side_effect=stripe.SignatureVerificationError("", ""),
        ):
            response = self.client.post(
                reverse("cart_api:webhook_stripe"),
                data="invalid",
                content_type="application/json",
            )
            self.assertEqual(response.status_code, 400)

    def test_ignores_payment_link_events(self):
        """Should ignore payment link events"""
        event = {
            "type": "checkout.session.completed",
            "data": {"object": {"payment_link": "link_123", "metadata": {}}},
        }
        with patch("stripe.Webhook.construct_event", return_value=event):
            response = self.client.post(
                reverse("cart_api:webhook_stripe"),
                data=json.dumps(event),
                content_type="application/json",
            )
            self.assertEqual(response.json()["status"], "ignored - payment link")

    def _post(self, event):
        with patch("stripe.Webhook.construct_event", return_value=event):
            return self.client.post(
                reverse("cart_api:webhook_stripe"),
                data=json.dumps(event),
                content_type="application/json",
            )

    def _pay(self, order):
        return self._post(make_stripe_checkout_event(str(order.uuid)))

    @patch("cart.services.email_services.send_mail")
    def test_marks_order_paid_and_notifies_owner(self, mock_send):
        """Should mark the order paid, mail the owner and record it"""
        response = self._pay(self.order)

        self.assertEqual(response.json()["status"], "success")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PAID)
        self.assertIsNotNone(self.order.owner_notified_at)
        mock_send.assert_called_once()
        self.assertIn(
            f"Numéro de commande : {self.order.id}", mock_send.call_args[0][1]
        )

    @patch("cart.services.email_services.send_mail")
    def test_paid_order_keeps_lines_after_cart_deleted(self, mock_send):
        """Should mail the frozen lines even when the cart is gone"""
        session = self.client.session
        session.save()
        cart = Cart.objects.create(session_id=session.session_key)
        make_cart_item(cart, make_product(name="Bracelet"))
        cart.delete()

        self._pay(self.order)

        self.assertIn("Sac", mock_send.call_args[0][1])

    @patch("cart.services.email_services.send_mail")
    def test_two_paid_sessions_give_two_orders(self, mock_send):
        """Should keep two visible orders when the same cart is paid twice"""
        session = self.client.session
        session.save()
        cart = Cart.objects.create(session_id=session.session_key)
        product = make_product(name="Sac")
        make_cart_item(cart, product)
        terms = make_terms_document()
        first = create_pending_order(cart, terms, False, False)
        second = create_pending_order(cart, terms, False, False)

        self._pay(first)
        self._pay(second)

        self.assertEqual(Order.objects.filter(status=OrderStatus.PAID).count(), 2)
        self.assertEqual(mock_send.call_count, 2)
        self.assertEqual(second.items.get().name, "Sac")
        product.refresh_from_db()
        self.assertFalse(product.available)
        self.assertFalse(Cart.objects.filter(id=cart.id).exists())

    @patch("cart.services.email_services.send_mail")
    def test_same_event_twice_sends_one_email(self, mock_send):
        """Should process a redelivered event only once"""
        first = self._pay(self.order)
        second = self._pay(self.order)

        self.assertEqual(first.json()["status"], "success")
        self.assertEqual(second.json()["status"], "already processed")
        mock_send.assert_called_once()

    def test_returns_400_when_order_uuid_missing(self):
        """Should reject a completed session without an order UUID"""
        event = make_stripe_checkout_event("")
        event["data"]["object"]["metadata"] = {"cart_uuid": str(uuid.uuid4())}

        response = self._post(event)

        self.assertEqual(response.status_code, 400)

    def test_logs_error_when_order_uuid_missing(self):
        """Should log a session in the old format instead of dropping it silently"""
        event = make_stripe_checkout_event("")
        event["data"]["object"]["metadata"] = {}

        with self.assertLogs("cart.api.views", "ERROR"):
            self._post(event)

    def test_returns_400_when_order_uuid_malformed(self):
        """Should reject a malformed order UUID"""
        response = self._post(make_stripe_checkout_event("not-a-uuid"))

        self.assertEqual(response.status_code, 400)

    def test_returns_404_when_order_unknown(self):
        """Should answer 404 for an order that does not exist"""
        response = self._post(make_stripe_checkout_event(str(uuid.uuid4())))

        self.assertEqual(response.status_code, 404)

    def test_mail_failure_keeps_order_paid_and_unnotified(self):
        """Should keep the payment when the mail fails, and show it unnotified"""
        with patch(
            "cart.services.email_services.send_mail", side_effect=Exception("SMTP")
        ):
            response = self._pay(self.order)

        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.PAID)
        self.assertIsNone(self.order.owner_notified_at)

    def test_expired_event_expires_pending_order(self):
        """Should expire the order of an abandoned session"""
        response = self._post(
            make_stripe_checkout_event(
                str(self.order.uuid), event_type="checkout.session.expired"
            )
        )

        self.assertEqual(response.json()["status"], "expired")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.EXPIRED)

    def test_expired_event_without_order_uuid_is_ignored(self):
        """Should acknowledge an expired session it does not know"""
        event = make_stripe_checkout_event("", event_type="checkout.session.expired")
        event["data"]["object"]["metadata"] = {}

        response = self._post(event)

        self.assertEqual(response.status_code, 200)

    @patch("cart.services.email_services.send_mail")
    def test_completed_on_expired_order_is_ignored(self, mock_send):
        """Should leave an expired order alone"""
        self.order.status = OrderStatus.EXPIRED
        self.order.save()

        response = self._pay(self.order)

        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.EXPIRED)
        mock_send.assert_not_called()
