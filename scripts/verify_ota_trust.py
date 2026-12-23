#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check an Android whole-file signature and its packaged recovery against a pinned public cert."""
import argparse
import hashlib
import io
from pathlib import Path
import ssl
import struct
import subprocess
import tempfile
from zipfile import BadZipFile, ZipFile

from check_recovery import ramdisk_entries
from signing import check_zip, read, require, vbmeta_flags

ANDROID_TEST_CERT = 'a40da80a59d170caa950cf15c18c454d47a39b26989d8b640ecd745ba71bf5dc'


def der(pem):
    require(pem.count(b'-----BEGIN ') == 1, 'Expected one public X.509 certificate')
    return ssl.PEM_cert_to_DER_cert(pem.decode('ascii'))


def footer(file):
    # SignApk signs all bytes through the EOCD, excluding its comment length
    # and the comment itself. The last six bytes locate the detached CMS data.
    file.seek(0, 2)
    size = file.tell()
    require(size >= 28, 'Missing OTA signature footer')
    file.seek(-6, 2)
    start, magic, length = struct.unpack('<HHH', file.read(6))
    require(magic == 0xffff and 6 < start <= length <= size - 22, 'Invalid OTA signature footer')
    file.seek(-length - 22, 2)
    end = file.read()
    require(end.startswith(b'PK\x05\x06') and b'PK\x05\x06' not in end[4:] and
            struct.unpack_from('<H', end, 20)[0] == length, 'Ambiguous ZIP end record')
    return size - length - 2, end[-start:-6]


def verify_signature(file, certificate):
    length, cms = footer(file)
    with tempfile.TemporaryDirectory() as tmp:
        signature = Path(tmp) / 'signature.der'
        signature.write_bytes(cms)
        trusted = Path(tmp) / 'trusted.pem'
        trusted.write_bytes(certificate)
        # No CA chain: use only the independently supplied certificate for
        # signer lookup. Never accept a signer supplied by the package itself.
        command = ['openssl', 'cms', '-verify', '-binary', '-inform', 'DER', '-in', signature,
                   '-nointern', '-certfile', trusted, '-noverify', '-content', '/dev/stdin',
                   '-out', '/dev/null']
        file.seek(0)
        try:
            with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
                while length:
                    chunk = file.read(min(length, 4 << 20))
                    require(chunk, 'Truncated OTA')
                    proc.stdin.write(chunk)
                    length -= len(chunk)
                proc.stdin.close()
                require(proc.wait() == 0, 'OTA signature verification failed')
        except BrokenPipeError as exc:
            # OpenSSL can reject a different signer before reading the content.
            raise ValueError('OpenSSL rejected the signature or signer before reading the full OTA') from exc


def check_trust(archive, expected):
    check_zip(archive, ['META-INF/com/android/otacert', 'recovery.img', 'vbmeta.img', 'vbmeta_system.img'])
    require(der(read(archive, 'META-INF/com/android/otacert')) == expected, 'Unexpected OTA certificate')
    recovery = read(archive, 'recovery.img', 96 << 20)
    stores = [(name, data) for name, data in ramdisk_entries(recovery) if name.endswith('/otacerts.zip')]
    require(len(stores) == 1 and stores[0][0] == 'system/etc/security/otacerts.zip',
            'Expected one recovery OTA trust store at system/etc/security/otacerts.zip')
    with ZipFile(io.BytesIO(stores[0][1])) as store:
        check_zip(store, [])
        trusted = {der(read(store, name, 65536)) for name in store.namelist() if not name.endswith('/')}
    require(expected in trusted, 'Packaged recovery does not trust this signer')
    flags = {name: vbmeta_flags(read(archive, name, 65536)) for name in ('vbmeta.img', 'vbmeta_system.img')}
    print('Recovery certificate SHA-256:', ', '.join(sorted(hashlib.sha256(c).hexdigest() for c in trusted)))
    print('AVB header flags:', flags)
    blockers = []
    if hashlib.sha256(expected).hexdigest() == ANDROID_TEST_CERT:
        blockers.append('known Android test certificate')
    if len(trusted) != 1:
        blockers.append('additional recovery trust')
    if any(flags.values()):
        blockers.append('nonzero AVB flags')
    require(not blockers, 'Release review blocked: ' + ', '.join(blockers))


def verify(path, cert):
    pem = cert.read_bytes()
    expected = der(pem)
    with path.open('rb') as file:
        verify_signature(file, pem)
        print('Verified OTA signer SHA-256:', hashlib.sha256(expected).hexdigest())
        with ZipFile(file) as archive:
            check_trust(archive, expected)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('ota', type=Path)
    cli.add_argument('--certificate', required=True, type=Path, help='Independently trusted public PEM')
    args = cli.parse_args()
    try:
        verify(args.ota, args.certificate)
    except (BadZipFile, OSError, KeyError, ValueError) as exc:
        cli.exit(1, f'OTA trust check failed: {exc}\n')
