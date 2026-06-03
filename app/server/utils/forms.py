# -*- coding: utf-8 -*-
from django.core.exceptions import NON_FIELD_ERRORS
from django.utils.html import escape
from django.utils.safestring import mark_safe

from server.utils.constants import LECTURE_NORMAL_DURATION_CHOICES, LECTURE_SPONSOR_DURATION_CHOICES, \
    LectureInternals, UserInternals, WORKSHOP_DURATION_CHOICES


def errors_format(form):
    infos = []
    for field, errors in form.errors.items():
        label = ""
        if field != NON_FIELD_ERRORS:
            title = 'Terms & Conditions' if field == 'terms_accepted' else form.fields[field].label
            label = f"<strong>{escape(title)}</strong><br/>"
        infos.append(f"<span>{label}{'<br/>'.join(map(escape, errors))}</span>")

    return mark_safe("<p>" + "<br/><br/>".join(infos) + "</p>")


def get_durations(lecture_type, user):
    if lecture_type == LectureInternals.TYPE_WORKSHOP:
        return WORKSHOP_DURATION_CHOICES

    if lecture_type == LectureInternals.TYPE_LECTURE:
        return LECTURE_SPONSOR_DURATION_CHOICES \
            if user.person_type == UserInternals.PERSON_SPONSOR \
            else LECTURE_NORMAL_DURATION_CHOICES

    return []
