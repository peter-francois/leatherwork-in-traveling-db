from django.core.management.base import BaseCommand
from django.utils import timezone

from cart.models import Order


class Command(BaseCommand):
    help = "Supprime les commandes dont la durée de conservation (10 ans) est passée"

    def handle(self, *args, **kwargs):
        expiration_date = timezone.now()
        expired_orders = Order.objects.filter(retention_expires_at__lt=expiration_date)

        if not expired_orders.exists():
            self.stdout.write("✅ Aucune commande expirée à supprimer.")
            return

        count = expired_orders.count()
        expired_orders.delete()

        self.stdout.write(f"✔️ {count} commande(s) supprimée(s).")
