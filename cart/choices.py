from django.db import models
from django.utils.translation import gettext_lazy as _


class OrderStatus(models.TextChoices):
    PENDING = "pending", _("En attente")
    PAID = "paid", _("Payée")
    EXPIRED = "expired", _("Expirée")
