from django.shortcuts import get_object_or_404
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from server.rooms.models import Room
from server.utils.sites import site_atomic


class BaseRoomSerializer(serializers.ModelSerializer):
    beds_single = serializers.IntegerField(min_value=0, max_value=42)
    beds_double = serializers.IntegerField(min_value=0, max_value=42)
    available_beds_single = serializers.IntegerField(min_value=0, max_value=42)
    available_beds_double = serializers.IntegerField(min_value=0, max_value=42)

    class Meta:
        model = Room
        fields = ("id", "name", "description", "hidden", "beds_single", "beds_double",
                  "available_beds_single", "available_beds_double", "lock", "members")

    @staticmethod
    def validate_capacity(room, data):
        single = data.get("beds_single", room.beds_single)
        double = data.get("beds_double", room.beds_double)
        available_single = data.get("available_beds_single", room.available_beds_single)
        available_double = data.get("available_beds_double", room.available_beds_double)

        if available_single > single + double:
            raise serializers.ValidationError(
                _("Available single beds cannot exceed real single beds plus double beds")
            )

        double_as_single = max(0, available_single - single)
        if available_double > double - double_as_single:
            raise serializers.ValidationError(
                _("Available double beds cannot exceed real double beds minus double-as-single beds")
            )

        if room.pk and available_single + 2 * available_double < room.members_count:
            raise serializers.ValidationError(_("Available beds must exceed already joined members"))

    def validate(self, data):
        self.validate_capacity(self.instance or Room(), data)
        return data

    @site_atomic
    def update(self, instance, validated_data):
        # A join or another partial edit may have committed since is_valid().
        room = get_object_or_404(Room.objects.select_for_update(no_key=True), pk=instance.pk)
        self.validate_capacity(room, validated_data)
        for attr, value in validated_data.items():
            setattr(room, attr, value)
        room.save(update_fields=list(validated_data))
        return room
