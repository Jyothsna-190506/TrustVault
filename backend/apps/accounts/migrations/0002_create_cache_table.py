"""Create PostgreSQL cache table for shared DatabaseCache login throttling."""

from django.core.management import call_command
from django.db import migrations


def create_cache_table(apps, schema_editor):
    call_command(
        "createcachetable",
        "trustvault_cache",
        database=schema_editor.connection.alias,
        verbosity=0,
    )


def drop_cache_table(apps, schema_editor):
    table_name = schema_editor.quote_name("trustvault_cache")
    schema_editor.execute(f"DROP TABLE IF EXISTS {table_name};")


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_cache_table, reverse_code=drop_cache_table),
    ]
