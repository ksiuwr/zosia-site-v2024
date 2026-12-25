import json

from django.contrib import admin
from django.contrib.messages import get_messages
from django.test import RequestFactory, TestCase
from django.urls import reverse

from server.utils.test_helpers import create_user, create_user_preferences, create_zosia
from .models import Boardgame, Vote


class VoteReplacementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = create_user(0)
        create_user_preferences(cls.user, create_zosia(active=True), payment_accepted=True)
        cls.games = [
            Boardgame.objects.create(user=cls.user, name=str(pk), url=f'https://boardgamegeek.com/boardgame/{pk}')
            for pk in range(1, 4)
        ]
        Vote.objects.create(user=cls.user, boardgame=cls.games[0])

    def setUp(self):
        self.client.force_login(self.user)

    def submit(self, ids):
        return self.client.post(reverse('vote_edit'), {'new_ids': json.dumps(ids)})

    def test_removed_selection_preserves_previous_votes(self):
        old, selected, removed = self.games
        ids = [selected.pk, removed.pk]
        removed.delete()
        response = self.submit(ids)
        self.assertRedirects(response, reverse('boardgames_vote'), fetch_redirect_response=False)
        self.assertIn('removed', str(next(iter(get_messages(response.wsgi_request)))))
        self.assertEqual(Vote.objects.get(user=self.user).boardgame, old)

    def test_replace_and_explicit_reset(self):
        self.submit([self.games[1].pk])
        self.assertEqual(Vote.objects.get(user=self.user).boardgame, self.games[1])
        self.submit([])
        self.assertFalse(Vote.objects.filter(user=self.user).exists())

    def test_invalid_selection_does_not_reset_votes(self):
        for value in ('', 'null', '{}', '[true]'):
            with self.subTest(value=value):
                response = self.client.post(reverse('vote_edit'), {'new_ids': value})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(Vote.objects.get(user=self.user).boardgame, self.games[0])


class BoardgameAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = create_user(0, is_staff=True, is_superuser=True)

    def form(self, number, instance=None):
        request = RequestFactory().get('/')
        request.user = self.user
        form = admin.site._registry[Boardgame].get_form(request, instance)
        return form(data={
            'name': 'Game',
            'url': f'https://boardgamegeek.com/boardgame/{number}/game',
            'user': self.user.pk,
        }, instance=instance)

    def test_derives_id_on_add_and_edit(self):
        form = self.form('013')
        self.assertNotIn('bgg_id', form.fields)
        self.assertTrue(form.is_valid(), form.errors)
        game = form.save()
        self.assertEqual(game.bgg_id, '13')
        edit = self.form('27', game)
        self.assertTrue(edit.is_valid(), edit.errors)
        edit.save()
        game.refresh_from_db()
        self.assertEqual(game.bgg_id, '27')

    def test_duplicate_and_invalid_ids_are_url_errors(self):
        self.form('13').save()
        other = self.form('14').save()
        for number in ('013', 'invalid', '9' * 33):
            with self.subTest(number=number):
                self.assertIn('url', self.form(number, other).errors)

    def test_partial_url_save_updates_id(self):
        game = Boardgame.objects.create(user=self.user, name='Game', url='https://boardgamegeek.com/boardgame/13')
        self.assertEqual(game.bgg_id, '13')
        game.url = 'https://boardgamegeek.com/boardgame/014'
        game.save(update_fields=['url'])
        game.refresh_from_db()
        self.assertEqual(game.bgg_id, '14')
