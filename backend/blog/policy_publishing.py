"""Publishes a new text of legal/PRIVACY_POLICY.md together with the code it describes.

For a migration: `publish_policy(apps, PREVIOUS)`, where PREVIOUS is the fingerprint of the text that
is on the site now (`git show origin/main:backend/legal/PRIVACY_POLICY.md`, then `fingerprint`).
"""

import hashlib
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / 'legal' / 'PRIVACY_POLICY.md'


def fingerprint(text):
    lines = text.replace('\r', '').strip().split('\n')
    return hashlib.sha256('\n'.join(line.rstrip() for line in lines).encode()).hexdigest()


def publish_policy(apps, previous):
    """Nothing happens when the text was changed in the admin meanwhile: then a person has to join
    the two. The visitors see the cookie window again, because it names the version."""
    PrivacyPolicy = apps.get_model('blog', 'PrivacyPolicy')
    latest = PrivacyPolicy.objects.order_by('-date').first()
    if latest is None or fingerprint(latest.content) != previous:
        return
    if not FILE.exists():
        raise FileNotFoundError(f'{FILE} is missing: the new privacy policy cannot be published.')
    PrivacyPolicy.objects.create(user=latest.user, content=FILE.read_text(encoding='utf-8'))
