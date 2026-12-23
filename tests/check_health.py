#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Exercise the patched RMX2061 sources on a host, without a phone or Android build."""
from pathlib import Path
import argparse
import re
import subprocess
import tempfile


def section(source, start, end):
    pos = source.index(start)
    return source[pos:source.index(end, pos + len(start))]


def run(tmp, name, compiler, *flags):
    program = tmp / name
    subprocess.run([compiler, *flags, '-o', program], check=True)
    subprocess.run([program], check=True)


def usb(root, tmp):
    ic = root / 'kernel/realme/sm7125/drivers/power/oppo/charger_ic'
    board = (ic / 'oplus_battery_msm7125_R.c').read_text()
    monitor = (ic / 'oplus_usbtemp.c').read_text()
    assert '.recovery_usbtemp = recover_usb_ntc_19721,' in board
    assert '.get_usbtemp_volt = oplus_get_usbtemp_volt,' in board
    # Keep the production reader, retry loops and recovery decisions. Replace
    # kernel services and the physical discharge action with the test fixture.
    (tmp / 'reader.inc').write_text(
        section(board, '#define OPEN_LOG_BIT', 'static int oplus_dischg_gpio_init('))
    (tmp / 'monitor.inc').write_text(
        section(monitor, '#define USB_20C', '#if (LINUX_VERSION_CODE') +
        section(monitor, '#ifdef CONFIG_OPLUS_CHARGER_MTK', 'static int usbtemp_debug') +
        section(monitor, '#define OPEN_LOG_BIT', 'MODULE_PARM_DESC') +
        section(monitor, '#define USB_TEMP_HIGH', 'int oplus_usbtemp_dischg_action(') +
        section(monitor, 'static bool usbtemp_fault_19721(', 'EXPORT_SYMBOL(oplus_usbtemp_recover_func)') +
        section(monitor, '#define RETRY_COUNT', 'EXPORT_SYMBOL(oplus_usbtemp_monitor_common)'))
    run(tmp, 'usb', 'clang', '-std=gnu11', '-I', tmp, '-I', ic,
        Path(__file__).with_name('usbtemp_test.c'))


def thermal(root, tmp):
    hal = root / 'device/realme/sm7125-common/thermal'
    config = (hal / 'thermalConfig.cpp').read_text()
    utils = (hal / 'thermalUtils.cpp').read_text()
    data = (hal / 'thermalData.h').read_text()
    (tmp / 'config.inc').write_text(
        section(data, 'struct target_therm_cfg {', 'struct therm_sensor {') +
        section(config, 'constexpr std::string_view socIDPath', 'ThermalConfig::ThermalConfig()'))
    (tmp / 'select.inc').write_text(section(config, 'thermalConfig = add_target_config',
                                           'LOG(DEBUG) << "Total sensors:'))
    (tmp / 'read.inc').write_text(section(utils, 'int ThermalUtils::readTemperatures(',
                                         'int ThermalUtils::readTemperatures(TemperatureType'))
    run(tmp, 'thermal', 'clang++', '-std=c++17', '-I', tmp,
        Path(__file__).with_name('thermal_test.cpp'))


def dolby(root, tmp):
    project = root / 'hardware/dolby'
    bp = (project / 'Android.bp').read_text()
    product = (project / 'dolby.mk').read_text()
    modules = re.findall(r'^(cc_\w+) \{\n(.*?)^\}', bp, re.M | re.S)
    # A host double verifies launcher control flow, not Android linking or decoding.
    for header in ('binder/ProcessState.h', 'codec2/hidl/1.0/ComponentStore.h',
                   'hidl/HidlTransportSupport.h', 'log/log.h'):
        (tmp / header).parent.mkdir(parents=True, exist_ok=True)
        (tmp / header).touch()
    for name, library, vision in [('vendor.dolby.media.c2@1.0-service', 'libcodec2_store_dolby', False),
                                  ('dolbycodec2', 'c2.dolby.store', True)]:
        [(kind, body)] = [(k, b) for k, b in modules if f'name: "{name}"' in b]
        assert kind == 'cc_binary' and '"dolby_codec2_service_defaults"' in body
        assert f'shared_libs: ["{library}"]' in body and ('-DDOLBY_VISION_STORE' in body) == vision
        assert re.search(r'^\s+' + re.escape(name) + r'\s*$', product, re.M)
        run(tmp, name, 'clang++', '-std=c++17', '-I', tmp, '-I', project,
            *(['-DDOLBY_VISION_STORE'] if vision else []), Path(__file__).with_name('codec2_test.cpp'))
    assert 'srcs: ["Codec2Service.cpp"]' in bp and '"libcodec2-hidl-defaults@1.0"' in bp
    assert (project / 'Codec2Service.cpp').is_file()
    print('Dolby: product selection, launcher registration and error handling passed with mocks')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout', type=Path)
    src = parser.parse_args().checkout.resolve()
    if not __debug__:
        parser.error('Assertions must be enabled')
    with tempfile.TemporaryDirectory() as directory:
        usb(src, Path(directory))
        thermal(src, Path(directory))
        dolby(src, Path(directory))
