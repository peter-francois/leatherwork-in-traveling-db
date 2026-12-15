import logging

from django.conf import settings
from django.core.mail import send_mail

from cart.services.pricing_services import convert_centimes_to_euros

logger = logging.getLogger(__name__)


def send_email_to_owner(order, customer: dict) -> bool:
    message = _build_email_message(order, customer)

    try:
        send_mail(
            "Nouvelle commande reçue depuis leatherworkintravelingdb.com",
            message,
            settings.EMAIL_HOST_USER,
            [settings.CLIENT_EMAIL],
            html_message=message,
        )
    except Exception as e:
        logger.error(f"Error sending email: {e} for order: {order.uuid}")
        return False
    return True


def _build_email_message(order, customer: dict) -> str:
    """Build HTML email message"""
    shipping_address = customer["shipping_address"]
    cgv_version = order.cgv_accepted.version if order.cgv_accepted else "Inconnue"
    insurance = "Oui" if order.insurance_centimes else "Non"
    home_delivery = "Oui" if order.is_home_delivery else "Non"

    message = f"""
    <html><body>
    <p>Une nouvelle commande a été passée par {customer["customer_name"]}.</p>
    <p>Numéro de commande : {order.id}</p>
    <h5>Condition générale de vente et UUID:</h5>
    <ul>
        <li>UUID: {order.uuid}</li>
        <li>Version des Conditions Générales de vente acceptée : {cgv_version}</li>
    </ul>
    <h5>Détails du client :</h5>
    <ul>
        <li>Nom: {customer["customer_name"]}</li>
        <li>Email: {customer["customer_email"]}</li>
        <li>Pays: {shipping_address.get("country", "Unknown")}</li>
        <li>Addresse : {shipping_address.get("formatted_shipping_address", "Unknown")}</li>
        <li>Code postal : {shipping_address.get("postal_code", "Unknown")}</li>
        <li>Ville: {shipping_address.get("city", "Unknown")}</li>
    </ul>
    <h5>Détails de la commande:</h5>
    <ul>
        <li>Assurance: {insurance}</li>
        <li>Livraison à domicile: {home_delivery}</li>
        <li>Frais de port : {convert_centimes_to_euros(order.shipping_centimes)}€</li>
        <li>Total des articles : {convert_centimes_to_euros(order.total_articles_centimes)}€</li>
        <li>Coût de l'assurance: {convert_centimes_to_euros(order.insurance_centimes)}€</li>
        <li><strong>Total de la commande frais de port et assurance inclus : {convert_centimes_to_euros(order.total_centimes)}€</strong></li>
        <li><h5>Produits commandés :</h5><ul>
    """

    for item in order.items.all():
        image = (
            f'<img src="{item.image_url}" alt="{item.name}" style="width:200px;" /> '
            if item.image_url
            else ""
        )
        message += f"<li>{image}{item.name}</li>"

    message += """
        </ul></li>
    </ul>
    <p>Merci de traiter la commande.</p>
    </body></html>
    """
    return message
