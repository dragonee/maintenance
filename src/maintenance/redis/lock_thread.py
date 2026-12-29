import logging

from ..threading import StoppableThread
from .lock import Lock


class LockThread(StoppableThread):
    def __init__(self, lock, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.lock = lock

    def run(self):
        while not self._stop_event.wait(1):
            try:
                if self.lock.expires_soon():
                    self.lock.extend()
            except Exception:
                # Keep retrying as the previous thread supervisor did.
                logging.exception("Could not renew lock, retrying")


def run_with_lock_thread(r, func, name):
    with Lock(r, name) as lock:
        renewer = LockThread(lock)
        try:
            renewer.start()
            # Let the command handle Ctrl-C in the main thread.
            func()
        finally:
            renewer.stop()
            if renewer.is_alive():
                renewer.join()
