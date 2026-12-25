import re

from django.db import migrations, models


def populate_bgg_ids(apps, schema_editor):
    Boardgame = apps.get_model('boardgames', 'Boardgame')
    seen = set()

    for boardgame in Boardgame.objects.using(schema_editor.connection.alias).order_by('pk'):
        match = re.search(r'boardgame/([0-9]+)', boardgame.url or '')
        bgg_id = str(int(match.group(1))) if match else None

        if not bgg_id or len(bgg_id) > 32 or bgg_id in seen:
            bgg_id = f'legacy-{boardgame.pk}'

        seen.add(bgg_id)
        boardgame.bgg_id = bgg_id
        boardgame.save(using=schema_editor.connection.alias, update_fields=['bgg_id'])


def deduplicate_votes(apps, schema_editor):
    Vote = apps.get_model('boardgames', 'Vote')
    seen = set()

    for vote in Vote.objects.using(schema_editor.connection.alias).order_by('pk'):
        key = (vote.user_id, vote.boardgame_id)
        if key in seen:
            vote.delete(using=schema_editor.connection.alias)
        else:
            seen.add(key)


class Migration(migrations.Migration):

    dependencies = [
        ('boardgames', '0002_relations'),
    ]

    operations = [
        migrations.AddField(
            model_name='boardgame',
            name='bgg_id',
            field=models.CharField(blank=True, max_length=32, null=True),
        ),
        migrations.RunPython(populate_bgg_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='boardgame',
            name='bgg_id',
            field=models.CharField(max_length=32, unique=True),
        ),
        # deploy.sh migrates while the previous revision is still serving.
        # Keep its inserts and URL edits compatible until that revision retires.
        migrations.RunSQL(
            sql="""
                CREATE FUNCTION boardgames_fill_bgg_id() RETURNS trigger AS $$
                DECLARE
                    game_id text;
                BEGIN
                    IF TG_OP = 'UPDATE' AND NEW.url = OLD.url THEN
                        RETURN NEW;
                    END IF;
                    game_id := substring(NEW.url FROM 'boardgame/([0-9]+)')::numeric::text;
                    NEW.bgg_id := CASE WHEN length(game_id) <= 32 THEN game_id
                                       ELSE 'legacy-' || NEW.id END;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;
                CREATE TRIGGER boardgames_fill_bgg_id
                BEFORE INSERT OR UPDATE OF url ON boardgames_boardgame
                FOR EACH ROW EXECUTE FUNCTION boardgames_fill_bgg_id();
            """,
            reverse_sql="""
                DROP TRIGGER boardgames_fill_bgg_id ON boardgames_boardgame;
                DROP FUNCTION boardgames_fill_bgg_id();
            """,
        ),
        migrations.RunPython(deduplicate_votes, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='vote',
            constraint=models.UniqueConstraint(
                fields=('user', 'boardgame'),
                name='unique_vote_per_boardgame',
            ),
        ),
    ]
