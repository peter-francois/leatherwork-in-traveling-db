# Dependabot pour les mises à jour de sécurité — design

Ticket : PET-81.

## Intention
Ne plus rater un correctif de sécurité sur une dépendance. Aujourd'hui, rien ne prévient quand une faille est publiée sur un paquet de `requirements/` : la mise à jour dépend d'un audit manuel.

## Objectifs
- Dependabot ouvre automatiquement une PR quand un avis de sécurité touche une dépendance de `requirements/` (`base.txt`, `dev.txt`, `lock.txt`) ou une action GitHub de `.github/workflows/`.
- La PR passe par la CI habituelle, puis par une relecture humaine.

## Non-objectifs
- Les mises à jour ordinaires (montées de version sans faille : stripe, django-csp…).
- Les hooks de `.pre-commit-config.yaml`.

## Anti-objectifs
- Un auto-merge : chaque merge sur `main` déploie en prod (`cd.yml`), donc chaque PR du bot doit être relue.
- Un document du dépôt (public) qui décrive une faille non corrigée.

## Contraintes
- Dépôt public : les PR du bot sont publiques (elles citent des avis déjà publiés), les alertes restent privées.
- Merge sur `main` = déploiement en prod.
- Django doit rester en 5.2.x (LTS).
- La prod n'installe que `requirements/base.txt` : une dépendance indirecte figée seulement dans `lock.txt` n'y est pas mise à jour.

## Approches considérées
1. **Dependabot natif, sécurité seulement** (retenue) : rien à installer, configuration d'une dizaine de lignes, PR seulement quand un avis existe.
2. Renovate, sécurité seulement : même résultat, mais une app GitHub à installer et une configuration pour qu'il lise `base.txt` et `lock.txt`. Plus de travail sans gain.
3. `pip-audit` planifié dans GitHub Actions : prévient par mail mais ne propose pas de correctif. Écartée.

## Design
1. **Réglages du dépôt** (*Settings → Code security*) : activer le graphe des dépendances, les alertes Dependabot et les correctifs de sécurité Dependabot.
2. **`.github/dependabot.yml`** :
   - `pip`, `directory: /requirements`, `open-pull-requests-limit: 0`.
   - `github-actions`, `directory: /`, `open-pull-requests-limit: 0`.
   - `commit-message.prefix: chore(deps)` sur les deux.

   D'après la doc GitHub, `open-pull-requests-limit: 0` coupe les mises à jour ordinaires et garde les correctifs de sécurité. Le reste de la configuration s'applique alors aux PR de sécurité.
3. **`CONTRIBUTING.md`** : un court paragraphe (en anglais, comme le reste du fichier) qui explique que Dependabot ouvre des PR de sécurité et qu'on les relit avant de merger.

## Vérification
- Pas de test automatisé : c'est de la configuration. La CI de lint doit passer.
- Après le merge : l'onglet *Insights → Dependency graph → Dependabot* liste `base.txt`, `dev.txt`, `lock.txt` et les workflows, sans erreur.
- Aucune PR de mise à jour ordinaire n'est ouverte par le bot.
- À la première vraie PR de sécurité : vérifier que `lock.txt` est mis à jour en même temps que `base.txt`.
- Si une PR de sécurité ne touche que `lock.txt` (dépendance indirecte), ajouter aussi la version corrigée dans `base.txt` avant de merger, sinon la prod garde l'ancienne version. Règle écrite dans `CONTRIBUTING.md`.

## Ordre
Après PET-49 (montée de Django en 5.2.x), qui est urgent et se fait à la main.

## Choix à vérifier
- Inclure `github-actions` : `appleboy/ssh-action` manipule la clé SSH de la prod, une faille dessus concerne directement le déploiement.
- Préfixe `chore(deps)` : le commit squash reprend le titre de la PR, ce qui garde un message Conventional Commits avec scope.
- Pas de règle `ignore` pour Django 6 : un correctif de sécurité prend la plus petite version qui corrige la faille, donc reste en 5.2.x.
- Paragraphe dans `CONTRIBUTING.md` pour que le fonctionnement du bot soit documenté.
