from unittest.mock import patch

from django.test import TestCase

from cart.services.email_services import _build_email_message, send_email_to_owner
from cart.tests.helpers import make_order, make_order_item

CUSTOMER = {
    "customer_email": "john@example.com",
    "customer_name": "John Doe",
    "shipping_address": {
        "country": "FR",
        "formatted_shipping_address": "1 rue de la Paix",
        "postal_code": "75001",
        "city": "Paris",
    },
}


class BuildEmailMessageTest(TestCase):
    """Tests for _build_email_message helper"""

    def setUp(self):
        self.order = make_order(
            total_articles_centimes=10000,
            insurance_centimes=0,
            shipping_centimes=500,
            total_centimes=10500,
        )
        make_order_item(self.order, name="Sac", image_url="http://example.com/sac.jpg")
        make_order_item(self.order, name="Bracelet")

    def test_contains_customer_name(self):
        """Should contain the customer name read from Stripe"""
        self.assertIn("John Doe", _build_email_message(self.order, CUSTOMER))

    def test_contains_order_id_and_uuid(self):
        """Should identify the order by its number and UUID"""
        message = _build_email_message(self.order, CUSTOMER)

        self.assertIn(f"Numéro de commande : {self.order.id}", message)
        self.assertIn(str(self.order.uuid), message)

    def test_contains_item_names(self):
        """Should list every frozen line"""
        message = _build_email_message(self.order, CUSTOMER)

        self.assertIn("Sac", message)
        self.assertIn("Bracelet", message)

    def test_shows_image_only_when_set(self):
        """Should add an image tag only for lines that have an image"""
        message = _build_email_message(self.order, CUSTOMER)

        self.assertEqual(message.count("<img"), 1)

    def test_contains_totals(self):
        """Should show articles, shipping and total in euros"""
        message = _build_email_message(self.order, CUSTOMER)

        self.assertIn("Total des articles : 100.0€", message)
        self.assertIn("Frais de port : 5.0€", message)
        self.assertIn("assurance inclus : 105.0€", message)

    def test_insurance_is_oui_when_insurance_charged(self):
        """Should say insurance is included when the order paid for it"""
        self.order.insurance_centimes = 350

        self.assertIn("Assurance: Oui", _build_email_message(self.order, CUSTOMER))

    def test_message_lists_item_without_product(self):
        """Should list a line whose product left the catalog"""
        order = make_order()
        make_order_item(order, product=None, name="Ancien sac")

        self.assertIn("Ancien sac", _build_email_message(order, CUSTOMER))


class SendEmailToOwnerTest(TestCase):
    """Tests for send_email_to_owner service"""

    def setUp(self):
        self.order = make_order()

    def test_returns_true_when_sent(self):
        """Should report success when the mail is sent"""
        with patch("cart.services.email_services.send_mail") as mock_send:
            self.assertTrue(send_email_to_owner(self.order, CUSTOMER))
            mock_send.assert_called_once()

    def test_sends_to_correct_recipient(self):
        """Should send email to CLIENT_EMAIL"""
        with patch("cart.services.email_services.send_mail") as mock_send:
            with patch("cart.services.email_services.settings") as mock_settings:
                mock_settings.CLIENT_EMAIL = "owner@example.com"
                mock_settings.EMAIL_HOST_USER = "host@example.com"
                send_email_to_owner(self.order, CUSTOMER)
                self.assertIn("owner@example.com", mock_send.call_args[0][3])

    def test_returns_false_when_send_mail_raises(self):
        """Should report failure without raising when send_mail fails"""
        with patch(
            "cart.services.email_services.send_mail",
            side_effect=Exception("SMTP error"),
        ):
            self.assertFalse(send_email_to_owner(self.order, CUSTOMER))
