# Table de commande distincte du panier — design

Ticket : PET-85 (règle PET-50, en partie PET-83 et PET-51).

## Intention
`Cart` joue aujourd'hui deux rôles : le **panier** (temporaire, modifiable, supprimé à l'expiration de la session) et la **commande** (après paiement, il garde `paid`, `paid_at` et l'acceptation des CGV). Un panier doit pouvoir changer et disparaître ; une commande doit rester figée et durer. On introduit une commande (`Order`) avec ses lignes (`OrderItem`), créée au checkout à partir du panier, et c'est elle que le paiement, le mail au propriétaire, la page de succès et l'admin utilisent.

## Objectifs
- Au checkout, une commande « en attente » est créée avec ses lignes figées (produit, nom, prix, image).
- Les métadonnées Stripe ne portent plus que l'identifiant de la commande.
- Le webhook passe la commande à « payée », marque les produits vendus et envoie le mail à partir des lignes figées.
- Une commande par session Stripe : deux sessions payées pour un même panier donnent deux commandes.
- Les commandes sont visibles dans l'admin, avec la date de notification du propriétaire.
- `Cart` redevient un simple panier : ses champs de paiement et d'acceptation des CGV passent sur la commande.

## Non-objectifs
- Stocker les coordonnées du client (nom, e-mail, adresse) : elles restent dans Stripe. Le webhook les lit dans la session pour le mail, comme aujourd'hui ; la commande garde l'identifiant de session Stripe pour les retrouver dans le tableau de bord.
- Statuts de suivi après paiement (expédiée, remboursée) : l'expédition se gère à la main.
- Renvoi du mail au propriétaire (action admin ou commande) : reste dans PET-51.
- Réservation des produits par la commande en attente : la réservation (`pending_in_cart`) reste portée par le panier. Le point restant est suivi dans PET-83.
- Purge des commandes expirées : volume négligeable.
- Créer une app `orders` séparée : c'est la bonne cible à terme, mais elle alourdirait une PR déjà sensible. Ce sera un ticket à part, une fois celui-ci livré.

## Anti-objectifs
- Une commande payée qui dépend encore du panier (lignes relues depuis `CartItem` au webhook) : c'est ce que la PR #136, fermée, faisait et ce que la commande figée évite.
- Une commande qui disparaît parce qu'un produit est supprimé du catalogue.
- Des montants en `float` sur la commande.

## Contraintes
- Merge = déploiement en production. Une seule PR (choix de Peter).
- Les sessions Stripe ouvertes au moment du déploiement portent l'ancien format (`cart_uuid`), et la migration supprime des données à conserver (paniers payés, champs de paiement et de CGV de `Cart`). **Conditions de déploiement**, à vérifier par Peter juste avant le merge :
  1. aucune session Checkout ouverte dans le tableau de bord Stripe ;
  2. une sauvegarde du fichier SQLite de production téléchargée depuis PythonAnywhere.
  La migration de données n'a donc pas de fonction inverse : le retour en arrière passe par la sauvegarde.
- Le endpoint webhook Stripe doit être abonné à `checkout.session.expired` en plus de `checkout.session.completed` (réglage manuel dans le tableau de bord, fait par Peter).
- Conventions du projet : modèle dans `cart/models.py`, `TextChoices` dans un nouveau `cart/choices.py`, logique dans `cart/services/`, `verbose_name` en français, migrations de données en `RunPython` dans leur propre fichier, données de test via des helpers dans `cart/tests/helpers.py`.
- Le dépôt est public : la PR décrit le modèle, pas les failles qu'il corrige.

## Approches considérées
**Que devient le panier après le clic sur « payer » ?**
1. **Conservé et modifiable** (retenue) : la commande en attente est une photo du panier ; modifier le panier puis repayer crée une autre commande. Le plus simple, et ce qui est payé correspond toujours à la commande.
2. Verrouillé tant qu'une commande est en attente : demande de gérer un verrou, son expiration et le client bloqué.
3. Vidé au checkout : un client qui annule chez Stripe retrouve un panier vide.

**Les paniers déjà payés en production**
1. **Migration de données** vers des commandes payées (retenue, il y en a peu) : un seul endroit pour les commandes, `Cart` perd ses champs de paiement tout de suite. Les montants d'époque ne sont pas connus (restent vides) et le prix des lignes est le prix actuel du produit.
2. Pas de migration : `Cart` aurait gardé ses champs de paiement pendant des années.

**Livraison**
1. **Une seule PR** (retenue) : simple, avec la condition de déploiement ci-dessus.
2. Deux PR « étendre puis contracter » (ancien chemin du webhook gardé pendant 24 h) : écartée par Peter, une PR de plus.

## Design

### Modèle

**`OrderStatus`** (`cart/choices.py`) : `PENDING` (« En attente »), `PAID` (« Payée »), `EXPIRED` (« Expirée »).

Transitions : `PENDING → PAID` (webhook `checkout.session.completed`), `PENDING → EXPIRED` (webhook `checkout.session.expired`). Aucune autre.

**`Order`**
| Champ | Rôle |
|---|---|
| `uuid` | identifiant envoyé à Stripe (seule métadonnée) |
| `status` | `OrderStatus`, défaut `PENDING` |
| `stripe_session_id` | identifiant de session Checkout, nullable (vide pour les commandes migrées et tant que la session n'est pas créée) |
| `is_optional_insurance`, `is_home_delivery` | options choisies |
| `total_articles_centimes`, `insurance_centimes`, `shipping_centimes`, `total_centimes` | montants calculés au checkout, entiers, nullables (vides pour les commandes migrées) |
| `cgv_accepted`, `cgv_accepted_at`, `cgv_expires_at` | repris de `Cart`, même sens et même durée (5 ans) |
| `created_at`, `paid_at` | dates |
| `retention_expires_at` | remplace `Cart.cart_expires_at` : `paid_at` + 10 ans |
| `owner_notified_at` | rempli seulement quand le mail au propriétaire est parti |

**`OrderItem`**
| Champ | Rôle |
|---|---|
| `order` | FK `CASCADE` |
| `product` | FK nullable, `SET_NULL` : la ligne survit à la suppression du produit |
| `name` | nom du produit au moment du checkout |
| `unit_price_centimes` | `price - discount` du produit, en centimes |
| `image_url` | première image du produit (même règle qu'aujourd'hui dans `_build_product_list`) |
| `quantity` | toujours 1 aujourd'hui, gardé pour suivre `CartItem` |

**`Cart`** perd `paid`, `paid_at`, `cart_expires_at`, `cgv_accepted`, `cgv_accepted_at`, `cgv_expires_at`.

### Checkout (`cart/api/views.py`, `checkout`)
1. Validations actuelles inchangées (session, panier, CGV acceptées, calcul et `verify_total`).
2. Création de la commande `PENDING` et de ses lignes depuis le panier, dans une transaction, avec les montants calculés et l'acceptation des CGV.
3. Création de la session Stripe avec `metadata = {"order_uuid": ...}`, puis enregistrement de `stripe_session_id`.
4. Si la création de la session Stripe échoue, la commande en attente est supprimée.

`register_cgv_acceptance` écrit sur la commande et non plus sur le panier.

### Webhook (`stripe_webhook`)
- `checkout.session.completed` :
  - Pas de `order_uuid` dans les métadonnées : erreur explicite dans les logs, réponse 400 (couvre une session à l'ancien format).
  - Commande introuvable : 404. Commande déjà `PAID` : « already processed », 200.
  - Sinon, dans une transaction (`select_for_update` sur la commande) : statut `PAID`, `paid_at`, `retention_expires_at` ; produits des lignes marqués vendus (`available=False`, `pending_in_cart=False`, `on_demand=True`, comme aujourd'hui) ; retrait des articles dont le produit est dans la commande, **dans tous les paniers** qui les contiennent (chaque produit est une pièce unique), et suppression des paniers devenus vides.
  - Après la transaction : mail au propriétaire construit à partir de la commande (lignes, options, montants, CGV) et des coordonnées lues dans la session Stripe. Si l'envoi réussit, `owner_notified_at` est rempli.
  - Commande `EXPIRED` : journalisé, rien d'autre (Stripe ne termine pas une session expirée).
- `checkout.session.expired` : commande `PENDING` → `EXPIRED`. Rien d'autre (le panier et ses réservations suivent leur propre expiration). Sans `order_uuid` (lien de paiement, ancienne session) : ignoré, réponse 200, pour que Stripe ne renvoie pas l'événement.
- Autres événements : ignorés, comme aujourd'hui.

### Mail (`cart/services/email_services.py`)
`send_email_to_owner` prend la commande et les données client de la session, et renvoie si l'envoi a réussi. Le numéro de commande affiché devient `order.id`, l'UUID affiché devient celui de la commande. Contenu du mail inchangé par ailleurs. `list_products`, `_build_product_list` et `_parse_list_products` disparaissent.

### Page de succès (`cart/views.py`, `success_view`)
`get_stripe_session` lit `order_uuid` ; la page affiche `order.id` et `order.paid_at` (« Non disponible » si le webhook n'est pas encore passé, comme aujourd'hui).

### Panier
- Les filtres `paid=False` disparaissent (`cart`, `cart_count`, `empty_cart`, `remove_from_cart`, `checkout`, `release_expiring_carts`).
- `get_or_create_active_cart` perd la branche « panier payé → nouvelle session ».

### Commandes de nettoyage
- `release_expiring_carts` : inchangée hors filtre `paid`.
- `release_expiring_carts_10_years` : supprime les **commandes** dont `retention_expires_at` est passée.
- `release_expiring_terms_acceptation` : vide l'acceptation des CGV sur les **commandes**.

Les noms des commandes ne changent pas (crons existants).

### Admin
`Order` en lecture seule : liste avec numéro, statut, date de création, date de paiement, total, `owner_notified_at` ; filtres par statut et par « propriétaire notifié » (oui/non) ; lignes en inline lecture seule.

### Migrations
1. Schéma : création de `Order` et `OrderItem`.
2. Données (`RunPython`, fichier à part) : pour chaque `Cart` payé, une commande `PAID` qui **reprend l'`id` et l'`uuid` du panier** (le numéro donné au client et l'UUID présent dans les anciennes sessions Stripe et les anciens mails restent valables ; les nouvelles commandes sont numérotées au-dessus), avec `paid_at`, `retention_expires_at = cart_expires_at`, l'acceptation des CGV recopiée, montants et `stripe_session_id` vides ; une ligne par `CartItem` (nom en français, prix actuel en centimes, première image si disponible). Puis suppression des paniers payés.
3. Schéma : suppression des champs de paiement et de CGV de `Cart`.

### Tests (en plus de l'adaptation des tests existants)
- Une commande payée garde ses lignes si le panier est modifié ou supprimé ensuite.
- Deux sessions Stripe payées pour un même panier donnent deux commandes `PAID`, deux mails.
- Un panier de 10 articles passe le checkout ; les métadonnées ne contiennent que `order_uuid`.
- `checkout.session.expired` passe la commande en `EXPIRED`.
- `owner_notified_at` reste vide quand l'envoi du mail échoue.
- Une session sans `order_uuid` est rejetée et journalisée.
- La migration de données transforme un panier payé en commande payée avec ses lignes.

Réutilisable depuis la branche `contact/pet-50-le-paiement-echoue-des-que-le-panier-contient` : le test du checkout de 10 articles, `make_stripe_checkout_event` aligné sur les vraies clés Stripe, `make_cart_item`, `with_cloudinary_cloud_name`.

## Choix faits par Claude (à vérifier)
- Montants de la commande en centimes entiers, nullables pour les commandes migrées.
- `owner_notified_at` (date) plutôt qu'un booléen : dit aussi *quand*.
- `retention_expires_at` sur la commande remplace `cart_expires_at`.
- Au paiement, on retire les articles vendus de tous les paniers qui les contiennent (le client a pu ajouter autre chose entre-temps, et un produit libéré pendant le paiement a pu entrer dans un autre panier), et on supprime les paniers devenus vides.
- Commande en attente supprimée si Stripe refuse de créer la session.
- Session à l'ancien format : 400 et erreur journalisée.
- Commandes migrées : même `id` et même `uuid` que leur panier ; options (`is_optional_insurance`, `is_home_delivery`) nullables comme les montants ; une commande migrée peut n'avoir aucune ligne si ses produits ont été supprimés.
- `cgv_accepted` en `PROTECT`, comme sur `Cart`.

## Laissé au développeur
- Noms exacts des services et découpage dans `cart/services/` (par exemple un `order_services.py`).
- Forme exacte de l'admin.
- Comportement de la migration de données quand une image Cloudinary n'est pas lisible (ligne gardée sans image).
