# PureArch v1.0.0

Click the gauge beside Timer to see CPU, memory, home filesystem usage and a scrollable list of Hyprland windows. Local sampling runs every two seconds while open and pauses during confirmation. No network requests.

Each row reports the window owner's resident memory and CPU share of total machine capacity. Windows belonging to the same process repeat its numbers. Child processes are excluded. Idle means zero CPU ticks during a 450 ms sample. I/O wait and stopped reflect Linux process states. Still open means a close request was issued and the window remains present. None proves an app is hung.

Close requests a normal window close. Force quit requires confirmation and kills the owning process including all its windows. Unsaved work can be lost.

## Install

Requires Omarchy Shell, Hyprland with Lua dispatchers and Python 3 on Linux.

```sh
git clone https://github.com/jonaprieto/jonaprieto.purearch ~/.config/omarchy/plugins/jonaprieto.purearch
omarchy plugin validate ~/.config/omarchy/plugins/jonaprieto.purearch
omarchy bar put jonaprieto.purearch --section right
```

Run `python -B -m unittest -v` from the repository in a live session with foot installed. The integration test opens and closes two temporary terminals.
