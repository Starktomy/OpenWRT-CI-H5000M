"""Resolve the selected Git branches once per matrix, before the parallel builds."""
import concurrent.futures
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import tempfile

from check_defconfig import parse_config

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'Config'
MANIFEST = Path('files/usr/share/h5000m/package-sources.json')
# Only the driver/variant selected by MTK-AUTO may request modem-specific repos.
PACKAGES = {
    'argon': ('sbwml/luci-theme-argon', 'openwrt-25.12'),
    'aurora': ('eamonxg/openwrt-aurora', 'main'),
    'vantage': ('anothaDev/luci-theme-vantage', 'main'),
    'momo': ('nikkinikki-org/OpenWrt-momo', 'main'),
    'nikki': ('nikkinikki-org/OpenWrt-nikki', 'main'),
    'openclash': ('vernesong/OpenClash', 'dev'),
    'passwall': ('Openwrt-Passwall/openwrt-passwall', 'main'),
    'passwall2': ('Openwrt-Passwall/openwrt-passwall2', 'main'),
    'luci-app-tailscale': ('asvow/luci-app-tailscale', 'main'),
    'ddns-go': ('sirpdboy/luci-app-ddns-go', 'main'),
    'diskman': ('sbwml/luci-app-diskman', 'main'),
    'diskmanager': ('4IceG/luci-app-mini-diskmanager', 'main'),
    'easytier': ('EasyTier/luci-app-easytier', 'main'),
    'mosdns': ('sbwml/luci-app-mosdns', 'v5'),
    'netspeedtest': ('sirpdboy/netspeedtest', 'main'),
    'netwizard': ('sirpdboy/luci-app-netwizard', 'main'),
    'openlist2': ('sbwml/luci-app-openlist2', 'main'),
    'partexp': ('sirpdboy/luci-app-partexp', 'main'),
    'qbittorrent': ('sbwml/luci-app-qbittorrent', 'master'),
    'qmodem': ('FUjr/QModem', 'main'),
    'luci-app-qmodem-generic': ('LianXia233/luci-app-qmodem-generic', 'main'),
    'modem-pro-unified': ('LianXia233/modem-pro-unified', 'main'),
    'quickfile': ('sbwml/luci-app-quickfile', 'main'),
    'timecontrol': ('sirpdboy/luci-app-timecontrol', 'main'),
    'viking': ('VIKINGYFY/packages', 'main'),
    'luci-app-mt5700': ('LianXia233/luci-app-mt5700', 'main'),
    'luci-app-h5000m-netmode': ('LianXia233/luci-app-h5000m-netmode', 'main'),
}
MODEMS = {
    'qmodem-next': ('qmodem', 'luci-app-qmodem-generic'),
    'modem-pro': ('modem-pro-unified',),
    'mt5700': ('luci-app-mt5700',),
}
AURORA_PATHS = ('themes/luci-theme-aurora', 'applications/luci-app-aurora-config')
ALIASES = {
    'aurora': ('luci-app-aurora-config',),
    'diskmanager': ('luci-app-mini-diskmanager',),
    'netspeedtest': ('homebox', 'ookla-speedtest'),
    'mosdns': ('v2dat',),
    'qbittorrent': ('qt6base', 'qt6tools', 'rblibtorrent'),
    'nikki': ('mihomo-alpha',),
    'argon': ('luci-app-argon-config',),
    'luci-app-tailscale': ('tailscale',),
}
FAN = 'luci-app-h5000m-fancontrol'


def selected(driver, variant, extra='', theme=''):
    info = subprocess.check_output([
        'bash', '-ec', '''source "$1"; h5000m_driver "$2"; h5000m_profile "H5000M-$3"
        echo "$WRT_SOURCE $WRT_BRANCH $WRT_VARIANT_CONFIG $H5000M_FANCONTROL_REPO"''',
        'profile', ROOT / 'Scripts/H5000M-Profiles.sh', driver, variant], text=True)
    source, branch, fragment, fan = info.split()
    if not theme:
        theme = re.search(r'^WRT_THEME=([\w-]+)', (CONFIG / 'OWRT-DEFAULT.txt').read_text(), re.M)[1]
    cfg = {}
    files = ['H5000M.txt', 'GENERAL.txt', driver + '.txt']
    if variant == 'mt5700':
        files.append('MODEM-STANDALONE.txt')
    for path in [*files, fragment]:
        cfg.update(parse_config(CONFIG / path))
    # Settings.sh enables the selected theme, its companion UI and optional Aurora.
    cfg.update({f'CONFIG_PACKAGE_luci-theme-{theme}': 'y', 'CONFIG_PACKAGE_luci-theme-aurora': 'y',
                'CONFIG_PACKAGE_luci-app-aurora-config': 'y'})
    if (CONFIG / 'PRIVATE.txt').exists():
        cfg.update(parse_config(CONFIG / 'PRIVATE.txt'))
    for line in extra.replace('\\n', '\n').splitlines():
        if match := re.fullmatch(r'(CONFIG_PACKAGE_[^=\s]+)=([ymn])', line.strip()):
            cfg[match[1]] = match[2]
        elif match := re.fullmatch(r'# (CONFIG_PACKAGE_\S+) is not set', line.strip()):
            cfg[match[1]] = 'n'
    packages = {k.removeprefix('CONFIG_PACKAGE_') for k, v in cfg.items()
                if k.startswith('CONFIG_PACKAGE_') and v in ('y', 'm')}
    names = {'viking', 'luci-app-h5000m-netmode', *MODEMS[variant]}
    for name in PACKAGES.keys() - set(sum(MODEMS.values(), ())):
        candidates = {name, 'luci-app-' + name, 'luci-theme-' + name, *ALIASES.get(name, ())}
        if packages & candidates or any(p.startswith('luci-i18n-' + name + '-') for p in packages):
            names.add(name)
    return {'source': (source, branch), FAN: (fan, 'main'),
            **{n: PACKAGES[n] for n in sorted(names)}}


def git_url(repo):
    return 'https://github.com/' + repo + '.git'


def resolve(spec):
    repo, branch = spec
    ref = 'refs/heads/' + branch if branch else 'HEAD'
    for attempt in range(3):
        try:
            sha = subprocess.check_output(['git', 'ls-remote', '--exit-code', git_url(repo), ref],
                                          text=True, timeout=35).split()[0]
            if not re.fullmatch('[a-f0-9]{40}', sha):
                raise ValueError(repo)
            return dict(repo=repo, branch=branch or 'HEAD', commit=sha)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def feeds(text):
    result = {}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        m = re.fullmatch(r'src-git\s+(\w+)\s+https://github.com/([\w.-]+/[\w.-]+)\.git(?:;([\w./-]+))?', line.strip())
        if not m:
            raise ValueError('需要复核上游 feeds.conf.default 格式 ' + line)
        result['feed-' + m[1]] = (m[2], m[3])
    return result


def plan(matrix, extra):
    specs = {driver: {v: selected(driver, v, extra) for v in matrix['variant']}
             for driver in matrix['driver']}
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        pins = {s: pool.submit(resolve, s) for s in {p for group in specs.values()
                                                    for row in group.values() for p in row.values()}}
        for group in specs.values():
            source = pins[next(iter(group.values()))['source']].result()
            url = 'https://raw.githubusercontent.com/{repo}/{commit}/feeds.conf.default'.format(**source)
            text = subprocess.check_output(['curl', '-fsSL', '--retry', '3', '--max-time', '30', url], text=True)
            feed_specs = feeds(text)
            for spec in feed_specs.values():
                if spec not in pins:
                    pins[spec] = pool.submit(resolve, spec)
            for row in group.values():
                row.update(feed_specs)
    return {driver: {v: {key: pins[spec].result() for key, spec in row.items()}
                     for v, row in group.items()} for driver, group in specs.items()}


def checkout(pin, directory):
    sha = pin['commit']
    if not re.fullmatch('[a-f0-9]{40}', sha):
        raise ValueError(sha)
    def git(*args):
        return subprocess.check_output(['git', '-C', directory, *args], text=True, timeout=240).strip()
    directory.mkdir(exist_ok=True)
    git('init', '-q')
    git('remote', 'add', 'origin', git_url(pin['repo']))
    git('fetch', '--quiet', '--depth=1', '--no-tags', 'origin', sha)
    git('checkout', '-q', '-B', pin['branch'], 'FETCH_HEAD')
    if git('rev-parse', 'HEAD') != sha:
        raise ValueError('检出的版本不符合本轮计划')


def checkout_package(name, pin, package_dir):
    if name == 'aurora':
        # The upstream monorepo also ships unrelated themes and CI fixture Makefiles.
        with tempfile.TemporaryDirectory(dir=package_dir) as work:
            checkout(pin, Path(work))
            for subdir in AURORA_PATHS:
                folder = Path(work) / subdir
                if not (folder / 'Makefile').is_file():
                    raise ValueError(f'Aurora 缺少软件包 {subdir}')
            for subdir in AURORA_PATHS:
                folder = Path(work) / subdir
                folder.rename(package_dir / folder.name)
        return 'luci-theme-aurora'
    directory = package_dir / pin['repo'].split('/')[1]
    checkout(pin, directory)
    return directory.name


def prepare(directory, lock):
    checkout(lock['source'], directory)
    pattern = (directory / 'feeds.conf.default').read_text()
    lines = []
    for key, (repo, branch) in feeds(pattern).items():
        item = lock[key]
        if (repo, branch or 'HEAD') != (item['repo'], item['branch']):
            raise ValueError('Feed 来源不一致 ' + key)
        lines.append(f"src-git {key[5:]} {git_url(repo)}^{item['commit']}\n")
    (directory / 'feeds.conf').write_text(''.join(lines))
    target = directory / MANIFEST
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(lock, sort_keys=True, indent=2) + '\n')


if __name__ == '__main__':
    command = sys.argv[1]
    if command == 'plan':
        lock = plan(json.loads(os.environ['MATRIX']), os.environ.get('WRT_PACKAGE', ''))
        with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
            print('sources=' + json.dumps(lock, separators=(',', ':')), file=output)
    elif command == 'checkout':
        prepare(Path('wrt'), json.loads(os.environ['WRT_LOCK']))
    elif command == 'verify':
        for key, pin in json.loads(MANIFEST.read_text()).items():
            if key.startswith('feed-'):
                actual = subprocess.check_output(['git', '-C', 'feeds/' + key[5:], 'rev-parse', 'HEAD'], text=True)
                if actual.strip() != pin['commit']:
                    raise ValueError('Feed 版本不一致 ' + key)
    elif command == 'package':
        pin = json.loads((Path('..') / MANIFEST).read_text()).get(sys.argv[2])
        if pin:
            print(checkout_package(sys.argv[2], pin, Path('.')))
    else:
        raise ValueError(command)
