from datetime import timedelta
from unittest.mock import patch

from django.test import RequestFactory, TestCase
from django.utils import timezone

from cart.constants import CGV_EXPIRATION_DAYS
from cart.models import Cart, CartItem
from cart.services.cart_services import (
    add_product_to_cart,
    build_product_list,
    empty_cart_and_release_products,
    get_or_create_active_cart,
    process_successful_payment,
    register_cgv_acceptance,
    remove_product_from_cart,
)
from cart.tests.helpers import (
    make_cart,
    make_product,
    make_session,
    with_cloudinary_cloud_name,
)
from legal.choices import DocumentType
from legal.models import LegalDocument
from legal.tests import make_terms_document


class RegisterCgvAcceptanceTest(TestCase):
    """Tests for register_cgv_acceptance service"""

    def setUp(self):
        self.cgv = make_terms_document()

        self.cart = Cart.objects.create(session_id="test_session")

    def test_registers_cgv_when_not_accepted(self):
        """Should register CGV acceptance when not already accepted"""
        self.assertIsNone(self.cart.cgv_accepted_at)
        register_cgv_acceptance(self.cart, self.cgv)
        self.cart.refresh_from_db()
        self.assertEqual(self.cart.cgv_accepted, self.cgv)
        self.assertIsNotNone(self.cart.cgv_accepted_at)
        self.assertIsNotNone(self.cart.cgv_expires_at)

    def test_does_not_override_existing_acceptance(self):
        """Should not override existing CGV acceptance"""
        original_time = timezone.now()
        self.cart.cgv_accepted = self.cgv
        self.cart.cgv_accepted_at = original_time
        self.cart.save()

        future = timezone.now() + timedelta(days=1)
        with patch("django.utils.timezone.now", return_value=future):
            new_doc = LegalDocument.objects.create(
                document_type=DocumentType.TERMS,
                version="2024-06-01",
                content_fr="Nouveau contenu",
                content_en="New content",
            )

        register_cgv_acceptance(self.cart, self.cgv)
        self.cart.refresh_from_db()
        self.assertEqual(self.cart.cgv_accepted_at, original_time)
        self.assertNotEqual(self.cart.cgv_accepted, new_doc)

    def test_expiration_is_5_years(self):
        """Should set CGV expiration to constant CGV_EXPIRATION_DAYS"""
        register_cgv_acceptance(self.cart, self.cgv)
        self.cart.refresh_from_db()

        self.assertIsNotNone(self.cart.cgv_accepted_at)
        self.assertIsNotNone(self.cart.cgv_expires_at)
        assert self.cart.cgv_accepted_at is not None  # Pylance hint
        assert self.cart.cgv_expires_at is not None  # Pylance hint

        expected = self.cart.cgv_accepted_at + timedelta(days=CGV_EXPIRATION_DAYS)
        self.assertAlmostEqual(
            self.cart.cgv_expires_at.timestamp(), expected.timestamp(), delta=1
        )


class ProcessSuccessfulPaymentTest(TestCase):
    """Tests for process_successful_payment service"""

    def setUp(self):
        self.session = make_session(expire_delta=timedelta(hours=24))
        self.product = make_product(available=True, pending_in_cart=True)
        self.cart = make_cart(self.session)
        CartItem.objects.create(cart=self.cart, product=self.product, quantity=1)

    def test_marks_cart_as_paid(self):
        """Should mark cart as paid"""
        process_successful_payment(self.cart)
        self.cart.refresh_from_db()
        self.assertTrue(self.cart.paid)
        self.assertIsNotNone(self.cart.paid_at)

    def test_marks_products_unavailable(self):
        """Should mark products as unavailable after payment"""
        process_successful_payment(self.cart)
        self.product.refresh_from_db()
        self.assertFalse(self.product.available)
        self.assertFalse(self.product.pending_in_cart)
        self.assertTrue(self.product.on_demand)

    def test_does_not_process_already_paid_cart(self):
        """Should not process an already paid cart"""
        self.cart.paid = True
        self.cart.save()
        original_paid_at = self.cart.paid_at
        process_successful_payment(self.cart)
        self.cart.refresh_from_db()
        self.assertEqual(self.cart.paid_at, original_paid_at)


class GetOrCreateActiveCartTest(TestCase):
    """Tests for get_or_create_active_cart service"""

    def setUp(self):
        self.factory = RequestFactory()

    def test_creates_cart_when_none_exists(self):
        """Should create a new cart when none exists"""
        request = self.factory.get("/")
        request.session = self.client.session
        self.assertEqual(Cart.objects.count(), 0)
        cart = get_or_create_active_cart(request)
        self.assertEqual(Cart.objects.count(), 1)
        self.assertFalse(cart.paid)

    def test_returns_existing_cart(self):
        """Should return existing unpaid cart"""
        session = self.client.session
        session.save()
        existing_cart = Cart.objects.create(session_id=session.session_key)

        request = self.factory.get("/")
        request.session = session
        cart = get_or_create_active_cart(request)
        self.assertEqual(cart.id, existing_cart.id)

    def test_creates_new_cart_when_existing_is_paid(self):
        """Should create a new cart when existing cart is paid"""
        session = self.client.session
        session.save()
        Cart.objects.create(session_id=session.session_key, paid=True)

        request = self.factory.get("/")
        request.session = session
        cart = get_or_create_active_cart(request)
        self.assertFalse(cart.paid)


class AddProductToCartTest(TestCase):
    """Tests for add_product_to_cart service"""

    def setUp(self):
        self.session = make_session(expire_delta=timedelta(hours=24))
        self.product = make_product(available=True)
        self.cart = make_cart(self.session)

    def test_adds_product_to_cart(self):
        """Should add product to cart"""
        add_product_to_cart(self.cart, self.product)
        self.assertEqual(CartItem.objects.filter(cart=self.cart).count(), 1)

    def test_marks_product_as_pending(self):
        """Should mark product as pending in cart"""
        add_product_to_cart(self.cart, self.product)
        self.product.refresh_from_db()
        self.assertTrue(self.product.pending_in_cart)

    def test_returns_true_on_success(self):
        """Should return True when the product was added"""
        result = add_product_to_cart(self.cart, self.product)
        self.assertTrue(result)

    def test_returns_false_when_product_unavailable(self):
        """Should return False and not add the product when it's unavailable"""
        self.product.available = False
        self.product.save()

        result = add_product_to_cart(self.cart, self.product)

        self.assertFalse(result)
        self.assertEqual(CartItem.objects.filter(cart=self.cart).count(), 0)

    def test_returns_false_when_product_on_demand(self):
        """Should return False and not add the product when it's on demand"""
        self.product.on_demand = True
        self.product.save()

        result = add_product_to_cart(self.cart, self.product)

        self.assertFalse(result)
        self.assertEqual(CartItem.objects.filter(cart=self.cart).count(), 0)

    def test_returns_false_when_product_already_pending(self):
        """Should return False when the product is already pending in another cart"""
        self.product.pending_in_cart = True
        self.product.save()

        result = add_product_to_cart(self.cart, self.product)

        self.assertFalse(result)
        self.assertEqual(CartItem.objects.filter(cart=self.cart).count(), 0)


class EmptyCartAndReleaseProductsTest(TestCase):
    """Tests for empty_cart_and_release_products service"""

    def setUp(self):
        self.session = make_session(expire_delta=timedelta(hours=24))
        self.product = make_product(available=True, pending_in_cart=True)
        self.cart = make_cart(self.session)
        CartItem.objects.create(cart=self.cart, product=self.product, quantity=1)

    def test_deletes_cart(self):
        """Should delete cart"""
        cart_id = self.cart.id
        empty_cart_and_release_products(self.cart)
        self.assertFalse(Cart.objects.filter(id=cart_id).exists())

    def test_releases_products(self):
        """Should release products from pending state"""
        empty_cart_and_release_products(self.cart)
        self.product.refresh_from_db()
        self.assertFalse(self.product.pending_in_cart)

    def test_returns_false_when_cart_already_empty(self):
        """Should return False and not delete anything when cart has no items"""
        empty_cart = Cart.objects.create(session_id="empty-session")

        result = empty_cart_and_release_products(empty_cart)

        self.assertFalse(result)
        self.assertTrue(Cart.objects.filter(id=empty_cart.id).exists())


class RemoveProductFromCartTest(TestCase):
    """Tests for remove_product_from_cart service"""

    def setUp(self):
        self.session = make_session(expire_delta=timedelta(hours=24))
        self.product = make_product(available=True, pending_in_cart=True)
        self.cart = make_cart(self.session)
        CartItem.objects.create(cart=self.cart, product=self.product, quantity=1)

    def test_removes_product_from_cart(self):
        """Should remove the cart item"""
        self.assertEqual(CartItem.objects.filter(cart=self.cart).count(), 1)
        remove_product_from_cart(self.cart, self.product.id)
        self.assertEqual(CartItem.objects.filter(cart=self.cart).count(), 0)

    def test_releases_product(self):
        """Should release product from pending state"""
        self.assertTrue(self.product.pending_in_cart)
        remove_product_from_cart(self.cart, self.product.id)
        self.product.refresh_from_db()
        self.assertFalse(self.product.pending_in_cart)

    def test_returns_true_on_success(self):
        """Should return True when the product was removed"""
        result = remove_product_from_cart(self.cart, self.product.id)
        self.assertTrue(result)

    def test_returns_false_when_product_not_in_cart(self):
        """Should return False when product not found in cart"""
        result = remove_product_from_cart(self.cart, 9999)
        self.assertFalse(result)

    def test_does_not_delete_other_items_in_cart(self):
        """Should only remove the targeted item, leaving the rest of the cart untouched"""
        other_product = make_product(available=True)
        CartItem.objects.create(cart=self.cart, product=other_product, quantity=2)

        remove_product_from_cart(self.cart, self.product.id)

        remaining_item = CartItem.objects.get(cart=self.cart)
        self.assertEqual(remaining_item.product, other_product)

    def test_does_not_affect_other_carts(self):
        """Should not touch a CartItem with the same product in a different cart"""
        other_session = make_session(expire_delta=timedelta(hours=24))
        other_cart = make_cart(other_session)
        CartItem.objects.create(cart=other_cart, product=self.product, quantity=1)

        remove_product_from_cart(self.cart, self.product.id)

        self.assertEqual(CartItem.objects.filter(cart=other_cart).count(), 1)


@with_cloudinary_cloud_name
class BuildProductListTest(TestCase):
    """Tests for build_product_list service"""

    def setUp(self):
        self.cart = Cart.objects.create(session_id="test_session")

    def add_to_cart(self, **product_kwargs):
        product = make_product(**product_kwargs)
        CartItem.objects.create(cart=self.cart, product=product, quantity=1)

    def test_returns_name_and_first_image_of_each_product(self):
        """Should list each product with the URL of its first image"""
        self.add_to_cart(name="Wallet", image1="products/wallet")
        self.add_to_cart(name="Belt", image1="products/belt")

        result = build_product_list(self.cart)

        self.assertEqual([p["name"] for p in result], ["Wallet", "Belt"])
        self.assertIn("products/wallet", result[0]["image_url"])
        self.assertIn("products/belt", result[1]["image_url"])

    def test_uses_later_image_when_first_ones_are_empty(self):
        """Should fall back to image5 or image6 when image1 to image4 are empty"""
        self.add_to_cart(name="Wallet", image6="products/wallet_back")

        result = build_product_list(self.cart)

        self.assertIn("products/wallet_back", result[0]["image_url"])

    def test_uses_default_image_when_product_has_none(self):
        """Should use the default image URL when the product has no image"""
        self.add_to_cart(name="Wallet")

        result = build_product_list(self.cart)

        self.assertEqual(result[0]["image_url"], "default-image-url")
