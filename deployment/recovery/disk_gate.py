"""Root-only, read-only gate for a single fstab volume. No mount or repair here."""
from pathlib import Path
import os
import subprocess
import time

DEV = Path("/dev/disk/by-uuid/ABCD-1234")
ROOT = "/media/mediauser/MEDIA"
STAMP = Path("/run/stremio-disk-checked")
EXPECTED = {"ID_WWN": "0x5000000000000000",
            "ID_PART_ENTRY_UUID": "00000000-0000-4000-8000-000000000001",
            "ID_FS_TYPE": "exfat", "ID_FS_UUID": DEV.name}


def identify():
    dev = DEV.resolve(strict=True)
    props = subprocess.check_output(["/usr/bin/udevadm", "info", "-q", "property", "-n", str(dev)],
                                    text=True, timeout=5)
    attrs = dict(line.split("=", 1) for line in props.splitlines() if "=" in line)
    if any(attrs.get(k) != v for k, v in EXPECTED.items()):
        raise RuntimeError("Idegen meghajtó vagy partíció")
    block = Path("/sys/class/block", dev.name).resolve(strict=True)
    return dev, int((block.parent / "diskseq").read_text())


def check():
    STAMP.unlink(missing_ok=True)
    dev, seq = identify()
    if os.path.ismount(ROOT) or subprocess.run(
            ["/usr/bin/findmnt", "-rn", "-S", str(dev)], timeout=5).returncode != 1:
        raise RuntimeError("Már csatolt lemez")
    subprocess.run(["/usr/sbin/fsck.exfat", "-n", str(dev)], check=True, timeout=180)
    if identify() != (dev, seq):
        raise RuntimeError("Vizsgálat közben megváltozott a meghajtó")
    with STAMP.open("x") as handle:
        handle.write(f"{seq} {time.time()}\n")


if __name__ == "__main__":
    check()
