"""The policy and the terms that describe another e-mail, own comments and own approved songs and memes."""

from django.db import migrations

from blog.policy_publishing import publish_policy, publish_terms

PREVIOUS_POLICY = '55589a484b6e8f31fd537a1f947a0fb26cd31f32eb93357ec8e6cca7cb429a5a'
PREVIOUS_TERMS = '4f0d644f371f672fe3ac431a86175270e066e395fd95e04af88ee6da4a5f32ff'


def publish(apps, schema_editor):
    publish_policy(apps, PREVIOUS_POLICY)
    publish_terms(apps, PREVIOUS_TERMS)


class Migration(migrations.Migration):

    dependencies = [('blog', '0120_finish_what_is_started')]

    operations = [migrations.RunPython(publish, migrations.RunPython.noop)]
