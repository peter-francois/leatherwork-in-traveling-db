# Dependabot pour les mises à jour de sécurité — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** Dependabot ouvre une PR seulement quand un avis de sécurité touche une dépendance de `requirements/` ou une action GitHub.

**Architecture :** un fichier `.github/dependabot.yml` qui coupe les mises à jour ordinaires (`open-pull-requests-limit: 0`) et règle les PR de sécurité. Trois réglages GitHub activés après le merge. Un paragraphe dans `CONTRIBUTING.md`.

**Tech Stack :** Dependabot (GitHub), YAML, `check-jsonschema` lancé via `uvx` (outil temporaire, pas une dépendance du projet).

**Spec :** `docs/superpowers/specs/2026-12-04-dependabot-security-updates-design.md`

## Global Constraints

- Aucun auto-merge : chaque merge sur `main` déploie en prod.
- Aucun texte du dépôt (public) ne décrit une faille non corrigée.
- Pas de mises à jour ordinaires : `open-pull-requests-limit: 0` sur chaque entrée.
- Préfixe de commit des PR du bot : `chore(deps)`.
- Ne jamais toucher `scripts/deploy.sh`.
- Commit, push, PR et réglages GitHub : seulement avec l'accord explicite de Peter, un accord par action.
- À faire après le merge de PET-49.

## Review Focus

1. **Fichiers non détectés** : si Dependabot ne trouve pas `base.txt` ou `lock.txt` dans `/requirements`, aucune alerte n'arrive et tout semble silencieux. On attend les trois fichiers listés dans l'onglet Dependabot (Task 2, étape 4).
2. **Mises à jour ordinaires qui passent quand même** : une entrée sans `open-pull-requests-limit: 0` ouvrirait des PR de version. On attend zéro PR ordinaire (Task 2, étape 5).
3. **`lock.txt` décroché** : à la première PR de sécurité, `base.txt` et `lock.txt` doivent changer ensemble. Sinon, ouvrir un ticket de suivi (Task 2, étape 6).
4. **YAML invalide** : Dependabot ignore un fichier mal formé sans casser la CI. On attend un schéma validé avant commit (Task 1, étapes 2 et 4).
5. **Réglages activés avant le merge** : le bot ouvrirait des PR avec la configuration par défaut (sans préfixe). Les réglages s'activent après le merge (Task 2, étape 3).

---

### Task 1: configuration Dependabot et documentation

**Files :**
- Create : `.github/dependabot.yml`
- Modify : `CONTRIBUTING.md` (nouvelle section `## Dependency updates` entre `## Tests` et `## Submitting a pull request`)
- Add : `docs/superpowers/specs/2026-12-04-dependabot-security-updates-design.md`, `docs/superpowers/plans/2026-12-04-dependabot-security-updates.md`

**Interfaces :**
- Produces : `.github/dependabot.yml` sur la branche, utilisé par la Tâche 2.

- [ ] **Étape 1 : vérifier que la validation échoue sans le fichier**

Run : `uvx check-jsonschema --builtin-schema vendor.dependabot .github/dependabot.yml`
Expected : échec, fichier introuvable.

- [ ] **Étape 2 : écrire `.github/dependabot.yml`**

`version: 2`, deux entrées dans `updates` :
- `package-ecosystem: "pip"`, `directory: "/requirements"`
- `package-ecosystem: "github-actions"`, `directory: "/"`

Sur chacune : `schedule.interval: "weekly"` (clé obligatoire), `open-pull-requests-limit: 0`, `commit-message.prefix: "chore(deps)"`. Un commentaire d'une ligne en tête explique le *pourquoi* : sécurité seulement, pas d'auto-merge car merge = déploiement.

- [ ] **Étape 3 : valider le schéma**

Run : `uvx check-jsonschema --builtin-schema vendor.dependabot .github/dependabot.yml`
Expected : `ok -- validation done`.

- [ ] **Étape 4 : ajouter la section `## Dependency updates` dans `CONTRIBUTING.md`**

En anglais, trois ou quatre phrases : Dependabot ouvre une PR seulement pour un correctif de sécurité (pas de mises à jour ordinaires) ; la CI tourne dessus comme sur toute PR ; elle doit être relue avant merge, car un merge sur `main` déploie en prod ; les autres montées de version se font à la main.

- [ ] **Étape 5 : lint**

Run : `ruff check . && ruff format --check . && djlint . --check && djlint . --lint`
Expected : aucune erreur (rien de Python ni de template n'a changé, mais c'est ce que la CI lance).

- [ ] **Étape 6 : relecture et commit**

Demander à Peter de relire dans Orca, sans afficher le diff. Proposer le message, attendre son OK explicite :

```bash
git add .github/dependabot.yml CONTRIBUTING.md docs/superpowers/specs/2026-12-04-dependabot-security-updates-design.md docs/superpowers/plans/2026-12-04-dependabot-security-updates.md
git commit -m "chore(deps): enable Dependabot security updates"
```

### Task 2: PR, activation et vérification sur GitHub

**Interfaces :**
- Consumes : `.github/dependabot.yml` de la Tâche 1.

- [ ] **Étape 1 : push et PR (avec accord)**

Avant le push, vérifier qu'aucun fichier ne décrit une faille non corrigée (dépôt public). Avec l'accord de Peter : push de la branche, PR vers `main` titrée `chore(deps): enable Dependabot security updates`, avec un lien vers PET-81 dans la description.
Expected : CI `test-success` verte.

- [ ] **Étape 2 : merge**

Peter fait le squash merge lui-même. Ce merge déploie en prod un changement sans effet sur le site.

- [ ] **Étape 3 : activer les réglages (après le merge)**

Peter active dans *Settings → Code security* : graphe des dépendances, alertes Dependabot, correctifs de sécurité Dependabot. Variante, avec son accord explicite :

```bash
gh api -X PUT repos/peter-francois/leatherwork-in-traveling-db/vulnerability-alerts
gh api -X PUT repos/peter-francois/leatherwork-in-traveling-db/automated-security-fixes
```

Run : `gh api repos/peter-francois/leatherwork-in-traveling-db --jq .security_and_analysis.dependabot_security_updates.status`
Expected : `enabled`.

- [ ] **Étape 4 : vérifier la détection**

*Insights → Dependency graph → Dependabot* liste `requirements/base.txt`, `requirements/dev.txt`, `requirements/lock.txt` et les workflows, sans erreur.

- [ ] **Étape 5 : vérifier l'absence de PR ordinaire**

Run : `gh pr list --author app/dependabot`
Expected : aucune PR (ou seulement des PR qui citent un avis de sécurité).

- [ ] **Étape 6 : suivi `lock.txt` (à la première vraie PR de sécurité)**

Vérifier que `base.txt` et `lock.txt` changent ensemble. Si la PR ne touche que `lock.txt` (dépendance indirecte), ajouter la version corrigée dans `base.txt` avant de merger (règle de `CONTRIBUTING.md`). Noter le résultat en commentaire sur PET-81, puis passer le ticket en Done.
