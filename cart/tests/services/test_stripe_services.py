import json
import uuid
from unittest.mock import Mock, patch

import stripe
from django.test import TestCase

from cart.services.stripe_services import (
    StripeAmountError,
    StripeMetadataError,
    StripePaymentNotCompletedError,
    StripeSessionError,
    StripeSessionUrlMissingError,
    _format_shipping_address,
    _parse_list_products,
    create_stripe_session,
    extract_session_data,
    get_stripe_session,
)
from cart.tests.helpers import make_order, make_order_item


class CreateStripeSessionTest(TestCase):
    """Tests for create_stripe_session"""

    def setUp(self):
        self.order = make_order(total_centimes=10500)
        make_order_item(self.order)

    def _create(self):
        return create_stripe_session(
            order=self.order,
            success_url="https://success.com",
            cancel_url="https://cancel.com",
        )

    @patch("cart.services.stripe_services.stripe.checkout.Session.create")
    def test_returns_url_and_session_id(self, mock_create):
        """Should return the Stripe session URL and id"""
        mock_create.return_value = Mock(url="https://stripe.com/pay", id="cs_test_1")

        self.assertEqual(self._create(), ("https://stripe.com/pay", "cs_test_1"))

    @patch("cart.services.stripe_services.stripe.checkout.Session.create")
    def test_sends_only_order_uuid_as_metadata(self, mock_create):
        """Should send the order UUID as the only metadata"""
        mock_create.return_value = Mock(url="https://stripe.com/pay", id="cs_test_1")

        self._create()

        self.assertEqual(
            mock_create.call_args.kwargs["metadata"],
            {"order_uuid": str(self.order.uuid)},
        )

    @patch("cart.services.stripe_services.stripe.checkout.Session.create")
    def test_charges_order_total(self, mock_create):
        """Should charge the total stored on the order"""
        mock_create.return_value = Mock(url="https://stripe.com/pay", id="cs_test_1")

        self._create()

        line_item = mock_create.call_args.kwargs["line_items"][0]
        self.assertEqual(line_item["price_data"]["unit_amount"], 10500)

    @patch("cart.services.stripe_services.stripe.checkout.Session.create")
    def test_raises_StripeSessionUrlMissingError_when_session_url_is_missing(
        self, mock_create
    ):
        """Should raise StripeSessionUrlMissingError when Stripe session URL is missing"""
        mock_create.return_value = Mock(url=None, id="cs_test_1")

        with self.assertRaises(StripeSessionUrlMissingError):
            self._create()

    @patch("cart.services.stripe_services.stripe.checkout.Session.create")
    def test_raises_stripe_session_error_when_stripe_fails(self, mock_create):
        """Should raise StripeSessionError on Stripe API error"""
        mock_create.side_effect = stripe.StripeError("Stripe failure")

        with self.assertRaises(StripeSessionError):
            self._create()


class GetStripeSessionTest(TestCase):
    """Tests for get_stripe_session"""

    @patch("cart.services.stripe_services.stripe.checkout.Session.retrieve")
    def test_returns_session_and_cart_uuid_when_valid(self, mock_retrieve):
        """Should return session and parsed cart UUID"""

        cart_uuid = uuid.uuid4()

        session = Mock()
        session.payment_status = "paid"
        session.metadata = {"cart_uuid": str(cart_uuid)}
        session.amount_total = 1000

        mock_retrieve.return_value = session

        result_session, result_uuid = get_stripe_session("session_id")

        self.assertEqual(result_session, session)
        self.assertEqual(result_uuid, cart_uuid)

    @patch("cart.services.stripe_services.stripe.checkout.Session.retrieve")
    def test_raises_StripePaymentNotCompletedError_when_payment_not_completed(
        self, mock_retrieve
    ):
        """Should raise StripePaymentNotCompletedError when payment is not paid"""

        session = Mock()
        session.payment_status = "unpaid"
        session.metadata = {"cart_uuid": str(uuid.uuid4())}
        session.amount_total = 1000

        mock_retrieve.return_value = session

        with self.assertRaises(StripePaymentNotCompletedError):
            get_stripe_session("session_id")

    @patch("cart.services.stripe_services.stripe.checkout.Session.retrieve")
    def test_raises_StripeMetadataError_when_metadata_is_missing(self, mock_retrieve):
        """Should raise StripeMetadataError when metadata is invalid"""

        session = Mock()
        session.payment_status = "paid"
        session.metadata = {}
        session.amount_total = 1000

        mock_retrieve.return_value = session

        with self.assertRaises(StripeMetadataError):
            get_stripe_session("session_id")

    @patch("cart.services.stripe_services.stripe.checkout.Session.retrieve")
    def test_raises_StripeMetadataError_when_cart_uuid_is_invalid(self, mock_retrieve):
        """Should raise StripeMetadataError when cart UUID is invalid"""

        session = Mock()
        session.payment_status = "paid"
        session.metadata = {"cart_uuid": "invalid-uuid"}
        session.amount_total = 1000

        mock_retrieve.return_value = session

        with self.assertRaises(StripeMetadataError):
            get_stripe_session("session_id")

    @patch("cart.services.stripe_services.stripe.checkout.Session.retrieve")
    def test_raises_StripeAmountError_when_amount_total_is_missing(self, mock_retrieve):
        """Should raise StripeAmountError when amount_total is None"""

        session = Mock()
        session.payment_status = "paid"
        session.metadata = {"cart_uuid": str(uuid.uuid4())}
        session.amount_total = None

        mock_retrieve.return_value = session

        with self.assertRaises(StripeAmountError):
            get_stripe_session("session_id")


class ExtractSessionDataTest(TestCase):
    """Tests for extract_session_data"""

    def test_extracts_session_data_correctly(self):
        """Should return formatted session data"""

        metadata = {
            "list_products": json.dumps([{"name": "Product"}]),
            "cart_uuid": "123",
            "total_articles_centimes": "1000",
            "cgv_version": "v1",
            "is_optional_insurance": "True",
            "is_home_delivery": "False",
            "total_verified_centimes": "1200",
        }

        session = {
            "customer_details": {
                "email": "test@test.com",
                "name": "John Doe",
            },
            "collected_information": {
                "shipping_details": {
                    "address": {
                        "line1": "10 rue test",
                        "line2": "Batiment A",
                    }
                }
            },
        }

        result = extract_session_data(session, metadata)

        self.assertEqual(result["customer_email"], "test@test.com")
        self.assertEqual(result["customer_name"], "John Doe")
        self.assertEqual(result["cart_uuid"], "123")
        self.assertEqual(result["total_articles_centimes"], "1000")
        self.assertEqual(result["total_verified_centimes"], "1200")
        self.assertEqual(
            result["shipping_address"]["formatted_shipping_address"],
            "10 rue test, Batiment A",
        )


class ParseListProductsTest(TestCase):
    """Tests for _parse_list_products"""

    def test_returns_list_when_json_string_is_valid(self):
        """Should deserialize valid JSON string"""

        result = _parse_list_products('[{"name": "Product"}]')

        self.assertEqual(result, [{"name": "Product"}])

    def test_returns_none_when_json_is_invalid(self):
        """Should return None when JSON is invalid"""

        result = _parse_list_products("invalid-json")

        self.assertIsNone(result)

    def test_returns_none_when_value_is_not_list(self):
        """Should return None when parsed value is not a list"""

        result = _parse_list_products('{"name": "Product"}')

        self.assertIsNone(result)


class FormatShippingAddressTest(TestCase):
    """Tests for _format_shipping_address"""

    def test_formats_address_with_line2(self):
        """Should include line2 in formatted address"""

        address = {
            "line1": "10 rue test",
            "line2": "Batiment A",
        }

        result = _format_shipping_address(address)

        self.assertEqual(
            result["formatted_shipping_address"], "10 rue test, Batiment A"
        )

    def test_formats_address_without_line2(self):
        """Should only use line1 when line2 is missing"""

        address = {
            "line1": "10 rue test",
        }

        result = _format_shipping_address(address)

        self.assertEqual(result["formatted_shipping_address"], "10 rue test")

    def test_formats_unknown_address_when_line1_missing(self):
        """Should fallback to Unknown when line1 is missing"""

        address = {}

        result = _format_shipping_address(address)

        self.assertEqual(result["formatted_shipping_address"], "Unknown")
