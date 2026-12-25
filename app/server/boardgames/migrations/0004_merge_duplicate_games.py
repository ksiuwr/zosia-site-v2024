import re

from django.db import migrations, models


def merge_duplicate_games(apps, schema_editor):
    alias = schema_editor.connection.alias
    games = apps.get_model('boardgames', 'Boardgame').objects.using(alias)
    votes = apps.get_model('boardgames', 'Vote').objects.using(alias)

    # 0003 assigned legacy IDs both to duplicates and to unrecognizable URLs.
    for game in games.filter(bgg_id__startswith='legacy-').order_by('pk'):
        match = re.search(r'boardgame/([0-9]+)', game.url or '')
        if not match:
            continue
        bgg_id = str(int(match.group(1)))
        if len(bgg_id) > 32:
            continue

        existing = games.filter(bgg_id=bgg_id).first()
        if existing:
            # Keep the accepted proposal, then the oldest, including its owner.
            keep, remove = sorted((existing, game), key=lambda row: (not row.accepted, row.pk))
            voters = votes.filter(boardgame_id=keep.pk).values('user_id')
            votes.filter(boardgame_id=remove.pk).exclude(user_id__in=voters).update(boardgame_id=keep.pk)
            # Only votes already represented on the surviving proposal cascade here.
            remove.delete(using=alias)
            if keep is existing:
                continue

        # The original proposal may have been deleted since 0003.
        games.filter(pk=game.pk).update(bgg_id=bgg_id)


class Migration(migrations.Migration):
    dependencies = [
        ('boardgames', '0003_boardgame_bgg_id_vote_constraints'),
    ]

    operations = [
        migrations.AlterField(
            model_name='boardgame',
            name='bgg_id',
            field=models.CharField(editable=False, max_length=32, unique=True),
        ),
        migrations.RunPython(merge_duplicate_games, migrations.RunPython.noop),
    ]
