"""Send a small test email the way the site sends its letters (blog/mailing.py)."""

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email

from blog import mailing


class Command(BaseCommand):
    help = 'Изпраща пробен имейл с текущите настройки. Същото прави и бутонът в „Настройки“ → „Имейли“.'

    def add_arguments(self, parser):
        parser.add_argument('recipient', help='Имейл адресът, на който да бъде изпратен.')

    def handle(self, *args, **options):
        recipient = options['recipient'].strip()
        try:
            validate_email(recipient)
        except ValidationError as exc:
            raise CommandError(f'Невалиден имейл адрес: {recipient}') from exc
        try:
            mailing.send_test(recipient, recipient.partition('@')[0])
        except Exception as exc:
            raise CommandError(f'Имейлът не беше изпратен. {mailing.trouble_of(exc).words}') from exc
        self.stdout.write(self.style.SUCCESS(f'Пробният имейл беше изпратен до {recipient}.'))
