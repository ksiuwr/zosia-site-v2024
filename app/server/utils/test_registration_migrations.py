from django.db import connections
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from server.boardgames.models import Boardgame, Vote
from server.users.models import UserPreferences
from server.utils.sites import use_site
from server.utils.test_helpers import create_user, create_user_preferences, create_zosia


class RegistrationMigrationTests(TransactionTestCase):
    databases = {'default', 'leosia'}

    def migrate(self, targets):
        executor = MigrationExecutor(connections['leosia'])
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def test_previous_revision_can_write_after_migration(self):
        # During deployment the previous model knows only the URL, not bgg_id.
        executor = MigrationExecutor(connections['leosia'])
        old = executor.loader.project_state([('boardgames', '0002_relations')]).apps
        OldGame = old.get_model('boardgames', 'Boardgame')
        with use_site('leosia'):
            user = create_user(0)
            game = OldGame.objects.create(user_id=user.pk, name='Game', url='https://boardgamegeek.com/boardgame/013')
            self.assertEqual(Boardgame.objects.get(pk=game.pk).bgg_id, '13')
            game.url = 'https://boardgamegeek.com/boardgame/27'
            game.save()
            self.assertEqual(Boardgame.objects.get(pk=game.pk).bgg_id, '27')

    def test_migrating_leosia_from_default_site_preserves_zosia(self):
        before = [('boardgames', '0002_relations'), ('users', '0003_userpreferences_vegan')]
        after = [('boardgames', '0004_merge_duplicate_games'),
                 ('users', '0004_unique_user_preferences_per_zosia')]
        apps = self.migrate(before)
        self.addCleanup(self.migrate, after)
        Game = apps.get_model('boardgames', 'Boardgame')
        OldVote = apps.get_model('boardgames', 'Vote')

        # Use matching primary keys so a write routed to the default site corrupts real rows.
        user = create_user(0)
        prefs = create_user_preferences(user, create_zosia(), pk=1, payment_accepted=True)
        game = Boardgame.objects.create(pk=1, user=user, name='Go', url='https://boardgamegeek.com/boardgame/188')
        vote = Vote.objects.create(pk=4, user=user, boardgame=game)

        with use_site('leosia'):
            first, second = create_user(0), create_user(1)
            conference = create_zosia()
            create_user_preferences(first, conference, pk=1)
            create_user_preferences(first, conference, pk=2, payment_accepted=True)
            create_user_preferences(second, conference, pk=3)
            create_user_preferences(second, conference, pk=4)
            for pk, number, owner, accepted in [(1, '013', first, False), (2, '13', second, True),
                                                (3, '13', first, True), (4, 'unknown', first, False),
                                                (5, '99', first, False), (6, '099', second, False)]:
                Game.objects.create(pk=pk, name='Game', user_id=owner.pk, accepted=accepted,
                                    url=f'https://boardgamegeek.com/boardgame/{number}')
            OldVote.objects.create(pk=1, boardgame_id=1, user_id=first.pk)
            OldVote.objects.create(pk=2, boardgame_id=2, user_id=first.pk)
            OldVote.objects.create(pk=3, boardgame_id=3, user_id=second.pk)
            OldVote.objects.create(pk=4, boardgame_id=3, user_id=second.pk)

        # Equivalent to migrate --database=leosia without the migrate_sites wrapper.
        # Exercise the upgrade from the original PR, which left legacy duplicates.
        self.migrate([('boardgames', '0003_boardgame_bgg_id_vote_constraints'), after[1]])
        Boardgame.objects.using('leosia').filter(pk=5).delete()
        self.migrate(after)
        self.assertTrue(UserPreferences.objects.filter(pk=prefs.pk, payment_accepted=True).exists())
        self.assertTrue(Vote.objects.filter(pk=vote.pk).exists())
        game.refresh_from_db()
        self.assertEqual(game.bgg_id, '188')

        with use_site('leosia'):
            self.assertCountEqual(UserPreferences.objects.values_list('pk', flat=True), [2, 3])
            self.assertCountEqual(Boardgame.objects.values_list('pk', 'bgg_id'),
                                  [(2, '13'), (4, 'legacy-4'), (6, '99')])
            self.assertCountEqual(Vote.objects.values_list('user_id', 'boardgame_id'),
                                  [(first.pk, 2), (second.pk, 2)])
