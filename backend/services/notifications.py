"""Stage notifications in the transaction owned by the calling workflow."""

from sqlalchemy.orm import Session

from models import Deliveries, FoodRequest, Notification


def create_notification(
    db: Session,
    *,
    user_id: int,
    event_type: str,
    title: str,
    message: str,
    donation_id: int | None = None,
    request_id: int | None = None,
    delivery_id: int | None = None,
) -> Notification:
    notification = Notification(
        user_id=user_id,
        type=event_type,
        title=title,
        message=message,
        donation_id=donation_id,
        request_id=request_id,
        delivery_id=delivery_id,
    )
    db.add(notification)
    return notification


def notify_delivery_event(db: Session, delivery: Deliveries) -> Notification:
    """Call once on assignment or a successful status transition."""
    if delivery.id is None:
        # The new match and delivery need IDs before we can link the message.
        db.flush()
    if delivery.id is None:
        raise ValueError("Add the delivery to the session before notifying.")

    match = delivery.match
    donation = match.donation
    member = delivery.assigned_ngo_member
    food = f"{match.allocated_quantity} {donation.unit} of {donation.food_name}"
    recipient = donation.donor_id

    if delivery.status == "assigned" and match.request_id is not None:
        # One donor response also assigns the pickup to the requesting member.
        recipient = delivery.assigned_ngo_member_id
        event_type = "request_accepted"
        title = "New pickup for your request"
        message = f"A donor offered {food}. Open Deliveries for pickup details."
    elif delivery.status == "assigned":
        event_type = "donation_reserved"
        title = "Donation reserved"
        message = f"{member.organization_name or member.name} reserved {food}."
    elif delivery.status == "picked_up":
        event_type = "picked_up"
        title = "Food collected"
        message = f"{member.name} collected {food}."
    elif delivery.status == "in_transit":
        event_type = "in_transit"
        title = "Delivery started"
        message = f"{member.name} is delivering {food}."
    elif delivery.status == "delivered":
        event_type = "delivered"
        title = "Delivery completed"
        message = f"{member.name} delivered {food}."
    else:
        raise ValueError(f"Unsupported delivery event: {delivery.status}")

    return create_notification(
        db,
        user_id=recipient,
        event_type=event_type,
        title=title,
        message=message,
        donation_id=donation.id,
        request_id=match.request_id,
        delivery_id=delivery.id,
    )


def notify_request_fulfilled(db: Session, request: FoodRequest) -> Notification:
    """Call only when the request first transitions to fulfilled."""
    if request.status != "fulfilled":
        raise ValueError("The request is still incomplete.")
    return create_notification(
        db,
        user_id=request.ngo_id,
        event_type="request_fulfilled",
        title="Request fulfilled",
        message=f"Your request for {request.quantity} {request.unit} of {request.food_name} is complete.",
        request_id=request.id,
    )
