# Migration vers GitHub flow — design

## Intention
Le dépôt suit git-flow (`develop` + `main`) alors qu'il n'y a qu'un seul environnement (la prod sur PythonAnywhere) et que presque chaque PR vers `develop` est aussitôt releasée dans `main`. `develop` n'apporte que de la synchro (commits de merge, compteur « behind »). On passe à GitHub flow : `main` seule branche longue, toujours déployable.

## Objectifs
- `main` est la seule branche longue ; les branches de feature partent de `main` et y reviennent en **squash merge**.
- Déploiement inchangé : chaque push sur `main` déploie (`cd.yml` intact).
- La CI (`test-success`) reste obligatoire sur les PR vers `main`.
- Doc à jour : `CLAUDE.md`, `CONTRIBUTING.md`.

## Non-objectifs
- Pas de staging, pas de déploiement par tag (option B écartée).
- Pas de changement du contenu de la CI ni du script de déploiement.
- Pas de réécriture de l'historique existant.

## Anti-objectifs
- Une période où `main` peut recevoir du code sans que la CI tourne.
- Perdre un commit présent seulement sur `develop` (aujourd'hui : CLAUDE.md, PR #128).

## Approches considérées
1. **Deux PR successives** (retenue) : dernière release `develop` → `main` (merge commit), puis branche `chore/github-flow` depuis `main`, squash-mergée ; réglages GitHub ensuite. Chaque étape est vérifiable, la CI protège `main` tout du long, et la 2ᵉ PR teste le nouveau workflow.
2. Une seule PR depuis `develop` : une PR de moins, mais les changements arrivent par l'ancien workflow.
3. Réglages GitHub d'abord : la CI ne tournerait plus sur la PR de migration. Écartée.

## Design
1. **Release finale** : PR `develop` → `main` (merge commit). Amène CLAUDE.md.
2. **PR `chore/github-flow`** (depuis `main`, squash merge) :
   - `.github/workflows/ci.yml` : `push` et `pull_request` sur `["main"]` (au lieu de `develop` / `develop,main`). `paths-ignore` conservé.
   - `CLAUDE.md` : la règle de branche devient « partir de `main`, PR vers `main`, squash merge ; chaque merge déploie en prod ».
   - `CONTRIBUTING.md` : section *Branching strategy* (une seule branche longue `main`) et *Submitting a pull request* (`dev` → `main`, squash merge par le mainteneur).
3. **Réglages GitHub** (après le merge de la PR 2) :
   - Ruleset `main` : `allowed_merge_methods` = `["squash"]`.
   - Repo : désactiver merge commit et rebase merge, activer `delete_branch_on_merge`, titre du squash = titre de la PR.
   - Supprimer le ruleset `develop`, puis la branche `develop`.
   - Supprimer les 13 branches distantes déjà mergées.

## Choix faits par Claude (à vérifier)
- Titre du commit squash = titre de la PR : garantit un message Conventional Commits si le titre de PR l'est.
- La CI tourne aussi sur push vers `main`, pour confirmer que `main` reste verte après chaque squash.
- Dans CONTRIBUTING, on garde « merge `main` dans ta branche » pour se mettre à jour (pas de passage au rebase : hors périmètre).

## Laissé au plan
L'ordre exact des commandes `gh api`, et les vérifications après chaque étape.
