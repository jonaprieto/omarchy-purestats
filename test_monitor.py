import subprocess
import time
import unittest
from unittest.mock import patch
import monitor


class TestMonitor(unittest.TestCase):
    def test_markup(self):
        title = '<img src="https://example.invalid">'
        with patch('monitor.clients', return_value=[dict(pid=monitor.os.getpid(), title=title,
                address='0x123', stableId='1', **{'class':title})]):
            row = monitor.sample()['rows'][0]
            self.assertEqual(row['title'], title)
            self.assertEqual(row['name'], title)
        qml = monitor.Path('BarWidget.qml').read_text()
        self.assertIn('textFormat: Text.PlainText', qml)
        self.assertEqual([s.strip() for s in qml.splitlines() if 'tooltipText:' in s],
                         ['tooltipText: "PureArch v1.1.0"'])

    def test_disposable_windows(self):
        for action in ['close', 'force']:
            with subprocess.Popen(['foot', '--app-id=purearch-test', 'sleep', '12']) as child:
                time.sleep(.7)
                row = next(r for r in monitor.sample()['rows'] if r['pid'] == child.pid)
                with self.assertRaises(ValueError):
                    monitor.act(action, row['key'] + '0')
                self.assertIsNone(child.poll())
                monitor.act(action, row['key'])
                result = child.wait(timeout=3)
                if action == 'force':
                    self.assertEqual(result, -9)

class TestCache(unittest.TestCase):
    def test_file_cache_only(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            group = monitor.Path(tmp)
            monitor.reclaim(group)
            self.assertEqual((group / 'memory.reclaim').read_text(), '536870912 swappiness=0')
