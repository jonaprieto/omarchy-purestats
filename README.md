# PureStats v1.7.0

Click the gauge beside Timer to see CPU, memory, home filesystem usage and four scrollable views. Local sampling runs every two seconds while open and pauses during confirmation. No network requests.

<img src="preview.png" alt="The PureStats card with CPU, GPU, memory and disk use above a list of open windows" width="554">

Click CPU or RAM in the summary to rank all readable processes with nonzero usage, including system processes. Each PID appears once with its window class or systemd service where available. This view is read-only. Select a tab to return. Click the list heading to sort by name, or CPU or RAM to sort by usage. Click again to reverse. The ranking updates with every sample.

Services sums CPU and resident memory across sampled members of each matching cgroup. A dash means no matching measurement. Shared pages can count toward multiple processes, so RSS totals can exceed physical RAM.

Background shows current-user processes without a mapped Hyprland window, including helpers and child processes. Plugins lists unique widgets configured in the bar layout, including built-ins. Configuration does not prove a widget loaded. Quickshell shares CPU and memory across widgets. Services lists running system and user systemd services, including PostgreSQL when running as a service. Plugins is read-only. Background offers SIGTERM and SIGKILL after confirmation. Services can restart running units through systemd, subject to permissions. Restarting services can interrupt connections or the desktop session. Arbitrary processes cannot be relaunched reliably. The list shows up to eleven rows with a draggable scrollbar when needed.

In Windows, each row reports the window owner's resident memory and CPU share of total machine capacity. Windows belonging to the same process repeat its numbers. Child processes are excluded. Idle means zero CPU ticks during a 450 ms sample. I/O wait and stopped reflect Linux process states. Still open means a close request was issued and the window remains present. None proves an app is hung.

Close requests a normal window close. Force quit requires confirmation and kills the owning process including all its windows. Unsaved work can be lost.

## Install

Requires Omarchy Shell, Hyprland with Lua dispatchers and Python 3 on Linux.

```sh
omarchy plugin add https://github.com/jonaprieto/omarchy-purestats.git --enable
```

## Remove

```sh
omarchy plugin remove jonaprieto.purearch
```

## Tests

Run `python -B -m unittest -v` from the repository in a live session with foot installed. The integration test opens and closes two temporary terminals.

Windows are sorted by resident memory on opening. Purge cache asks Linux to reclaim 512 MiB of file-backed pages from your systemd user app.slice with swappiness=0. It requires writable cgroup v2 memory.reclaim and kernel support for that option. It does not close apps or remove files. The kernel may reclaim less, and rereading files can cost time. The displayed change in available system RAM includes unrelated activity and can be negative.

## Hardware monitoring

PureStats shows load per supported DRM card using gpu_busy_percent. Suspended GPUs show as asleep. The numbers correspond to Linux card IDs. Read and write speeds measure actual traffic across whole NVMe, SATA/SCSI, virtio and MMC disks over the CPU sampling interval. They exclude partitions to avoid double counting. Idle drives can read zero. These values describe current activity, not maximum throughput. Uptime counts from the last boot and includes time spent suspended.

The installed ID remains jonaprieto.purearch to preserve bar placement. Use × to close a window or the power symbol to review a force quit.

## License

[MIT](LICENSE), the same as Omarchy.
