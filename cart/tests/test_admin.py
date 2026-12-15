from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils.timezone import now

from cart.tests.helpers import make_order, make_order_item


class OrderAdminTest(TestCase):
    """Tests for the read-only order admin"""

    def setUp(self):
        self.client.force_login(
            User.objects.create_superuser("admin", "admin@example.com", "pass")
        )

    def test_changelist_lists_orders(self):
        """Should list orders with their number"""
        order = make_order()

        response = self.client.get(reverse("admin:cart_order_changelist"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response, reverse("admin:cart_order_change", args=[order.id])
        )

    def test_filter_not_notified(self):
        """Should isolate the orders whose owner was never notified"""
        unnotified = make_order()
        notified = make_order(owner_notified_at=now())

        response = self.client.get(
            reverse("admin:cart_order_changelist"), {"owner_notified_at__isempty": "1"}
        )

        self.assertEqual(
            [o.id for o in response.context["cl"].result_list], [unnotified.id]
        )
        self.assertNotIn(notified, response.context["cl"].result_list)

    def test_change_view_shows_items_read_only(self):
        """Should show the order lines without a save button"""
        order = make_order()
        make_order_item(order, name="Sac tressé")

        response = self.client.get(reverse("admin:cart_order_change", args=[order.id]))

        self.assertContains(response, "Sac tressé")
        self.assertNotContains(response, 'name="_save"')

    def test_migrated_order_without_amounts_displays(self):
        """Should display migrated orders that have no amounts"""
        make_order(total_centimes=None, total_articles_centimes=None)

        response = self.client.get(reverse("admin:cart_order_changelist"))

        self.assertEqual(response.status_code, 200)
