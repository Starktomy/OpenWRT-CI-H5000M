/* SPDX-License-Identifier: GPL-2.0-or-later */
(function () {
  'use strict';
  var entries = [], fields = ['driver', 'variant', 'channel'];
  function $(id) { return document.getElementById(id); }
  function append(parent, tag, text) { var e = document.createElement(tag); e.textContent = text; parent.appendChild(e); return e; }
  function renderComponents(card, entry, previous) {
    if (!entry.components) return;
    var table = append(card, 'table', '');
    append(table, 'caption', previous && previous.components ? '组件版本及与上一版的差异' : '固件内置组件');
    var heading = append(table, 'tr', '');
    ['组件', '镜像版本', '源码提交'].forEach(function (name) { append(heading, 'th', name); });
    ['modem', 'fan', 'netmode', 'homeproxy', 'singbox', 'ota'].forEach(function (key) {
      var c = entry.components[key], old = previous && previous.components && previous.components[key];
      if (!c) return;
      var row = append(table, 'tr', '');
      append(row, 'td', c.name);
      var version = append(row, 'td', c.version);
      if (old && old.version !== c.version) append(version, 'small', '原版本 ' + old.version);
      else if (old && old.commit !== c.commit) append(version, 'small', '来源仓库提交变化');
      var link = append(append(row, 'td', ''), 'a', c.commit.slice(0, 8));
      link.href = 'https://github.com/' + c.repo + '/commit/' + c.commit;
    });
  }
  function render() {
    var list = entries.filter(function (e) { return fields.every(function (key) { return e[key] === $(key).value; }); });
    $('releases').textContent = '';
    $('status').textContent = list.length ? list.length + ' 个可用版本' : '此组合暂无版本。稳定版需要完成实机验证后由维护者发布。';
    list.sort(function (a, b) { return b.version.localeCompare(a.version); });
    list.forEach(function (e, index) {
      var card = document.createElement('article');
      append(card, 'h2', e.version);
      append(card, 'p', new Date(e.published_at).toLocaleString('zh-CN') + ' · ' + (e.size / 1048576).toFixed(1) + ' MB' + (e.kernel ? ' · 内核 ' + e.kernel : ''));
      renderComponents(card, e, list[index + 1]);
      if (!e.components && e.fan) append(card, 'p', '风扇：' + e.fan);
      if (!e.ota_client_commit) append(card, 'p', '早期构建：未内置本次统一 OTA 客户端。');
      if (e.ota_client_commit && !e.ota_client_tree) append(card, 'p', '此版本使用旧 OTA 目录，建议优先下载带新版目录的固件。');
      if (e.ota_client_tree) append(card, 'p', '已内置新版 OTA 目录');
      var url = 'https://github.com/' + e.repo + '/releases/download/' + e.tag + '/' + e.asset;
      if (e.url === url && e.repo === 'Starktomy/OpenWRT-CI-H5000M') {
        var download = append(card, 'a', '下载 sysupgrade 固件'); download.href = url; download.className = 'download';
        var notes = append(card, 'a', '发布说明'); notes.href = 'https://github.com/' + e.repo + '/releases/tag/' + e.tag;
      }
      append(card, 'code', 'SHA256  ' + e.sha256);
      $('releases').appendChild(card);
    });
  }
  fields.forEach(function (key) { $(key).addEventListener('change', render); });
  fetch('catalog.json', { cache: 'no-cache' }).then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
    .then(function (catalog) {
      if (catalog.schema_version !== 1 || catalog.device !== 'hiveton,h5000m' || !Array.isArray(catalog.entries)) throw new Error('目录格式错误');
      entries = catalog.entries; $('updated').textContent = '目录更新：' + new Date(catalog.generated_at).toLocaleString('zh-CN'); render();
    }).catch(function (e) { $('status').textContent = '目录暂时无法读取：' + e.message; });
})();
