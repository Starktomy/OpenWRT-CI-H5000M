// SPDX-License-Identifier: GPL-2.0-or-later
const { test } = require('node:test');
const assert = require('node:assert/strict');
const ota = require('../package/luci-app-online-upgrade/root/www/luci-static/resources/online-upgrade/h5000m.js');
const drivers = ['mt76', 'mt_wifi7'];
const variants = ['qmodem-next', 'modem-pro', 'mt5700'];
test('all 36 source/target combinations only preserve identical driver and profile', () => {
  for (const driver of drivers) for (const variant of variants) {
    for (const targetDriver of drivers) for (const targetVariant of variants) {
      const target = { driver: targetDriver, variant: targetVariant };
      assert.equal(ota.canKeep({ driver, variant }, target), driver === targetDriver && variant === targetVariant);
      assert.equal(ota.canKeep(null, target), false);
    }
  }
});
test('retired profiles cannot be selected or keep configuration', () => {
  const entries = drivers.flatMap(driver => variants.flatMap(variant => ['development', 'stable'].map(channel => ({ driver, variant, channel }))));
  for (const variant of ['qmodem', 'mt5700m']) {
    const old = { driver: 'mt_wifi7', variant, channel: 'stable' };
    assert.deepEqual(ota.matching([...entries, old], old.driver, variant, old.channel), []);
    assert.equal(ota.canKeep(old, old), false);
  }
  assert.equal(ota.matching(entries, 'mt_wifi7', 'mt5700', 'stable').length, 1);
  assert.equal(ota.matching(entries, 'mt76', 'unknown', 'development').length, 0);
});
test('newest same-profile development entry replaces an installed stale target', () => {
  const entries = [
    { id: 'new', driver: 'mt76', variant: 'qmodem-next', channel: 'development', version: '27.01.02-09.58.11' },
    { id: 'old', driver: 'mt76', variant: 'qmodem-next', channel: 'development', version: '26.12.31-13.11.43' },
    { id: 'other', driver: 'mt_wifi7', variant: 'qmodem-next', channel: 'development', version: '27.01.01-09.50.02' },
  ];
  assert.equal(ota.newestDevelopment(entries, { driver: 'mt76', variant: 'qmodem-next' }).id, 'new');
  assert.equal(ota.newestDevelopment(entries, { driver: 'mt76', variant: 'modem-pro' }), null);
});
