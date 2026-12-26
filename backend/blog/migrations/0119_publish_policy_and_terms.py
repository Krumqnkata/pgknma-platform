"""The policy and the terms that describe stopping and deleting an account by its owner."""

from django.db import migrations

from blog.policy_publishing import publish_policy, publish_terms

PREVIOUS_POLICY = '6061dac0606ef2bf7f76cfd9d8a5d15a9eb5eb32fe2c59cf183552e877fd1f6e'
PREVIOUS_TERMS = 'ef42a68e17ce844b269ac1e701ecde5e1ed3a65a477cb7a7b48507633995daa4'


def publish(apps, schema_editor):
    publish_policy(apps, PREVIOUS_POLICY)
    publish_terms(apps, PREVIOUS_TERMS)


class Migration(migrations.Migration):

    dependencies = [('blog', '0118_who_stopped_alone')]

    operations = [migrations.RunPython(publish, migrations.RunPython.noop)]
