# Migration vers GitHub flow — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** faire de `main` la seule branche longue (features en squash merge, déploiement à chaque merge) et supprimer `develop`.

**Architecture :** une dernière release `develop` → `main`, puis une PR `chore/github-flow` (squash) qui modifie CI et doc, puis les réglages GitHub via `gh api`, puis le ménage local.

**Tech Stack :** GitHub Actions, rulesets GitHub, `gh` CLI, Orca CLI (worktrees).

**Spec :** `docs/superpowers/specs/2026-12-04-github-flow-design.md`

## Global Constraints

- Aucun commit, push, création de PR, merge ou appel `gh api` qui modifie GitHub sans l'accord explicite de Peter, **un accord par action**. Avant chaque commit : lui demander de relire dans Orca et proposer le message, sans afficher le diff.
- Peter merge les PR lui-même.
- Dépôt : `peter-francois/leatherwork-in-traveling-db`. Ruleset `main` : id `14579545`. Ruleset `develop` : id `15699283`.
- Le check requis `test-success` doit rester produit sur chaque PR vers `main`.
- Le projet utilise `venv` + pip (pas uv). Tests : `SECRET_KEY=test-key DJANGO_ENV=test DATABASE_URL=sqlite:///db.sqlite3 ALLOWED_HOSTS=localhost pytest -v`.
- Ne pas toucher à `cd.yml`, ni au contenu des jobs de `ci.yml`.

## Review Focus

1. **`ci.yml` mal reciblé** : la PR vers `main` n'affiche jamais `test-success` et reste bloquée en « Expected ». Vérifié à la tâche 2, étape 7.
2. **`paths-ignore` sur `pull_request`** : une PR qui ne touche que des `.md` ne produirait pas `test-success` et serait bloquée. Ne pas ajouter de `paths-ignore` sous `pull_request`. Vérifié par la PR de la tâche 2, qui contient des `.md`.
3. **PUT du ruleset `main`** : il remplace la règle entière. Toute autre règle perdue (CI requise, interdiction du force-push, PR requise) ouvrirait `main`. Vérifié par diff JSON avant/après à la tâche 3.
4. **Suppression d'une branche avec du travail non mergé** : contrôle `git merge-base --is-ancestor` sur chaque branche avant suppression (tâche 3).
5. **Branche PET-14** (`peter-francois/PET-14-fable-effort-hight`, locale, non poussée, basée sur `main` 55bab60) : ne pas la toucher ; sa future PR visera `main`.

---

### Task 1 : Release finale `develop` → `main`

**Files :** aucun.

**Interfaces :**
- Produces : `origin/main` contient `611b50e` (CLAUDE.md).

- [ ] **Step 1 : Ouvrir la PR (avec accord)**
  `gh pr create --base main --head develop --title "docs: add project CLAUDE.md (PET-12)"`, avec en corps : une ligne sur CLAUDE.md, une ligne « dernière release git-flow avant le passage à GitHub flow », et l'attribution Claude Code.
- [ ] **Step 2 : Peter merge la PR** avec un merge commit (pas squash).
- [ ] **Step 3 : Vérifier**
  `git fetch origin && git merge-base --is-ancestor 611b50e origin/main && echo ok` affiche `ok`.
  `gh run list --workflow CD --limit 1` affiche `completed success`.

### Task 2 : PR `chore/github-flow`

**Files :**
- Create : `docs/superpowers/specs/2026-12-04-github-flow-design.md` (déplacé depuis le scratchpad)
- Create : `docs/superpowers/plans/2026-12-04-github-flow.md` (ce plan, déplacé depuis le scratchpad)
- Modify : `.github/workflows/ci.yml:3-10`
- Modify : `CLAUDE.md:34`
- Modify : `CONTRIBUTING.md`, sections « Branching strategy » (~l.60-80) et « Submitting a pull request » (~l.175-190)

**Interfaces :**
- Consumes : `origin/main` avec CLAUDE.md (tâche 1).
- Produces : `ci.yml` déclenché sur `main` ; la branche distante `chore/github-flow`, à supprimer à la tâche 3.

- [ ] **Step 1 : Créer le worktree via Orca**
  `"$ORCA_WSL_CLI_DIR/orca-ide" worktree create --repo id:<repoId> --name github-flow --branch chore/github-flow --base-branch origin/main --activate --json` (repoId via `orca-ide worktree current`), puis EnterWorktree sur ce chemin.
- [ ] **Step 2 : Déplacer le design et le plan** du scratchpad vers `docs/superpowers/specs/` et `docs/superpowers/plans/`.
- [ ] **Step 3 : `ci.yml`**
  `push.branches: ["main"]` (garder `paths-ignore: '**.md'`), `pull_request.branches: ["main"]` (garder `types`, sans `paths-ignore`).
- [ ] **Step 4 : `CLAUDE.md:34`** devient :
  ``- Branch from `main` and open PRs against `main`; PRs are squash-merged. Every merge to `main` deploys to production (`cd.yml`).``
- [ ] **Step 5 : `CONTRIBUTING.md`**
  - Branching strategy : « We use a single long-lived branch: `main` — production, always deployable, protected. Every merge to `main` is deployed. » Puis « Create your working branch from `main` ».
  - Submitting a pull request : remplacer `dev` par `main` dans le texte et le bloc bash ; point 1 « open a pull request against `main` » ; point 3 « Once approved, a maintainer will squash-merge it ».
- [ ] **Step 6 : Vérifier localement**
  `git grep -n -E "\bdev\b|develop\b" -- CLAUDE.md CONTRIBUTING.md .github/` ne renvoie aucune référence à une branche.
  `python -c "import yaml,sys; yaml.safe_load(open('.github/workflows/ci.yml'))"` ne renvoie aucune erreur (venv du projet).
  La commande de tests des Global Constraints passe en entier.
- [ ] **Step 7 : Commits (un accord par commit)**
  - `docs: add GitHub flow migration design and plan` (fichiers de l'étape 2)
  - `chore: switch branching model to GitHub flow` (`ci.yml`, `CLAUDE.md`, `CONTRIBUTING.md`)
- [ ] **Step 8 : Push et PR vers `main` (avec accord)**
  `git push -u origin chore/github-flow` ; `gh pr create --base main --title "chore: switch branching model to GitHub flow"`.
  Vérifier : `gh pr checks` affiche `test-success` en `pass`.
- [ ] **Step 9 : Peter squash-merge la PR.**
  Vérifier : `gh run list --branch main --limit 3` montre CI et CD en `success` sur le commit squash.

### Task 3 : Réglages GitHub et branches distantes

**Files :** aucun. Un accord par commande qui modifie GitHub.

- [ ] **Step 1 : Ruleset `main` en squash uniquement**
  Sauvegarder `gh api repos/{owner}/{repo}/rulesets/14579545 > before.json` (dans le scratchpad). Construire le corps avec jq (`name`, `target`, `enforcement`, `conditions`, `rules`, `bypass_actors`), en remplaçant `allowed_merge_methods` par `["squash"]`. Puis `gh api -X PUT .../rulesets/14579545 --input body.json`.
  Vérifier : relire le ruleset dans `after.json` ; le diff avec `before.json` ne doit porter que sur `allowed_merge_methods` (et `updated_at`).
- [ ] **Step 2 : Réglages du dépôt**
  `gh api -X PATCH repos/{owner}/{repo} -F allow_merge_commit=false -F allow_rebase_merge=false -F allow_squash_merge=true -F delete_branch_on_merge=true -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=COMMIT_MESSAGES`.
  Vérifier : `gh repo view --json mergeCommitAllowed,rebaseMergeAllowed,squashMergeAllowed,deleteBranchOnMerge` → `false,false,true,true`.
- [ ] **Step 3 : Supprimer le ruleset `develop`, puis la branche**
  `gh api -X DELETE repos/{owner}/{repo}/rulesets/15699283`.
  `git merge-base --is-ancestor origin/develop origin/main && git push origin --delete develop`.
- [ ] **Step 4 : Supprimer les branches distantes mergées**
  Liste : `chore/add-ruff-linter chore/setup-djlint contact/pet-12-ecrire-le-claudemd-du-projet docs/contributor-docs feat/contributor-fixtures feat/llms-txt-doc feat/product-detail-page feat/seo-rework fix/checkout fix/discount fix/templates perf/pagespeed-optimization refactor/js`, plus `chore/github-flow`.
  Pour chacune, `git merge-base --is-ancestor origin/<b> origin/main` doit réussir avant la suppression. Exception : `chore/github-flow` a été squashée, son contenu est dans `main` via le commit squash ; vérifier `git diff origin/main origin/chore/github-flow --stat` vide. Puis `git push origin --delete <b>...`.
  Vérifier : `git fetch --prune && git branch -r` → seulement `origin/HEAD` et `origin/main`.

### Task 4 : Ménage local

**Files :**
- Modify : `~/.claude/projects/-home-peter-projects-leatherwork-in-traveling-db/memory/orca-worktrees.md`

- [ ] **Step 1 : Retirer les worktrees mergés (avec accord)** : `.claude/worktrees/pet-12` et celui de `chore/github-flow` (via Orca si c'est lui qui les a créés), puis supprimer les branches locales `contact/pet-12-…` et `chore/github-flow`.
- [ ] **Step 2 : Mettre `main` local à jour** : `git -C ~/projects/leatherwork-in-traveling-db pull --ff-only`.
- [ ] **Step 3 : Mettre à jour la mémoire** `orca-worktrees.md` : `--base-branch origin/main`, et « les branches de travail partent de `main` ».
  Vérifier : `git worktree list` ne montre que `main` et PET-14.
