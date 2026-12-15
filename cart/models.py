import uuid

from django.db import models

from cart.choices import OrderStatus
from catalog.models import Product
from legal.models import LegalDocument


class Cart(models.Model):
    id = models.AutoField(primary_key=True)
    session_id = models.CharField(max_length=255, unique=True, blank=True, null=True)
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    cgv_accepted = models.ForeignKey(
        LegalDocument,
        on_delete=models.PROTECT,
        null=True,
        limit_choices_to={"document_type": "terms"},
        related_name="carts",
    )
    cgv_accepted_at = models.DateTimeField(null=True, blank=True)
    cgv_expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    cart_expires_at = models.DateTimeField(null=True, blank=True)
    paid = models.BooleanField(default=False)
    paid_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Cart {self.uuid}"

    def get_total(self):
        return sum(
            (item.product.price - item.product.discount) * item.quantity
            for item in self.cartitem_set.all()
        )


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f"Cart/Item: {self.cart}/{self.product}"


class Order(models.Model):
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    status = models.CharField(
        max_length=20,
        choices=OrderStatus.choices,
        default=OrderStatus.PENDING,
        verbose_name="Statut",
    )
    stripe_session_id = models.CharField(
        max_length=255, blank=True, default="", verbose_name="Session Stripe"
    )
    # Nullable: orders migrated from paid carts have no recorded options or amounts
    is_optional_insurance = models.BooleanField(
        null=True, verbose_name="Assurance optionnelle"
    )
    is_home_delivery = models.BooleanField(
        null=True, verbose_name="Livraison à domicile"
    )
    total_articles_centimes = models.PositiveIntegerField(
        null=True, verbose_name="Total des articles (centimes)"
    )
    insurance_centimes = models.PositiveIntegerField(
        null=True, verbose_name="Assurance (centimes)"
    )
    shipping_centimes = models.PositiveIntegerField(
        null=True, verbose_name="Frais de port (centimes)"
    )
    total_centimes = models.PositiveIntegerField(
        null=True, verbose_name="Total (centimes)"
    )
    cgv_accepted = models.ForeignKey(
        LegalDocument,
        on_delete=models.PROTECT,
        null=True,
        limit_choices_to={"document_type": "terms"},
        related_name="orders",
        verbose_name="CGV acceptées",
    )
    cgv_accepted_at = models.DateTimeField(
        null=True, blank=True, verbose_name="CGV acceptées le"
    )
    cgv_expires_at = models.DateTimeField(
        null=True, blank=True, verbose_name="Preuve des CGV expire le"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Créée le")
    paid_at = models.DateTimeField(null=True, blank=True, verbose_name="Payée le")
    retention_expires_at = models.DateTimeField(
        null=True, blank=True, verbose_name="Conservation jusqu'au"
    )
    owner_notified_at = models.DateTimeField(
        null=True, blank=True, verbose_name="Propriétaire notifié le"
    )

    class Meta:
        verbose_name = "Commande"
        verbose_name_plural = "Commandes"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Order {self.id}"


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="items", verbose_name="Commande"
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Produit",
    )
    name = models.CharField(max_length=50, verbose_name="Nom")
    unit_price_centimes = models.PositiveIntegerField(
        verbose_name="Prix unitaire (centimes)"
    )
    image_url = models.URLField(
        max_length=500, blank=True, default="", verbose_name="Image"
    )
    quantity = models.PositiveIntegerField(default=1, verbose_name="Quantité")

    class Meta:
        verbose_name = "Ligne de commande"
        verbose_name_plural = "Lignes de commande"

    def __str__(self):
        return f"Order/Item: {self.order}/{self.name}"
