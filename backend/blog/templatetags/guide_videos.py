from django import template

from blog.guide_videos import TOPICS

register = template.Library()


@register.inclusion_tag('admin/_guide_video.html', takes_context=True)
def guide_video(context, topic):
    """The film of a topic of the guide, or only the button for choosing one."""
    video = context['guide_videos'].get(topic)
    minutes, seconds = divmod(video.duration, 60) if video else (0, 0)
    return {
        'topic': topic, 'title': TOPICS[topic], 'video': video, 'length': f'{minutes}:{seconds:02d}',
        'may_change': context['may_change_videos'],
    }
