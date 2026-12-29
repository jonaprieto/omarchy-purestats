import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time


def clients():
    data = subprocess.check_output(['hyprctl', '-j', 'clients'], timeout=2)
    if len(data) > 4_000_000:
        raise ValueError("Too many windows")
    return [w for w in json.loads(data) if w['mapped']][:512]


def process(pid):
    fields = Path(f'/proc/{pid}/stat').read_text(errors='replace').rsplit(')', 1)[1].split()
    return (fields[19], int(fields[11]) + int(fields[12]),
            int(fields[21]) * os.sysconf('SC_PAGE_SIZE') / 2**20, fields[0])


def identity(w, start):
    return f"{w['address']}:{w['stableId']}:{w['pid']}:{start}"


def manageable(pid, name):
    return (pid > 1 and pid not in (os.getpid(), os.getppid())
            and name.lower() not in {'systemd', 'hyprland', 'quickshell', 'qs', 'omarchy-shell'})


def signal_background(action, key):
    pid_text, start = key.split(':')
    pid = int(pid_text)
    fd = os.pidfd_open(pid)
    try:
        path = Path(f'/proc/{pid}')
        name = (path / 'comm').read_text(errors='replace').rstrip()
        if (not manageable(pid, name) or path.stat().st_uid != os.getuid()
                or process(pid)[0] != start or any(w['pid'] == pid for w in clients())):
            raise ValueError('Process changed or protected')
        sig = {'terminate': signal.SIGTERM, 'kill': signal.SIGKILL}[action]
        signal.pidfd_send_signal(fd, sig)
    finally:
        os.close(fd)


def restart_service(key):
    scope, unit = key.split(':', 1)
    if scope not in ('user', 'system') or not any(r['key'] == key for r in services()[0]):
        raise ValueError('Service no longer running')
    subprocess.run(['systemctl', '--' + scope, '--no-ask-password', 'try-restart', '--', unit],
                   check=True, timeout=90)


def act(action, key):
    if action in ('terminate', 'kill'):
        return signal_background(action, key)
    if action == 'restart':
        return restart_service(key)
    for w in clients():
        pid = int(w['pid'])
        if pid <= 1 or not re.fullmatch('0x[0-9a-f]+', w['address']):
            continue
        if not key.startswith(w['address'] + ':'):
            continue
        fd = os.pidfd_open(pid)
        try:
            if identity(w, process(pid)[0]) != key:
                break
            if action == 'close':
                cmd = 'hl.dsp.window.close({ window = "address:%s" })' % w['address']
                if subprocess.check_output(['hyprctl', 'dispatch', cmd], timeout=2).strip() != b'ok':
                    raise RuntimeError('Close failed')
            elif action == 'force' and pid != os.getppid() and Path(f'/proc/{pid}').owner() == Path.home().owner():
                signal.pidfd_send_signal(fd, signal.SIGKILL)
            else:
                raise ValueError('Invalid action')
            return
        finally:
            os.close(fd)
    raise ValueError('Window changed')


def app_slice():
    uid = os.getuid()
    return Path(f'/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service/app.slice')


def reclaim(group, amount=512 * 2**20):
    # File-backed pages only. Never retry with a policy that allows swapping.
    try:
        (group / 'memory.reclaim').write_text(f'{amount} swappiness=0')
    except BlockingIOError:
        pass  # EAGAIN means the kernel reclaimed less than requested.


def cpu():
    ticks = list(map(int, Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    return sum(ticks), ticks[3] + ticks[4]


def gpu_load():
    cards = []
    for card in sorted(Path('/sys/class/drm').glob('card[0-9]*')):
        if not re.fullmatch('card[0-9]+', card.name):
            continue
        device = card / 'device'
        busy = device / 'gpu_busy_percent'
        if not busy.exists():
            continue
        value = None
        asleep = False
        try:
            power = device / 'power/runtime_status'
            asleep = power.exists() and power.read_text().strip() == 'suspended'
            if not asleep:
                value = min(100, max(0, int(busy.read_text())))
        except (OSError, ValueError):
            pass
        cards.append(dict(id=int(card.name[4:]), load=value, asleep=asleep))
    return cards


def counters():
    disks = {}
    for line in Path('/proc/diskstats').read_text().splitlines():
        fields = line.split()
        if re.fullmatch(r'(nvme[0-9]+n[0-9]+|[svh]d[a-z]+|mmcblk[0-9]+)', fields[2]):
            disks[fields[2]] = (int(fields[5]), int(fields[9]))
    return disks


def rates(first, last, seconds):
    # Linux diskstats reports 512-byte sectors, even on 4K devices.
    common = first.keys() & last.keys()
    if not common or seconds <= 0:
        return [None, None]
    return [sum(max(0, last[k][i] - first[k][i]) for k in common)
            / 2048 / seconds for i in (0, 1)]


def background_pids(windows):
    excluded = {w['pid'] for w in windows} | {os.getpid()}
    for path in Path('/proc').glob('[0-9]*'):
        pid = int(path.name)
        try:
            if pid not in excluded and path.stat().st_uid == os.getuid():
                yield pid
        except OSError:
            continue


def services():
    rows, errors = [], []
    for scope in ('system', 'user'):
        try:
            output = subprocess.check_output(
                ['systemctl', '--' + scope, 'list-units', '--type=service',
                 '--state=running', '--no-legend', '--plain', '--no-pager', '--full'],
                timeout=2, text=True, errors='replace', env={**os.environ, 'SYSTEMD_COLORS': '0'})
        except (OSError, subprocess.SubprocessError):
            errors.append(scope)
            continue
        for line in output.splitlines():
            fields = line.split(None, 4)
            if len(fields) >= 4 and fields[3] == 'running':
                unit = fields[0]
                rows.append(dict(key=scope + ':' + unit, name=unit.removesuffix('.service'),
                                 title=fields[4] if len(fields) > 4 else unit, status=scope))
    return sorted(rows, key=lambda row: row['name'].lower()), errors


def plugins():
    base = Path.home() / '.config/omarchy'
    layout = json.loads((base / 'shell.json').read_text())['bar']['layout']
    ids = {item.get('id') if isinstance(item, dict) else item
           for section in layout.values() if isinstance(section, list) for item in section}
    names = {}
    for path in (base / 'plugins').glob('*/manifest.json'):
        try:
            info = json.loads(path.read_text())
            names[info['id']] = info['name']
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return [dict(key=i, name=names.get(i, i.split('.')[-1].capitalize()),
                 title=i, status='configured')
            for i in sorted(i for i in ids if isinstance(i, str))]


def service_key(cgroup):
    # A user manager also contains ordinary app scopes, not just services.
    scope = 'system'
    for part in cgroup.strip().split('/'):
        if part == f'user@{os.getuid()}.service':
            scope = 'user'
        elif part.startswith('user@') and part.endswith('.service'):
            return None
        elif part.endswith('.service'):
            return f'{scope}:{part}'
    return None


def process_service(pid):
    try:
        return service_key(Path(f'/proc/{pid}/cgroup').read_text(errors='replace'))
    except OSError:
        return None


def service_usage(units, processes):
    by_key = {unit['key']: unit for unit in units}
    for row in processes:
        unit = by_key.get(row.get('service'))
        if unit is not None:
            for metric in ('cpu', 'rss'):
                unit[metric] = unit.get(metric, 0) + row[metric]
    return units


def sample(view='apps'):
    windows = clients() if view in ('apps', 'background', 'all') else []
    owners = {w['pid']: w['class'] for w in windows}
    system_wide = view in ('all', 'services')
    before = {}
    disks = counters()
    started = time.monotonic()
    total, idle = cpu()
    pids = background_pids(windows) if view == 'background' else {w['pid'] for w in windows}
    if system_wide:
        pids = (int(p.name) for p in Path('/proc').glob('[0-9]*') if int(p.name) != os.getpid())
    for pid in pids:
        try:
            before[pid] = process(pid)
        except OSError:
            pass
    time.sleep(.45)
    end, rest = cpu()
    read, write = rates(disks, counters(), time.monotonic() - started)
    elapsed = max(1, end - total)
    rows, errors = [], []
    entries = (dict(pid=pid) for pid in before) if system_wide or view == 'background' else windows
    for w in entries:
        pid = w['pid']
        try:
            service = process_service(pid) if system_wide else None
            if system_wide or view == 'background':
                name = Path(f'/proc/{pid}/comm').read_text(errors='replace').rstrip()
            start, ticks, rss, state = process(pid)
        except OSError:
            continue
        if pid not in before or before[pid][0] != start or state == 'Z':
            continue
        delta = max(0, ticks - before[pid][1])
        status = 'stopped' if state in 'Tt' else 'waiting' if state == 'D' else 'busy' if delta else 'idle'
        if system_wide or view == 'background':
            key, title = f'{pid}:{start}', f'PID {pid}'
            if owners.get(pid):
                title += ' · ' + name
                name = str(owners[pid])[:80]
            if service:
                title += ' · ' + service
        else:
            key, name, title = identity(w, start), str(w['class'] or pid)[:80], str(w['title'])[:160]
        rows.append(dict(key=key, name=name, title=title, pid=pid, status=status,
                         service=service, manageable=manageable(pid, name),
                         cpu=min(100, delta * 100 / elapsed), rss=rss))
    rows.sort(key=lambda r: -r['rss'])
    if view == 'services':
        units, errors = services()
        rows = service_usage(units, rows)
    elif view == 'plugins':
        try:
            rows = plugins()
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            rows, errors = [], ['plugins']
    mem = {line.split(':')[0]: int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()}
    disk = shutil.disk_usage(Path.home())
    uptime = float(Path('/proc/uptime').read_text().split()[0])
    return dict(view=view, errors=errors, uptime=uptime, gpus=gpu_load(), read=read, write=write,
                canReclaim=os.access(app_slice() / 'memory.reclaim', os.W_OK), cpu=max(0, 100 * (1 - (rest - idle) / elapsed)),
                ram=(mem['MemTotal'] - mem['MemAvailable']) / 2**20,
                memory=mem['MemTotal'] / 2**20, used=disk.used / 2**30,
                disk=disk.total / 2**30, rows=rows)


if __name__ == '__main__':
    if len(sys.argv) == 1:
        print(json.dumps(sample()))
    elif len(sys.argv) == 2 and sys.argv[1] in ('apps', 'background', 'plugins', 'services', 'all'):
        print(json.dumps(sample(sys.argv[1])))
    elif sys.argv[1:] == ['reclaim']:
        reclaim(app_slice())
    else:
        act(*sys.argv[1:])
