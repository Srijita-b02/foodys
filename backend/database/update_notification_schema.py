"""Create the notification table and indexes on an existing Foodys database."""

from database.database import engine
from models import Notification


def update_notification_schema():
    Notification.__table__.create(bind=engine, checkfirst=True)


if __name__ == "__main__":
    update_notification_schema()
