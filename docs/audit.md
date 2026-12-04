# Audit du projet : état des lieux

Ticket : PET-14. Date : 15 novembre 2026. Commit audité : `55bab60` (`main`).

Audit en lecture seule : aucun fichier du projet n'a été modifié. Les vérifications ont tourné dans un environnement jetable, avec les variables d'environnement de la CI et une base SQLite en mémoire. Le fichier `.env` n'a pas été lu.

Le détail de chaque problème (preuve, fichiers, lignes, critères de fin) est dans l'issue Linear correspondante. Ce document donne la vue d'ensemble.

## En bref

- **Le socle est sain.** 202 tests passent, le lint est propre, `manage.py check --deploy` ne remonte rien en configuration de production, aucune migration n'est en attente.
- **Le risque principal est dans les dépendances.** Django est resté sur la toute première version 5.2 et Python 3.10 n'est plus maintenu.
- **Le tunnel de paiement a deux défauts sérieux** : il refuse les paniers d'environ 4 articles et plus, et une commande payée peut ne jamais être signalée au propriétaire.
- **Les tests sont concentrés sur le panier.** Les pages que le chantier SEO va modifier (fiche produit, sitemaps, redirections) ne sont presque pas couvertes.
- **Les refontes ont laissé des traces** : code mort, documentation périmée, règles de prix écrites en trois endroits.

## Issues créées

| Priorité | Issue | Sujet | Type |
| --- | --- | --- | --- |
| Urgente | PET-49 | Passer Django 5.2.0 au dernier correctif 5.2.x | chore |
| Haute | PET-50 | Paiement impossible à partir d'environ 4 articles | fix |
| Haute | PET-51 | Commande payée jamais signalée au propriétaire | fix |
| Moyenne | PET-53 | Carrousel de la fiche produit : les flèches sautent une image | fix |
| Moyenne | PET-54 | Installation neuve : fixture de démo illisible, panier en erreur | fix |
| Moyenne | PET-55 | Sortir la production de Python 3.10 | chore |
| Moyenne | PET-56 | Tests de caractérisation des pages publiques | test |
| Moyenne | PET-57 | Fiches anglaises exposées sans contenu anglais | fix, seo |
| Moyenne | PET-59 | Un panier abandonné bloque ses articles deux semaines | feat |
| Moyenne | PET-64 | README et CONTRIBUTING périmés | docs |
| Basse | PET-52 | Trois erreurs 500 dans le tunnel de paiement | fix |
| Basse | PET-58 | Calculer les totaux du panier côté serveur uniquement | refactor |
| Basse | PET-60 | Aperçus de partage, redirections, dates du sitemap | fix, seo |
| Basse | PET-61 | Validation du prix et de la remise dans l'admin | fix |
| Basse | PET-62 | Pages légales rendues côté serveur | refactor |
| Basse | PET-63 | Code et configuration morts | refactor |

Ordre conseillé : PET-49, puis PET-50 et PET-51 (mêmes fichiers, dans cet ordre), puis PET-53. PET-56 passe avant PET-57, PET-60 et PET-62, qu'elle bloque.

## 1. Où en est le refactor commencé

| Chantier | État | Reste à faire |
| --- | --- | --- |
| Renommage des apps (`catalogue` → `catalog`, `panier` → `cart`), suppression de `page_vente` | Terminé dans le code | La documentation cite encore les anciens noms (PET-64). Des exports de `page_vente` traînent dans `backups/` (PET-63). |
| Découpage en services (`services.py`, `cart/services/`) | Terminé | Rien. |
| Fiches produit à la place de la modale | Terminé | L'ancienne API `get_product_images` et des écouteurs JavaScript vides sont restés (PET-63). Le carrousel a un doublon d'écouteurs (PET-53). |
| Migration HTMX du panier | Ajout, retrait, vidage et compteur : faits | Les totaux sont encore calculés en JavaScript, avec les tarifs recopiés (PET-58). `ROADMAP.md` marque pourtant le panier comme terminé. |
| Migration HTMX des filtres du catalogue | Pas commencée | Prévue dans `ROADMAP.md`. Pas d'issue : c'est une évolution, pas un défaut. |
| Langue dans l'URL plutôt qu'en JavaScript | Presque terminé | Les pages légales chargent encore leur texte par JavaScript (PET-62). Le `TODO` de `core/script.js` ligne 7 disparaîtra avec PET-58 et PET-62. |
| Séparation du JavaScript par app, organisation du CSS | Pas commencés | Prévus après la migration HTMX. `script.js` fait 482 lignes, `style.css` 1 839. |

## 2. Tests et couverture

202 tests, tous au vert, en 5 secondes.

| App | Couverture du code applicatif |
| --- | --- |
| `cart` | 96 % |
| `core` | 88 % |
| `catalog` | 82 % |
| `legal` | 76 % |
| `leatherwork` (configuration) | 74 % |
| **Total** | **87 %** |

Le chiffre monte à 94 % si l'on compte les fichiers de test eux-mêmes, ce qui flatte le résultat.

Zones non couvertes :

- `catalog/views.py` : toute la vue `product_detail` (réponse 200, 404, redirections 301).
- `core/views.py` : les vues des sitemaps et la page de création sur mesure.
- `leatherwork/middleware.py` : les deux branches utiles (redirection des anciennes URL, blocage WordPress).
- `legal/views.py` et `legal/api/views.py` : les quatre pages et l'API.
- `catalog/admin.py` : les actions d'administration.
- Tout le JavaScript : aucun test.

Tout cela est repris dans PET-56, sauf l'admin et le JavaScript.

Un point de qualité, plus important que le pourcentage : **plusieurs tests du paiement vérifient le mock et non le code**. Un mock est un faux objet qui remplace un vrai service pendant un test. Ici :

- les tests de la page de succès simulent une `ValueError`, alors que le vrai code lève d'autres exceptions (PET-52) ;
- le faux événement Stripe du helper `make_stripe_checkout_event` utilise des noms de métadonnées qui n'existent plus (PET-50, PET-51) ;
- les objets Stripe sont simulés par des `dict`, ce qui masquerait une rupture du SDK (voir la section dépendances).

## 3. Dette technique

Défauts fonctionnels :

- Carrousel de la fiche produit : deux écouteurs par flèche, donc un clic avance de deux images (PET-53).
- Trois anciennes URL redirigent vers une page 404, huit autres font deux sauts (PET-60).
- Les balises Open Graph sont identiques sur toutes les pages (PET-60).
- Aucune validation sur le prix et la remise (PET-61).
- Modifier un document légal sans changer sa version fait planter l'admin (PET-62).
- La fixture de démo est encodée en UTF-16 et ne se charge pas (PET-54).

Structure :

- Les tarifs (port, assurance) sont écrits en Python, en JavaScript et dans un gabarit (PET-58).
- Le calcul `price - discount` est recopié à trois endroits au lieu d'utiliser `Product.final_price` (noté dans PET-61).
- La réservation d'un article dépend de la durée de session par défaut de Django (PET-59).
- Code et réglages morts : API orpheline, vues sans route, champ `Product.slug` jamais lu, réglages `SITEMAP_*` jamais lus, dépendance `django-cloudinary-storage` devenue inutile (PET-63).

Documentation :

- README, CONTRIBUTING et ROADMAP décrivent un état dépassé. Pas de fichier `LICENSE`. Les commandes à planifier ne sont documentées nulle part (PET-64, PET-59).

## 4. Dépendances

`pip-audit` ne signale des failles connues que sur Django.

| Paquet | Installé | Dernier | Avis |
| --- | --- | --- | --- |
| Django | 5.2.0 | 5.2.19 (LTS), 6.1.3 | **À faire tout de suite** : rester en 5.2 et prendre le dernier correctif (PET-49). Django 6 demande Python 3.12. |
| Python (production) | 3.10 | 3.13 testé en CI | Fin de vie depuis octobre 2026 (PET-55). |
| stripe | 11.6.0 | 17.0.0 | **Ne pas monter sans préparation.** En version 17, les objets Stripe ne sont plus des `dict` et n'ont plus de `.get()` : le webhook et la page de succès casseraient, avec des tests toujours au vert. |
| django-csp | 3.8 | 4.0 | Version majeure : lire les notes de version avant de monter. Pas urgent. |
| django-environ | 0.11.2 | 0.14.0 | Sans urgence. |
| cloudinary | 1.42.2 | 1.47.0 | Sans urgence. |
| django-modeltranslation | 0.20.3 | 0.20.6 | Correctifs mineurs. |
| django-extensions | 3.2.3 | 4.1 | Outil de développement installé en production (PET-63). |
| django-cloudinary-storage | 0.3.0 | 0.3.0 | Plus utilisé (PET-63). |
| ruff, djlint, pre-commit | — | — | Outils de dev, légèrement en retard. Sans urgence. |

Reproductibilité : `requirements/lock.txt` n'est lu ni par la CI ni par le déploiement. Seules les dépendances directes sont figées ; les dépendances indirectes sont résolues à chaque installation, et peuvent donc différer entre la CI et la production. `pytest-django` et `pytest-sugar` ne sont pas figés du tout.

## 5. Sécurité et `check --deploy`

`manage.py check --deploy`, lancé en configuration de production avec des valeurs factices : aucun avertissement, hormis celui provoqué par la clé secrète factice de l'audit.

Ce qui est bien fait :

- HTTPS forcé, HSTS, cookies sécurisés, politique de sécurité du contenu (CSP) stricte en production.
- Signature du webhook Stripe vérifiée. Montant recalculé côté serveur avant paiement.
- Jeton CSRF sur toutes les requêtes HTMX qui modifient le panier.
- Aucun secret dans le dépôt : `.env` est ignoré, `.env.example` ne contient que des noms de variables.
- Aucun `|safe` dans les gabarits. La branche `main` est protégée.

Ce qui est à corriger :

- Django et Python en retard de correctifs de sécurité (PET-49, PET-55).
- Une route réservée au mode `DEBUG` sert plus de fichiers que prévu (PET-63, à traiter en premier dans cette issue).
- La réservation des articles n'a ni limite de durée raisonnable ni limite de quantité (PET-59).
- Des exports de production sont versionnés dans un dépôt public (`backups/`, PET-63). Vérifié : ni mot de passe ni adresse mail dedans.

## 6. Constats laissés sans issue

Écartés volontairement, parce que le gain ne justifie pas une issue aujourd'hui :

- **Prix en `FloatField`.** La bonne pratique est `DecimalField`, mais les conversions en centimes passent déjà par `round()`. Risque faible, migration coûteuse.
- **Filtres du catalogue appliqués en Python** plutôt qu'en SQL. Sans effet mesurable avec une centaine de produits.
- **Le déploiement n'attend pas la CI.** `cd.yml` part sur tout push vers `main`. La protection de branche suffit tant que personne ne pousse directement sur `main`.
- **Action GitHub de déploiement référencée par étiquette** (`appleboy/ssh-action@v1.0.3`) plutôt que par empreinte de commit. Durcissement possible, pas urgent.
- **Mail de commande construit par concaténation de HTML**, sans échappement du nom du client. Il faudrait payer une commande pour en profiter, et le seul destinataire est le propriétaire.
- **L'API légale renvoie le texte de l'exception** en cas d'erreur 500. Elle disparaît avec PET-62.
- **`settings.py` crée un dossier `../logs`** à l'import, hors du dépôt. Surprenant dans un worktree, sans conséquence.
- ~~**`develop` a 48 commits de retard sur `main`.** Ce sont uniquement les commits de fusion des pull requests.~~ Résolu le 2026-12-04 : passage à GitHub flow, `develop` supprimée.
- **Règles Ruff supplémentaires** (`B`, `UP`, `SIM`) : 23 remarques mineures. Le `pyproject.toml` prévoit déjà de les activer plus tard.
- **Deux ajouts simultanés du même article** peuvent réussir tous les deux. Très rare ; noté dans PET-59 pour être traité dans la même passe.

## 7. Règle pour la suite

Avant de modifier une zone, vérifier qu'elle est couverte par des tests. Sinon, écrire d'abord des tests de caractérisation : des tests qui décrivent le comportement actuel, pour qu'un changement involontaire se voie tout de suite.

Application directe :

- `cart` est couvert à 96 % : PET-50, PET-51, PET-52 et PET-58 peuvent démarrer, à condition de réaligner les mocks sur le vrai code.
- `catalog`, `core`, `legal` et le middleware ne le sont pas assez : PET-56 passe avant PET-57, PET-60 et PET-62.
- Le JavaScript n'a aucun test : toute modification de `script.js` se vérifie à la main dans le navigateur.

## Annexe : rejouer l'audit

Variables d'environnement de la CI : `SECRET_KEY`, `DJANGO_ENV=test`, `DATABASE_URL=sqlite:///:memory:`, `ALLOWED_HOSTS=localhost`.

```bash
# Tests et couverture du code applicatif (environnement jetable, rien n'est installé dans le projet)
uv run --no-project --with-requirements requirements/dev.txt --with pytest-cov \
  pytest --cov=. --cov-report=
uv run --no-project --with-requirements requirements/dev.txt --with pytest-cov \
  coverage report --omit="*/tests/*,*/tests.py,*/migrations/*,manage.py"

# Failles connues et versions en retard
uvx pip-audit -r requirements/base.txt
uv pip list --outdated

# Lint, comme la CI
ruff check . && ruff format --check . && djlint . --check && djlint . --lint

# Contrôles Django (avec DJANGO_ENV=production et les variables Cloudinary, Stripe et mail renseignées)
python manage.py check --deploy
python manage.py makemigrations --check --dry-run
```
