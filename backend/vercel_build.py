"""
Build step for the Django service on Vercel (see vercel.json at the repo root).

Applies database migrations to the database in DATABASE_URL (Neon). If
DEMO_SEED=1 it also loads the synthetic demo clinic; that command does nothing
when the demo clinic already exists, so it is safe on every deploy.
"""
import os
import sys

import django
from django.core.management import call_command


def main() -> int:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    if not os.environ.get("DATABASE_URL"):
        print("vercel_build: DATABASE_URL is not set. Connect a Neon database to the project.", file=sys.stderr)
        return 1
    # Neon's integration also provides a direct (non-pooled) URL; migrations
    # are more reliable on a direct connection than through the pooler.
    if os.environ.get("DATABASE_URL_UNPOOLED"):
        os.environ["DATABASE_URL"] = os.environ["DATABASE_URL_UNPOOLED"]
    django.setup()
    call_command("migrate", interactive=False)
    if os.environ.get("DEMO_SEED", "").lower() in {"1", "true", "yes"}:
        call_command("seed_demo")
    return 0


if __name__ == "__main__":
    sys.exit(main())
