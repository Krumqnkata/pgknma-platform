"""The policy that describes the two choices about cookies and the content from other sites that waits for them."""

from django.db import migrations

from blog.policy_publishing import publish_policy

PREVIOUS = 'b4003fcf951d34611729c5015cb2dbd1ce3cb62a05f30310de8d021e27e4bb4d'


def publish(apps, schema_editor):
    publish_policy(apps, PREVIOUS)


class Migration(migrations.Migration):

    dependencies = [('blog', '0127_consent_choices')]

    operations = [migrations.RunPython(publish, migrations.RunPython.noop)]
