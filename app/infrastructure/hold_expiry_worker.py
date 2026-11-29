"""Periodic cleanup for the single-process demonstration application."""

import logging
from threading import Event, Thread


class HoldExpiryWorker:
    def __init__(self, booking_manager, interval_seconds=30):
        if interval_seconds <= 0:
            raise ValueError("Expiry interval must be positive")
        self._manager = booking_manager
        self._interval = interval_seconds
        self._stop = Event()
        self._thread = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = Thread(target=self._run, name="booking-hold-expiry", daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop.wait(self._interval):
            try:
                self._manager.release_expired_holds()
            except Exception:
                logging.getLogger(__name__).exception("Hold expiry check failed")

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None
