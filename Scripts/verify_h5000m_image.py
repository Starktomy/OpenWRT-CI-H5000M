#!/usr/bin/env python3
"""Validate the sysupgrade artifact and derive release metadata from its APK database."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from check_homeproxy import check as check_homeproxy
from verify_sdk_image import verify_boot
from sources import MANIFEST, FAN

HERE = Path(__file__).resolve().parent
MODEMS = {
    'qmodem-next': ('luci-app-qmodem-next', 'qmodem', 'QModem Next'),
    'modem-pro': ('modem-pro', 'modem-pro-unified', 'Modem Pro'),
    'mt5700': ('luci-app-mt5700', 'luci-app-mt5700', 'MT5700'),
}
USB = {'kmod-usb-net-' + s for s in ('cdc-ether', 'cdc-mbim', 'cdc-ncm', 'qmi-wwan', 'rndis')}
USB.add('kmod-usb-serial-option')


def components(packages, pins, driver, variant, expected_ota):
    modem, source, title = MODEMS[variant]
    if {name for name, _, _ in MODEMS.values()} & packages.keys() != {modem}:
        raise ValueError('模组方案不匹配或同时安装了多个方案')
    if any('samba4' in p for p in packages):
        raise ValueError('镜像包含 Samba4')
    required = USB | {FAN, 'luci-app-online-upgrade', 'luci-app-homeproxy', 'sing-box',
                      'luci-app-h5000m-netmode', 'kernel'}
    if variant == 'qmodem-next':
        required.update(('qmodem', 'quectel-CM-5G-M', 'ndisc6'))
        if driver == 'mt76':
            required.add('rdisc6')
    elif 'qmodem' in packages:
        raise ValueError('独立方案意外包含 qmodem')
    if driver == 'mt76':
        required.add('kmod-mt7996e')
        forbidden = 'kmod-mt_wifi7'
    else:
        required.update(('kmod-mt_wifi7', 'kmod-warp', 'kmod-mediatek_hnat'))
        forbidden = 'kmod-mt7996e'
    if required - packages.keys() or forbidden in packages:
        raise ValueError(f'缺包 {sorted(required - packages.keys())} 或误装 {forbidden}')
    if packages['luci-app-online-upgrade'] != expected_ota:
        raise ValueError('OTA 版本与本轮配置不一致')
    if not pins or any(not re.fullmatch('[0-9a-f]{40}', p['commit']) for p in pins.values()):
        raise ValueError('无效的源码记录')
    info = {}
    for key, name, package, pin in [
        ('modem', title, modem, source),
        ('fan', '风扇', FAN, FAN),
        ('netmode', '网络模式', 'luci-app-h5000m-netmode', 'luci-app-h5000m-netmode'),
        ('homeproxy', 'HomeProxy', 'luci-app-homeproxy', 'viking'),
        ('singbox', 'sing-box', 'sing-box', 'viking'),
        ('ota', '在线升级', 'luci-app-online-upgrade', 'ota'),
    ]:
        version = packages[package]
        if not re.fullmatch(r'[A-Za-z0-9.+_~-]{1,100}', version):
            raise ValueError(f'无效的包版本 {package}')
        info[key] = dict(name=name, version=version, repo=pins[pin]['repo'], commit=pins[pin]['commit'])
    return info


def run_homeproxy(root):
    check_homeproxy(root / 'etc/homeproxy/scripts')
    cmd = ['unshare', '--net', 'bash', str(HERE / 'test_homeproxy_image.sh'), str(root)]
    if os.getuid():
        cmd = ['sudo', '-n', 'env', '-i', 'PATH=/usr/sbin:/usr/bin:/sbin:/bin', *cmd, str(os.getuid())]
    subprocess.run(cmd, check=True, timeout=180)


def verify(image, driver, variant, prefix):
    if image.name != prefix + '-sysupgrade.bin':
        raise ValueError('文件名不匹配')
    with tempfile.TemporaryDirectory(prefix='h5000m-image-') as tmp:
        work = Path(tmp)
        squashfs = verify_boot(image, work, driver == 'mt_wifi7')
        root = work / 'fs'
        extract = ['unsquashfs', '-no-xattrs', '-no-progress', '-d', str(root), str(squashfs)]
        if os.getuid() != 0:
            extract = ['sudo', '-n', *extract]
        subprocess.run(extract, check=True, stdout=subprocess.DEVNULL)
        if os.getuid() != 0:
            subprocess.run(['sudo', '-n', 'chown', '-R', f'{os.getuid()}:{os.getgid()}', str(root)], check=True)
        identity = json.loads((root / 'usr/share/h5000m/firmware.json').read_text())
        expected = dict(device='hiveton,h5000m', driver=driver, variant=variant, arch='aarch64',
                        version=os.environ['WRT_DATE'], source_commit=os.environ['WRT_HASH'],
                        source_repo=os.environ['WRT_SOURCE'], source_branch=os.environ['WRT_BRANCH'],
                        ota_client_commit=os.environ['ONLINE_UPGRADE_HASH'],
                        ota_client_tree=os.environ['ONLINE_UPGRADE_TREE'],
                        build_run_id=os.environ['GITHUB_RUN_ID'], ci_repo=os.environ['GITHUB_REPOSITORY'])
        if any(identity.get(k) != v for k, v in expected.items()):
            raise ValueError('实际构建身份与任务不符')
        pins = json.loads((root / MANIFEST.relative_to('files')).read_text())
        if pins != json.loads(os.environ['WRT_LOCK']) or pins['source']['commit'] != identity['source_commit']:
            raise ValueError('镜像源码清单与矩阵不符')
        pins['ota'] = dict(repo=identity['ci_repo'], commit=identity['ota_client_commit'])
        db = (root / 'lib/apk/db/installed').read_text()
        packages = dict(re.findall(r'^P:(.*)\nV:(.*)$', db, re.M))
        makefile = (HERE.parent / 'ota/package/luci-app-online-upgrade/Makefile').read_text()
        version, release = [re.search(f'^PKG_{k}:=(\\S+)', makefile, re.M)[1] for k in ('VERSION', 'RELEASE')]
        info = components(packages, pins, driver, variant, f'{version}-r{release}')
        if not packages['kernel'].startswith(os.environ['WRT_KERNEL'] + '.'):
            raise ValueError('内核主次版本不匹配')
        if variant == 'qmodem-next':
            dial = (root / 'usr/share/qmodem/modem_dial.sh').read_text()
            if 'set_interface_device()' not in dial or 'probe_ipv6()' not in dial:
                raise ValueError('QModem 缺少 IPv6 接口绑定或路由发现修复')
        run_homeproxy(root)
        return info


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--image', required=True, type=Path)
    parser.add_argument('--driver', required=True, choices=('mt76', 'mt_wifi7'))
    parser.add_argument('--variant', required=True, choices=MODEMS)
    parser.add_argument('--prefix', required=True)
    args = parser.parse_args()
    info = verify(args.image, args.driver, args.variant, args.prefix)
    with open(os.environ['GITHUB_ENV'], 'a') as out:
        print('H5000M_MODEM_VERSION=' + info['modem']['version'], file=out)
        print('H5000M_FANCONTROL_VERSION=' + info['fan']['repo'] + ' ' + info['fan']['version'], file=out)
        print('H5000M_PACKAGES<<COMPONENTS_END', file=out)
        print('\n| 组件 | 镜像版本 | 源码提交 |\n|---|---|---|', file=out)
        for item in info.values():
            print('| {name} | {version} | [{commit:.8}](https://github.com/{repo}/commit/{commit}) |'.format(**item), file=out)
        print('\n<!-- h5000m-components:' + json.dumps(info, ensure_ascii=False, separators=(',', ':')) + ' -->', file=out)
        print('COMPONENTS_END', file=out)
    print('镜像验证通过', args.image, info)


if __name__ == '__main__':
    main()
