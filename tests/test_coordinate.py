import sys
import threading
import unittest
from unittest.mock import Mock, patch

from maintenance.redis import lock_thread
from maintenance.tools import coordinate


class CoordinateTests(unittest.TestCase):
    def test_interrupt_stops_renewal_before_releasing_lock(self):
        with patch.object(lock_thread, 'Lock') as lock_class:
            lock = lock_class.return_value
            renewer = lock_thread.LockThread(lock.__enter__.return_value)
            self.addCleanup(renewer.stop)

            def command():
                self.assertIs(threading.current_thread(), threading.main_thread())
                self.assertTrue(renewer.is_alive())
                raise KeyboardInterrupt

            def release(*args):
                self.assertFalse(renewer.is_alive())

            lock.__exit__.side_effect = release
            with patch.object(lock_thread, 'LockThread', return_value=renewer):
                with self.assertRaises(KeyboardInterrupt):
                    lock_thread.run_with_lock_thread(None, command, 'resource')
            lock.__exit__.assert_called_once()

    def test_renewal_retries_after_a_temporary_failure(self):
        lock = Mock()
        lock.expires_soon.return_value = True
        lock.extend.side_effect = [ConnectionError, True]
        renewer = lock_thread.LockThread(lock)
        with patch.object(renewer._stop_event, 'wait', side_effect=[False, False, True]):
            with self.assertLogs(level='ERROR'):
                renewer.run()
        self.assertEqual(lock.extend.call_count, 2)

    @patch.object(coordinate, 'CoordinateConfigFile')
    @patch.object(coordinate.redis, 'Redis')
    @patch.object(coordinate, 'run_with_lock_thread', side_effect=KeyboardInterrupt)
    def test_cli_exits_with_130_on_interrupt(self, run, redis, config):
        with patch.object(sys, 'argv', ['coordinate', 'resource', 'command']):
            with self.assertRaises(SystemExit) as exit:
                coordinate.main()
        self.assertEqual(exit.exception.code, 130)
