from django.contrib import admin

from cart.models import Order, OrderItem
from cart.services.pricing_services import convert_centimes_to_euros


class ReadOnlyAdminMixin:
    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class OrderItemInline(ReadOnlyAdminMixin, admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Order)
class OrderAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "id",
        "status",
        "created_at",
        "paid_at",
        "total_euros",
        "owner_notified_at",
    )
    list_filter = ("status", ("owner_notified_at", admin.EmptyFieldListFilter))
    search_fields = ("uuid", "stripe_session_id")
    inlines = [OrderItemInline]

    @admin.display(description="Total (€)")
    def total_euros(self, order):
        if order.total_centimes is None:
            return "—"
        return convert_centimes_to_euros(order.total_centimes)
