import json
import unittest
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from models import Notification, User
from routers import deliveries, donations, matches, notifications
from utils.auth import create_access_token


class NotificationApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        engine = create_engine(
            "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
        )
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)

        def test_db():
            with Session(engine) as db:
                yield db

        self.app = FastAPI()
        for module in (notifications, donations, matches, deliveries):
            self.app.include_router(module.router)
        self.engine = engine
        self.app.dependency_overrides[get_db] = test_db
        with Session(engine) as db:
            for i in (1, 2):
                db.add(User(
                    id=i, name="Member", email=f"user{i}@example.com",
                    password_hash="test", phone=f"987654321{i}", location="Vellore",
                    role="donor" if i == 1 else "ngo",
                    donor_type="individual" if i == 1 else None,
                    organization_name=None if i == 1 else "Hope",
                ))
            db.flush()
            for i in range(1, 24):
                db.add(Notification(
                    id=i, user_id=1 if i <= 22 else 2, type="reserved",
                    title="Reserved", message="Rice", is_read=i == 22,
                    created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                ))
            db.commit()

    async def request(self, path, user=1, method=None, data=None):
        """Exercise FastAPI routing, bearer authentication and serialization via ASGI."""
        headers = [(b"content-type", b"application/json")]
        if user is not None:
            token = create_access_token(user)
            headers.append((b"authorization", f"Bearer {token}".encode()))
        events = []

        async def receive():
            return {"type": "http.request", "body": json.dumps(data).encode()}

        async def send(event):
            events.append(event)

        await self.app({
            "type": "http", "method": method or ("GET" if path == "my" else "PATCH"),
            "path": path if path.startswith("/") else "/notifications/" + path, "query_string": b"", "headers": headers,
        }, receive, send)
        body = b"".join(event.get("body", b"") for event in events)
        return events[0]["status"], json.loads(body) if body else None

    async def test_delivery_events_reach_donor_bell(self):
        with Session(self.engine) as db:
            db.query(Notification).delete()
            db.add(Notification(user_id=2, type="matching_donation", title="Old", message="Rice"))
            db.commit()
        now = datetime.now(timezone.utc)
        status, donation = await self.request("/donations", 1, "POST", {
            "food_name": "Rice", "category": "Cooked meal", "quantity": 10,
            "unit": "kg", "pickup_address": "Vellore", "prepared_at": now.isoformat(),
            "expiry_time": (now + timedelta(hours=4)).isoformat(),
        })
        self.assertEqual(status, 201, donation)
        empty = (200, {"notifications": [], "unread_count": 0})
        self.assertEqual(await self.request("my", 1), empty)
        self.assertEqual(await self.request("my", 2), empty)
        status, match = await self.request("/matches/reserve", 2, "POST", {
            "donation_id": donation["id"], "allocated_quantity": 5,
        })
        self.assertEqual(status, 201, match)
        _, feed = await self.request("my")
        self.assertEqual(feed["unread_count"], 1)
        notice, = feed["notifications"]
        self.assertEqual(notice["type"], "donation_reserved")
        self.assertEqual(notice["donation_id"], donation["id"])
        delivery_id = notice["delivery_id"]
        for count, target in enumerate(("picked_up", "in_transit", "delivered"), 2):
            status, result = await self.request(
                f"/deliveries/{delivery_id}/status", 2, "PATCH", {"status": target}
            )
            self.assertEqual(status, 200, result)
            _, feed = await self.request("my")
            self.assertEqual(feed["unread_count"], count)
            self.assertEqual(feed["notifications"][0]["type"], target)
            self.assertEqual(feed["notifications"][0]["delivery_id"], delivery_id)
        self.assertEqual(await self.request("my", 2), empty)

    async def test_badge_counts_older_messages_and_list_breaks_timestamp_ties(self):
        status, data = await self.request("my")
        self.assertEqual(status, 200)
        self.assertEqual(data["unread_count"], 21)
        self.assertEqual([row["id"] for row in data["notifications"]], list(range(22, 2, -1)))

    async def test_read_one_twice_and_read_all(self):
        for _ in range(2):
            status, item = await self.request("21/read")
            self.assertEqual(status, 200)
            self.assertTrue(item["is_read"])
        self.assertEqual((await self.request("my"))[1]["unread_count"], 20)
        self.assertEqual(await self.request("read-all"), (204, None))
        self.assertEqual((await self.request("my"))[1]["unread_count"], 0)
        self.assertEqual((await self.request("my", 2))[1]["unread_count"], 1)

    async def test_authentication_and_owner_checks(self):
        for path in ("my", "21/read", "read-all"):
            self.assertEqual((await self.request(path, None))[0], 401)
        for path in ("23/read", "999/read"):
            self.assertEqual((await self.request(path))[0], 404)
        self.assertEqual((await self.request("my", 2))[1]["unread_count"], 1)
