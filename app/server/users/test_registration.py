from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import connection, connections
from django.forms.models import model_to_dict
from django.test import RequestFactory, TestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from server.utils.test_helpers import create_transport, create_user, create_user_preferences, create_zosia
from .admin import UserPreferencesInline
from .forms import RegistrationForm, UserPreferencesAdminForm, UserPreferencesForm
from .models import UserFilters, UserPreferences


def registration(user, **values):
    return UserPreferencesForm(user, {
        'contact': 'phone',
        'shirt_size': 'S',
        'shirt_type': 'm',
        'terms_accepted': True,
        **values,
    })


def edit_data(prefs, **changes):
    return {**model_to_dict(prefs), 'revision': RegistrationForm.registration_revision(prefs), **changes}


class TransportCapacityTests(TestCase):
    def setUp(self):
        self.conf = create_zosia(active=True)
        self.bus = create_transport(self.conf, capacity=1)
        self.prefs = create_user_preferences(create_user(0), self.conf, contact='phone')
        self.other = create_user(1)

    def staff_edit(self):
        data = edit_data(self.prefs, transport=self.bus.pk)
        return UserPreferencesAdminForm(data, instance=self.prefs)

    def test_staff_cannot_take_last_seat_after_participant_books_it(self):
        edit = self.staff_edit()
        self.assertTrue(edit.is_valid(), edit.errors)
        signup = registration(self.other, transport=self.bus.pk)
        self.assertTrue(signup.is_valid(), signup.errors)
        signup.call(self.conf, True)
        with self.assertRaisesMessage(ValidationError, 'no free seats'):
            edit.save()
        self.prefs.refresh_from_db()
        self.assertIsNone(self.prefs.transport_id)
        self.assertEqual(self.bus.passengers.count(), 1)

    def test_participant_cannot_take_last_seat_after_staff_books_it(self):
        signup = registration(self.other, transport=self.bus.pk)
        self.assertTrue(signup.is_valid(), signup.errors)
        self.staff_edit().save()
        with self.assertRaisesMessage(ValidationError, 'no free seats'):
            signup.call(self.conf, True)
        self.assertFalse(UserPreferences.objects.filter(user=self.other).exists())

    def test_staff_can_keep_existing_seat_on_full_transport(self):
        self.staff_edit().save()
        self.prefs.refresh_from_db()
        edit = self.staff_edit()
        self.assertTrue(edit.is_valid(), edit.errors)
        self.assertEqual(edit.save().transport_id, self.bus.pk)

    def test_staff_shirt_edit_preserves_concurrent_payment_and_cancellation(self):
        self.prefs.transport = self.bus
        self.prefs.save()
        edit = UserPreferencesAdminForm(edit_data(self.prefs, shirt_size='M'), instance=self.prefs)
        self.assertTrue(edit.is_valid(), edit.errors)
        UserPreferences.objects.filter(pk=self.prefs.pk).update(payment_accepted=True, transport=None)

        saved = edit.save()
        saved.refresh_from_db()
        self.assertTrue(saved.payment_accepted)
        self.assertIsNone(saved.transport_id)
        self.assertEqual(saved.shirt_size, 'M')

    def test_staff_cannot_approve_payment_after_participant_adds_transport(self):
        approval = UserPreferencesAdminForm(edit_data(self.prefs, payment_accepted=True), instance=self.prefs)
        self.assertTrue(approval.is_valid(), approval.errors)
        prefs = UserPreferences.objects.get(pk=self.prefs.pk)
        edit = UserPreferencesForm(prefs.user, edit_data(prefs, transport=self.bus.pk), instance=prefs)
        self.assertTrue(edit.is_valid(), edit.errors)
        edit.call(self.conf, False)

        with self.assertRaisesMessage(ValidationError, 'registration has changed'):
            approval.save()
        self.prefs.refresh_from_db()
        self.assertFalse(self.prefs.payment_accepted)
        self.assertEqual(self.prefs.transport_id, self.bus.pk)

    def test_staff_transport_edit_cannot_change_price_after_concurrent_payment(self):
        edit = self.staff_edit()
        self.assertTrue(edit.is_valid(), edit.errors)
        UserPreferences.objects.filter(pk=self.prefs.pk).update(payment_accepted=True)
        with self.assertRaisesMessage(ValidationError, 'registration has changed'):
            edit.save()
        self.prefs.refresh_from_db()
        self.assertIsNone(self.prefs.transport_id)
        self.assertTrue(self.prefs.payment_accepted)

    def test_participant_shirt_edit_preserves_concurrent_cancellation(self):
        self.prefs.transport = self.bus
        self.prefs.shirt_size = 'S'
        self.prefs.save()
        edit = UserPreferencesForm(self.prefs.user, edit_data(self.prefs, shirt_size='M'), instance=self.prefs)
        self.assertTrue(edit.is_valid(), edit.errors)
        UserPreferences.objects.filter(pk=self.prefs.pk).update(transport=None)
        edit.call(self.conf, False)
        self.prefs.refresh_from_db()
        self.assertIsNone(self.prefs.transport_id)
        self.assertEqual(self.prefs.shirt_size, 'M')

    def test_participant_cannot_rebook_from_page_opened_before_cancellation(self):
        self.prefs.transport = self.bus
        self.prefs.save()
        self.client.force_login(self.prefs.user)
        url = reverse('user_zosia_register')
        data = edit_data(self.prefs, shirt_size='M')
        self.assertContains(self.client.get(url), f'name="revision" value="{data["revision"]}"')
        UserPreferences.objects.filter(pk=self.prefs.pk).update(transport=None)
        response = self.client.post(url, {k: v for k, v in data.items() if v is not None}, follow=True)
        self.assertRedirects(response, url)
        self.assertContains(response, 'registration has changed')
        self.prefs.refresh_from_db()
        self.assertIsNone(self.prefs.transport_id)

        # The served form is usable right away
        data = edit_data(self.prefs, shirt_size='M')
        self.assertContains(response, f'name="revision" value="{data["revision"]}"')
        response = self.client.post(url, {k: v for k, v in data.items() if v is not None})
        self.assertRedirects(response, reverse('accounts_profile'), fetch_redirect_response=False)
        self.prefs.refresh_from_db()
        self.assertEqual(self.prefs.shirt_size, 'M')

    def test_participant_cannot_add_transport_after_payment(self):
        edit = UserPreferencesForm(self.prefs.user, edit_data(self.prefs, transport=self.bus.pk), instance=self.prefs)
        self.assertTrue(edit.is_valid(), edit.errors)
        UserPreferences.objects.filter(pk=self.prefs.pk).update(payment_accepted=True)
        with self.assertRaisesMessage(ValidationError, 'registration has changed'):
            edit.call(self.conf, False)
        self.prefs.refresh_from_db()
        self.assertIsNone(self.prefs.transport_id)
        self.assertTrue(self.prefs.payment_accepted)

    def test_staff_cannot_submit_form_opened_before_payment(self):
        self.client.force_login(create_user(2, is_staff=True))
        url = reverse('user_preferences_edit', args=[self.prefs.pk])
        revision = UserPreferencesAdminForm(instance=self.prefs)['revision'].value()
        self.assertContains(self.client.get(url), f'name="revision" value="{revision}"')
        UserPreferences.objects.filter(pk=self.prefs.pk).update(payment_accepted=True)
        response = self.client.post(url, {
            'revision': revision, 'shirt_size': 'M', 'shirt_type': 'm', 'terms_accepted': True, 'bonus_minutes': 0,
        }, follow=True)
        self.assertRedirects(response, url)
        self.assertContains(response, 'registration has changed')
        self.prefs.refresh_from_db()
        self.assertTrue(self.prefs.payment_accepted)
        revision = UserPreferencesAdminForm(instance=self.prefs)['revision'].value()
        self.assertContains(response, f'name="revision" value="{revision}"')

    def test_inline_locks_parent_before_preferences_and_transport(self):
        request = RequestFactory().post('/')
        request.user = create_user(2, is_superuser=True, is_staff=True)
        parent = UserFilters.objects.get(pk=self.prefs.user_id)
        inline = UserPreferencesInline(UserFilters, admin.site)
        form = inline.get_formset(request, parent).form
        edit = form(edit_data(self.prefs, transport=self.bus.pk), instance=self.prefs)
        with CaptureQueriesContext(connection) as queries:
            self.assertTrue(edit.is_valid(), edit.errors)
        locks = [query['sql'] for query in queries if 'FOR NO KEY UPDATE' in query['sql']]
        self.assertIn('FROM "users_user"', locks[0])
        self.assertIn('FROM "users_userpreferences"', locks[1])
        self.assertIn('FROM "conferences_transport"', locks[2])

    def test_django_admin_rejects_full_transport(self):
        create_user_preferences(self.other, self.conf, transport=self.bus)
        request = RequestFactory().get('/')
        request.user = create_user(2, is_superuser=True, is_staff=True)
        form = admin.site._registry[UserPreferences].get_form(request, self.prefs)
        edit = form(edit_data(self.prefs, transport=self.bus.pk), instance=self.prefs)
        self.assertIn('no free seats', str(edit.errors['transport']))


class RegistrationInlineTests(TestCase):
    def setUp(self):
        request = RequestFactory().post('/')
        request.user = create_user(1, is_superuser=True, is_staff=True)
        self.parent = UserFilters.objects.get(pk=create_user(0).pk)
        self.conf = create_zosia(active=True)
        inline = UserPreferencesInline(UserFilters, admin.site)
        self.formset = inline.get_formset(request, self.parent)

    def submit(self, data, initial):
        prefix = self.formset.get_default_prefix()
        post = {f'{prefix}-TOTAL_FORMS': 1, f'{prefix}-INITIAL_FORMS': initial}
        post.update({f'{prefix}-0-{key}': value for key, value in data.items() if value is not None})
        return self.formset(data=post, instance=self.parent)

    def test_delete_stops_if_payment_accepted_since_page_load(self):
        prefs = create_user_preferences(self.parent, self.conf, contact='phone')
        data = edit_data(prefs, DELETE='on')
        UserPreferences.objects.filter(pk=prefs.pk).update(payment_accepted=True)
        formset = self.submit(data, initial=1)
        self.assertFalse(formset.is_valid())
        self.assertIn('registration has changed', str(formset.non_form_errors()))
        self.assertTrue(UserPreferences.objects.filter(pk=prefs.pk, payment_accepted=True).exists())

    def test_create_rechecks_registration_after_locking_user(self):
        prefs = create_user_preferences(self.parent, self.conf, contact='phone')
        data = model_to_dict(prefs, exclude=['id'])
        # The admin opened an empty inline before the participant registered.
        formset = self.submit(data, initial=0)
        self.assertFalse(formset.is_valid())
        self.assertIn('already registered', str(formset.errors))
        self.assertEqual(UserPreferences.objects.count(), 1)

    def test_create_and_delete_with_current_data(self):
        prefs = UserPreferences(user=self.parent, zosia=self.conf, contact='phone', terms_accepted=True)
        create = self.submit(model_to_dict(prefs), initial=0)
        self.assertTrue(create.is_valid(), create.errors)
        saved, = create.save()
        delete = self.submit(edit_data(saved, DELETE='on'), initial=1)
        self.assertTrue(delete.is_valid(), delete.non_form_errors())
        delete.save()
        self.assertFalse(UserPreferences.objects.exists())


class ConcurrentRegistrationTests(TransactionTestCase):
    def register_together(self, conference, users):
        ready = Barrier(len(users), timeout=10)

        def register(user):
            try:
                form = registration(user, is_student=True)
                self.assertTrue(form.is_valid(), form.errors)
                ready.wait()
                try:
                    return form.call(conference, True).discount_round
                except ValidationError as error:
                    return error.messages[0]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(users)) as pool:
            return list(pool.map(register, users))

    def test_double_submission_creates_one_registration(self):
        conference = create_zosia(active=True, first_discount_limit=1)
        user = create_user(0)
        results = self.register_together(conference, [user, user])
        self.assertCountEqual(results, [1, 'You are already registered for ZOSIA.'])
        self.assertEqual(UserPreferences.objects.count(), 1)

    def test_last_discount_is_allocated_once(self):
        conference = create_zosia(active=True, first_discount_limit=1)
        results = self.register_together(conference, [create_user(0), create_user(1)])
        self.assertCountEqual(results, [1, 0])
