"""The policy that describes forms on the pages, embedded videos and maps, and the helper in the text editor."""

from django.db import migrations

from blog.policy_publishing import publish_policy

PREVIOUS = 'f3af4043cee15f1b6ea62624dbf3aed8a59165cff8741914b7b49f0fbf7ee7e4'


def publish(apps, schema_editor):
    publish_policy(apps, PREVIOUS)


class Migration(migrations.Migration):

    dependencies = [('blog', '0105_editor_forms_and_schedule')]

    operations = [migrations.RunPython(publish, migrations.RunPython.noop)]
