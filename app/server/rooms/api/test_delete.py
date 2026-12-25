import time
from concurrent.futures import ThreadPoolExecutor

from django.db import connection, connections, transaction
from django.test import TransactionTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from server.rooms.models import Room
from server.rooms.test_helpers import create_room
from server.utils.test_helpers import create_user


def wait_until_blocked(request, timeout=10):
    """Wait until the request running in another thread waits for a lock held by this one."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and not request.done():
        with connection.cursor() as cursor:
            cursor.execute("SELECT EXISTS (SELECT 1 FROM pg_locks"
                           " WHERE NOT granted AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))")
            if cursor.fetchone()[0]:
                return
        time.sleep(0.01)
    raise AssertionError("The request did not wait for the lock")


class ConcurrentRoomDeleteTests(TransactionTestCase):
    def delete_room(self, staff, url):
        try:
            client = APIClient(raise_request_exception=False)
            client.force_authenticate(user=staff)
            return client.delete(url).status_code
        finally:
            connections.close_all()

    def test_room_can_be_deleted_while_member_leaves(self):
        staff = create_user(0, is_staff=True)
        user = create_user(1)
        for index, endpoint in enumerate(('rooms_api_detail', 'rooms_api2_detail')):
            with self.subTest(endpoint=endpoint), ThreadPoolExecutor(max_workers=1) as pool:
                room = create_room(index, capacity=2)
                room.join(user)
                with transaction.atomic():
                    # Holds the room, like any other operation on it that is in progress
                    room.set_hidden(False)
                    delete = pool.submit(self.delete_room, staff, reverse(endpoint, args=[room.pk]))
                    wait_until_blocked(delete)
                    room.leave(user)
                self.assertEqual(delete.result(timeout=10), 204)
                self.assertFalse(Room.objects.filter(pk=room.pk).exists())
                self.assertFalse(user.room_of_user.exists())
