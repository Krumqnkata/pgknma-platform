from django.apps import AppConfig
from django.db.models.signals import post_migrate


class BlogConfig(AppConfig):
    name = 'blog'
    verbose_name = 'Блог'

    def ready(self):
        from .gamification import signals  # noqa: F401
        from . import push_signals  # noqa: F401
        from . import notification_event_signals  # noqa: F401
        from . import team_chat_bot_signals  # noqa: F401
        from . import old_texts  # noqa: F401
        from . import one_login  # noqa: F401
        from . import login_failures  # noqa: F401
        from . import photo_privacy
        from . import system_status  # noqa: F401  (remembers when the server started)
        from .admin_chat import install_team_chat_admin_sharing
        from .admin_roles import sync_admin_roles_after_migrate

        install_team_chat_admin_sharing()
        photo_privacy.connect()

        post_migrate.connect(
            sync_admin_roles_after_migrate,
            sender=self,
            dispatch_uid="blog.sync_admin_roles_after_migrate",
        )
