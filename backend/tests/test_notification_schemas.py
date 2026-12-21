import unittest
from datetime import datetime, timezone

from pydantic import ValidationError

from models import Notification
from schemas.notification import NotificationListResponse


class NotificationSchemaTests(unittest.TestCase):
    def test_recent_notifications_and_total_unread(self):
        row = Notification(
            id=1, user_id=7, type="donation_reserved", title="Reserved",
            message="Rice reserved", donation_id=3, is_read=False,
            created_at=datetime(2026, 12, 21, tzinfo=timezone.utc),
        )
        response = NotificationListResponse(unread_count=25, notifications=[row])
        data = response.model_dump(mode="json")
        self.assertEqual(data["unread_count"], 25)
        item, = data["notifications"]
        self.assertNotIn("user_id", item)
        self.assertEqual(item["donation_id"], 3)
        self.assertIsNone(item["delivery_id"])
        self.assertFalse(item["is_read"])
        self.assertEqual(item["created_at"], "2026-12-21T00:00:00Z")

    def test_negative_unread_count_is_invalid(self):
        with self.assertRaises(ValidationError):
            NotificationListResponse(unread_count=-1, notifications=[])
