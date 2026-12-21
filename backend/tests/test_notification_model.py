import unittest
from unittest.mock import patch

from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError

from database.database import Base
from database import update_notification_schema as migration
from models import Notification, User


class NotificationModelTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys = ON")
            Base.metadata.create_all(conn, tables=[
                table for table in Base.metadata.sorted_tables
                if table is not Notification.__table__
            ])
            conn.execute(User.__table__.insert(), dict(
                id=1, name="Donor", email="donor@example.com", password_hash="test",
                phone="9876543210", role="donor", donor_type="individual", location="Vellore",
            ))
        with patch.object(migration, "engine", self.engine):
            migration.update_notification_schema()
        self.table = Notification.__table__
        self.values = dict(user_id=1, type="reserved", title="Reserved", message="Rice reserved")

    def test_repeat_update_preserves_unread_message(self):
        with self.engine.begin() as conn:
            conn.execute(self.table.insert(), self.values)
        with patch.object(migration, "engine", self.engine):
            migration.update_notification_schema()
        with self.engine.begin() as conn:
            row = conn.execute(select(self.table)).one()
            self.assertFalse(row.is_read)
            self.assertIsNotNone(row.created_at)
            self.assertEqual(row.message, self.values["message"])
            conn.execute(User.__table__.delete())
            self.assertIsNone(conn.execute(select(self.table)).first())

    def test_foreign_keys(self):
        keys = inspect(self.engine).get_foreign_keys("notifications")
        self.assertEqual({key["referred_table"] for key in keys
                          if key["options"]["ondelete"] == "SET NULL"},
                         {"donations", "food_requests", "deliveries"})
        for field in ("user_id", "donation_id", "request_id", "delivery_id"):
            with self.subTest(field=field), self.assertRaises(IntegrityError):
                with self.engine.begin() as conn:
                    conn.execute(self.table.insert(), {**self.values, field: 999})
