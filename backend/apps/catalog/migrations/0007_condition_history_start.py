"""Copies registered before the condition history existed start it with their current state."""

from django.db import migrations


def start_history(apps, schema_editor):
    Copy = apps.get_model("catalog", "Copy")
    Log = apps.get_model("catalog", "CopyConditionLog")
    Log.objects.bulk_create(
        Log(copy=copy, condition=copy.condition, source="registered")
        for copy in Copy.objects.filter(condition_log__isnull=True)
    )


class Migration(migrations.Migration):
    dependencies = [("catalog", "0006_copyconditionlog_loan")]

    operations = [migrations.RunPython(start_history, migrations.RunPython.noop)]
