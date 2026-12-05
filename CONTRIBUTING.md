# Contributing to Leather Work In Traveling DB

Thanks for your interest in contributing! This document explains how to set up your environment and the workflow we follow.

## Project overview

This is a Django e-commerce platform for handmade leather and macramé products. It uses:

- Django 5.2 LTS, SQLite
- Cloudinary for image storage
- Stripe for payments
- pytest-django for testing

## Getting started

### Prerequisites

- Python 3.10 or 3.13
- Git

### Setup

1. Fork the repository and clone your fork
2. Create a virtual environment and install dependencies:

   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   pip install -r requirements/dev.txt
   ```

3. Copy the example environment file and fill in the required values:

   ```bash
   cp .env.example .env
   ```

4. Apply migrations:

   ```bash
   python manage.py migrate
   ```

5. Load demo catalog data (products and categories, with publicly hosted images — no Cloudinary credentials required to view them):

   ```bash
   python manage.py loaddata fixtures/catalog_demo.json fixtures/legal_demo.json
   ```

6. Run the development server:

   ```bash
   python manage.py runserver
   ```

### About Cloudinary and Stripe credentials

You don't need real Cloudinary or Stripe credentials to develop most features. Demo product images are served from public Cloudinary URLs already stored in the fixture data. If you're working on a feature that requires uploading new images or testing payments, create your own free Cloudinary account and Stripe test account, and add your credentials to your local `.env`.

### Updating the demo fixture

Only do this when you deliberately want to change the demo data: `dumpdata` **overwrites** `fixtures/catalog_demo.json` with whatever your local database contains (an empty database gives an empty fixture). To load the demo data, use `loaddata` (step 5 above).

The fixture must stay UTF-8 encoded; a test checks that it loads. Write it with `-o` rather than a shell redirection, and on Windows force UTF-8 with `-X utf8` (Windows PowerShell 5 redirections write UTF-16, and Python defaults to the system code page there):

```bash
python -X utf8 manage.py dumpdata catalog.product --indent 2 -o fixtures/catalog_demo.json
```

If you change the number of products, update the count in `DemoFixtureTestCase` (`catalog/tests.py`).

## Branching strategy

We use a single long-lived branch: `main` — production, always deployable, protected. Every merge to `main` is deployed.

Create your working branch from `main`, using the format:

```
type/short-description
```

Examples:
```
feat/wishlist
fix/pagination-bug
docs/contributing-guide
```

We follow the same `type` prefixes as our commit convention (see below).

## Commit convention

We follow [Conventional Commits](https://www.conventionalcommits.org/):

```
type(scope): short description
```

Common types: `feat`, `fix`, `refactor`, `docs`, `test`, `chore`, `ci`.

Example:
```
fix(cart): prevent duplicate items when adding the same product twice
```

Write commit messages and code comments in English. French is used only for `verbose_name`, translatable strings, and other user-facing content (see Code conventions below).

## Code conventions

- Code identifiers (variables, functions, classes, fields) are named in English
- User-facing strings use Django's translation system (`{% trans %}` / `gettext`)
- `verbose_name` on model fields is written in French
- Business logic lives in `services.py`; generic helpers live in `utils.py`
- Choice fields use `TextChoices` defined in a dedicated `choices.py`
- Reusable template partials live in the `components/` folder of the app that owns the data they display (e.g. a product card lives in `catalog/components/`, even if it's reused in the cart page)

## Linting and formatting

### Python

We use [Ruff](https://docs.astral.sh/ruff/) for both linting and formatting Python code. It's already in `requirements/dev.txt`, so it's installed once you've followed the setup above.

```bash
ruff check . --fix    # auto-fix lint issues where possible
ruff format .          # apply consistent formatting
ruff check .           # check what's left manually
```

### Django templates

We use [djLint](https://djlint.com/docs/) for both linting and formatting Django templates. It's already in `requirements/dev.txt`.

djLint has two independent commands, and they don't overlap the way you might expect:

```bash
djlint . --reformat    # auto-fix formatting (indentation, spacing, line length)
djlint . --lint        # reports quality issues (missing alt text, malformed tags, etc.)
```

Unlike `ruff check --fix`, `djlint --lint` has no autofix — issues it reports (e.g. an `<img>` missing `alt`, a duplicated attribute) require a judgment call, so they need to be fixed by hand. Run `--reformat` first to clear out anything mechanical, then go through what `--lint` reports.

### Pre-commit hook (recommended)

This repo ships a [pre-commit](https://pre-commit.com/) config that runs Ruff and djLint automatically on every commit. Set it up once after cloning:

```bash
pip install pre-commit
pre-commit install
```

From then on, `git commit` will automatically lint and format staged Python files and Django templates. If a hook modifies a file, the commit is aborted so you can review the changes and re-stage them. This is expected, just run `git add` and commit again.

### Manual run

You can also run all the checks manually at any time — see the commands above for Python and templates respectively.

### CI

CI runs the following on every PR, all of which must pass for the PR to be mergeable:

- `ruff check .` and `ruff format --check .`
- `djlint . --lint` and `djlint . --check`

The pre-commit hook catches most issues before you even push, saving you a round-trip through CI.

## Frontend
 
The frontend is currently transitioning toward HTMX for dynamic interactions. This is a work in progress — see [ROADMAP.md](ROADMAP.md) for the current state and which pages follow which pattern. If you're touching cart or catalog templates/JS, check the roadmap or ask a maintainer before picking an approach.
 
A couple of conventions are already stable regardless of the migration:
 
- One JavaScript file per app, no bundler

## Tests

Run the test suite with:

```bash
pytest -v
```

Tests are organized per app, with shared helpers where applicable. Please add or update tests for any behavior change.

## Dependency updates

[Dependabot](https://docs.github.com/en/code-security/dependabot) opens a pull request only when a security advisory affects a dependency in `requirements/` or a GitHub Action (see `.github/dependabot.yml`). It does not propose regular version updates: those are done by hand.

CI runs on these pull requests like on any other. Review them before merging: every merge to `main` deploys to production.

Production installs `requirements/base.txt` only. If a security pull request changes only `requirements/lock.txt` (an indirect dependency), also pin the fixed version in `requirements/base.txt` before merging, otherwise production keeps the old version.

## Submitting a pull request

Before opening your pull request, make sure your branch is up to date with `main`. This catches conflicts early, while they're still yours to resolve, instead of surfacing them later during review.
 
```bash
git checkout main
git pull
git checkout your-branch-name
git merge main
```
 
If this produces merge conflicts, resolve them locally, commit the resolution, and push before opening the PR.

Prefer rebasing? `git fetch && git rebase origin/main` works too; if the branch is already pushed, update it with `git push --force-with-lease`.

1. Push your branch and open a pull request against `main`
2. Make sure CI passes (tests run automatically on every PR)
3. Once approved, a maintainer will squash-merge it

Direct PRs are welcome — opening an issue first is not required, but feel free to open one if you'd like to discuss an idea before investing time in it.

## Code of Conduct

By participating in this project, you agree to abide by our [Code of Conduct](CODE_OF_CONDUCT.md).

## Questions?

If anything in this guide is unclear, feel free to open an issue asking for clarification — improving this document is itself a welcome contribution.****