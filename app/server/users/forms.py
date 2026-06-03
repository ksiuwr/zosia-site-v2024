import hashlib
import json

from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm, UsernameField
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.contrib.sites.shortcuts import get_current_site
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _
from django.db import transaction
from django.forms.models import construct_instance, model_to_dict

from server.conferences.models import Transport, Zosia
from .actions import SendActivationEmail, SendEmailToAll
from .models import Organization, User, UserPreferences
from server.utils.constants import PAYMENT_GROUPS
from server.utils.sites import get_site, get_site_database, site_atomic

GROUPS = (
    ('pick', 'Pick users'),
    ('all_users', 'All users'),
    ('staff', 'Staff'),
    ('active', 'Active'),
    ('inactive', "Haven't activated their account yet"),
    ('registered', 'Registered to zosia'),
    ('paid', 'Paid for zosia'),
    ('not_paid', "Didn't pay for zosia"),
)


class MailForm(forms.Form):
    subject = forms.CharField()
    text = forms.CharField(widget=forms.Textarea)
    select_groups = forms.ChoiceField(choices=GROUPS, initial=GROUPS[0][0])
    pick = forms.ModelMultipleChoiceField(
        queryset=User.objects.all(), to_field_name="email", required=False)
    all_users = forms.ModelMultipleChoiceField(
        queryset=User.objects.all(), to_field_name="email", required=False)
    staff = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(is_staff=True),
        to_field_name="email", required=False)
    active = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(is_active=True),
        to_field_name="email", required=False)
    inactive = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(is_active=False),
        to_field_name="email", required=False)
    registered = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(preferences__isnull=False).distinct(),
        to_field_name="email", required=False)
    paid = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(preferences__payment_accepted=True).distinct(),
        to_field_name="email", required=False)
    not_paid = forms.ModelMultipleChoiceField(
        queryset=User.objects.filter(preferences__payment_accepted=False).distinct(),
        to_field_name="email", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["all_users"].initial = (
            User.objects.all().values_list('email', flat=True)
        )
        self.fields["staff"].initial = (
            User.objects.filter(is_staff=True).values_list('email', flat=True)
        )
        self.fields["active"].initial = (
            User.objects.filter(is_active=True).values_list('email', flat=True)
        )
        self.fields["inactive"].initial = (
            User.objects.filter(is_active=False).values_list('email', flat=True)
        )
        self.fields["registered"].initial = (
            User.objects.filter(preferences__isnull=False).distinct()
                .values_list('email', flat=True)
        )
        self.fields["paid"].initial = (
            User.objects.filter(preferences__payment_accepted=True).distinct()
                .values_list('email', flat=True)
        )
        self.fields["not_paid"].initial = (
            User.objects.filter(preferences__payment_accepted=False).distinct()
                .values_list('email', flat=True)
        )

    def receivers(self):
        return self.cleaned_data[self.cleaned_data["select_groups"]]

    def send_mail(self):
        users = self.receivers()
        SendEmailToAll(users=users).call(
            self.cleaned_data['subject'],
            self.cleaned_data['text']
        )
        print(users)


class UserAuthenticationForm(AuthenticationForm):
    username = UsernameField(widget=forms.EmailInput(attrs={"autofocus": True}))


class UserForm(UserCreationForm):
    privacy_consent = forms.BooleanField(required=True)

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        label = 'I agree to the Privacy Policy'
        help_text = f'<a href="{reverse("privacy_policy")}" target="_blank" class="link">Read full Privacy Policy</a>'
        self.fields['privacy_consent'].label = mark_safe(label)
        self.fields['privacy_consent'].help_text = mark_safe(help_text)

    # Without the activation email the account can't be activated and its email
    # can't sign up again, so the user is rolled back if sending fails
    @site_atomic
    def save(self, request):
        user = super().save(commit=False)
        user.is_active = False
        user.save()

        SendActivationEmail(
            user=user,
            site=get_current_site(request),
            token_generator=default_token_generator,
            use_https=request.is_secure(),
        ).call()

        self.user = user
        return user


class DeletePersonalDataForm(forms.Form):
    confirmation = forms.CharField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['confirmation'].label = \
            _("Type %(site)s to confirm") % {'site': get_site()['name']}

    def clean_confirmation(self):
        confirmation = self.cleaned_data['confirmation']

        if confirmation != get_site()['name']:
            raise forms.ValidationError(_("This is not the name of this site"))

        return confirmation


class EditUserForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name']


class OrganizationForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = ['name', 'accepted']


def check_transport_capacity(transport_id, previous_transport_id):
    """Call inside the transaction that saves the registration, after locking its row."""
    if transport_id is None or transport_id == previous_transport_id:
        return

    transport = Transport.objects.select_for_update(no_key=True).filter(pk=transport_id).first()
    if transport is None or transport.passengers.count() >= transport.capacity:
        raise forms.ValidationError(_("Selected transport has no free seats left."), code='invalid')


class RegistrationForm(forms.ModelForm):
    # POST reconstructs the form from a fresh instance. Detect edits made since
    # the page was opened, before Django computes changed_data against that instance.
    revision = forms.CharField(widget=forms.HiddenInput, required=False)
    stale_message = _("This registration has changed. Reload the page before editing.")
    # Set once an edit was rejected, the view then has to serve a fresh form
    is_stale = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial['revision'] = self.registration_revision(self.instance)

    @staticmethod
    def registration_revision(instance):
        data = json.dumps(model_to_dict(instance), sort_keys=True)
        return hashlib.sha256(data.encode()).hexdigest()

    def reject_stale(self):
        self.is_stale = True
        raise forms.ValidationError(self.stale_message)

    def clean(self):
        data = super().clean()
        if data.get('revision') != self.initial.get('revision', ''):
            self.reject_stale()
        return data

    def check_locked_revision(self, current):
        if current is None or self.cleaned_data.get('revision') != self.registration_revision(current):
            self.reject_stale()


class UserPreferencesWithTransportForm(RegistrationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['transport'].queryset = self.transport_queryset(kwargs.get('instance'))

    def transport_queryset(self, instance=None):
        zosia = instance.zosia if instance else Zosia.objects.find_active()
        return Transport.objects.find_available(zosia, passenger=instance)

    def apply_fields(self, preferences, fields):
        previous_transport_id = preferences.transport_id
        construct_instance(self, preferences, fields=fields)
        check_transport_capacity(preferences.transport_id, previous_transport_id)


class UserPreferencesForm(UserPreferencesWithTransportForm):
    terms_accepted = forms.BooleanField(required=True)
    discount_offer_round = forms.CharField(required=False, widget=forms.HiddenInput)

    use_required_attribute = False

    # NOTE: In hindsight, this sucks.
    # Forget about this whitelist after adding fields
    # and weird stuff happens when someone tries to update preferences.
    CAN_CHANGE_AFTER_PAYMENT_ACCEPTED = ['contact', 'shirt_size', 'shirt_type']

    class Meta:
        model = UserPreferences
        fields = [
            'is_student',
            'student_number',
            'organization',
            'transport',
            'transport_baggage',
            'dinner_day_1',
            'accommodation_day_1',
            'breakfast_day_2',
            'dinner_day_2',
            'accommodation_day_2',
            'breakfast_day_3',
            'dinner_day_3',
            'accommodation_day_3',
            'breakfast_day_4',
            'contact',
            'information',
            'vegetarian',
            'vegan',
            'shirt_size',
            'shirt_type',
            'terms_accepted'
        ]

    def __init__(self, user, *args, **kwargs):
        discount_offer_round = kwargs.pop('discount_offer_round', 0)
        super().__init__(*args, **kwargs)
        self.user = user
        self.set_discount_offer_round(discount_offer_round)
        self.fields['is_student'].label = "I am a student under 25 and I have a valid Student ID card."

        self.fields['transport_baggage'].label = "I want to have my baggage transferred."

        terms_help_text = f'<a href="{reverse("terms_and_conditions")}" class="link">Read full Terms & Conditions here</a>.'
        self.fields["terms_accepted"].label = f'I agree to Terms & Conditions of {get_site()["name"]}.'
        self.fields["terms_accepted"].help_text = mark_safe(terms_help_text)
        self.fields["terms_accepted"].error_messages = \
            {'required': "You have to accept Terms & Conditions."}

        self.fields['organization'].queryset = Organization.objects.order_by("-accepted", "name")

    def set_discount_offer_round(self, discount_offer_round, update_bound_data=False):
        signed_discount_offer_round = signing.dumps(discount_offer_round)
        self.fields['discount_offer_round'].initial = signed_discount_offer_round

        if self.is_bound and update_bound_data:
            data = self.data.copy()
            data['discount_offer_round'] = signed_discount_offer_round
            self.data = data

    def get_discount_offer_round(self):
        return signing.loads(self.cleaned_data['discount_offer_round'])

    def clean_discount_offer_round(self):
        discount_offer_round = self.cleaned_data['discount_offer_round']
        if not discount_offer_round:
            return signing.dumps(0)

        try:
            signing.loads(discount_offer_round)
        except signing.BadSignature:
            raise forms.ValidationError(_("Invalid discount offer. Please refresh the page and try again."))

        return discount_offer_round

    def call(self, zosia, first_call, offered_discount_round=None):
        with transaction.atomic(using=get_site_database()):
            User.objects.select_for_update(no_key=True).get(pk=self.user.pk)
            # Work on the current row, not on the instance the view loaded before taking the lock,
            # so that fields changed by admins in the meantime (e.g. payment) are kept
            user_preferences = UserPreferences.objects.select_for_update(no_key=True) \
                .filter(zosia=zosia, user=self.user).first()

            if first_call and user_preferences is not None:
                raise forms.ValidationError(
                    _("You are already registered for %(site)s.") % {'site': get_site()['name']})

            if not first_call and (user_preferences is None or user_preferences.pk != self.instance.pk):
                raise forms.ValidationError(_("Your registration has been removed in the meantime."))

            if user_preferences is None:
                user_preferences = UserPreferences(user=self.user, zosia=zosia)

            # Replay only the user's edits. In particular, a shirt change must
            # never rebook transport that staff cancelled during validation.
            fields = [name for name in self.Meta.fields if not self.fields[name].disabled]
            if not first_call:
                fields = [name for name in fields if name in self.changed_data]
                if set(fields).difference(self.CAN_CHANGE_AFTER_PAYMENT_ACCEPTED):
                    self.check_locked_revision(user_preferences)
                    if user_preferences.payment_accepted:
                        self.reject_stale()
            self.apply_fields(user_preferences, fields)

            if first_call:
                if user_preferences.is_student:
                    # Serializes the students' registrations, so no discount round goes over its limit
                    zosia = Zosia.objects.select_for_update(no_key=True).get(pk=zosia.pk)
                    user_preferences.discount_round = UserPreferences.get_current_discount_round(zosia)
                    if offered_discount_round not in (None, user_preferences.discount_round):
                        raise forms.ValidationError(
                            _("Discount availability has changed. "
                              "Please review the updated price and submit again."))

                user_preferences.save()
            else:
                user_preferences.save(update_fields=fields)

        return user_preferences

    def clean(self):
        cleaned_data = super().clean()

        def _pays_for(d):
            return cleaned_data.get(d, False)

        if (_pays_for('accommodation_day_1') and _pays_for('accommodation_day_3')
                and not _pays_for('accommodation_day_2')):
            self.add_error(
                        'accommodation_day_2',
                        forms.ValidationError(
                            _("When choosing the other days, this one must also be chosen. Please check `%(accomm)s`"),
                            code='invalid',
                            params={'accomm': self.fields['accommodation_day_2'].label}
                        )
                    )

        for accommodation, meals in PAYMENT_GROUPS.items():
            for m in meals.values():
                if _pays_for(m) and not _pays_for(accommodation):
                    self.add_error(
                        m,
                        forms.ValidationError(
                            _("You need to check `%(accomm)s` before you can check `%(meal)s`"),
                            code='invalid',
                            params={'accomm': self.fields[accommodation].label,
                                    'meal': self.fields[m].label}
                        )
                    )

            # TODO: this is the hotfix for ZOSIA 2024 agreement
            if _pays_for(accommodation) and not _pays_for(meals["breakfast"]):
                self.add_error(
                    meals['breakfast'],
                    forms.ValidationError(
                        _("This year breakfast is required (its price is included in accommodation price). Please check `%(meal)s`"),
                        code='invalid',
                        params={'accomm': self.fields[accommodation].label,
                                'meal': self.fields[meals['breakfast']].label}
                    )
                )

            if _pays_for(accommodation) and not _pays_for(meals["dinner"]):
                self.add_error(
                    meals['dinner'],
                    forms.ValidationError(
                        _("This year dinner is required (its price is included in accommodation price). Please check `%(meal)s`"),
                        code='invalid',
                        params={'accomm': self.fields[accommodation].label,
                                'meal': self.fields[meals['dinner']].label}
                    )
                )

    def disable(self):
        for field in self.Meta.fields:
            if field not in self.CAN_CHANGE_AFTER_PAYMENT_ACCEPTED:
                self.fields[field].disabled = True


class UserPreferencesAdminForm(UserPreferencesWithTransportForm):
    class Meta:
        model = UserPreferences
        exclude = [
            'user',
            'zosia',
            'organization',
            'accommodation_day_1',
            'dinner_day_1',
            'accommodation_day_2',
            'dinner_day_2',
            'breakfast_day_2',
            'accommodation_day_3',
            'dinner_day_3',
            'breakfast_day_3',
            'breakfast_day_4',
            'vegetarian',
            'vegan',
            'discount_round'
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['contact'].disabled = True

    @site_atomic
    def save(self, commit=True):
        instance = super().save(commit=False)
        if not commit:
            return instance

        current = UserPreferences.objects.select_for_update(no_key=True).filter(pk=instance.pk).first()
        if current is None:
            raise forms.ValidationError(_("This registration has been removed in the meantime."))

        # Preserve unrelated writes that committed between validation and the row lock.
        fields = [name for name in self.changed_data if name != 'revision']
        # A payment and the options that determine its amount must agree,
        # whichever of the two edits obtains the row lock first.
        if {'payment_accepted', 'transport', 'transport_baggage', 'is_student'}.intersection(fields):
            self.check_locked_revision(current)
        self.apply_fields(current, fields)
        current.save(update_fields=fields)
        self.instance = current
        return current
