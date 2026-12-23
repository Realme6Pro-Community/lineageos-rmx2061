#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Inspect the actual RMX2061 recovery image, not just the build staging tree."""

import gzip
from pathlib import Path
import struct
import sys


def require(condition, message):
    if not condition:
        raise SystemExit('Recovery check failed: ' + message)


def ramdisk_entries(image):
    # RMX2061 uses Android boot header v2 and a gzip-compressed newc archive.
    require(image[:8] == b'ANDROID!' and len(image) <= 96 * 1024**2, 'header or partition size')
    kernel, _, length, _, _, _, _, page, version = struct.unpack_from('<9I', image, 8)
    require(version == 2 and page == 4096, 'unexpected boot format')
    require(b'androidboot.hardware=qcom' in image[64:576].split(), 'hardware is not qcom')
    start = page + (kernel + page - 1) // page * page
    data = gzip.decompress(image[start:start + length])
    offset = 0
    while True:
        require(data[offset:offset + 6] in (b'070701', b'070702'), 'invalid newc header')
        size = int(data[offset + 54:offset + 62], 16)
        namesize = int(data[offset + 94:offset + 102], 16)
        offset += 110
        name = data[offset:offset + namesize - 1].decode().removeprefix('./')
        if name == 'TRAILER!!!':
            return
        offset = (offset + namesize + 3) & ~3
        require(offset + size <= len(data), 'truncated ' + name)
        yield name, data[offset:offset + size]
        offset = (offset + size + 3) & ~3


def ramdisk_files(image):
    for name, contents in ramdisk_entries(image):
        if name.endswith(('.rc', '.fstab')) or name == 'prop.default':
            yield name, contents.decode()


def check(image):
    files = dict(ramdisk_files(image))
    init = files.get('system/etc/init/hw/init.rc', '')
    require('import /init.recovery.${ro.hardware}.rc' in init.splitlines(), 'hardware import')
    require('trigger fs' in init and 'trigger boot' in init and
            init.index('trigger fs') < init.index('trigger boot'), 'init trigger order')
    require('sys.usb.config=sideload' in init and 'service adbd ' in init, 'USB sideload setup')
    qcom = files.get('init.recovery.qcom.rc', '')
    require(qcom, 'missing /init.recovery.qcom.rc')
    require('import /init.recovery.usb.rc' not in qcom, 'conflicting legacy USB import')
    commands = [line.split() for line in qcom.splitlines() if line.strip() and not line.lstrip().startswith('#')]
    target = '/dev/block/platform/soc/${ro.boot.bootdevice}'
    require(commands == [['on', 'fs'], ['wait', target], ['symlink', target, '/dev/block/bootdevice']],
            'unexpected UFS link or trigger')
    mounts = {row[1]: row[0] for row in (line.split() for line in files.get('system/etc/recovery.fstab', '').splitlines())
              if len(row) >= 2 and row[0].startswith('/')}
    for partition in ('misc', 'cache', 'userdata', 'boot', 'recovery'):
        mount = '/data' if partition == 'userdata' else '/' + partition
        require(mounts.get(mount) == '/dev/block/bootdevice/by-name/' + partition, mount + ' path')
    require('ro.product.system.device=RMX2061' in files.get('prop.default', '').splitlines(), 'device ID')
    print('RMX2061 recovery: ramdisk import, UFS alias, fstab and USB declarations verified.')


if __name__ == '__main__':
    check(Path(sys.argv[1]).read_bytes())
