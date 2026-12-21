#!/usr/bin/env bash
# Run on a disposable Ubuntu 24.04 x86-64 builder, with a dedicated build path.
set -eo pipefail
kit=$(cd "$(dirname "$0")" && pwd)
src=${1:?Pass an absolute path to a dedicated LineageOS source directory}
lock=${2:-}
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
if [[ -n $lock ]]; then
    [[ $lock == /* && -f $lock && ! -d .repo ]] || {
        echo 'Replay requires an absolute manifest path and a fresh source directory.' >&2
        exit 2
    }
    # repo manifest -r includes local projects. Do not add them a second time.
    # The GitHub remote is normally relative to the LineageOS manifest Git URL.
    python3 - "$lock" "$HOME/results/replay.xml" <<'PY'
import re, sys, xml.etree.ElementTree as ET
tree = ET.parse(sys.argv[1])
for remote in tree.findall('remote'):
    if remote.get('name') == 'github' and remote.get('fetch') == '..':
        remote.set('fetch', 'https://github.com/')
for project in tree.iter('project'):
    if not re.fullmatch('[0-9a-f]{40}', project.get('revision', '')):
        raise SystemExit('Unpinned project: ' + project.get('name'))
tree.write(sys.argv[2], encoding='utf-8', xml_declaration=True)
PY
    repo init --standalone-manifest -u "file://$HOME/results/replay.xml" \
        --git-lfs --no-clone-bundle --depth=1
else
    repo init -u https://github.com/LineageOS/android.git -b lineage-24.0 \
        --git-lfs --no-clone-bundle --depth=1
    mkdir -p .repo/local_manifests
    cp "$kit/RMX2061.xml" .repo/local_manifests/RMX2061.xml
fi
repo sync -c --no-clone-bundle --no-tags --retry-fetches=2 -j6
repo manifest -r -o "$HOME/results/manifest.xml"
python3 - "$kit/RMX2061.xml" "$lock" "$HOME/results/manifest.xml" <<'PY'
import subprocess, sys, xml.etree.ElementTree as ET
def revisions(filename):
    return {p.get('path', p.get('name')): p.get('revision') for p in ET.parse(filename).iter('project')}
if sys.argv[2] and revisions(sys.argv[2]) != revisions(sys.argv[3]):
    raise SystemExit('Synced checkout differs from the saved manifest')
for project in ET.parse(sys.argv[1]).findall('project'):
    path = project.get('path')
    actual = subprocess.check_output(['git', '-C', path, 'rev-parse', 'HEAD'], text=True).strip()
    if actual != project.get('revision'):
        raise SystemExit(f'Wrong revision for {path}: {actual}')
    print('Verified:', path, actual)
PY
