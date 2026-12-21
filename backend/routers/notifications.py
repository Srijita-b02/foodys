from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from database.database import get_db
from models import Notification, User
from schemas.notification import NotificationListResponse, NotificationRead
from utils.auth import get_current_user


router = APIRouter(prefix="/notifications", tags=["Notifications"])


def _visible_to(user_id: int):
    # Older databases may contain retired food-discovery alerts.
    return (Notification.user_id == user_id) & (Notification.type != "matching_donation")


@router.get("/my", response_model=NotificationListResponse)
def list_my_notifications(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    owner = _visible_to(current_user.id)
    # Use one statement so the badge and the list see the same snapshot.
    unread = (
        select(func.count(Notification.id))
        .where(owner, Notification.is_read.is_(False))
        .correlate(None)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Notification, unread.label("unread_count"))
        .where(owner)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(20)
    ).all()
    return NotificationListResponse(
        unread_count=rows[0].unread_count if rows else 0,
        notifications=[notification for notification, _ in rows],
    )


@router.patch("/read-all", status_code=status.HTTP_204_NO_CONTENT)
def mark_all_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    db.execute(
        update(Notification)
        .where(_visible_to(current_user.id), Notification.is_read.is_(False))
        .values(is_read=True)
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{notification_id}/read", response_model=NotificationRead)
def mark_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            _visible_to(current_user.id),
        )
    )
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notification.is_read = True
    result = NotificationRead.model_validate(notification)
    db.commit()
    return result
