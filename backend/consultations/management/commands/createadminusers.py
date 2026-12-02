import os

from django.conf import settings
from django.core.management import BaseCommand

from authentication.models import User

logger = settings.LOGGER


class Command(BaseCommand):
    help = "creates initial admin users who can add others"

    def handle(self, *args, **options):
        emails = [e.strip() for e in os.environ.get("ADMIN_USERS", "").split(",") if e.strip()]
        if not emails:
            logger.warning("ADMIN_USERS is unset or empty, no admin users created")
        for email in emails:
            user, created = User.objects.update_or_create(email=email, defaults={"is_staff": True})
            if created:
                logger.info("created {email} as admin", email=user.email)
            else:
                logger.info("set {email} as admin", email=user.email)
