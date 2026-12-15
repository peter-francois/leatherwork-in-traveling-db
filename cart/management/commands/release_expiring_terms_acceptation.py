from django.core.management.base import BaseCommand
from django.utils import timezone

from cart.models import Order


class Command(BaseCommand):
    help = "Libère les acceptations des CGV après 5 ans"

    def handle(self, *args, **kwargs):
        expiration_date = timezone.now()
        expired_cgv_orders = Order.objects.filter(cgv_expires_at__lt=expiration_date)

        if not expired_cgv_orders.exists():
            self.stdout.write("✅ Aucun CGV expiré à libérer.")
            return

        count = expired_cgv_orders.count()
        expired_cgv_orders.update(
            cgv_accepted=None,
            cgv_accepted_at=None,
            cgv_expires_at=None,
        )

        self.stdout.write(
            f"✔️ Preuves d'acceptation des CGV supprimées pour {count} commande(s)."
        )
