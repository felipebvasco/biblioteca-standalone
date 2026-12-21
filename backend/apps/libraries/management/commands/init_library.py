"""Create the installation's library from the command line.

Temporary: the setup wizard (roadmap step 4) replaces it. Use create_owner afterwards.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.audit.log import record
from apps.audit.models import Action
from apps.libraries.models import Library
from apps.libraries.serializers import LibraryRegistrationSerializer


class Command(BaseCommand):
    help = "Create the library (only once). Temporary until the setup wizard exists."

    def add_arguments(self, parser):
        for field in ("name", "cnpj", "phone", "email", "cep", "street", "number"):
            parser.add_argument(f"--{field}", required=True)
        parser.add_argument("--complement", default="")
        parser.add_argument("--neighborhood", required=True)
        parser.add_argument("--city", required=True)
        parser.add_argument("--state", required=True)

    def handle(self, *args, **options):
        if Library.objects.exists():
            raise CommandError("The library already exists. Owners edit it in the app.")
        fields = [f for f in LibraryRegistrationSerializer.Meta.fields if f not in ("id",)]
        data = {f: options[f] for f in fields if f in options}
        serializer = LibraryRegistrationSerializer(data=data)
        if not serializer.is_valid():
            raise CommandError(serializer.errors)
        with transaction.atomic():
            library = serializer.save()
            record(Action.LIBRARY_CREATED, library=library, target=library, command_line=True)
        self.stdout.write(self.style.SUCCESS(f"Library created: {library.name}"))
