import re

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _
from server.users.models import User


def bgg_id_from_url(url):
    match = re.search(r'boardgame/([0-9]+)', url or '')
    # Through int, so that boardgame/013 and boardgame/13 count as the same game
    game_id = str(int(match.group(1))) if match else None
    return game_id if game_id and len(game_id) <= 32 else None


class Boardgame(models.Model):
    name = models.CharField(verbose_name=_(
        "Name of the boardgame"), max_length=200)
    bgg_id = models.CharField(max_length=32, unique=True, editable=False)
    accepted = models.BooleanField(default=False)
    user = models.ForeignKey(User, on_delete=models.PROTECT, null=False)
    url = models.CharField(verbose_name=_(
        "Url to boardgamegeek.com"), max_length=200)

    def __str__(self):
        return self.name

    def _derived_bgg_id(self):
        game_id = bgg_id_from_url(self.url)
        if game_id:
            return game_id
        # Allow unrelated edits to old proposals without a recognizable BGG URL.
        if self.pk and self.bgg_id == f'legacy-{self.pk}':
            return self.bgg_id
        raise ValidationError({'url': _("This is not a valid boardgame url")})

    def clean(self):
        self.bgg_id = self._derived_bgg_id()
        # ModelForms exclude non-editable fields from uniqueness validation.
        if Boardgame.objects.filter(bgg_id=self.bgg_id).exclude(pk=self.pk).exists():
            raise ValidationError({'url': _("This boardgame has been already added")})

    def save(self, *args, **kwargs):
        fields = kwargs.get('update_fields')
        if fields is None or 'url' in fields:
            self.bgg_id = self._derived_bgg_id()
            if fields is not None:
                kwargs['update_fields'] = set(fields) | {'bgg_id'}
        super().save(*args, **kwargs)

    def toggle_accepted(self):
        self.accepted = not self.accepted
        self.save(update_fields=['accepted'])


class Vote(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE)
    boardgame = models.ForeignKey(
        Boardgame,
        on_delete=models.CASCADE,
        related_name="boardgame_votes"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'boardgame'], name='unique_vote_per_boardgame')
        ]
