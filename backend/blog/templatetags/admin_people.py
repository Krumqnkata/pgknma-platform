from django import template

from blog import admin_people

register = template.Library()


@register.simple_tag
def user_avatar(user, size=''):
    return admin_people.user_avatar(user, size)


@register.filter
def full_name(user):
    return admin_people.full_name(user)
