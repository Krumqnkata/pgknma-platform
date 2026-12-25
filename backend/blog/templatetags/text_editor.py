from django import template

from blog.text_editor import editor_config

register = template.Library()


@register.simple_tag(takes_context=True)
def text_editor_config(context):
    """What the text editor of this person may use; nothing on a page without an editor."""
    if not context.get('has_text_editor') and 'text_editor.js' not in str(context.get('media', '')):
        return None
    return editor_config(context['request'].user)
