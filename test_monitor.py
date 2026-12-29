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
        self.assertEqual([s.strip() for s in qml.splitlines() if "tooltipText:" in s and not any(k in s for k in ('tooltipText: strings.t("hint")', 'tooltipText: strings.t("close")', 'tooltipText: strings.t("force")'))],
                         ['tooltipText: "PureStats v1.7.0"'])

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


class TestDisk(unittest.TestCase):
    def test_rates(self):
        first = {'a': (100, 100), 'b': (200, 200)}
        last = {'a': (1124, 0), 'b': (200, 2248), 'new': (9000, 9000)}
        self.assertEqual(monitor.rates(first, last, .5), [1, 2])
        self.assertEqual(monitor.rates({}, last, .5), [None, None])


class TestViews(unittest.TestCase):
    def test_uptime(self):
        self.assertAlmostEqual(monitor.sample('plugins')['uptime'],
                               time.clock_gettime(time.CLOCK_BOOTTIME), delta=2)

    def test_services_partial_failure(self):
        units = 'postgresql.service loaded active running PostgreSQL database server\n'
        with patch('monitor.subprocess.check_output', side_effect=[units, OSError()]):
            rows, errors = monitor.services()
        self.assertEqual(errors, ['user'])
        self.assertEqual(rows[0]['name'], 'postgresql')
        self.assertEqual(rows[0]['status'], 'system')

    def test_background_exclusions(self):
        with subprocess.Popen(['sleep', '3']) as child:
            try:
                self.assertIn(child.pid, set(monitor.background_pids([])))
                pids = set(monitor.background_pids([dict(pid=child.pid)]))
                self.assertTrue(pids.isdisjoint({child.pid, monitor.os.getpid()}))
            finally:
                child.terminate()

    def test_configured_plugins(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp, patch.object(monitor.Path, 'home', return_value=monitor.Path(tmp)):
            base = monitor.Path.home() / '.config/omarchy'
            plugin = base / 'plugins/example'
            plugin.mkdir(parents=True)
            (plugin / 'manifest.json').write_text('{"id":"a.widget","name":"Example"}')
            (base / 'shell.json').write_text('{"bar":{"layout":{"left":[{"id":"a.widget"},"a.widget"]}}}')
            self.assertEqual([r['name'] for r in monitor.plugins()], ['Example'])

    def test_process_actions(self):
        for action, expected in [('terminate', -15), ('kill', -9)]:
            with subprocess.Popen(['sleep', '5']) as child, patch('monitor.clients', return_value=[]) as windows:
                key = f'{child.pid}:{monitor.process(child.pid)[0]}'
                with self.assertRaises(ValueError):
                    monitor.act(action, key + '0')
                windows.return_value = [dict(pid=child.pid)]
                with self.assertRaises(ValueError):
                    monitor.act(action, key)
                windows.return_value = []
                monitor.act(action, key)
                self.assertEqual(child.wait(timeout=2), expected)

    def test_service_identity(self):
        key = 'user:demo.service'
        with patch('monitor.services', return_value=([dict(key=key)], [])), patch('monitor.subprocess.run') as run:
            with self.assertRaises(ValueError):
                monitor.act('restart', 'system:demo.service')
            run.assert_not_called()
            monitor.act('restart', key)
            self.assertIn('--user', run.call_args.args[0])
            self.assertEqual(run.call_args.args[0][-3:], ['try-restart', '--', 'demo.service'])

    def test_service_usage(self):
        user = f'/user.slice/user@{monitor.os.getuid()}.service/app.slice/'
        self.assertIsNone(monitor.service_key(user + 'terminal.scope'))
        self.assertEqual(monitor.service_key(user + 'demo.service'), 'user:demo.service')
        self.assertEqual(monitor.service_key('/system.slice/demo.service'), 'system:demo.service')
        units = [dict(key='user:demo.service'), dict(key='system:demo.service')]
        rows = [dict(service='system:demo.service', cpu=2, rss=50),
                dict(service='system:demo.service', cpu=3, rss=20)]
        monitor.service_usage(units, rows)
        self.assertNotIn('cpu', units[0])
        self.assertEqual((units[1]['cpu'], units[1]['rss']), (5, 70))

    def test_global_unique_pid(self):
        pid = monitor.os.getpid()
        windows = [{'pid': pid, 'class': 'Demo'}] * 2
        with patch('monitor.clients', return_value=windows), patch('monitor.os.getpid', return_value=-1):
            rows = [r for r in monitor.sample('all')['rows'] if r['pid'] == pid]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['name'], 'Demo')
