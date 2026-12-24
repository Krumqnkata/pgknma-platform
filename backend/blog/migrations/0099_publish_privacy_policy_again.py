"""On the live site 0098 ran without the folder legal/ and published nothing. This runs it again."""

from importlib import import_module

from django.db import migrations

publish = import_module('blog.migrations.0098_publish_privacy_policy').publish


class Migration(migrations.Migration):

    dependencies = [('blog', '0098_publish_privacy_policy')]

    operations = [migrations.RunPython(publish, migrations.RunPython.noop)]
