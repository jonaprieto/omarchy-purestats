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


def act(action, key):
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


def sample():
    windows = clients()
    before = {}
    disks = counters()
    started = time.monotonic()
    total, idle = cpu()
    for w in windows:
        try:
            before[w['pid']] = process(w['pid'])
        except OSError:
            pass
    time.sleep(.45)
    end, rest = cpu()
    read, write = rates(disks, counters(), time.monotonic() - started)
    elapsed = max(1, end - total)
    rows = []
    for w in windows:
        pid = w['pid']
        try:
            start, ticks, rss, state = process(pid)
        except OSError:
            continue
        if pid not in before or before[pid][0] != start:
            continue
        delta = max(0, ticks - before[pid][1])
        status = 'stopped' if state in 'Tt' else 'waiting' if state == 'D' else 'busy' if delta else 'idle'
        rows.append(dict(key=identity(w, start), name=str(w['class'] or pid)[:80],
                         title=str(w['title'])[:160], pid=pid, status=status,
                         cpu=min(100, delta * 100 / elapsed), rss=rss))
    mem = {line.split(':')[0]: int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()}
    disk = shutil.disk_usage(Path.home())
    rows.sort(key=lambda r: -r['rss'])
    return dict(gpus=gpu_load(), read=read, write=write,
                canReclaim=os.access(app_slice() / 'memory.reclaim', os.W_OK), cpu=max(0, 100 * (1 - (rest - idle) / elapsed)),
                ram=(mem['MemTotal'] - mem['MemAvailable']) / 2**20,
                memory=mem['MemTotal'] / 2**20, used=disk.used / 2**30,
                disk=disk.total / 2**30, rows=rows)


if __name__ == '__main__':
    if len(sys.argv) == 1:
        print(json.dumps(sample()))
    elif sys.argv[1:] == ['reclaim']:
        reclaim(app_slice())
    else:
        act(*sys.argv[1:])
