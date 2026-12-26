"""Publishes a new text of legal/PRIVACY_POLICY.md or legal/TERMS_OF_USE.md together with the code it describes.

For a migration: `publish_policy(apps, PREVIOUS)` or `publish_terms(apps, PREVIOUS)`, where PREVIOUS is the
fingerprint of the text that is on the site now (`git show origin/main:backend/legal/PRIVACY_POLICY.md`, then
`fingerprint`).
"""

import hashlib
from pathlib import Path

LEGAL = Path(__file__).resolve().parents[1] / 'legal'


def fingerprint(text):
    lines = text.replace('\r', '').strip().split('\n')
    return hashlib.sha256('\n'.join(line.rstrip() for line in lines).encode()).hexdigest()


def _publish(model, file, previous):
    """Nothing happens when the text was changed in the admin meanwhile: then a person has to join the two."""
    latest = model.objects.order_by('-date').first()
    if latest is None or fingerprint(latest.content) != previous:
        return
    if not file.exists():
        raise FileNotFoundError(f'{file} is missing: the new text cannot be published.')
    model.objects.create(user=latest.user, content=file.read_text(encoding='utf-8'))


def publish_policy(apps, previous):
    """The visitors see the cookie window again, because it names the version."""
    _publish(apps.get_model('blog', 'PrivacyPolicy'), LEGAL / 'PRIVACY_POLICY.md', previous)


def publish_terms(apps, previous):
    _publish(apps.get_model('blog', 'TermsOfService'), LEGAL / 'TERMS_OF_USE.md', previous)
