import secrets

from django.db import migrations, models

from apps.accounts.models import _gen_short_id

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _new_id():
    return secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ") + "".join(
        secrets.choice(ALPHABET) for _ in range(7)
    )


def backfill_short_ids(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    used = set(
        User.objects.exclude(short_id__isnull=True).values_list("short_id", flat=True)
    )
    for user in User.objects.filter(short_id__isnull=True).iterator():
        for _ in range(100):
            candidate = _new_id()
            if candidate not in used:
                used.add(candidate)
                user.short_id = candidate
                user.save(update_fields=["short_id"])
                break
        else:
            raise RuntimeError("could not allocate a unique short_id")


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0004_user_status_auto"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="short_id",
            field=models.CharField(
                db_index=True,
                editable=False,
                max_length=8,
                null=True,
                unique=True,
                verbose_name="短 ID",
            ),
        ),
        migrations.RunPython(backfill_short_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="user",
            name="short_id",
            field=models.CharField(
                db_index=True,
                default=_gen_short_id,
                editable=False,
                max_length=8,
                unique=True,
                verbose_name="短 ID",
            ),
        ),
    ]
