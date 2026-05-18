from __future__ import annotations

import signal
from threading import Event

from app.automation.scheduler import start_scheduler_from_settings
from app.config import get_settings
from app.db.session import init_db


def main() -> None:
    settings = get_settings()
    init_db()
    scheduler = start_scheduler_from_settings()
    stop_event = Event()

    def stop(*_args):
        stop_event.set()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    print(
        "Autonomous scheduler started for users: "
        f"{', '.join(settings.scheduler_user_ids)}"
    )
    try:
        stop_event.wait()
    finally:
        scheduler.shutdown(wait=False)
        print("Autonomous scheduler stopped.")


if __name__ == "__main__":
    main()
