#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if (( $# == 0 )); then exec python3 -I -B release.py; fi
if [[ $# != 5 || "$1" != "--compatible-data" ]]; then
    echo "Usage: $0 --compatible-data OLD_VERSION NEW_VERSION IMAGE IMAGE_ID" >&2
    exit 2
fi
# Pinned to the revision tested in the offline Docker project.
hash=31a9557dc7c1767e171bafe024bfcfa9c3aac91af23edaf18ecdfc5dd379c8a2
echo "$hash  release.py" | sha256sum -c -
sudo systemd-run --collect --unit=stremio-guarded-release --service-type=exec \
  -p RuntimeDirectory=stremio-guarded-release -p UMask=0077 --setenv=HOME=/root \
  /bin/bash -ec '
    cd /run/stremio-guarded-release
    cp /home/mediauser/.local/share/stremio-release-090/release.py .
    echo "$1  release.py" | sha256sum -c -
    exec /usr/bin/python3 -I -B release.py --apply --compatible-data \
      --old-version "$2" --version "$3" --image "$4" --id "$5"
  ' release "$hash" "$2" "$3" "$4" "$5"
echo "A feladat elindult. Az eredményhez használd a journalctl -u stremio-guarded-release parancsot."
