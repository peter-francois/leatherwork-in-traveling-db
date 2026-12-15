from django.db import migrations


def _first_image_url(product) -> str:
    for i in range(1, 7):
        image = getattr(product, f"image{i}")
        if image:
            try:
                return image.url
            except Exception:
                # Keep the line without an image rather than block the migration
                return ""
    return ""


def copy_paid_carts_to_orders(apps, schema_editor):
    Cart = apps.get_model("cart", "Cart")
    Order = apps.get_model("cart", "Order")
    OrderItem = apps.get_model("cart", "OrderItem")

    paid_carts = Cart.objects.filter(paid=True)
    for cart in paid_carts:
        # Same id and uuid: the order number and the UUID in old emails stay valid
        order = Order.objects.create(
            id=cart.id,
            uuid=cart.uuid,
            status="paid",
            paid_at=cart.paid_at,
            retention_expires_at=cart.cart_expires_at,
            cgv_accepted=cart.cgv_accepted,
            cgv_accepted_at=cart.cgv_accepted_at,
            cgv_expires_at=cart.cgv_expires_at,
        )
        # created_at is auto_now_add: only an update can keep the cart's date
        Order.objects.filter(id=order.id).update(created_at=cart.created_at)

        for item in cart.cartitem_set.select_related("product"):
            product = item.product
            OrderItem.objects.create(
                order=order,
                product=product,
                name=product.name_fr or product.name,
                unit_price_centimes=max(
                    0, round((product.price - product.discount) * 100)
                ),
                image_url=_first_image_url(product),
                quantity=item.quantity,
            )

    paid_carts.delete()


class Migration(migrations.Migration):
    dependencies = [("cart", "0004_order_orderitem")]

    operations = [
        # No real reverse: rolling back goes through the production backup
        migrations.RunPython(copy_paid_carts_to_orders, migrations.RunPython.noop),
    ]
