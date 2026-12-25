"""The policy that describes places, operators, systems, speed and forms in the statistics."""

from django.db import migrations

from blog.policy_publishing import publish_policy

PREVIOUS = 'c182d9b763a462cafdbc21b92d9bcf9c87ee9c6413083213e9e063a92e1c43e6'


def publish(apps, schema_editor):
    publish_policy(apps, PREVIOUS)


class Migration(migrations.Migration):

    dependencies = [('blog', '0102_media_library')]

    operations = [migrations.RunPython(publish, migrations.RunPython.noop)]
