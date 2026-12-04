"""Idempotent default data seeding for a fresh database."""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.models.setting import Setting

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS = {
    "automation_enabled": "false",
    "gathering_interval_minutes": "60",
}


def seed_defaults(db: Session) -> None:
    """Insert default settings only when they do not exist yet."""
    created = 0
    for key, value in DEFAULT_SETTINGS.items():
        exists = (
            db.query(Setting)
            .filter(Setting.setting_key == key)
            .first()
        )
        if exists:
            continue
        db.add(Setting(setting_key=key, setting_value=value))
        created += 1

    if created:
        db.commit()
        logger.info("Seeded %d default setting(s).", created)
    else:
        logger.info("Default settings already present.")


def main() -> None:
    from app.database.session import SessionLocal

    db = SessionLocal()
    try:
        seed_defaults(db)
    finally:
        db.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
