"""Publishes the policy that describes the new statistics together with the code that collects them."""

import hashlib
from pathlib import Path

from django.db import migrations

# The published text that legal/PRIVACY_POLICY.md continues. If someone has changed the policy
# in the admin since then, nothing is published and it has to be updated there by hand.
PREVIOUS = 'd1ca15e947b3d0bcfa3ba5deb50dcf4e8a285cb89bf68b6a1061dcb7b9ab09f7'
FILE = Path(__file__).resolve().parents[2] / 'legal' / 'PRIVACY_POLICY.md'


def fingerprint(text):
    lines = text.replace('\r', '').strip().split('\n')
    return hashlib.sha256('\n'.join(line.rstrip() for line in lines).encode()).hexdigest()


def publish(apps, schema_editor):
    PrivacyPolicy = apps.get_model('blog', 'PrivacyPolicy')
    latest = PrivacyPolicy.objects.order_by('-date').first()
    if latest is None or fingerprint(latest.content) != PREVIOUS:
        return
    if not FILE.exists():
        # The first upload came without the folder and skipped the policy in silence.
        raise FileNotFoundError(f'{FILE} is missing: the new privacy policy cannot be published.')
    PrivacyPolicy.objects.create(user=latest.user, content=FILE.read_text(encoding='utf-8'))


class Migration(migrations.Migration):

    dependencies = [('blog', '0097_visit_statistics')]

    operations = [migrations.RunPython(publish, migrations.RunPython.noop)]
