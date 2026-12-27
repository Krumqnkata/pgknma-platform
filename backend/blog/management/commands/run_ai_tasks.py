import logging

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from blog import code_activity
from blog.ai import config
from blog.ai.client import AINoConnection, AIQuotaExceeded
from blog.ai.knowledge_index import sync_knowledge
from blog.ai.polls import run_weekly_poll_tasks
from blog.ai.rule_drafts import run_rule_drafts
from blog.ai.moderation import CHECKED_MODELS, check_pending_content, pending_objects
from blog.ai.summaries import post_needs_summary, public_posts_needing_summary, summarize_pending_posts
from blog.models import PostVideo
from blog.school_calendar import run_school_calendar
from blog.site_alerts import system_troubles
from blog.videos import delete_unused, process_queue

logger = logging.getLogger(__name__)

# videos first: normally there are none, it only finishes what an interrupted
# process_videos left behind. rule_drafts after knowledge: it searches the fresh index.
# code last: when GitHub is slow, nothing waits for it.
TASKS = ('videos', 'polls', 'calendar', 'summaries', 'moderation', 'knowledge', 'rule_drafts', 'code')
QUOTA_TEXT = (
    'Лимитът на ИИ доставчика е изчерпан. Опитва пак при следващите пускания '
    '(безплатният лимит на Cloudflare се подновява в 00:00 UTC).'
)


class Command(BaseCommand):
    help = (
        'Прави ИИ резюметата на статиите, ИИ проверката на ново съдържание и '
        'обновява знанията на ИИ асистента. Подготвя ИИ черновите за седмичната '
        'анкета (от четвъртък) и пуска избраната в понеделник. Добавя празниците и '
        'ваканциите от МОН в „Събития“, пише чернови на правила за асистента и чете '
        'от GitHub промените за страницата „Разработчици“. '
        'Пуска се от systemd таймер на всеки 5 минути.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--only',
            choices=TASKS,
            help='Изпълни само една задача.',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=settings.AI_BATCH_SIZE,
            help='Максимален брой обработени записи от всеки вид (резюмета и проверки).',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Само показва колко записа чакат, без да вика ИИ.',
        )

    def handle(self, *args, **options):
        """Every task by itself: when one fails, or the limit of the AI is used up, the rest still run."""
        self.site_settings = config.get_site_settings()
        self.limit = max(1, options['limit'])
        self.forced = bool(options['only'])
        self.no_ai = False
        errors = []
        for task in [options['only']] if options['only'] else TASKS:
            if options['dry_run']:
                self.stdout.write(f'{task}: {self.waiting(task)}')
                continue
            try:
                self.stdout.write(f'{task}: {getattr(self, task)()}')
            except AIQuotaExceeded:
                self.no_ai = True
                self.stdout.write(self.style.WARNING(f'{task}: {QUOTA_TEXT}'))
            except AINoConnection as exc:
                self.stdout.write(self.style.WARNING(f'{task}: {exc} Опитва пак при следващото пускане.'))
            except Exception as exc:
                logger.exception('AI task %s failed', task)
                errors.append(f'{task}: {type(exc).__name__}')
        if options['dry_run']:
            return
        # Shown in „Състояние на системата“ on the admin start page.
        type(self.site_settings).objects.filter(pk=self.site_settings.pk).update(
            ai_tasks_last_run_at=timezone.now(), ai_tasks_error=', '.join(errors)[:200],
        )
        system_troubles()
        if errors:
            raise CommandError(f"Неуспешни задачи: {', '.join(errors)}. Подробности има в дневника на сървъра.")

    # ---------- the tasks; each answers with what it did ----------

    def videos(self):
        return f'обработени {process_queue()}, изтрити неизползвани {delete_unused()}.'

    def polls(self):
        report = run_weekly_poll_tasks(self.site_settings)
        published = f', публикувана „{report["published"].title}“' if report['published'] else ''
        return f'нови чернови {report["created"]}, неуспешни {report["failed"]}{published}.'

    def calendar(self):
        report = run_school_calendar(self.site_settings, force=self.forced)
        text = f'нови празници {report["holidays"]}, нови отбелязвани дни {report["observances"]}'
        if imported := report['imported']:
            text += f', нов график на МОН {imported.school_year} ({imported.get_status_display()})'
        if report['published']:
            text += f', публикувани автоматично {len(report["published"])}'
        return f'{text}.'

    def summaries(self):
        if not config.ai_feature_enabled(config.SUMMARIES, self.site_settings):
            return self.OFF
        done, failed = summarize_pending_posts(self.limit)
        return f'готови {done}, неуспешни {failed}.'

    def moderation(self):
        if not config.ai_feature_enabled(config.MODERATION, self.site_settings):
            return self.OFF
        checked, flagged = check_pending_content(self.limit)
        return f'проверени {checked}, маркирани {flagged}.'

    def knowledge(self):
        if not config.assistant_visible(self.site_settings):
            return 'асистентът е изключен в админа.'
        # Without the AI the search by meaning waits, but a hidden post leaves the answers at once.
        stats = sync_knowledge(
            embed=config.assistant_ai_enabled(self.site_settings) and not self.no_ai, site_settings=self.site_settings,
        )
        return 'нови {created}, променени {updated}, изтрити {deleted}, embeddings {embedded}.'.format(**stats)

    def rule_drafts(self):
        return 'проверени въпроси {checked}, нови чернови {drafts}, пуснати автоматично {published}.'.format(
            **run_rule_drafts(self.site_settings)
        )

    def code(self):
        return code_activity.refresh(force=self.forced)

    OFF = 'изключено (копче в админа или липсващи ключове).'

    # ---------- --dry-run ----------

    def waiting(self, task):
        if task == 'videos':
            return f'чакащи {PostVideo.objects.filter(status=PostVideo.Status.QUEUED).count()}.'
        if task == 'summaries':
            return f'чакащи записи — {sum(1 for post in public_posts_needing_summary().iterator() if post_needs_summary(post))}.'
        if task == 'moderation':
            return f'чакащи записи — {sum(pending_objects(model, field).count() for model, field, _ in CHECKED_MODELS)}.'
        return {
            'polls': 'черновите се правят от четвъртък, публикуването е в понеделник.',
            'calendar': 'празниците се добавят при всяко пускане, МОН се проверява веднъж дневно.',
            'knowledge': 'знанията се обновяват при всяко пускане.',
            'rule_drafts': 'черновите се правят за въпросите без отговор.',
            'code': 'GitHub се чете на половин час.',
        }[task]
