#!/usr/bin/env bash
# Run on a disposable Ubuntu 24.04 x86-64 builder, with a dedicated build path.
set -eo pipefail
kit=$(cd "$(dirname "$0")" && pwd)
src=${1:?Pass an absolute path to a dedicated LineageOS source directory}
[[ $src == /* && $src != *' '* && $(uname -sm) == 'Linux x86_64' && $EUID != 0 ]] || exit 2
mkdir -p "$src" "$HOME/results"
cd "$src"
if [[ ! -d .repo && -n $(ls -A) ]]; then
    echo 'Use an empty directory for initial sync.' >&2
    exit 2
fi
if [[ ! -d .repo && $(df -Pk . | awk 'END {print $4}') -lt 419430400 ]]; then
    echo 'Need at least 400 GiB free on the build volume.' >&2
    exit 2
fi
export GIT_TERMINAL_PROMPT=0
repo init -u https://github.com/LineageOS/android.git -b lineage-24.0 \
    --git-lfs --no-clone-bundle --depth=1
mkdir -p .repo/local_manifests
cp "$kit/RMX2061.xml" .repo/local_manifests/RMX2061.xml
repo sync -c --no-clone-bundle --no-tags --retry-fetches=2 -j6
repo manifest -r -o "$HOME/results/manifest.xml"
python3 - "$kit/RMX2061.xml" <<'PY'
import subprocess, sys, xml.etree.ElementTree as ET
for project in ET.parse(sys.argv[1]).findall('project'):
    path = project.get('path')
    actual = subprocess.check_output(['git', '-C', path, 'rev-parse', 'HEAD'], text=True).strip()
    if actual != project.get('revision'):
        raise SystemExit(f'Wrong revision for {path}: {actual}')
    print('Verified:', path, actual)
PY
