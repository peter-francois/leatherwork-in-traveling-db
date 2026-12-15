import logging
import uuid

import stripe
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, HttpResponseNotAllowed, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt

from cart.services import (
    create_stripe_session,
    extract_customer_data,
    verify_total,
)
from cart.services.cart_services import (
    add_product_to_cart,
    empty_cart_and_release_products,
    get_or_create_active_cart,
    remove_product_from_cart,
)
from cart.services.order_services import (
    create_pending_order,
    mark_order_expired,
    mark_order_paid,
    notify_owner,
)
from cart.services.pricing_services import (
    AmountMismatchError,
    AmountNegatifError,
    calculate_total_centimes,
    convert_euros_to_centimes,
)
from cart.services.stripe_services import StripeSessionError
from catalog.models import Product
from core.services import get_session_expiration
from legal.choices import DocumentType
from legal.models import LegalDocument

from ..choices import OrderStatus
from ..models import Cart, CartItem, Order

logger = logging.getLogger(__name__)
endpoint_secret = settings.STRIPE_WEBHOOK_SECRET


def add_to_cart(request, product_id):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    cart = get_or_create_active_cart(request)

    product = Product.objects.filter(id=product_id).first()
    if not product:
        return render(
            request,
            "core/components/_error.html",
            {
                "debug": settings.DEBUG,
                "error": "Product not found",
                "status_code": 404,
            },
        )

    result = add_product_to_cart(cart, product)
    if not result:
        return render(
            request,
            "core/components/_error.html",
            {
                "debug": settings.DEBUG,
                "error": "Product not available or already pending in cart",
                "status_code": 400,
            },
        )

    product.refresh_from_db()  # reload pending_in_cart updated by add_product_to_cart()

    source = request.headers.get("X-Source", "catalog")
    if source == "product_detail":
        response = HttpResponse()
        response["HX-Redirect"] = reverse("catalog:product_list")
        response["HX-Trigger"] = "cartUpdated"
        return response

    response = render(
        request,
        "catalog/components/_product_card.html",
        {"product": product, "page": "catalog"},
    )
    response["HX-Trigger"] = "cartUpdated"
    return response


def empty_cart(request):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    session_id = request.session.session_key
    if not session_id:
        return render(
            request,
            "core/components/_error.html",
            {
                "debug": settings.DEBUG,
                "error": "Session ID not found",
                "status_code": 404,
            },
        )

    cart = Cart.objects.filter(session_id=session_id, paid=False).first()
    if not cart:
        return render(
            request,
            "core/components/_error.html",
            {
                "debug": settings.DEBUG,
                "error": "Cart not found",
                "status_code": 404,
            },
        )

    result = empty_cart_and_release_products(cart)
    if not result:
        return render(
            request,
            "core/components/_error.html",
            {
                "debug": settings.DEBUG,
                "error": "No item found in cart",
                "status_code": 404,
            },
        )

    context = {
        "items": [],
        "total": 0,
        "expiration_date": None,
        "latest_cgv": LegalDocument.objects.filter(
            document_type=DocumentType.TERMS
        ).latest("created_at"),
    }
    response = render(request, "cart/components/_cart_content.html", context)
    response["HX-Trigger"] = "cartUpdated"
    return response


def remove_from_cart(request, product_id):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    session_id = request.session.session_key

    if not session_id:
        return render(
            request,
            "core/components/_error.html",
            {
                "debug": settings.DEBUG,
                "error": "Session ID not found",
                "status_code": 404,
            },
        )

    cart = Cart.objects.filter(session_id=session_id, paid=False).first()
    if not cart:
        return render(
            request,
            "core/components/_error.html",
            {
                "debug": settings.DEBUG,
                "error": "Cart not found",
                "status_code": 404,
            },
        )

    result = remove_product_from_cart(cart, product_id)
    if not result:
        return render(
            request,
            "core/components/_error.html",
            {
                "debug": settings.DEBUG,
                "error": "Item not found in cart",
                "status_code": 404,
            },
        )

    items = CartItem.objects.filter(cart=cart).select_related("product")
    latest_cgv = LegalDocument.objects.filter(document_type=DocumentType.TERMS).latest(
        "created_at"
    )
    total = sum(
        (item.product.price - item.product.discount) * item.quantity for item in items
    )
    expiration_date = get_session_expiration(request)
    context = {
        "expiration_date": expiration_date,
        "items": items,
        "total": total,
        "latest_cgv": latest_cgv,
    }
    response = render(request, "cart/components/_cart_content.html", context)
    response["HX-Trigger"] = "cartUpdated"
    return response


def checkout(request):
    session_id = request.session.session_key
    if not session_id:
        return JsonResponse({"error": "Session ID manquant"}, status=400)

    front_total_euros = float(request.GET.get("front_total"))
    is_optional_insurance = request.GET.get("insurance") == "1"
    is_home_delivery = request.GET.get("shipping") == "1"
    accept_cgv = request.GET.get("acceptCGV") == "1"
    success_url = request.build_absolute_uri(reverse("cart:success"))
    cancel_url = request.build_absolute_uri(reverse("cart:cancel"))

    cart = Cart.objects.filter(session_id=session_id, paid=False).first()
    if not cart:
        return JsonResponse({"error": "Panier invalide ou expiré."}, status=400)

    if not accept_cgv:
        logger.error("L'utilisateur n'a pas accepté les conditions générales de vente.")
        return JsonResponse(
            {"error": "Vous devez accepter les conditions générales de vente"},
            status=400,
        )
    accepted_terms = LegalDocument.objects.filter(
        document_type=DocumentType.TERMS
    ).latest("created_at")

    total_articles_euros = float(Cart.get_total(cart))
    total_articles_centimes = convert_euros_to_centimes(total_articles_euros)

    try:
        total_centimes = calculate_total_centimes(
            total_articles_centimes, is_optional_insurance, is_home_delivery
        )
        verify_total(total_centimes, convert_euros_to_centimes(front_total_euros))
    except AmountNegatifError:
        return JsonResponse({"error": "Montant total négatif"}, status=400)
    except AmountMismatchError:
        return JsonResponse({"error": "Montant incohérent"}, status=400)

    order = create_pending_order(
        cart, accepted_terms, is_optional_insurance, is_home_delivery
    )
    try:
        url, stripe_session_id = create_stripe_session(order, success_url, cancel_url)
    except StripeSessionError:
        order.delete()
        return JsonResponse({"error": "Erreur de paiement"}, status=500)

    order.stripe_session_id = stripe_session_id
    order.save(update_fields=["stripe_session_id"])
    return redirect(url)


@csrf_exempt  # Désactive la protection CSRF pour recevoir les requêtes Stripe
def stripe_webhook(request):
    payload = request.body
    sig_header = request.headers.get("Stripe-Signature", "")
    try:
        event = stripe.Webhook.construct_event(payload, sig_header, endpoint_secret)
    except ValueError:
        return HttpResponse("Invalid payload", status=400)
    except stripe.SignatureVerificationError:
        return HttpResponse("Invalid signature", status=400)

    session = event["data"]["object"]
    if event["type"] == "checkout.session.completed":
        return _handle_completed_session(session)
    if event["type"] == "checkout.session.expired":
        return _handle_expired_session(session)
    return JsonResponse({"status": "ignored"})


def _parse_order_uuid(session) -> uuid.UUID | None:
    try:
        return uuid.UUID(session.get("metadata", {}).get("order_uuid", ""))
    except ValueError:
        return None


def _handle_completed_session(session):
    if session.get("payment_link"):
        logger.warning("Payment via Payment Link ignored")
        return JsonResponse({"status": "ignored - payment link"}, status=200)

    order_uuid = _parse_order_uuid(session)
    if order_uuid is None:
        logger.error(
            f"Missing or invalid order UUID in Stripe session {session.get('id')}"
        )
        return JsonResponse({"status": "error - missing order UUID"}, status=400)

    try:
        with transaction.atomic():
            order = Order.objects.select_for_update().get(uuid=order_uuid)
            if order.status == OrderStatus.PAID:
                logger.info(f"Already processed {order_uuid}")
                return JsonResponse({"status": "already processed"}, status=200)
            if order.status == OrderStatus.EXPIRED:
                logger.warning(f"Completed session for expired order {order_uuid}")
                return JsonResponse({"status": "ignored - order expired"}, status=200)
            mark_order_paid(order)

        notify_owner(order, extract_customer_data(session))
        logger.info(f"Payment processed {order_uuid}")
        return JsonResponse({"status": "success"}, status=200)

    except Order.DoesNotExist:
        return JsonResponse({"status": "order not found"}, status=404)

    except Exception:
        logger.exception("Stripe webhook failed")
        return JsonResponse({"status": "error"}, status=500)


def _handle_expired_session(session):
    order_uuid = _parse_order_uuid(session)
    order = Order.objects.filter(uuid=order_uuid).first() if order_uuid else None
    if order is None:
        return JsonResponse({"status": "ignored"})

    mark_order_expired(order)
    return JsonResponse({"status": "expired"})
