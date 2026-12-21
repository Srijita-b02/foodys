from sqlalchemy import text

from database.database import engine


def update_location_schema():
    with engine.begin() as connection:
        connection.execute(text("""
            ALTER TABLE deliveries
                ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION,
                ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION,
                ADD COLUMN IF NOT EXISTS location_at TIMESTAMPTZ
        """))


if __name__ == "__main__":
    update_location_schema()
