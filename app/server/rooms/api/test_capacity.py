from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase

from server.rooms.api.v1.serializers import RoomSerializer as RoomSerializerV1
from server.rooms.api.v2.serializers import RoomSerializer as RoomSerializerV2
from server.rooms.models import Room
from server.rooms.test_helpers import create_room
from server.utils.test_helpers import create_user


class DeletedRoomTests(APITestCase):
    def test_room_deleted_between_lookup_and_lock_returns_404(self):
        staff = create_user(0, is_staff=True)
        self.client.force_authenticate(user=staff)
        room = create_room(1, capacity=2)
        Room.objects.filter(pk=room.pk).delete()
        for version, endpoint in [('v1', 'rooms_api_join'), ('v2', 'rooms_api2_member')]:
            with self.subTest(version=version):
                # The view already fetched the room before the delete committed.
                with patch(f'server.rooms.api.{version}.views.get_object_or_404', return_value=room):
                    response = self.client.post(reverse(endpoint, args=[room.pk]), {'user': staff.pk})
                self.assertEqual(response.status_code, 404)


class RoomCapacityTests(TestCase):
    def test_join_after_validation_prevents_shrinking_room(self):
        for index, serializer in enumerate((RoomSerializerV1, RoomSerializerV2)):
            with self.subTest(serializer=serializer):
                room = create_room(index, capacity=1)
                edit = serializer(room, data={'available_beds_single': 0}, partial=True)
                self.assertTrue(edit.is_valid())
                Room.objects.get(pk=room.pk).join(create_user(index))
                with self.assertRaises(ValidationError):
                    edit.save()
                room.refresh_from_db()
                self.assertEqual(room.capacity, 1)
                self.assertEqual(room.members_count, 1)

    def test_two_valid_partial_edits_cannot_combine_into_invalid_bed_counts(self):
        for serializer in (RoomSerializerV1, RoomSerializerV2):
            with self.subTest(serializer=serializer):
                room = create_room(1, capacity=2, available_beds_single=1)
                first = serializer(room, data={'beds_single': 1}, partial=True)
                second = serializer(Room.objects.get(pk=room.pk), data={'available_beds_single': 2}, partial=True)
                self.assertTrue(first.is_valid())
                self.assertTrue(second.is_valid())
                first.save()
                with self.assertRaises(ValidationError):
                    second.save()
                room.refresh_from_db()
                self.assertEqual((room.beds_single, room.available_beds_single), (1, 1))
