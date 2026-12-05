# Archil Shared Disk Setup (`RL_RUNS_DIR`)

Optional shared storage for `runs/` and the replay cache (see `docs/SPEC.md` §13.3).

> **Security:** Never commit or post `ARCHIL_MOUNT_TOKEN` on GitHub or the `RL-COORD` issue. Hand it over in person.

## Disk details

- **Disk name:** `hackathon`
- **Disk ID:** `dsk-000000000026c590`
- **Region:** `aws-us-east-1`
- **Mount point:** `/mnt/archil`
- **RedLedger runs dir:** `/mnt/archil/runs`

## Prerequisites (Linux)

- Linux kernel `>= 5.1` (`uname -r`)
- `libfuse2` (`libfuse.so.2`)
- `sudo` access for mounting

*(macOS requires the Archil macOS app; see [Archil Linux/macOS mounting docs](https://docs.archil.com/mounting/linux).)*

## 1. Install the Archil CLI

Run this on its own first (the installer is interactive):

```bash
curl -fsSL https://archil.com/install | sh
```

## 2. Mount the disk

Create the mount point and export the Read/Write token you received in person:

```bash
sudo mkdir -p /mnt/archil
export ARCHIL_MOUNT_TOKEN='<ARCHIL_MOUNT_TOKEN>'
```

Choose the mount mode that matches your setup:

### Option A — Single-writer / single-machine (recommended for A's engine)

Use this if **only one machine** (A's engine, or all three sessions on one machine) mounts the disk for writes. This gives standard POSIX writes and atomic renames (`temp file -> rename`) with no file-checkout step:

```bash
sudo --preserve-env=ARCHIL_MOUNT_TOKEN archil mount \
  'dsk-000000000026c590' /mnt/archil \
  --region aws-us-east-1
```

### Option B — Multi-machine (`--shared`)

Use this if **multiple machines** mount the disk at the same time:

```bash
sudo --preserve-env=ARCHIL_MOUNT_TOKEN archil mount \
  'dsk-000000000026c590' /mnt/archil \
  --region aws-us-east-1 --shared
```

> **Note:** Archil `--shared` mounts require checking out files before writing. If only A's engine writes `runs/` and B/C only read from it (or talk to A's API), Option A on A's machine is simpler and avoids checkout overhead.

### Grant non-root write access (on the writer machine)

```bash
sudo chown "$(id -u):$(id -g)" /mnt/archil
mkdir -p /mnt/archil/runs
```

## 3. Configure `.env`

In your local `.env` (copied from `.env.example`, never committed):

```env
RL_RUNS_DIR=/mnt/archil/runs
```

## 4. Verify atomic writes

Quick sanity check that your user can write and atomically rename files on `/mnt/archil/runs`:

```bash
python3 -c '
import os, tempfile
d = "/mnt/archil/runs"
fd, tmp = tempfile.mkstemp(dir=d)
os.write(fd, b"ok\n")
os.close(fd)
os.replace(tmp, os.path.join(d, ".archil_check"))
os.remove(os.path.join(d, ".archil_check"))
print("Archil mount OK")
'
```

## Unmounting safely

Always use `archil unmount` (not `umount`) so buffered writes flush cleanly:

```bash
archil unmount /mnt/archil
```

## Fallback (T+0:30 cut rule)

Per `docs/SPEC.md` §15, if Archil isn't working across the team by **T+0:30**, drop it and set `RL_RUNS_DIR=runs` in `.env` (and commit `demo-cache/` at freeze).
