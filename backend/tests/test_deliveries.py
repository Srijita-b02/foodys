from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from database.database import Base
from models.deliveries import Deliveries
from models.donation import Donation
from models.food_request import FoodRequest
from models.match import Match
from models.user import User
from models.notification import Notification
from services.notifications import notify_delivery_event, notify_request_fulfilled
from routers.donations import list_my_donation_allocations
from routers.deliveries import (
    get_deliveries, update_location,
    list_my_delivery_details,
    list_my_deliveries,
    update_deliveries_status,
)
from schemas.deliveries import DeliveriesStatusUpdate, LocationUpdate


class DeliveriesTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")

        @event.listens_for(self.engine, "connect")
        def enable_sqlite_foreign_keys(dbapi_connection, connection_record):
            del connection_record
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(self.engine)
        # Match the production SessionLocal configuration so aggregate status
        # recalculation cannot rely on SQLAlchemy's automatic flush behavior.
        self.Session = sessionmaker(bind=self.engine, autoflush=False)
        self.db = self.Session()

        self.donor = User(
            name="Donor",
            email="deliveries-donor@example.com",
            password_hash="test-hash",
            phone="9876543210",
            role="donor",
            donor_type="individual",
            location="Vellore",
        )
        self.ngo = User(
            name="Assigned NGO Member",
            organization_name="Hope Foundation",
            email="deliveries-ngo@example.com",
            password_hash="test-hash",
            phone="9876543211",
            role="ngo",
            location="Vellore",
        )
        self.other_ngo = User(
            name="Other NGO Member",
            organization_name="Care Foundation",
            email="deliveries-other-ngo@example.com",
            password_hash="test-hash",
            phone="9876543212",
            role="ngo",
            location="Katpadi",
        )
        self.db.add_all([self.donor, self.ngo, self.other_ngo])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def create_donation(self, quantity=100):
        now = datetime.now(timezone.utc)
        donation = Donation(
            donor_id=self.donor.id,
            food_name="Vegetable rice",
            category="Cooked",
            quantity=quantity,
            unit="meals",
            prepared_at=now,
            expiry_time=now + timedelta(hours=6),
            pickup_address="Vellore",
            status="available",
        )
        self.db.add(donation)
        self.db.commit()
        return donation

    def create_request(self, quantity=100):
        now = datetime.now(timezone.utc)
        request = FoodRequest(
            ngo_id=self.ngo.id,
            food_name="Cooked meals",
            category="Cooked",
            quantity=quantity,
            unit="meals",
            location="Vellore",
            needed_before=now + timedelta(hours=5),
            status="open",
        )
        self.db.add(request)
        self.db.commit()
        return request

    def create_match_and_deliveries(
        self,
        allocated_quantity=25,
        request_id=None,
        donation_quantity=100,
    ):
        donation = self.create_donation(donation_quantity)
        match = Match(
            donation_id=donation.id,
            request_id=request_id,
            ngo_id=self.ngo.id,
            allocated_quantity=allocated_quantity,
            status="active",
        )
        self.db.add(match)
        self.db.commit()

        deliveries = Deliveries(
            match_id=match.id,
            assigned_ngo_member_id=self.ngo.id,
            status="assigned",
        )
        self.db.add(deliveries)
        self.db.commit()
        return donation, match, deliveries

    def test_notification_for_new_reservation_uses_allocated_quantity(self):
        donation, match, delivery = self.create_match_and_deliveries()
        self.db.delete(delivery)
        self.db.flush()
        new_delivery = Deliveries(match_id=match.id, assigned_ngo_member_id=self.ngo.id)
        self.db.add(new_delivery)
        notice = notify_delivery_event(self.db, new_delivery)
        self.db.commit()
        self.assertEqual(notice.delivery_id, new_delivery.id)
        self.assertEqual(notice.donation_id, donation.id)
        self.assertEqual(notice.user_id, self.donor.id)
        self.assertEqual(notice.type, "donation_reserved")
        self.assertIn("25 meals", notice.message)
        self.assertIn(self.ngo.organization_name, notice.message)

    def test_notification_rolls_back_with_pickup(self):
        _, _, delivery = self.create_match_and_deliveries()
        delivery.status = "picked_up"
        notify_delivery_event(self.db, delivery)
        self.db.flush()
        self.assertIsNotNone(self.db.scalar(select(Notification)))
        self.db.rollback()
        self.assertEqual(delivery.status, "assigned")
        self.assertIsNone(self.db.scalar(select(Notification)))

    def test_notification_for_request_and_delivery_progress(self):
        request = self.create_request(quantity=25)
        _, _, delivery = self.create_match_and_deliveries(request_id=request.id)
        response = notify_delivery_event(self.db, delivery)
        self.assertEqual(response.user_id, self.ngo.id)
        self.assertEqual(response.request_id, request.id)
        self.assertEqual(response.type, "request_accepted")
        self.db.flush()
        self.assertEqual(self.db.scalars(select(Notification)).all(), [response])
        with self.assertRaises(ValueError):
            notify_request_fulfilled(self.db, request)
        for status in ("picked_up", "in_transit", "delivered"):
            delivery.status = status
            notice = notify_delivery_event(self.db, delivery)
            self.assertEqual(notice.user_id, self.donor.id)
            self.assertEqual(notice.type, status)
        request.status = "fulfilled"
        completed = notify_request_fulfilled(self.db, request)
        self.assertEqual(completed.user_id, self.ngo.id)
        self.assertEqual(completed.type, "request_fulfilled")

    def test_location_is_private_temporary_and_only_in_transit(self):
        _, _, delivery = self.create_match_and_deliveries()
        point = LocationUpdate(latitude=0, longitude=78.5)

        def share(payload):
            update_location(delivery.id, payload, self.db, self.ngo)

        def visible():
            return list_my_donation_allocations(self.db, self.donor)[0].latitude

        with self.assertRaises(HTTPException) as error:
            share(point)
        self.assertEqual(error.exception.status_code, 409)
        delivery.status = "in_transit"
        self.db.commit()
        with self.assertRaises(HTTPException) as error:
            update_location(delivery.id, point, self.db, self.other_ngo)
        self.assertEqual(error.exception.status_code, 403)
        share(point)
        share(point)
        self.assertEqual(visible(), 0)
        self.assertEqual(self.db.query(Notification).count(), 1)
        self.assertEqual(list_my_donation_allocations(self.db, self.other_ngo), [])
        delivery.location_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        self.db.commit()
        self.assertIsNone(visible())
        share(None)
        self.assertIsNone(delivery.latitude)
        share(point)
        update_deliveries_status(delivery.id, DeliveriesStatusUpdate(status="delivered"),
                                 self.db, self.ngo)
        self.assertIsNone(visible())
        self.assertIsNone(delivery.location_at)
        self.assertIsNone(delivery.longitude)
        with self.assertRaises(HTTPException):
            share(point)

    def test_one_match_creates_only_one_deliveries(self):
        donation, match, deliveries = self.create_match_and_deliveries()

        duplicate = Deliveries(
            match_id=match.id,
            assigned_ngo_member_id=self.ngo.id,
        )
        self.db.add(duplicate)

        with self.assertRaises(IntegrityError):
            self.db.commit()

        self.db.rollback()
        self.assertEqual(
            self.db.query(Deliveries).filter(Deliveries.match_id == match.id).count(),
            1,
        )
        self.assertEqual(deliveries.match_id, match.id)

    def test_duplicate_match_id_is_rejected(self):
        _, match, _ = self.create_match_and_deliveries()

        duplicate = Deliveries(
            match_id=match.id,
            assigned_ngo_member_id=self.ngo.id,
        )
        self.db.add(duplicate)

        with self.assertRaises(IntegrityError):
            self.db.commit()

        self.db.rollback()

    def test_assigned_ngo_can_view_own_deliveries(self):
        _, _, deliveries = self.create_match_and_deliveries()

        result = get_deliveries(deliveries.id, self.db, self.ngo)

        self.assertEqual(result.id, deliveries.id)

        results = list_my_deliveries(self.db, self.ngo)
        self.assertEqual([item.id for item in results], [deliveries.id])

    def test_delivery_details_use_multi_table_join(self):
        donation, match, deliveries = self.create_match_and_deliveries(
            allocated_quantity=25,
        )

        results = list_my_delivery_details(self.db, self.ngo)

        self.assertEqual(len(results), 1)
        details = results[0]
        self.assertEqual(details.id, deliveries.id)
        self.assertEqual(details.match_id, match.id)
        self.assertEqual(details.donation_id, donation.id)
        self.assertEqual(details.food_name, donation.food_name)
        self.assertEqual(details.allocated_quantity, 25)
        self.assertEqual(details.donor_name, self.donor.name)
        self.assertEqual(details.organization_name, self.ngo.organization_name)
        self.assertEqual(details.destination_location, self.ngo.location)

    def test_unrelated_ngo_cannot_update_deliveries(self):
        _, _, deliveries = self.create_match_and_deliveries()

        with self.assertRaises(HTTPException) as context:
            update_deliveries_status(
                deliveries.id,
                DeliveriesStatusUpdate(status="picked_up"),
                self.db,
                self.other_ngo,
            )

        self.assertEqual(context.exception.status_code, 403)

    def test_donor_cannot_update_deliveries(self):
        _, _, deliveries = self.create_match_and_deliveries()

        with self.assertRaises(HTTPException) as context:
            update_deliveries_status(
                deliveries.id,
                DeliveriesStatusUpdate(status="picked_up"),
                self.db,
                self.donor,
            )

        self.assertEqual(context.exception.status_code, 403)

    def test_assigned_to_picked_up_succeeds_and_sets_pickup_time(self):
        _, _, deliveries = self.create_match_and_deliveries()
        self.assertIsNotNone(deliveries.assigned_at)
        self.assertIsNone(deliveries.pickup_time)

        update_deliveries_status(
            deliveries.id,
            DeliveriesStatusUpdate(status="picked_up"),
            self.db,
            self.ngo,
        )

        self.db.refresh(deliveries)
        self.assertEqual(deliveries.status, "picked_up")
        self.assertIsNotNone(deliveries.pickup_time)

    def test_picked_up_to_in_transit_succeeds(self):
        _, _, deliveries = self.create_match_and_deliveries()
        update_deliveries_status(
            deliveries.id,
            DeliveriesStatusUpdate(status="picked_up"),
            self.db,
            self.ngo,
        )
        update_deliveries_status(
            deliveries.id,
            DeliveriesStatusUpdate(status="in_transit"),
            self.db,
            self.ngo,
        )

        self.db.refresh(deliveries)
        self.assertEqual(deliveries.status, "in_transit")

    def test_donor_sees_assigned_member_before_pickup(self):
        donation, _, _ = self.create_match_and_deliveries()
        allocation, = list_my_donation_allocations(self.db, self.donor)
        self.assertEqual(allocation.food_name, donation.food_name)
        self.assertEqual(allocation.ngo_member_name, self.ngo.name)
        self.assertEqual(allocation.organization_name, self.ngo.organization_name)
        self.assertIsNone(allocation.pickup_time)

    def test_in_transit_to_delivered_succeeds_and_sets_delivery_time(self):
        _, match, deliveries = self.create_match_and_deliveries()
        update_deliveries_status(
            deliveries.id,
            DeliveriesStatusUpdate(status="picked_up"),
            self.db,
            self.ngo,
        )
        update_deliveries_status(
            deliveries.id,
            DeliveriesStatusUpdate(status="in_transit"),
            self.db,
            self.ngo,
        )

        update_deliveries_status(
            deliveries.id,
            DeliveriesStatusUpdate(status="delivered"),
            self.db,
            self.ngo,
        )

        self.db.refresh(deliveries)
        self.db.refresh(match)
        self.assertEqual(deliveries.status, "delivered")
        self.assertIsNotNone(deliveries.delivery_time)
        self.assertEqual(match.status, "completed")

    def test_skipped_transitions_fail(self):
        _, _, deliveries = self.create_match_and_deliveries()

        with self.assertRaises(HTTPException) as context:
            update_deliveries_status(
                deliveries.id,
                DeliveriesStatusUpdate(status="in_transit"),
                self.db,
                self.ngo,
            )

        self.assertEqual(context.exception.status_code, 409)

    def test_backward_transitions_fail(self):
        _, _, deliveries = self.create_match_and_deliveries()

        update_deliveries_status(
            deliveries.id,
            DeliveriesStatusUpdate(status="picked_up"),
            self.db,
            self.ngo,
        )

        with self.assertRaises(HTTPException) as context:
            update_deliveries_status(
                deliveries.id,
                DeliveriesStatusUpdate(status="assigned"),
                self.db,
                self.ngo,
            )

        self.assertEqual(context.exception.status_code, 409)

    def test_missing_deliveries_returns_404(self):
        with self.assertRaises(HTTPException) as context:
            get_deliveries(999999, self.db, self.ngo)

        self.assertEqual(context.exception.status_code, 404)

    def test_partial_match_does_not_complete_donation_or_request(self):
        donation = self.create_donation(quantity=100)
        request = self.create_request(quantity=100)

        match = Match(
            donation_id=donation.id,
            request_id=request.id,
            ngo_id=self.ngo.id,
            allocated_quantity=40,
            status="active",
        )
        self.db.add(match)
        self.db.commit()

        deliveries = Deliveries(
            match_id=match.id,
            assigned_ngo_member_id=self.ngo.id,
        )
        self.db.add(deliveries)
        self.db.commit()

        for target in ("picked_up", "in_transit", "delivered"):
            update_deliveries_status(
                deliveries.id,
                DeliveriesStatusUpdate(status=target),
                self.db,
                self.ngo,
            )

        self.db.refresh(donation)
        self.db.refresh(request)
        self.assertEqual(donation.status, "available")
        self.assertEqual(request.status, "open")

    def test_completing_all_allocated_quantity_updates_donation_to_delivered(self):
        donation = self.create_donation(quantity=100)

        matches = []
        for quantity in (40, 60):
            match = Match(
                donation_id=donation.id,
                request_id=None,
                ngo_id=self.ngo.id,
                allocated_quantity=quantity,
                status="active",
            )
            self.db.add(match)
            self.db.flush()
            self.db.add(
                Deliveries(
                    match_id=match.id,
                    assigned_ngo_member_id=self.ngo.id,
                )
            )
            matches.append(match)
        self.db.commit()

        for match in matches:
            deliveries = self.db.scalar(
                select(Deliveries).where(Deliveries.match_id == match.id)
            )
            for target in ("picked_up", "in_transit", "delivered"):
                update_deliveries_status(
                    deliveries.id,
                    DeliveriesStatusUpdate(status=target),
                    self.db,
                    self.ngo,
                )

        self.db.refresh(donation)
        self.assertEqual(donation.status, "delivered")

    def test_completing_full_requested_quantity_updates_request_to_fulfilled(self):
        donation = self.create_donation(quantity=100)
        request = self.create_request(quantity=100)

        matches = []
        for quantity in (30, 70):
            match = Match(
                donation_id=donation.id,
                request_id=request.id,
                ngo_id=self.ngo.id,
                allocated_quantity=quantity,
                status="active",
            )
            self.db.add(match)
            self.db.flush()
            self.db.add(
                Deliveries(
                    match_id=match.id,
                    assigned_ngo_member_id=self.ngo.id,
                )
            )
            matches.append(match)
        self.db.commit()

        for match in matches:
            deliveries = self.db.scalar(
                select(Deliveries).where(Deliveries.match_id == match.id)
            )
            for target in ("picked_up", "in_transit", "delivered"):
                update_deliveries_status(
                    deliveries.id,
                    DeliveriesStatusUpdate(status=target),
                    self.db,
                    self.ngo,
                )

            notices = self.db.scalars(
                select(Notification).where(Notification.delivery_id == deliveries.id)
                .order_by(Notification.id)
            ).all()
            self.assertEqual([n.type for n in notices], ["picked_up", "in_transit", "delivered"])
            self.assertTrue(all(n.user_id == self.donor.id for n in notices))
            fulfilled = self.db.scalars(
                select(Notification).where(Notification.type == "request_fulfilled")
            ).all()
            if match == matches[0]:
                self.assertEqual(fulfilled, [])
            else:
                self.assertEqual([n.user_id for n in fulfilled], [self.ngo.id])
                self.assertEqual(fulfilled[0].request_id, request.id)

        self.db.refresh(request)
        self.assertEqual(request.status, "fulfilled")

    def test_forced_failure_rolls_back_deliveries_match_donation_and_request(self):
        donation = self.create_donation(quantity=50)
        request = self.create_request(quantity=50)
        match = Match(
            donation_id=donation.id,
            request_id=request.id,
            ngo_id=self.ngo.id,
            allocated_quantity=50,
            status="active",
        )
        self.db.add(match)
        self.db.commit()

        deliveries = Deliveries(
            match_id=match.id,
            assigned_ngo_member_id=self.ngo.id,
            status="in_transit",
        )
        self.db.add(deliveries)
        self.db.commit()

        with patch(
            "routers.deliveries._recalculate_food_request",
            side_effect=RuntimeError("forced failure"),
        ):
            with self.assertRaises(RuntimeError):
                update_deliveries_status(
                    deliveries.id,
                    DeliveriesStatusUpdate(status="delivered"),
                    self.db,
                    self.ngo,
                )

        self.db.refresh(deliveries)
        self.db.refresh(match)
        self.db.refresh(donation)
        self.db.refresh(request)

        self.assertEqual(deliveries.status, "in_transit")
        self.assertIsNone(deliveries.delivery_time)
        self.assertEqual(match.status, "active")
        self.assertEqual(donation.status, "available")
        self.assertEqual(request.status, "open")

    def test_notification_failure_rolls_back_completion_and_fulfillment(self):
        request = self.create_request(quantity=25)
        _, _, delivery = self.create_match_and_deliveries(request_id=request.id)
        delivery.status = "in_transit"
        self.db.commit()
        with patch("routers.deliveries.notify_delivery_event", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                update_deliveries_status(
                    delivery.id, DeliveriesStatusUpdate(status="delivered"), self.db, self.ngo
                )
        self.assertEqual(delivery.status, "in_transit")
        self.assertEqual(request.status, "open")
        self.assertIsNone(self.db.scalar(select(Notification)))

    def test_stale_status_update_cannot_succeed_twice(self):
        _, _, deliveries = self.create_match_and_deliveries()

        first = update_deliveries_status(
            deliveries.id,
            DeliveriesStatusUpdate(status="picked_up"),
            self.db,
            self.ngo,
        )
        self.assertEqual(first.status, "picked_up")

        with self.assertRaises(HTTPException) as context:
            update_deliveries_status(
                deliveries.id,
                DeliveriesStatusUpdate(status="picked_up"),
                self.db,
                self.ngo,
            )

        self.assertEqual(context.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
