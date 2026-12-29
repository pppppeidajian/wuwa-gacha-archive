/* 鸣潮抽卡记录器 · 本地存档版 前端 */
(function () {
  'use strict';

  // ---------------------------------------------------------------- constants
  const POOL_ORDER = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13];
  const LIMITED_POOLS = [1, 2];
  const OTHER_POOLS = [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13];
  const PAGE_META = {
    overview: { kicker: 'DASHBOARD', title: '抽卡总览', desc: '限定卡池与其他卡池的抽数、保底进度与出金花费一目了然，并显示当前官方 UP 卡池。' },
    pools: { kicker: 'POOL ANALYTICS', title: '卡池详情', desc: '按卡池查看保底、五星花费、出金分布与角色统计。' },
    records: { kicker: 'LOCAL RECORDS', title: '抽卡记录', desc: '官方逐抽记录与合并后的完整五星历史，最新记录在最前。' },
    data: { kicker: 'LOCAL ARCHIVE', title: '数据管理', desc: '备份、恢复与本地存档；所有记录只保存在这台电脑上。' }
  };
  const UPDATE_FALLBACK_VIDEO = 'https://www.bilibili.com/video/BV1UsS8z3ELr';
  const UPDATE_SOURCE_LABELS = { gitee: 'Gitee', github: 'GitHub' };
  const UPDATE_DEFAULT_SOURCE = 'gitee';
  const BANNER_TICK_MS = 60000;
  const UPDATE_RELEASE_URLS = {
    gitee: 'https://gitee.com/pppppeidajian/wuwa-gacha-archive/releases',
    github: 'https://github.com/pppppeidajian/wuwa-gacha-archive/releases'
  };

  const ICONS = {
    dashboard: '<rect x="3" y="3" width="7" height="9" rx="1.6"/><rect x="14" y="3" width="7" height="5" rx="1.6"/><rect x="14" y="12" width="7" height="9" rx="1.6"/><rect x="3" y="16" width="7" height="5" rx="1.6"/>',
    layers: '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5"/><path d="m3 17 9 5 9-5"/>',
    list: '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="3.4" cy="6" r="1.1" fill="currentColor" stroke="none"/><circle cx="3.4" cy="12" r="1.1" fill="currentColor" stroke="none"/><circle cx="3.4" cy="18" r="1.1" fill="currentColor" stroke="none"/>',
    database: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.66 3.58 3 8 3s8-1.34 8-3V5"/><path d="M4 11v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6"/>',
    upload: '<path d="M12 16V4m0 0L7 9m5-5 5 5"/><path d="M4 17v2a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-2"/>',
    download: '<path d="M12 4v12m0 0 5-5m-5 5-5-5"/><path d="M4 17v2a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-2"/>',
    star: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9L12 3Z"/>',
    users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    sword: '<path d="M14.5 17.5 3 6V3h3l11.5 11.5"/><path d="m13 19 6-6"/><path d="m16 16 4 4"/><path d="m19 21 2-2"/><path d="m14.5 17.5 3-3"/>',
    target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.2" fill="currentColor" stroke="none"/>',
    percent: '<path d="m19 5-14 14"/><circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/>',
    chart: '<path d="M4 20V10m6 10V4m6 16v-7m4 7H2"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"/>',
    shield: '<path d="M12 3 5 6v6c0 4.2 2.9 7.5 7 9 4.1-1.5 7-4.8 7-9V6l-7-3Z"/><path d="m9 12 2 2 4-4"/>',
    check: '<path d="m5 12 4.5 4.5L19 7"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    alert: '<path d="M12 4 2.8 19a1.5 1.5 0 0 0 1.3 2.2h15.8a1.5 1.5 0 0 0 1.3-2.2L12 4Z"/><path d="M12 9v5"/><circle cx="12" cy="17.5" r="1" fill="currentColor" stroke="none"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><circle cx="12" cy="8" r="1" fill="currentColor" stroke="none"/>',
    chevronRight: '<path d="m9 5 7 7-7 7"/>',
    chevronLeft: '<path d="m15 5-7 7 7 7"/>',
    refresh: '<path d="M20 11a8 8 0 0 0-14.9-4M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.9 4M20 20v-4h-4"/>',
    trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>',
    clipboard: '<rect x="8" y="3" width="8" height="4" rx="1"/><path d="M8 5H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2"/>',
    fileText: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6Z"/><path d="M14 3v6h6M8 13h8M8 17h5"/>',
    feather: '<path d="M20.2 3.8a6 6 0 0 0-8.5 0L5 10.5V19h8.5l6.7-6.7a6 6 0 0 0 0-8.5Z"/><path d="M16 8 2 22"/><path d="M17.5 15H9"/>',
    sparkles: '<path d="m12 3 1.8 4.8L18.5 9.5l-4.7 1.7L12 16l-1.8-4.8L5.5 9.5l4.7-1.7L12 3Z"/><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z"/>',
    lock: '<rect x="5" y="10" width="14" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    logout: '<path d="M10 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4"/><path d="M15 8l4 4-4 4M19 12H9"/>',
    external: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4"/>',
    calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M8 3v4M16 3v4M3 10h18"/>',
    ticket: '<path d="M4 8a2 2 0 0 0 2-2h12a2 2 0 0 0 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 0-2 2H6a2 2 0 0 0-2-2v-2a2 2 0 0 0 0-4V8Z"/><path d="M14 6v12"/>',
    award: '<circle cx="12" cy="9" r="6"/><path d="m8.5 14-1.5 7 5-3 5 3-1.5-7"/>',
    compass: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z"/>',
    cloud: '<path d="M17.5 19H7a5 5 0 0 1-.9-9.9A6 6 0 0 1 17.7 8 4.5 4.5 0 0 1 17.5 19Z"/>',
    link: '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
    image: '<rect x="3" y="4" width="18" height="16" rx="2.2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m21 15-5-5L5 20"/>',
    arrowUpRight: '<path d="M7 17 17 7M8 7h9v9"/>',
    filter: '<path d="M3 5h18l-7 8v6l-4 2v-8L3 5Z"/>',
    power: '<path d="M12 3v9"/><path d="M6.3 6.8a8 8 0 1 0 11.4 0"/>',
    archive: '<rect x="3" y="4" width="18" height="5" rx="1.5"/><path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9M10 13h4"/>',
    playCircle: '<circle cx="12" cy="12" r="9"/><path d="m10 8 5 4-5 4V8Z"/>'
  };

  function icon(name, cls) {
    const body = ICONS[name] || '';
    return '<svg class="ico' + (cls ? ' ' + cls : '') + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + body + '</svg>';
  }

  // ---------------------------------------------------------------- state
  const S = {
    catalog: null,
    charById: new Map(),
    charByName: new Map(),
    weaponById: new Map(),
    weaponByName: new Map(),
    data: null,
    bootError: null,
    page: 'overview',
    selectedPool: 1,
    recordFilters: { pool: '', rarity: '', q: '', page: 1 },
    recordSource: 'official',
    records: null,
    recordsLoading: false,
    recordsError: null,
    recordsSeq: 0,
    screenshots: null,
    screenshotsLoading: false,
    screenshotsError: null,
    screenshotsSeq: 0,
    recordDebounce: null,
    modal: null,
    summaryAll: false,
    exportingPoster: false,
    banners: null,
    bannersFetching: false,
    bannersLoading: true,
    bannersRefreshing: false,
    bannersError: null
  };

  // ---------------------------------------------------------------- utils
  const $ = (sel, root) => (root || document).querySelector(sel);

  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function fmtInt(n) {
    if (n == null || n === '' || Number.isNaN(Number(n))) return '—';
    return Number(n).toLocaleString('zh-CN');
  }

  function fmtStat(n) {
    if (n == null || Number.isNaN(Number(n))) return '—';
    const v = Number(n);
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    return v.toFixed(1).replace(/\.0$/, '');
  }

  function fmtPct(rate) {
    if (rate == null || Number.isNaN(Number(rate))) return '—';
    return (Number(rate) * 100).toFixed(1).replace(/\.0$/, '') + '%';
  }

  function statUnit(n, unit) {
    if (n == null || Number.isNaN(Number(n))) return '—';
    return fmtStat(n) + '<small>' + unit + '</small>';
  }

  function intUnit(n, unit) {
    if (n == null || Number.isNaN(Number(n))) return '—';
    return fmtInt(n) + '<small>' + unit + '</small>';
  }

  function clamp(n, lo, hi) {
    return Math.max(lo, Math.min(hi, n));
  }

  function fmtDateTime(value) {
    if (!value) return '—';
    return String(value).slice(0, 16);
  }

  function fmtLocalIso(iso) {
    if (!iso) return '—';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16).replace('T', ' ');
    const p = n => String(n).padStart(2, '0');
    return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
  }

  function fmtFileSize(bytes) {
    const n = Number(bytes) || 0;
    if (n >= 1024 * 1024) return (n / 1024 / 1024).toFixed(n >= 10 * 1024 * 1024 ? 0 : 1) + ' MB';
    if (n >= 1024) return Math.round(n / 1024) + ' KB';
    return n + ' B';
  }

  function poolOf(id) {
    if (!S.data) return null;
    return S.data.pools.find(p => p.id === Number(id)) || null;
  }

  function activeAccount() {
    if (!S.data) return null;
    return S.data.accounts.find(a => a.uid === S.data.active_uid) || null;
  }

  function hasAnyData() {
    return Boolean(S.data && S.data.overall && S.data.overall.total_pulls > 0);
  }

  function offBannerTotalCount() {
    if (!S.data) return 0;
    const o = S.data.overall || {};
    if (o.off_banner_total != null) return Number(o.off_banner_total) || 0;
    if (o.off_banner_count_all_fifty != null) return Number(o.off_banner_count_all_fifty) || 0;
    return (S.data.pools || []).filter(p => p.has_5050).reduce((sum, p) => sum + (Number(p.off_banner_count) || 0), 0);
  }

  function offBannerCounts() {
    if (S.data && S.data.overall && Array.isArray(S.data.overall.off_banner_character_counts)) {
      return S.data.overall.off_banner_character_counts;
    }
    const counts = new Map();
    for (const pool of ((S.data && S.data.pools) || [])) {
      if (!pool.has_5050) continue;
      for (const rec of (pool.five_star_records || [])) {
        if (rec.is_off_banner) counts.set(rec.name, (counts.get(rec.name) || 0) + 1);
      }
    }
    return Array.from(counts.entries()).map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count);
  }

  function fiveUnit(pool) {
    return pool.kind === 'weapon' ? '把' : '位';
  }

  // ---------------------------------------------------------------- catalog
  function indexCatalog() {
    S.charById = new Map();
    S.charByName = new Map();
    S.weaponById = new Map();
    S.weaponByName = new Map();
    for (const c of S.catalog.characters || []) {
      S.charById.set(String(c.id), c);
      if (!S.charByName.has(c.name)) S.charByName.set(c.name, c);
    }
    for (const w of S.catalog.weapons || []) {
      S.weaponById.set(String(w.id), w);
      if (!S.weaponByName.has(w.name)) S.weaponByName.set(w.name, w);
    }
  }

  // ---------------------------------------------------- manual screenshot review
  function manualAssetUrl(icon) {
    return '/assets/' + String(icon || '').split('/').map(encodeURIComponent).join('/');
  }

  function manualCandidates(kind) {
    if (!S.catalog) return [];
    const raw = kind === 'weapon' ? (S.catalog.weapons || []) : (S.catalog.characters || []);
    const seen = new Set();
    const out = [];
    for (const item of raw) {
      if (Number(item.quality) !== 5) continue;
      const name = String(item.name || '').trim();
      if (!name || seen.has(name)) continue;
      seen.add(name);
      const sub = kind === 'weapon'
        ? String(item.type || '')
        : [item.element, item.weapon_type].filter(Boolean).join(' · ');
      out.push({ name, id: String(item.id || ''), icon: String(item.icon || ''), sub, kind });
    }
    out.sort((a, b) => a.name.localeCompare(b.name, 'zh-Hans-CN'));
    return out;
  }

  function manualCandidateFor(kind, name) {
    const target = String(name || '').trim();
    if (!target) return null;
    return manualCandidates(kind).find(candidate => candidate.name === target) || null;
  }

  function manualMatchMarkup(kind, name) {
    const candidate = manualCandidateFor(kind, name);
    if (!candidate) {
      return '<span class="shot-review-match-hint">' + icon('search') + '输入完整名称后会自动匹配官方五星素材</span>';
    }
    const img = candidate.icon
      ? '<img class="shot-review-official" src="' + manualAssetUrl(candidate.icon) + '" alt="" draggable="false">'
      : '';
    return img + '<span class="shot-review-match-ok">' + icon('check') + '已匹配官方素材' +
      (candidate.sub ? ' · ' + esc(candidate.sub) : '') + '</span>';
  }

  function resolveVisual(item) {
    const rid = String(item.resource_id != null ? item.resource_id : (item.resourceId != null ? item.resourceId : ''));
    const name = String(item.name || '');
    const rtype = String(item.resource_type != null ? item.resource_type : (item.resourceType || ''));
    const quality = Number(item.quality != null ? item.quality : (item.qualityLevel != null ? item.qualityLevel : 5)) || 5;
    let kind;
    if (rtype.indexOf('武器') >= 0) kind = 'weapon';
    else if (rtype.indexOf('角色') >= 0) kind = 'character';
    else if (S.weaponById.has(rid) && !S.charById.has(rid)) kind = 'weapon';
    else kind = 'character';
    let entry = null;
    if (kind === 'weapon') entry = S.weaponById.get(rid) || S.weaponByName.get(name) || null;
    else {
      entry = S.charById.get(rid) || S.charByName.get(name) || null;
      if (!entry && S.catalog.character_aliases && S.catalog.character_aliases[name]) {
        entry = S.charById.get(String(S.catalog.character_aliases[name])) || null;
      }
    }
    return {
      kind,
      name: name || (entry && entry.name) || '未知',
      quality: quality || (entry && entry.quality) || 3,
      iconPath: entry && entry.icon ? entry.icon : ''
    };
  }

  function avatarHtml(item, opts) {
    opts = opts || {};
    const v = opts.visual || resolveVisual(item);
    const q = Number(item.quality != null ? item.quality : (item.qualityLevel != null ? item.qualityLevel : v.quality)) || 3;
    const off = opts.off != null ? Boolean(opts.off) : Boolean(item.is_off_banner);
    const classes = ['avatar', 'rarity-' + q];
    if (opts.size) classes.push(opts.size);
    if (off) classes.push('is-off');
    const initial = Array.from(v.name || '?')[0] || '?';
    const img = v.iconPath
      ? '<img src="/assets/' + v.iconPath.split('/').map(encodeURIComponent).join('/') + '" alt="' + esc(v.name) + '" loading="lazy" draggable="false">'
      : '';
    const stamp = opts.stamp && off ? '<span class="off-stamp">歪</span>' : '';
    return '<span class="avatar-wrap">' + stamp + '<span class="' + classes.join(' ') + '"><span class="avatar-fallback">' + esc(initial) + '</span>' + img + '</span></span>';
  }

  // ---------------------------------------------------------------- outcome badges
  function outcomeInfo(rec) {
    switch (rec && rec.outcome) {
      case 'off_banner': return { label: '歪', cls: 'badge-off', icon: 'alert', title: '小保底歪到了常驻五星角色' };
      case 'guaranteed_up': return { label: '大保底', cls: 'badge-gold', title: '大保底触发，必得当期 UP' };
      case 'up_win': return { label: 'UP', cls: 'badge-up', title: '小保底不歪，获得当期 UP' };
      case 'screenshot_up': return { label: 'UP', cls: 'badge-up', title: '截图中标为 UP；截图不显示大小保底结论' };
      case 'up': return { label: 'UP', cls: 'badge-up', title: '出金必为 UP' };
      case 'selected': return { label: '定向', cls: 'badge-blue', title: '定向选择的目标五星' };
      case 'standard': return { label: '常驻', cls: 'badge-muted', title: '常驻池五星，不计算歪' };
      case 'five_star': return { label: '常驻', cls: 'badge-muted', title: '常驻五星，不计算歪' };
      default: return null;
    }
  }

  function outcomeBadge(rec) {
    const info = outcomeInfo(rec);
    if (!info) return '';
    return '<span class="badge ' + info.cls + '" title="' + esc(info.title) + '">' + (info.icon ? icon(info.icon) : '') + info.label + '</span>';
  }

  // ---------------------------------------------------------------- API
  class ApiRequestError extends Error {
    constructor(message, code, detail) {
      super(message);
      this.name = 'ApiRequestError';
      this.code = code || 'request_failed';
      this.detail = detail || '';
    }
  }

  async function api(path, options) {
    options = options || {};
    const headers = Object.assign({ Accept: 'application/json' }, options.headers || {});
    if (options.body) headers['Content-Type'] = 'application/json';
    let res;
    try {
      res = await fetch(path, Object.assign({}, options, { headers }));
    } catch (err) {
      throw new ApiRequestError('无法连接本地服务，请确认程序仍在运行。', 'network_error');
    }
    let payload = null;
    try {
      payload = await res.json();
    } catch (err) {
      throw new ApiRequestError('本地服务返回了无法解析的内容。', 'bad_response');
    }
    if (!res.ok || payload.ok === false) {
      const e = payload && payload.error ? payload.error : {};
      throw new ApiRequestError(e.message || ('请求失败（HTTP ' + res.status + '）'), e.code, e.detail);
    }
    return payload;
  }

  // ---------------------------------------------------------------- toast
  function showToast(message, type) {
    const root = document.getElementById('toast-root');
    if (!root) return;
    const el = document.createElement('div');
    el.className = 'toast toast-' + (type || 'info');
    const iconName = type === 'error' ? 'alert' : (type === 'success' ? 'check' : 'info');
    el.innerHTML = icon(iconName) + '<span>' + esc(message) + '</span>';
    root.appendChild(el);
    requestAnimationFrame(() => el.classList.add('show'));
    window.setTimeout(() => {
      el.classList.remove('show');
      window.setTimeout(() => el.remove(), 240);
    }, 3600);
  }

  function clearToasts() {
    const root = document.getElementById('toast-root');
    if (root) root.innerHTML = '';
  }

  // ================================================================ rendering
  function render() {
    const app = document.getElementById('app');
    if (S.bootError) {
      app.innerHTML = '<div class="boot-error"><h2>无法载入本地数据</h2><p>' + esc(S.bootError.message || '发生未知错误') + '</p><button class="btn btn-primary" data-action="reload-app">重新载入</button></div>';
      return;
    }
    if (!S.catalog || !S.data) return;
    const page = S.page;
    let pageHtml = '';
    if (page === 'overview') pageHtml = renderOverview();
    else if (page === 'pools') pageHtml = renderPools();
    else if (page === 'records') pageHtml = renderRecords();
    else pageHtml = renderData();
    app.innerHTML = '<div class="shell">' + renderSidebar() + '<main class="main"><div class="content">' + renderTopbar() + '<div class="page page-' + page + '">' + pageHtml + '</div></div></main></div>';
    document.title = (PAGE_META[page] ? PAGE_META[page].title : '抽卡总览') + ' · 鸣潮抽卡记录器';
  }

  function renderSidebar() {
    const d = S.data;
    const total = d.overall ? d.overall.total_pulls : 0;
    const activePools = d.pools.filter(p => p.total_pulls > 0).length;
    const nav = [
      { page: 'overview', label: '抽卡总览', icon: 'dashboard' },
      { page: 'pools', label: '卡池详情', icon: 'layers', badge: activePools ? String(activePools) : '' },
      { page: 'records', label: '抽卡记录', icon: 'list', badge: total ? fmtInt(total) : '' },
      { page: 'data', label: '数据管理', icon: 'database' }
    ];
    return '<aside class="sidebar">' +
      '<div class="brand"><div class="brand-logo"><img src="/assets/logo_256.png" alt="秧秧"></div><div class="brand-text"><h1 class="brand-title">鸣潮抽卡记录器</h1><div class="brand-sub">WUTHERING WAVES · ARCHIVE</div></div></div>' +
      '<div class="nav-label">Local Archive</div>' +
      '<nav class="nav" aria-label="主导航">' +
      nav.map(n => '<button class="nav-item' + (S.page === n.page ? ' active' : '') + '" data-action="nav" data-page="' + n.page + '">' + icon(n.icon) + '<span>' + n.label + '</span>' + (n.badge ? '<span class="nav-count">' + esc(n.badge) + '</span>' : '') + '</button>').join('') +
      '</nav>' +
      '<div class="sidebar-foot">' +
      '<div class="local-card"><div class="local-line">' + icon('shield') + '本地存档已开启</div><div class="local-desc">记录保存在程序目录的 <code>data</code> 文件夹。移动整个文件夹，就能带走全部存档。</div></div>' +
      '<button class="sidebar-update" data-action="check-update" title="每 3 天首次启动自动检查；也可点击手动检查 Gitee / GitHub">' + icon('refresh') + '<span>检查更新</span><span class="ver">v' + esc(d.version || '1.0.0') + '</span></button>' +
      '<div class="sidebar-meta"><span>非官方工具 · 本地运行</span><span>自动检查 · 3天</span></div>' +
      '</div>' +
      '</aside>';
  }

  function renderTopbar() {
    const meta = PAGE_META[S.page] || PAGE_META.overview;
    const d = S.data;
    let switcher = '';
    if (d.accounts.length) {
      switcher = '<label class="account-switch" title="切换本地账号">' + icon('user') +
        '<select id="account-select" aria-label="选择账号">' +
        d.accounts.map(a => {
          const count = (a.uid === d.active_uid && d.overall) ? d.overall.total_pulls : a.record_count;
          return '<option value="' + esc(a.uid) + '"' + (a.uid === d.active_uid ? ' selected' : '') + '>UID ' + esc(a.uid) + ' · ' + fmtInt(count) + ' 抽</option>';
        }).join('') +
        '</select></label>';
    }
    const exportBtn = hasAnyData()
      ? '<button class="btn" data-action="export-poster" title="导出为 PNG 长图，可选择保存位置（默认桌面，文件名自动带日期）">' + icon('image') + '导出长图</button>'
      : '';
    return '<header class="topbar">' +
      '<div class="page-heading"><div class="kicker">' + esc(meta.kicker) + '</div><h1>' + esc(meta.title) + '</h1><p>' + esc(meta.desc) + '</p></div>' +
      '<div class="top-actions">' + switcher + exportBtn + '<button class="btn btn-primary" data-action="open-import">' + icon('upload') + '导入抽卡记录</button></div>' +
      '</header>';
  }

  // ================================================================ overview
  function renderOverview() {
    if (!hasAnyData()) return renderBannerSection() + renderEmptyHero();
    const d = S.data;
    const o = d.overall;
    const p1 = poolOf(1);
    const charFive = d.pools.filter(p => p.kind === 'character').reduce((s, p) => s + p.five_stars, 0);
    const weaponFive = d.pools.filter(p => p.kind === 'weapon').reduce((s, p) => s + p.five_stars, 0);
    const offTotal = offBannerTotalCount();
    const offLimited = Number(o.off_banner_limited_character != null ? o.off_banner_limited_character : p1.off_banner_count) || 0;
    const offOther = Math.max(0, offTotal - offLimited);
    const offDetail = offBannerCounts().map(c => c.name + ' ×' + fmtInt(c.count)).join('、');
    const fullNote = d.full_history_available
      ? '<div class="screenshot-note">' + icon('info') + '<div><strong>完整历史已合并截图：</strong>部分卡池的总抽数与旧五星包含截图历史；四星 / 三星数量与四星保底仍只按官方逐抽记录统计。</div></div>'
      : '';
    const kpis = '<section class="kpi-grid" aria-label="总览数据">' +
      '<div class="kpi kpi-teal"><div class="kpi-top">' + icon('ticket') + '累计抽数</div><div class="kpi-value">' + fmtInt(o.total_pulls) + '<small>抽</small></div><div class="kpi-sub">角色池 ' + fmtInt(o.character_pulls) + ' · 武器池 ' + fmtInt(o.weapon_pulls) + '</div></div>' +
      '<div class="kpi kpi-blue"><div class="kpi-top">' + icon('star') + '五星总数</div><div class="kpi-value">' + fmtInt(o.five_stars) + '<small>个</small></div><div class="kpi-sub">五星角色 ' + fmtInt(charFive) + ' · 五星武器 ' + fmtInt(weaponFive) + '</div></div>' +
      '<div class="kpi kpi-gold"><div class="kpi-top">' + icon('users') + '限定角色 UP</div><div class="kpi-value">' + fmtInt(o.limited_character.up_count) + '<small>位</small></div><div class="kpi-sub">限定池共出 ' + fmtInt(o.limited_character.five_stars) + ' 位五星 · 歪 ' + fmtInt(o.limited_character.off_banner_count) + ' 次</div></div>' +
      '<div class="kpi kpi-red" title="' + esc(offDetail ? '歪出常驻：' + offDetail : '还没有歪出常驻五星') + '"><div class="kpi-top">' + icon('alert') + '歪出常驻总计</div><div class="kpi-value">' + fmtInt(offTotal) + '<small>次</small></div><div class="kpi-sub">限定池 ' + fmtInt(offLimited) + ' 次 · 其他池 ' + fmtInt(offOther) + ' 次</div></div>' +
      '<div class="kpi kpi-violet"><div class="kpi-top">' + icon('percent') + '歪常驻概率</div><div class="kpi-value">' + fmtPct(p1.loss_rate) + '</div><div class="kpi-sub">' + (p1.fifty_attempts ? fmtInt(p1.off_banner_count) + ' / ' + fmtInt(p1.fifty_attempts) + ' 次小保底 · 平均每 UP ' + fmtStat(p1.avg_pulls_per_up) + ' 抽' : '还没有小保底记录') + '</div></div>' +
      '</section>';
    const limited = '<section class="section">' +
      '<div class="section-head"><div class="section-title"><span class="mark"></span><h2>限定卡池</h2><span class="en">Limited Convenes</span></div><p class="section-desc">所有限定角色池合并统计、所有限定武器池合并统计，保底各自独立。</p></div>' +
      '<div class="limited-grid">' + limitedCharacterCard(poolOf(1)) + limitedWeaponCard(poolOf(2)) + '</div>' +
      '</section>';
    const activeOther = OTHER_POOLS.map(id => poolOf(id)).filter(p => p && p.total_pulls > 0);
    const other = '<section class="section">' +
      '<div class="section-head"><div class="section-title"><span class="mark"></span><h2>其他卡池</h2><span class="en">Other Convenes</span></div><p class="section-desc">常驻、新手、新旅、联动、忆旅等卡池分别排列、独立计算保底。</p></div>' +
      (activeOther.length
        ? '<div class="other-grid">' + activeOther.map(otherPoolCard).join('') + '</div>'
        : '<div class="other-empty"><span class="glyph-circle">' + icon('archive') + '</span><div><strong>暂无其他卡池记录</strong>常驻、新手、新旅、联动、忆旅等卡池出现记录后，会分别显示在这里，不会与限定卡池混在一起。</div></div>') +
      '</section>';
    return renderBannerSection() + fullNote + kpis + limited + renderLuckSection() + other;
  }

  // =============================================================== current banners
  function bannerRemaining(endTs) {
    const seconds = Number(endTs) - Date.now() / 1000;
    if (!Number.isFinite(seconds) || seconds <= 0) return { text: '已结束', cls: 'is-ended' };
    if (seconds >= 86400) {
      return { text: '还剩 ' + Math.ceil(seconds / 86400) + ' 天', cls: seconds < 2 * 86400 ? 'is-soon' : '' };
    }
    if (seconds >= 3600) {
      return { text: '还剩 ' + Math.ceil(seconds / 3600) + ' 小时', cls: 'is-soon' };
    }
    if (seconds >= 60) return { text: '还剩 ' + Math.ceil(seconds / 60) + ' 分钟', cls: 'is-soon' };
    return { text: '即将结束', cls: 'is-soon' };
  }

  function groupCurrentBanners(banners) {
    const groups = new Map();
    for (const banner of banners || []) {
      const endTs = Number(banner.ends_ts) || 0;
      const key = String(banner.kind_label || '唤取') + '|' + endTs;
      if (!groups.has(key)) {
        groups.set(key, {
          kind: banner.kind || 'other',
          kind_label: banner.kind_label || '唤取',
          ends_ts: endTs,
          ends_text: banner.ends_text || '',
          items: []
        });
      }
      groups.get(key).items.push(banner);
    }
    const labelOrder = { '角色活动唤取': 0, '武器活动唤取': 1, '角色联动唤取': 2, '武器联动唤取': 3 };
    return Array.from(groups.values()).sort((a, b) => {
      const ao = labelOrder[a.kind_label] == null ? 9 : labelOrder[a.kind_label];
      const bo = labelOrder[b.kind_label] == null ? 9 : labelOrder[b.kind_label];
      return ao - bo || a.ends_ts - b.ends_ts || String(a.kind_label).localeCompare(String(b.kind_label), 'zh-CN');
    }).map(group => {
      group.items.sort((a, b) => (Number(a.id) || 0) - (Number(b.id) || 0));
      return group;
    });
  }

  function bannerUpChip(item) {
    const isWeapon = item.up_type === '武器';
    const visual = { name: item.up_name, quality: 5, resource_type: isWeapon ? '武器' : '角色' };
    const title = 'UP：' + item.up_name + (item.banner_name ? ' · 卡池：' + item.banner_name : '');
    return '<span class="banner-up" title="' + esc(title) + '">' + avatarHtml(visual, { size: 'avatar-sm' }) +
      '<span class="banner-up-name">' + esc(item.up_name || '未知') + '</span></span>';
  }

  function renderBannerGroups(groups) {
    return '<div class="banner-groups">' + groups.map(group => {
      const first = group.items[0] || {};
      const remaining = bannerRemaining(group.ends_ts);
      const collab = String(group.kind).indexOf('collab') === 0 || String(group.kind_label).indexOf('联动') >= 0;
      const weapon = first.up_type === '武器' || String(group.kind).indexOf('weapon') >= 0;
      const iconName = weapon ? 'sword' : 'users';
      const count = group.items.length;
      return '<article class="banner-group' + (collab ? ' is-collab' : '') + '">' +
        '<div class="banner-group-head"><div class="banner-group-title"><span class="banner-kind-icon">' + icon(iconName) + '</span><span>' + esc(group.kind_label) + '</span></div>' +
        '<span class="banner-left ' + remaining.cls + '" data-banner-end="' + esc(group.ends_ts) + '">' + esc(remaining.text) + '</span></div>' +
        '<div class="banner-ups">' + group.items.map(bannerUpChip).join('') + '</div>' +
        '<div class="banner-group-foot"><span>' + esc(group.ends_text || '') + ' 结束</span><span>' + fmtInt(count) + ' 个卡池</span></div>' +
        '</article>';
    }).join('') + '</div>';
  }

  function renderBannerSection() {
    const loaded = S.banners;
    const busy = S.bannersFetching || S.bannersRefreshing;
    const showLoading = (S.bannersLoading && !loaded) || (busy && !loaded);
    const groups = loaded && Array.isArray(loaded.banners) ? groupCurrentBanners(loaded.banners) : [];
    const warning = S.bannersError ? String(S.bannersError.message || '暂时无法读取官方卡池') : (loaded && loaded.warning ? String(loaded.warning) : '');
    const stale = Boolean(loaded && loaded.stale);
    const sourceLabel = (loaded && loaded.source && loaded.source.label) || '鸣潮官方游戏内公告（国服）';
    const updatedText = loaded && loaded.fetched_at ? '获取于 ' + fmtLocalIso(loaded.fetched_at) : '';
    const refreshLabel = S.bannersFetching ? (loaded ? '刷新中…' : '读取中…') : '刷新';
    const refreshDisabled = busy ? ' disabled' : '';
    const head = '<div class="section-head banner-head">' +
      '<div class="section-title"><span class="mark"></span><h2>当前 UP 卡池</h2><span class="en">Current Convenes</span></div>' +
      '<div class="banner-tools">' +
      (updatedText ? '<span class="banner-updated" title="' + esc(sourceLabel) + '">' + esc(updatedText) + '</span>' : '') +
      '<button type="button" class="btn btn-sm banner-refresh" data-action="refresh-banners" title="立即读取鸣潮官方游戏内公告"' + refreshDisabled + '>' +
      (busy ? '<span class="spinner sm"></span>' : icon('refresh')) + '<span>' + esc(refreshLabel) + '</span></button>' +
      '</div></div>';
    const desc = '<p class="section-desc banner-desc">数据来自鸣潮官方游戏内公告（国服），含角色 / 武器活动唤取与联动返场；结束时间按服务器时间（UTC+8）。</p>';
    let body = '';
    if (showLoading) {
      body = '<div class="banner-placeholder banner-loading"><span class="spinner"></span><strong>正在读取官方卡池公告</strong><span>当前 UP 角色、武器与联动返场会显示在这里。</span></div>';
    } else if (!loaded) {
      body = '<div class="banner-placeholder banner-error">' + icon('alert') + '<div><strong>暂时无法读取当前卡池</strong><span>' + esc(warning || '请检查网络后重试。') + '</span></div><button class="btn btn-sm" data-action="refresh-banners">重试</button></div>';
    } else if (groups.length) {
      body = (warning || stale ? '<div class="banner-warning">' + icon('info') + '<span>' + esc(warning || '官方公告暂时不可用，正在显示上次缓存。') + '</span></div>' : '') + renderBannerGroups(groups);
    } else {
      body = (warning || stale ? '<div class="banner-warning">' + icon('info') + '<span>' + esc(warning || '官方公告暂时不可用，正在显示上次缓存。') + '</span></div>' : '') +
        '<div class="banner-placeholder"><span class="glyph-circle">' + icon('ticket') + '</span><div><strong>当前没有可显示的限时 UP 卡池</strong><span>官方公告可能尚未更新，可稍后点击「刷新」。</span></div></div>';
    }
    return '<section class="section banner-section" id="banner-section" aria-label="当前 UP 卡池">' + head + desc + body + '</section>';
  }

  function updateBannerSectionDom() {
    if (S.page !== 'overview') return;
    const el = document.getElementById('banner-section');
    if (!el) return;
    el.outerHTML = renderBannerSection();
  }

  function updateBannerCountdownLabels() {
    const nodes = document.querySelectorAll('[data-banner-end]');
    for (const node of nodes) {
      const endTs = Number(node.getAttribute('data-banner-end')) || 0;
      const remaining = bannerRemaining(endTs);
      if (node.textContent !== remaining.text) node.textContent = remaining.text;
      node.classList.remove('is-soon', 'is-ended');
      if (remaining.cls) node.classList.add(remaining.cls);
    }
  }

  let bannerTicker = null;
  let bannerExpiryTriggeredKey = '';

  function syncBannerTicker() {
    const list = S.banners && Array.isArray(S.banners.banners) ? S.banners.banners : [];
    if (bannerTicker !== null) {
      window.clearInterval(bannerTicker);
      bannerTicker = null;
    }
    if (!list.length) {
      bannerExpiryTriggeredKey = '';
      return;
    }
    bannerTicker = window.setInterval(tickBannerTimer, BANNER_TICK_MS);
  }

  function tickBannerTimer() {
    updateBannerCountdownLabels();
    const list = S.banners && Array.isArray(S.banners.banners) ? S.banners.banners : [];
    if (!list.length) return;
    const now = Date.now() / 1000;
    const expired = list.filter(item => Number(item.ends_ts) <= now);
    if (!expired.length) return;
    const key = expired.map(item => String(item.id)).sort().join(',');
    if (bannerExpiryTriggeredKey === key || S.bannersFetching) return;
    bannerExpiryTriggeredKey = key;
    loadBanners(true, { silent: true });
  }

  async function loadBanners(force, options) {
    options = options || {};
    if (S.bannersFetching) return;
    S.bannersFetching = true;
    S.bannersError = null;
    const hasData = Boolean(S.banners);
    if (force) {
      if (hasData) S.bannersRefreshing = true;
      else S.bannersLoading = true;
    } else if (!hasData) {
      S.bannersLoading = true;
    }
    updateBannerSectionDom();
    try {
      const resp = await api('/api/banners' + (force ? '?refresh=1' : ''));
      S.banners = resp;
      S.bannersError = null;
      if (Array.isArray(resp.banners)) {
        S.banners.banners = resp.banners;
      }
      if (force && resp.warning && !options.silent) {
        showToast('官方公告刷新失败，正在显示上次缓存', 'info');
      }
      bannerExpiryTriggeredKey = '';
    } catch (err) {
      S.bannersError = { message: err.message || '读取官方卡池失败', code: err.code || 'banner_failed' };
      if (force && !options.silent) showToast(err.message || '当前卡池刷新失败', 'error');
    } finally {
      S.bannersFetching = false;
      S.bannersLoading = false;
      S.bannersRefreshing = false;
      updateBannerSectionDom();
      syncBannerTicker();
    }
  }

  function luckItemCard(item, kind, itemKind) {
    const isWeapon = itemKind === 'weapon';
    const isGood = kind === 'good';
    const noun = isWeapon ? '武器' : '角色';
    const title = isGood ? (isWeapon ? '最欧限定武器' : '最欧角色') : (isWeapon ? '最非限定武器' : '最非角色');
    const hint = isWeapon
      ? (isGood ? '平均每把花费最少' : '平均每把花费最多')
      : (isGood ? '每个 UP 平均花费最少（含歪）' : '每个 UP 平均花费最多（含歪）');
    const seal = isGood ? '欧' : '非';
    const copies = Number(item.copies) || 1;
    const lost = Number(item.lost_pulls) || 0;
    const sourceText = isWeapon
      ? '限定武器池中同名武器的出货合并计算，按累计花费 ÷ 出货把数后的平均花费比较。'
      : '限定角色池中同名角色的所有 UP 出货合并计算：累计花费包含歪常驻与大保底抽数，按平均每个 UP 花费比较。';
    const compareText = isGood ? '花费最少' : '花费最多';
    const lostMeta = !isWeapon && lost > 0 ? ' · 含歪 ' + fmtInt(lost) + ' 抽' : '';
    const recentMeta = item.last_time ? ' · 最近 ' + esc(fmtDateTime(item.last_time)) : '';
    return '<article class="luck-card ' + (isGood ? 'luck-good' : 'luck-bad') + (isWeapon ? ' luck-weapon' : '') + '" title="' + esc(sourceText) + '按' + compareText + '选择；并列时比较累计花费，仍并列时显示较早出货的' + noun + '。">' +
      '<div class="luck-head"><div class="luck-title">' + icon(isGood ? 'sparkles' : 'alert') + title + '<span>' + hint + '</span></div><span class="luck-seal">' + seal + '</span></div>' +
      '<div class="luck-person">' + avatarHtml(item, { size: 'avatar-xl', stamp: !isWeapon }) +
      '<div class="luck-person-main"><div class="luck-name-line"><span class="luck-name">' + esc(item.name) + '</span>' + (isWeapon ? '' : outcomeBadge(item)) + '</div><div class="luck-meta">' + (isWeapon ? '限定武器池' : '限定角色池') + ' · 出货 ' + fmtInt(copies) + ' ' + (isWeapon ? '把' : '次') + lostMeta + recentMeta + '</div></div></div>' +
      '<div class="luck-numbers">' +
      '<div class="luck-num"><span>' + (isWeapon ? '该武器累计花费' : '该角色累计花费（含歪）') + '</span><strong class="' + (isGood ? 'text-gold' : 'text-off') + '">' + fmtInt(item.cumulative_pulls) + '<small>抽</small></strong></div>' +
      '<div class="luck-num"><span>' + (isWeapon ? '平均每把' : '平均每个 UP（含歪）') + '</span><strong>' + statUnit(item.avg_pity, '抽') + '</strong></div>' +
      '</div></article>';
  }

  function luckEmptyCard(opts) {
    opts = opts || {};
    return '<article class="luck-card luck-empty' + (opts.cls ? ' ' + opts.cls : '') + '">' +
      '<div class="luck-head"><div class="luck-title">' + icon(opts.icon || 'info') + opts.title + '<span>' + (opts.hint || '') + '</span></div><span class="luck-seal' + (opts.cls === 'luck-off' ? '' : ' seal-avg') + '">' + (opts.seal || '—') + '</span></div>' +
      '<div class="luck-empty-text">' + icon('info') + '<span>' + (opts.message || '暂无记录') + '</span></div>' +
      '</article>';
  }

  function luckOffCard(item) {
    if (!item) {
      return luckEmptyCard({ title: '歪得最多的常驻角色', hint: '限定角色池中歪出次数最多', seal: '歪', icon: 'alert', cls: 'luck-off', message: '还没有歪出常驻角色' });
    }
    const count = Number(item.count != null ? item.count : item.copies) || 0;
    const recentMeta = item.last_time ? ' · 最近 ' + esc(fmtDateTime(item.last_time)) : '';
    return '<article class="luck-card luck-off" title="限定角色池中歪出次数最多的常驻角色；平均每次歪出按该角色所有歪出记录的出货抽数平均。">' +
      '<div class="luck-head"><div class="luck-title">' + icon('alert') + '歪得最多的常驻角色<span>限定角色池中歪出次数最多</span></div><span class="luck-seal">歪</span></div>' +
      '<div class="luck-person">' + avatarHtml(item, { size: 'avatar-xl', stamp: true }) +
      '<div class="luck-person-main"><div class="luck-name-line"><span class="luck-name">' + esc(item.name) + '</span>' + outcomeBadge(item) + '</div><div class="luck-meta">限定角色池' + recentMeta + '</div></div></div>' +
      '<div class="luck-numbers">' +
      '<div class="luck-num"><span>歪出次数</span><strong class="text-off">' + fmtInt(count) + '<small>次</small></strong></div>' +
      '<div class="luck-num"><span>平均每次歪出</span><strong>' + statUnit(item.avg_pity, '抽') + '</strong></div>' +
      '</div></article>';
  }

  function luckSpendCard(item) {
    if (!item) return '';
    const copies = Number(item.copies) || 1;
    const lost = Number(item.lost_pulls) || 0;
    const lostMeta = lost > 0 ? ' · 其中歪常驻 ' + fmtInt(lost) + ' 抽' : '';
    const recentMeta = item.last_time ? ' · 最近 ' + esc(fmtDateTime(item.last_time)) : '';
    return '<article class="luck-card luck-spend" title="限定角色池中同名角色的所有获得合并计算：累计总花费包含歪常驻与大保底抽数；本卡按累计总花费最多选择，平均每个 UP 花费 = 累计总花费 ÷ 出货次数。">' +
      '<div class="luck-head"><div class="luck-title">' + icon('award') + '花费最多抽的角色<span>同名角色累计总花费最高 · 含歪常驻与大保底</span></div><span class="luck-seal">耗</span></div>' +
      '<div class="luck-person">' + avatarHtml(item, { size: 'avatar-xl', stamp: true }) +
      '<div class="luck-person-main"><div class="luck-name-line"><span class="luck-name">' + esc(item.name) + '</span>' + outcomeBadge(item) + '</div><div class="luck-meta">限定角色池 · 出货 ' + fmtInt(copies) + ' 次' + lostMeta + recentMeta + '</div></div></div>' +
      '<div class="luck-numbers">' +
      '<div class="luck-num"><span>累计总花费（含歪）</span><strong class="text-gold">' + fmtInt(item.cumulative_pulls) + '<small>抽</small></strong></div>' +
      '<div class="luck-num"><span>平均每个 UP（含歪）</span><strong>' + statUnit(item.avg_pity, '抽') + '</strong></div>' +
      '</div></article>';
  }

  function renderLuckSection() {
    const pool = poolOf(1);
    const p2 = poolOf(2);
    const hasWeaponLuck = Boolean(p2 && (p2.luckiest_weapon || p2.unluckiest_weapon));
    if (!pool || !(pool.luckiest_character || pool.most_expensive_character || pool.most_off_banner_character || hasWeaponLuck)) return '';
    const spendCard = luckSpendCard(pool.most_expensive_character);
    const avgCard = '<article class="luck-card luck-avg">' +
      '<div class="luck-head"><div class="luck-title">' + icon('chart') + '平均抽数<span>限定角色池 · 按每次五星出货</span></div><span class="luck-seal seal-avg">均</span></div>' +
      '<div class="luck-avg-grid">' +
      '<div class="luck-avg-item"><span>每次五星平均</span><strong>' + statUnit(pool.avg_pity_5, '抽') + '</strong><em>按每次五星出货周期计算</em></div>' +
      '<div class="luck-avg-item"><span>平均每 UP</span><strong>' + statUnit(pool.avg_pulls_per_up, '抽') + '</strong><em>卡池总抽数 ÷ UP 数量</em></div>' +
      '</div>' +
      '<div class="luck-foot">' + icon('info') + '共 ' + fmtInt(pool.five_stars) + ' 位五星（含歪出的常驻五星）· 中位数 ' + fmtStat(pool.median_pity_5) + ' 抽</div>' +
      '</article>';
    const charGood = pool.luckiest_character
      ? luckItemCard(pool.luckiest_character, 'good')
      : luckEmptyCard({ title: '最欧角色', hint: '每个 UP 平均花费最少（含歪）', seal: '欧', icon: 'sparkles', message: '限定角色池还没有限定五星角色' });
    const charBad = pool.unluckiest_character
      ? luckItemCard(pool.unluckiest_character, 'bad')
      : luckEmptyCard({ title: '最非角色', hint: '每个 UP 平均花费最多（含歪）', seal: '非', icon: 'alert', message: '限定角色池还没有限定五星角色' });
    const weaponGood = p2 && p2.luckiest_weapon
      ? luckItemCard(p2.luckiest_weapon, 'good', 'weapon')
      : luckEmptyCard({ title: '最欧限定武器', hint: '平均每把花费最少', seal: '欧', icon: 'sword', message: '限定武器池还没有五星记录' });
    const weaponBad = p2 && p2.unluckiest_weapon
      ? luckItemCard(p2.unluckiest_weapon, 'bad', 'weapon')
      : luckEmptyCard({ title: '最非限定武器', hint: '平均每把花费最多', seal: '非', icon: 'sword', message: '限定武器池还没有五星记录' });
    return '<section class="section">' +
      '<div class="section-head"><div class="section-title"><span class="mark"></span><h2>欧非统计</h2><span class="en">Luck Insights</span></div><p class="section-desc">最欧 / 最非按同名每个 UP 的平均花费（含歪常驻与大保底）比较 · 花费最多抽的角色按累计总花费 · 限定武器按平均每把 · 歪出常驻另行统计。</p></div>' +
      spendCard +
      '<div class="luck-grid">' + charGood + charBad + avgCard + '</div>' +
      '<div class="luck-grid luck-grid-secondary">' + luckOffCard(pool.most_off_banner_character) + weaponGood + weaponBad + '</div>' +
      '</section>';
  }

  function renderEmptyHero() {
    return '<section class="empty-state">' +
      '<div class="empty-copy">' +
      '<div class="empty-kicker">' + icon('sparkles') + 'LOCAL GACHA ARCHIVE</div>' +
      '<h2>把每一次唤取，<em>留在自己的硬盘里</em></h2>' +
      '<p>导入官方抽卡链接或云鸣潮抽卡 JSON，自动归档全部卡池记录。限定卡池合并展示，其他卡池分别排列；保底、歪率、中位数与每个角色花费的抽数，都会随记录自动计算。</p>' +
      '<ol class="empty-steps">' +
      '<li><span class="step-no">1</span><span>打开抽卡记录：游戏内「唤取 → 唤取记录」，或云·鸣潮的「唤取记录」。</span></li>' +
      '<li><span class="step-no">2</span><span>复制官方抽卡链接或云鸣潮复制的 JSON（PC 端也可从最新 Client.log 中提取），粘贴到导入窗口。</span></li>' +
      '<li><span class="step-no">3</span><span>自动识别凭证格式与区服，读取全部 13 个卡池；新记录增量写入，重复部分不会影响旧记录。</span></li>' +
      '</ol>' +
      '<div class="empty-actions"><button class="btn btn-primary btn-lg" data-action="open-import">' + icon('upload') + '导入抽卡记录</button><button class="btn btn-lg" data-action="nav" data-page="data">' + icon('database') + '查看数据说明</button></div>' +
      '</div>' +
      '<div class="empty-visual"><div class="empty-portrait">' +
      '<img src="/assets/logo_256.png" alt="秧秧 · 看板娘">' +
      '<span class="portrait-tag tag-a">' + icon('shield') + ' 仅保存在本机</span>' +
      '<span class="portrait-tag tag-b">' + icon('layers') + ' 13 个卡池</span>' +
      '<span class="portrait-tag tag-c">' + icon('percent') + ' 50/50 歪率</span>' +
      '</div></div>' +
      '</section>';
  }

  function poolGlyph(pool) {
    let cls = '';
    let ic = 'user';
    if (pool.group === 'limited') {
      ic = pool.kind === 'weapon' ? 'sword' : 'users';
      cls = pool.kind === 'weapon' ? 'glyph-weapon' : '';
    } else if (pool.has_5050) {
      ic = pool.kind === 'weapon' ? 'sword' : 'users';
      cls = pool.kind === 'weapon' ? 'glyph-weapon' : '';
    } else if (pool.kind === 'weapon') {
      ic = 'sword';
      cls = 'glyph-muted';
    } else {
      ic = 'user';
      cls = 'glyph-muted';
    }
    return '<span class="pool-glyph ' + cls + '">' + icon(ic) + '</span>';
  }

  function poolBadges(pool) {
    const parts = [];
    if (pool.group === 'limited') {
      parts.push('<span class="pool-badge muted">' + esc(pool.name) + '</span>');
      if (pool.has_5050) parts.push('<span class="pool-badge gold">50/50 大小保底</span>');
      else parts.push('<span class="pool-badge blue">出金必 UP</span>');
    } else if (pool.has_5050) {
      parts.push('<span class="pool-badge gold">50/50 大小保底</span>');
      parts.push('<span class="pool-badge muted">' + esc(pool.badge) + '</span>');
    } else if (pool.up_policy === 'weapon_up') {
      parts.push('<span class="pool-badge blue">出金必 UP</span>');
      parts.push('<span class="pool-badge muted">' + esc(pool.badge) + '</span>');
    } else if (pool.up_policy === 'standard') {
      parts.push('<span class="pool-badge muted">' + esc(pool.badge) + '</span>');
      parts.push('<span class="pool-badge muted">无 UP 机制</span>');
    } else if (pool.up_policy === 'newcomer') {
      parts.push('<span class="pool-badge muted">' + esc(pool.badge) + '</span>');
      parts.push('<span class="pool-badge muted">常驻五星</span>');
    } else {
      parts.push('<span class="pool-badge blue">定向自选</span>');
      parts.push('<span class="pool-badge muted">' + esc(pool.badge) + '</span>');
    }
    if (pool.screenshot_history) {
      parts.push('<span class="pool-badge teal" title="五星记录与总抽数包含截图历史">含截图历史</span>');
    }
    return parts.join('');
  }

  function poolHead(pool, opts) {
    opts = opts || {};
    const title = opts.title || pool.name;
    return '<div class="pool-head">' +
      '<div class="pool-ident">' + poolGlyph(pool) +
      '<div class="pool-title-wrap"><h3 class="pool-title">' + esc(title) + '</h3><div class="pool-sub">' + poolBadges(pool) + '</div></div>' +
      '</div>' +
      '<div class="pool-total"><strong>' + fmtInt(pool.total_pulls) + '<small>抽</small></strong><span>卡池累计</span></div>' +
      '</div>';
  }

  function renderPityPanel(pool, compact) {
    if (pool.closed) {
      let sub = '已获得五星' + (pool.kind === 'weapon' ? '武器' : '角色') + '，该唤取已完成。';
      if (pool.id === 5) sub = '已获得五星角色，新手池已关闭，不再累计保底。';
      else if (pool.id === 6) sub = '已获得自选五星角色，此卡池已关闭。';
      else if (pool.id === 7) sub = '已使用潮声答谢券获得所选角色，此唤取仅可进行一次。';
      return '<div class="pity-panel' + (compact ? '' : ' detail-pity') + '"><div class="pity-boxes single"><div class="pity-box closed-box"><div class="closed-icon">' + icon('check') + '</div><div><div class="closed-title">该唤取已完成</div><div class="closed-sub">' + esc(sub) + '</div></div></div></div></div>';
    }
    const hard = Number(pool.hard_pity) || 80;
    const cur = Number(pool.current_pity) || 0;
    if (pool.has_5050) {
      const guaranteed = Boolean(pool.guaranteed);
      const smallPct = clamp((cur / hard) * 100, 0, 100);
      const bigRemaining = pool.remaining_big != null ? Number(pool.remaining_big) : (pool.remaining_small + hard);
      const bigPct = clamp((1 - bigRemaining / (hard * 2)) * 100, 0, 100);
      const statePill = guaranteed
        ? '<span class="state-pill state-big">' + icon('shield') + '大保底已触发</span>'
        : '<span class="state-pill state-small">' + icon('target') + '小保底</span>';
      const stateNote = guaranteed ? '下一位五星必为 UP' : '下一位五星 50% 概率为 UP';
      return '<div class="pity-panel' + (guaranteed ? ' is-guaranteed' : '') + (compact ? '' : ' detail-pity') + '">' +
        '<div class="pity-state">' + statePill + '<span class="pity-state-note">' + icon('info') + stateNote + '</span></div>' +
        '<div class="pity-boxes">' +
        '<div class="pity-box small-box" title="小保底：距离下一位五星的硬保底抽数"><div class="pity-label"><span>小保底</span><span class="tag">下一金</span></div><div class="pity-value">' + fmtInt(pool.remaining_small) + '<span class="unit">抽</span></div><div class="pity-bar"><i style="width:' + smallPct.toFixed(1) + '%"></i></div><div class="pity-foot">已垫 <b>' + fmtInt(cur) + '</b> / ' + hard + ' 抽 · 再抽 <b>' + fmtInt(pool.remaining_small) + '</b> 抽必出五星</div></div>' +
        '<div class="pity-box big-box' + (guaranteed ? ' is-active' : '') + '" title="大保底：从现在起最坏情况下必得限定 UP 的抽数"><div class="pity-label"><span>大保底</span><span class="tag">' + (guaranteed ? '下一位必为 UP' : '必得限定 UP') + '</span></div><div class="pity-value">' + fmtInt(bigRemaining) + '<span class="unit">抽</span></div><div class="pity-bar"><i style="width:' + bigPct.toFixed(1) + '%"></i></div><div class="pity-foot">' + (guaranteed ? '大保底已就绪 · 最坏再抽 <b>' + fmtInt(bigRemaining) + '</b> 抽' : '现在起最坏再抽 <b>' + fmtInt(bigRemaining) + '</b> 抽必得 UP') + '</div></div>' +
        '</div>' +
        '</div>';
    }
    let stateLabel = '';
    let note = '';
    let foot = '';
    let tag = hard + ' 抽保底';
    if (pool.up_policy === 'weapon_up') {
      stateLabel = '<span class="state-pill state-small">' + icon('check') + '出金必为 UP</span>';
      note = '没有 50/50，出金即为 UP 武器';
      foot = '已垫 <b>' + fmtInt(cur) + '</b> / ' + hard + ' 抽 · 再抽 <b>' + fmtInt(pool.remaining_next) + '</b> 抽必出五星武器';
    } else if (pool.up_policy === 'standard') {
      stateLabel = '<span class="state-pill state-soft">' + icon('archive') + '常驻池 · 无 UP</span>';
      note = '常驻池不计算歪';
      foot = '已垫 <b>' + fmtInt(cur) + '</b> / ' + hard + ' 抽 · 再抽 <b>' + fmtInt(pool.remaining_next) + '</b> 抽必出五星';
    } else if (pool.up_policy === 'newcomer') {
      stateLabel = '<span class="state-pill state-soft">' + icon('star') + '常驻五星</span>';
      note = '新手池没有 UP 机制';
      foot = '已垫 <b>' + fmtInt(cur) + '</b> / ' + hard + ' 抽 · 至多再抽 <b>' + fmtInt(pool.remaining_next) + '</b> 抽必出五星角色';
    } else {
      stateLabel = '<span class="state-pill state-small">' + icon('compass') + '定向自选</span>';
      note = '必得所选目标五星';
      foot = '已垫 <b>' + fmtInt(cur) + '</b> / ' + hard + ' 抽 · 再抽 <b>' + fmtInt(pool.remaining_next) + '</b> 抽必得所选' + (pool.kind === 'weapon' ? '武器' : '角色');
    }
    const pct = clamp((cur / hard) * 100, 0, 100);
    return '<div class="pity-panel' + (compact ? '' : ' detail-pity') + '">' +
      '<div class="pity-state">' + stateLabel + '<span class="pity-state-note">' + icon('info') + note + '</span></div>' +
      '<div class="pity-boxes single"><div class="pity-box next-box"><div class="pity-label"><span>距离下一金</span><span class="tag">' + tag + '</span></div><div class="pity-value">' + fmtInt(pool.remaining_next) + '<span class="unit">抽</span></div><div class="pity-bar"><i style="width:' + pct.toFixed(1) + '%"></i></div><div class="pity-foot">' + foot + '</div></div></div>' +
      '</div>';
  }

  function metricHtml(m) {
    return '<div class="metric"><div class="metric-label">' + esc(m.label) + '</div><div class="metric-value' + (m.tone ? ' ' + m.tone : '') + '">' + m.value + '</div><div class="metric-sub">' + esc(m.sub || '') + '</div></div>';
  }

  function avgMetric(pool) {
    if (pool.has_5050) return { label: '平均每 UP', value: statUnit(pool.avg_pulls_per_up, '抽'), sub: '总抽数 ÷ UP 数', tone: 'is-gold' };
    if (pool.up_policy === 'weapon_up') return { label: '平均每金', value: statUnit(pool.avg_pulls_per_up, '抽'), sub: '总抽数 ÷ 五星武器数', tone: 'is-gold' };
    return { label: '五星平均', value: statUnit(pool.avg_pity_5, '抽'), sub: '每个五星平均抽数', tone: 'is-gold' };
  }

  function overviewMetrics(pool) {
    const m = [];
    m.push({ label: '抽卡中位数', value: statUnit(pool.median_pity_5, '抽'), sub: '每个五星所需抽数' });
    m.push(avgMetric(pool));
    if (pool.has_5050) {
      m.push({ label: '歪常驻概率', value: fmtPct(pool.loss_rate), sub: fmtInt(pool.off_banner_count) + ' / ' + fmtInt(pool.fifty_attempts) + ' 次小保底', tone: pool.off_banner_count > 0 ? 'is-red' : '' });
      m.push({ label: 'UP 角色', value: intUnit(pool.up_count, '位'), sub: '歪 ' + fmtInt(pool.off_banner_count) + ' 次' });
    } else if (pool.up_policy === 'weapon_up') {
      m.push({ label: '五星武器', value: intUnit(pool.five_stars, '把'), sub: '出金必为 UP' });
      m.push({ label: '当前已垫', value: intUnit(pool.current_pity, '抽'), sub: '距下一金 ' + fmtInt(pool.remaining_next) + ' 抽' });
    } else {
      m.push({ label: pool.kind === 'weapon' ? '五星武器' : '五星角色', value: intUnit(pool.five_stars, fiveUnit(pool)), sub: '共 ' + fmtInt(pool.total_pulls) + ' 抽' });
      m.push({ label: '当前已垫', value: intUnit(pool.current_pity, '抽'), sub: pool.closed ? '该唤取已完成' : '距下一金 ' + fmtInt(pool.remaining_next) + ' 抽' });
    }
    return '<div class="metrics">' + m.map(metricHtml).join('') + '</div>';
  }

  function compactMetrics(pool) {
    const m = [];
    m.push({ label: '抽卡中位数', value: statUnit(pool.median_pity_5, '抽'), sub: '' });
    const avg = avgMetric(pool);
    m.push({ label: avg.label, value: avg.value, sub: '', tone: avg.tone });
    if (pool.has_5050) m.push({ label: '歪常驻概率', value: fmtPct(pool.loss_rate), sub: '', tone: pool.off_banner_count > 0 ? 'is-red' : '' });
    else if (pool.up_policy === 'weapon_up') m.push({ label: '五星武器', value: intUnit(pool.five_stars, '把'), sub: '', tone: '' });
    else m.push({ label: pool.kind === 'weapon' ? '五星武器' : '五星角色', value: intUnit(pool.five_stars, fiveUnit(pool)), sub: '', tone: '' });
    return '<div class="metrics cols-3">' + m.map(metricHtml).join('') + '</div>';
  }

  function detailMetrics(pool) {
    const hard = Number(pool.hard_pity) || 80;
    const cards = [];
    cards.push({ label: '抽卡中位数', value: statUnit(pool.median_pity_5, '抽'), sub: '每个五星所需抽数' });
    if (pool.has_5050) {
      cards.push({ label: '平均每 UP', value: statUnit(pool.avg_pulls_per_up, '抽'), sub: '总抽数 ÷ UP 数', tone: 'is-gold' });
      cards.push({ label: 'UP 角色', value: intUnit(pool.up_count, '位'), sub: '歪 ' + fmtInt(pool.off_banner_count) + ' 次', tone: 'is-teal' });
      cards.push({ label: '五星平均', value: statUnit(pool.avg_pity_5, '抽'), sub: '每个五星平均抽数' });
      cards.push({ label: '歪常驻概率', value: fmtPct(pool.loss_rate), sub: fmtInt(pool.off_banner_count) + ' / ' + fmtInt(pool.fifty_attempts) + ' 次小保底', tone: pool.off_banner_count > 0 ? 'is-red' : '' });
      cards.push({ label: '当前已垫', value: intUnit(pool.closed ? 0 : pool.current_pity, '抽'), sub: pool.closed ? '该唤取已完成' : '四星保底还差 ' + pool.remaining_four_star + ' 抽' });
    } else if (pool.up_policy === 'weapon_up') {
      cards.push({ label: '平均每金', value: statUnit(pool.avg_pulls_per_up, '抽'), sub: '总抽数 ÷ 五星武器数', tone: 'is-gold' });
      cards.push({ label: '五星武器', value: intUnit(pool.five_stars, '把'), sub: '出金必为 UP', tone: 'is-teal' });
      cards.push({ label: '五星平均', value: statUnit(pool.avg_pity_5, '抽'), sub: '每把五星平均抽数' });
      cards.push({ label: '四星数量', value: intUnit(pool.four_stars, '个'), sub: pool.closed ? '该唤取已完成' : '四星保底还差 ' + pool.remaining_four_star + ' 抽' });
      cards.push({ label: '当前已垫', value: intUnit(pool.closed ? 0 : pool.current_pity, '抽'), sub: pool.closed ? '该唤取已完成' : '距下一金 ' + pool.remaining_next + ' 抽' });
    } else {
      cards.push({ label: '五星平均', value: statUnit(pool.avg_pity_5, '抽'), sub: '每个五星平均抽数', tone: 'is-gold' });
      cards.push({ label: pool.kind === 'weapon' ? '五星武器' : '五星角色', value: intUnit(pool.five_stars, fiveUnit(pool)), sub: pool.up_policy === 'standard' ? '常驻五星' : '新手 / 自选五星', tone: 'is-teal' });
      cards.push({ label: '四星数量', value: intUnit(pool.four_stars, '个'), sub: '四星物品总数' });
      cards.push({ label: '当前已垫', value: intUnit(pool.closed ? 0 : pool.current_pity, '抽'), sub: pool.closed ? '该唤取已完成' : '距下一金 ' + pool.remaining_next + ' 抽' });
      cards.push({ label: '四星保底', value: pool.closed ? '—' : statUnit(pool.remaining_four_star, '抽'), sub: pool.closed ? '该唤取已完成' : '再抽 ' + pool.remaining_four_star + ' 抽必出四星' });
    }
    if (pool.screenshot_history) {
      cards.forEach(card => {
        if (String(card.label).startsWith('四星')) {
          card.label += '（官方）';
          card.sub = '仅官方逐抽记录 · 截图无四星明细';
        } else if (card.label === '当前已垫' && String(card.sub || '').includes('四星保底')) {
          card.sub = String(card.sub).replace('四星保底还差 ', '四星保底(官方) 还差 ');
        }
      });
    }
    return '<div class="metrics detail-metrics">' + cards.map(metricHtml).join('') + '</div>';
  }

  function recordTimeLabel(rec) {
    const historyTime = rec.display_time || rec.time;
    if (historyTime) return fmtDateTime(historyTime);
    return rec.history_source === 'screenshot' ? '截图历史' : '—';
  }

  function fiveRow(pool, rec) {
    const off = Boolean(rec.is_off_banner);
    const timeText = recordTimeLabel(rec);
    const sourceHint = rec.history_source === 'screenshot' ? ' · 截图历史' : '';
    return '<div class="five-row' + (off ? ' is-off' : '') + '" title="' + (off ? '歪到常驻角色' : ('花费 ' + rec.pity + ' 抽')) + esc(String(sourceHint)) + '">' +
      avatarHtml(rec, { stamp: true }) +
      '<div class="five-main"><div class="five-name-line"><span class="five-name">' + esc(rec.name) + '</span>' + outcomeBadge(rec) + '</div><div class="five-sub">第 ' + fmtInt(rec.order_no) + ' ' + fiveUnit(pool) + '五星 · ' + esc(timeText) + '</div></div>' +
      '<div class="five-cost">' + fmtInt(rec.pity) + '<small>抽</small></div>' +
      '</div>';
  }

  function fiveList(pool, listClass) {
    if (!pool.five_star_records || !pool.five_star_records.length) {
      return '<div class="summary-empty">还没有五星记录</div>';
    }
    return '<div class="five-list ' + (listClass || '') + '">' + pool.five_star_records.map(rec => fiveRow(pool, rec)).join('') + '</div>';
  }

  function screenshotFiveRow(rec, opts) {
    opts = opts || {};
    const off = Boolean(rec.is_off_banner);
    const sub = opts.sub || ('全历史第 ' + fmtInt(rec.order_no) + ' 张五星 · 截图补充');
    const flag = rec.ambiguous ? '<span class="shot-flag" title="截图素材中存在同图多角色，属性无法仅靠图标区分">属性待确认</span>' : '';
    const altTitle = (rec.alternatives && rec.alternatives.length) ? ('；同图候选：' + rec.alternatives.join(' / ')) : '';
    return '<div class="five-row shot-five-row' + (off ? ' is-off' : '') + '" title="截图补充；花费 ' + esc(String(rec.pity)) + ' 抽' + esc(altTitle) + '">' +
      avatarHtml(rec, { stamp: true }) +
      '<div class="five-main"><div class="five-name-line"><span class="five-name">' + esc(rec.name) + '</span>' + outcomeBadge(rec) + flag + '</div><div class="five-sub">' + esc(sub) + '</div></div>' +
      '<div class="five-cost">' + fmtInt(rec.pity) + '<small>抽</small></div>' +
      '</div>';
  }

  function findCharacterByName(name) {
    return S.charByName.get(name) || null;
  }

  function offStrip(pool) {
    if (!pool.has_5050 || !pool.off_banner_count || !pool.off_banner_summary || !pool.off_banner_summary.length) return '';
    const chips = pool.off_banner_summary.map(item => {
      const ch = findCharacterByName(item.name);
      const pseudo = { name: item.name, quality: 5, resource_type: '角色', resource_id: ch ? ch.id : '' };
      return '<span class="off-chip">' + avatarHtml(pseudo, { visual: ch ? { kind: 'character', name: ch.name, quality: 5, iconPath: ch.icon } : { kind: 'character', name: item.name, quality: 5, iconPath: '' } }) + '<span>' + esc(item.name) + ' ×' + fmtInt(item.count) + '</span></span>';
    }).join('');
    return '<div class="off-strip"><span class="off-strip-label">' + icon('alert') + '歪出常驻 · 本池总计 ' + fmtInt(pool.off_banner_count) + ' 次</span>' + chips + '</div>';
  }

  function limitedCharacterCard(pool) {
    return '<article class="pool-card limited-char">' +
      poolHead(pool, { title: '限定角色池' }) +
      renderPityPanel(pool, false) +
      overviewMetrics(pool) +
      '<div class="five-block">' +
      '<div class="five-head"><div class="five-head-title">' + icon('users') + '五星角色花费</div><div class="five-head-note">每位角色花费的抽数 · 最新在前</div></div>' +
      fiveList(pool, '') + offStrip(pool) +
      '</div>' +
      '<div class="pool-card-foot"><span class="foot-note">' + icon('info') + '按每个五星所需抽数计算中位数</span><button class="link-btn" data-action="open-pool" data-pool="1">查看卡池详情' + icon('chevronRight') + '</button></div>' +
      '</article>';
  }

  function limitedWeaponCard(pool) {
    return '<article class="pool-card limited-weapon">' +
      poolHead(pool, { title: '限定武器池' }) +
      renderPityPanel(pool, false) +
      overviewMetrics(pool) +
      '<div class="five-block">' +
      '<div class="five-head"><div class="five-head-title">' + icon('sword') + '五星武器花费</div><div class="five-head-note">每把武器花费的抽数 · 最新在前</div></div>' +
      fiveList(pool, '') +
      '</div>' +
      '<div class="pool-card-foot"><span class="foot-note">' + icon('info') + '武器池出金必为 UP，无 50/50</span><button class="link-btn" data-action="open-pool" data-pool="2">查看卡池详情' + icon('chevronRight') + '</button></div>' +
      '</article>';
  }

  function otherPoolCard(pool) {
    const title = pool.has_5050 ? '五星角色花费' : (pool.kind === 'weapon' ? '五星武器花费' : '五星记录');
    return '<article class="pool-card compact' + (pool.has_5050 && pool.off_banner_count > 0 ? ' is-off-card' : '') + '">' +
      poolHead(pool) +
      renderPityPanel(pool, true) +
      compactMetrics(pool) +
      '<div class="five-block">' +
      '<div class="five-head"><div class="five-head-title">' + icon(pool.kind === 'weapon' ? 'sword' : 'users') + title + '</div><div class="five-head-note">最新在前</div></div>' +
      fiveList(pool, 'short') + offStrip(pool) +
      '</div>' +
      '<div class="pool-card-foot"><span class="foot-note">' + icon('info') + '共 ' + fmtInt(pool.five_stars) + ' ' + (pool.kind === 'weapon' ? '把' : '位') + '五星</span><button class="link-btn" data-action="open-pool" data-pool="' + pool.id + '">查看详情' + icon('chevronRight') + '</button></div>' +
      '</article>';
  }

  // ================================================================ pools page
  function renderPools() {
    if (!poolOf(S.selectedPool)) S.selectedPool = 1;
    const limitedTabs = LIMITED_POOLS.map(id => poolTab(poolOf(id))).join('');
    const otherTabs = OTHER_POOLS.map(id => poolTab(poolOf(id))).join('');
    const tabs = '<div class="pool-tabs-wrap">' +
      '<div class="pool-tabs-group"><span class="pool-tabs-label">限定卡池</span>' + limitedTabs + '</div>' +
      '<div class="pool-tabs-group"><span class="pool-tabs-label">其他卡池</span>' + otherTabs + '</div>' +
      '</div>';
    const pool = poolOf(S.selectedPool);
    return tabs + renderPoolDetail(pool);
  }

  function poolTab(pool) {
    const active = pool.id === S.selectedPool;
    return '<button class="pool-tab' + (active ? ' active' : '') + (pool.total_pulls ? '' : ' is-empty') + '" data-action="select-pool" data-pool="' + pool.id + '" title="' + esc(pool.name) + '">' + icon(pool.kind === 'weapon' ? 'sword' : 'user') + '<span>' + esc(pool.short) + '</span><span class="tab-count">' + fmtInt(pool.total_pulls) + '</span></button>';
  }

  function renderPoolDetail(pool) {
    if (!pool) return '';
    const head = '<div class="detail-head">' +
      '<div><div class="detail-title-row">' + poolGlyph(pool) + '<h2 class="detail-title">' + esc(pool.name) + '</h2>' + poolBadges(pool) + '</div><p class="detail-desc">' + esc(pool.description) + '</p></div>' +
      '<div class="quick-stat"><span>卡池累计抽数</span><strong>' + fmtInt(pool.total_pulls) + '<small>抽</small></strong></div>' +
      '</div>';
    if (!pool.total_pulls) {
      return '<div class="detail-card" id="pool-detail">' + head +
        '<div class="empty-inline"><strong>这个卡池还没有本地记录</strong>导入官方链接或云鸣潮 JSON 后，这里会显示保底进度、每个五星花费的抽数、出金分布与角色统计。<br><button class="btn btn-primary btn-sm" data-action="open-import" style="margin-top:14px">' + icon('upload') + '导入抽卡记录</button></div>' +
        '</div>';
    }
    const history = pool.screenshot_history;
    const historyNote = history
      ? '<div class="screenshot-note">' + icon('info') + '<div><strong>完整五星历史已合并截图。</strong>' +
        '当前总抽数 <b>' + fmtInt(pool.total_pulls) + '</b> 抽（' + esc(fullHistoryBreakdown(history)) + '）；' +
        '截图中的旧五星已补入下方五星记录与统计。四星 / 三星数量与四星保底仍只按官方逐抽记录统计。' +
        '</div></div>'
      : '';
    const summary = renderSummary(pool);
    const hist = renderHistogram(pool);
    const left = '<div class="subpanel">' +
      '<div class="subpanel-head"><div class="subpanel-title">' + icon('star') + '五星记录</div><div class="subpanel-note">最新在前 · 共 ' + fmtInt(pool.five_stars) + ' ' + fiveUnit(pool) + '</div></div>' +
      fiveList(pool, 'tall') + offStrip(pool) +
      '</div>';
    const right = '<div class="detail-side">' +
      '<div class="subpanel"><div class="subpanel-head"><div class="subpanel-title">' + icon(pool.kind === 'weapon' ? 'sword' : 'users') + (pool.kind === 'weapon' ? '按武器统计' : '按角色统计') + '</div><div class="subpanel-note">花费抽数汇总</div></div>' + summary + '</div>' +
      '<div class="subpanel"><div class="subpanel-head"><div class="subpanel-title">' + icon('chart') + '出金抽数分布</div><div class="subpanel-note">每个五星需要多少抽</div></div>' + hist + '</div>' +
      '</div>';
    return '<div class="detail-card" id="pool-detail">' + head + historyNote +
      renderPityPanel(pool, false) +
      detailMetrics(pool) +
      '<div class="detail-grid">' + left + right + '</div>' +
      '</div>';
  }

  function renderSummary(pool) {
    const groups = pool.char_summary || [];
    if (!groups.length) return '<div class="summary-empty">还没有可统计的五星记录</div>';
    const hasOff = pool.has_5050;
    const limit = S.summaryAll ? groups.length : Math.min(groups.length, 8);
    const head = '<div class="summary-row is-head' + (hasOff ? '' : ' no-off') + '"><span>' + (pool.kind === 'weapon' ? '武器' : '角色') + '</span><span>次数</span><span title="该角色每次五星出货的原始抽数平均；不含前置歪常驻的抽数。含歪平均见上方欧非统计卡片。">单次平均</span><span>区间</span>' + (hasOff ? '<span>歪</span>' : '') + '</div>';
    const rows = groups.slice(0, limit).map(g => {
      const pseudo = { name: g.name, quality: 5, resource_id: g.resource_id, resource_type: g.resource_type };
      return '<div class="summary-row' + (hasOff ? '' : ' no-off') + '">' +
        '<div class="summary-person">' + avatarHtml(pseudo, { size: 'avatar-sm' }) + '<span title="' + esc(g.name) + '">' + esc(g.name) + ' <small style="color:var(--faint);font-weight:600">×' + fmtInt(g.count) + '</small></span></div>' +
        '<span class="num">' + fmtInt(g.count) + ' 次</span>' +
        '<span class="num">' + fmtStat(g.avg_pity) + ' 抽</span>' +
        '<span class="num">' + fmtInt(g.min_pity) + '–' + fmtInt(g.max_pity) + ' 抽</span>' +
        (hasOff ? '<span class="num ' + (g.off_banner_count ? 'off-count' : 'muted-val') + '">' + (g.off_banner_count ? g.off_banner_count + ' 次' : '—') + '</span>' : '') +
        '</div>';
    }).join('');
    const more = groups.length > 8
      ? '<div class="summary-more"><button data-action="toggle-summary">' + (S.summaryAll ? '收起，只显示前 8 项' : '展开全部 ' + groups.length + ' 项') + '</button></div>'
      : '';
    return '<div class="summary-list">' + head + rows + '</div>' + more;
  }

  function renderHistogram(pool) {
    const hist = pool.pity_histogram || [];
    const total = hist.reduce((s, b) => s + b.count, 0);
    if (!total) return '<div class="summary-empty">还没有足够的数据绘制分布</div>';
    const max = Math.max.apply(null, hist.map(b => b.count));
    const bars = hist.map(b => {
      const pct = max ? Math.max(b.count ? 8 : 0, Math.round((b.count / max) * 100)) : 0;
      const cls = ['hist-col'];
      if (!b.count) cls.push('is-zero');
      if (b.count && b.count === max) cls.push('is-top');
      return '<div class="' + cls.join(' ') + '" title="' + esc(b.label) + ' 抽：' + b.count + ' 个五星"><span class="hist-count">' + (b.count || '') + '</span><div class="hist-bar-track"><i class="hist-bar" style="height:' + (b.count ? Math.max(8, pct) : 3) + '%"></i></div><span class="hist-label">' + esc(b.label) + '</span></div>';
    }).join('');
    return '<div class="histogram">' + bars + '</div>';
  }

  function fullHistoryFiveStarCount() {
    return (S.data.pools || []).reduce((sum, p) => sum + (Number(p.five_stars) || 0), 0);
  }

  function normalizeRecordSource() {
    if (S.recordSource === 'full' && !(S.data && S.data.full_history_available)) {
      S.recordSource = 'official';
    }
  }

  function renderRecordSourceTabs() {
    normalizeRecordSource();
    const officialCount = S.records && S.records.all_total != null
      ? S.records.all_total
      : (activeAccount() ? activeAccount().record_count : 0);
    const shotCount = S.screenshots && S.screenshots.total != null
      ? S.screenshots.total
      : (Number(S.data.screenshot_count) || 0);
    const fullAvailable = Boolean(S.data && S.data.full_history_available);
    return '<div class="record-sources">' +
      '<button class="record-source' + (S.recordSource === 'official' ? ' active' : '') + '" data-action="record-source" data-source="official">' +
      icon('list') + '<span>官方逐抽记录</span><small>' + fmtInt(officialCount) + '</small></button>' +
      (fullAvailable ? '<button class="record-source' + (S.recordSource === 'full' ? ' active' : '') + '" data-action="record-source" data-source="full" title="包含截图补全的旧五星与官方逐抽中的五星">' +
        icon('star') + '<span>完整五星历史</span><small>' + fmtInt(fullHistoryFiveStarCount()) + '</small></button>' : '') +
      '<button class="record-source' + (S.recordSource === 'screenshot' ? ' active' : '') + '" data-action="record-source" data-source="screenshot">' +
      icon('image') + '<span>截图补充五星</span><small>' + fmtInt(shotCount) + '</small></button>' +
      '</div>';
  }

  function fullHistoryBreakdown(history) {
    if (!history) return '';
    const parts = ['截图记录 ' + fmtInt(history.total_pulls) + ' 抽'];
    if (history.post_official_pulls) parts.push('截图后官方 ' + fmtInt(history.post_official_pulls) + ' 抽');
    return parts.join(' + ');
  }

  function renderFullFiveStarHistory() {
    const pools = (S.data.pools || []).filter(p => Number(p.five_stars) > 0 || (p.five_star_records || []).length);
    const notice = '<div class="screenshot-note">' + icon('info') + '<div><strong>完整五星历史 = 截图快照中的全部五星 + 截图结束时间之后官方逐抽中的新五星。</strong>' +
      '这里能看到截图里更早的五星、每张五星的抽数和完整总数；截图历史部分没有单条精确时间。' +
      '四星 / 三星数量与四星保底仍只按官方逐抽记录统计。' +
      '</div></div>';
    if (!pools.length) {
      return notice + '<div class="records-empty"><strong>还没有五星历史</strong>导入官方逐抽或截图后，这里会显示完整五星列表。</div>';
    }
    const blocks = pools.map(p => {
      const records = p.five_star_records || [];
      if (!records.length) return '';
      const h = p.screenshot_history;
      const range = h ? screenshotRangeText({ pool_start: h.start, pool_end: h.end }) : '';
      const breakdown = h ? fullHistoryBreakdown(h) : '';
      return '<div class="shot-pool-block">' +
        '<div class="shot-pool-head">' +
        '<div class="shot-pool-title">' + icon(p.kind === 'weapon' ? 'sword' : 'users') + '<span>' + esc(p.name) + '</span><b>' + fmtInt(p.five_stars) + '<small>个</small></b></div>' +
        (range ? '<span class="shot-pool-range" title="截图中的该卡池时间范围">截图范围 ' + esc(range) + '</span>' : '') +
        '</div>' +
        '<div class="shot-skip-line">' + icon('info') + '<span>完整总抽数 <b>' + fmtInt(p.total_pulls) + '</b> 抽' +
        (h ? '（' + esc(breakdown) + '）' : '') +
        '</span></div>' +
        '<div style="margin-top:9px">' + fiveList(p, 'tall') + '</div>' +
        '</div>';
    }).join('');
    return notice + blocks;
  }

  function screenshotRangeText(item) {
    const start = item && item.pool_start ? String(item.pool_start).slice(0, 10) : '';
    const end = item && item.pool_end ? String(item.pool_end).slice(0, 10) : '';
    if (!start && !end) return '';
    if (start && end && start !== end) return start + ' ~ ' + end;
    return start || end;
  }

  function renderScreenshotImports(imports) {
    if (!imports || !imports.length) return '';
    return '<div class="shot-imports"><div class="shot-section-title">' + icon('clock') + '最近截图导入</div>' +
      imports.map(item => {
        const detail = (item.by_pool || []).filter(p => Number(p.incoming) > 0).map(p => p.name + ' +' + fmtInt(p.added)).join(' · ');
        return '<div class="import-row shot-import-row">' +
          '<span class="import-icon">' + icon('image') + '</span>' +
          '<div class="import-main">' +
          '<div class="import-title"><span>' + esc(item.source_name || '截图补充') + '</span>' +
          (item.feature_code ? '<span class="shot-code">特征码 ' + esc(item.feature_code) + '</span>' : '') +
          '<span class="import-time">' + esc(fmtDateTime(item.imported_at)) + '</span></div>' +
          '<div class="import-counts">新增 <b class="add">' + fmtInt(item.added_count) + '</b> · 跳过 <b class="dup">' + fmtInt(item.duplicate_count) + '</b> · 识别 <b>' + fmtInt(item.screenshot_count) + '</b></div>' +
          (detail ? '<div class="import-breakdown">' + esc(detail) + '</div>' : '') +
          '</div></div>';
      }).join('') + '</div>';
  }

  function renderScreenshotRecords() {
    const data = S.screenshots;
    const notice = '<div class="screenshot-note">' + icon('info') + '<div><strong>截图只包含五星历史、每张五星的抽数和卡池时间范围。</strong>这里单列本地此前没有的截图五星，方便核对来源；完整五星历史与总抽数会合并到总览、卡池详情与「完整五星历史」页签。官方逐抽明细不会被改写，四星 / 三星与四星保底仍只按官方记录统计。</div></div>';
    const toolbar = '<div class="screenshot-toolbar">' +
      '<div><strong>截图补充五星</strong><span>只新增缺失的五星，按卡池分组；完整历史会自动合并截图数据。</span></div>' +
      '<div class="screenshot-toolbar-actions">' +
      '<button class="btn btn-sm" data-action="reload-screenshots">' + icon('refresh') + '刷新</button>' +
      '<button class="btn btn-sm btn-primary" data-action="open-import-screenshot">' + icon('image') + '导入截图</button>' +
      '</div></div>';
    let body;
    if (S.screenshotsError) {
      body = '<div class="global-error" style="margin:14px 0 0">' + icon('alert') + '<div><b>读取截图补充失败：</b>' + esc(S.screenshotsError) + '<div style="margin-top:8px"><button class="btn btn-sm" data-action="reload-screenshots">' + icon('refresh') + '重试</button></div></div></div>';
    } else if (!data && S.screenshotsLoading) {
      body = '<div class="records-loading"><span class="spinner sm"></span>正在读取截图补充记录…</div>';
    } else if (!data) {
      body = '<div class="records-loading"><span class="spinner sm"></span>正在读取截图补充记录…</div>';
    } else if (!data.total) {
      body = '<div class="records-empty shot-empty"><strong>还没有截图补充五星</strong>' +
        '<span>用群机器人或鸣潮工坊生成包含顶部特征码的完整长图，上传后会识别旧五星与总抽数。已有官方记录不会重复写入，也不会修改官方逐抽明细。</span><br>' +
        '<button class="btn btn-primary btn-sm" data-action="open-import-screenshot" style="margin-top:14px">' + icon('image') + '导入截图补充</button></div>';
    } else {
      const byPool = new Map();
      for (const item of data.items || []) {
        const pid = Number(item.pool_type);
        if (!byPool.has(pid)) byPool.set(pid, []);
        byPool.get(pid).push(item);
      }
      const blocks = (data.pools || []).map(p => {
        const items = byPool.get(Number(p.id)) || [];
        if (!items.length) return '';
        const range = screenshotRangeText(items[0]);
        return '<div class="shot-pool-block">' +
          '<div class="shot-pool-head">' +
          '<div class="shot-pool-title">' + icon(Number(p.id) % 2 === 0 ? 'sword' : 'users') + '<span>' + esc(p.name) + '</span><b>' + fmtInt(items.length) + '<small>张</small></b></div>' +
          (range ? '<span class="shot-pool-range" title="截图顶部显示的该卡池时间范围；截图不包含单条五星的精确时间">截图范围 ' + esc(range) + '</span>' : '') +
          '</div>' +
          '<div class="five-list tall">' + items.map(rec => screenshotFiveRow(rec)).join('') + '</div>' +
          '</div>';
      }).join('');
      body = '<div class="shot-history">' + blocks + '</div>' + renderScreenshotImports(data.imports || []);
      if (S.screenshotsLoading) body += '<div class="records-loading" style="padding:12px 0 2px"><span class="spinner sm"></span>正在更新截图补充…</div>';
    }
    return toolbar + notice + body;
  }

  // ================================================================ records page
  function renderRecords() {
    const d = S.data;
    if (!d.active_uid) {
      return '<div class="records-panel"><div class="records-empty"><strong>还没有本地抽卡记录</strong>导入官方链接或云鸣潮 JSON 后，每一条唤取都会归档在这里。<br><button class="btn btn-primary btn-sm" data-action="open-import" style="margin-top:14px">' + icon('upload') + '导入抽卡记录</button></div></div>';
    }
    normalizeRecordSource();
    if (S.recordSource === 'full' && d.full_history_available) {
      return '<div class="records-panel">' + renderRecordSourceTabs() + renderFullFiveStarHistory() + '</div>';
    }
    if (S.recordSource === 'screenshot') {
      return '<div class="records-panel">' + renderRecordSourceTabs() + renderScreenshotRecords() + '</div>';
    }
    const fullHint = d.full_history_available
      ? '<div class="screenshot-note">' + icon('info') + '<div><strong>官方接口只返回最近约 180 天。</strong>更早的五星已由截图补进完整历史与总抽数；当前列表仍保留官方逐抽原始明细。' +
        ' <button class="link-btn" data-action="record-source" data-source="full">查看完整五星历史' + icon('chevronRight') + '</button></div></div>'
      : '';
    const f = S.recordFilters;
    const pool = poolOf(f.pool);
    const activeFilters = Boolean(f.pool || f.rarity || f.q);
    const poolOpts = '<option value="">全部卡池</option>' + d.pools.map(p => {
      const count = S.records && S.records.counts && S.records.counts.pools ? S.records.counts.pools[String(p.id)] : null;
      return '<option value="' + p.id + '"' + (String(f.pool) === String(p.id) ? ' selected' : '') + '>' + esc(p.name) + (count != null ? '（' + fmtInt(count) + '）' : '') + '</option>';
    }).join('');
    const segs = [['', '全部'], ['5', '5★'], ['4', '4★'], ['3', '3★']].map(([val, label]) =>
      '<button class="seg-btn' + (String(f.rarity) === val ? ' active' : '') + '" data-action="record-rarity" data-rarity="' + val + '">' + label + '</button>'
    ).join('');
    const countHtml = S.recordsLoading && !S.records
      ? '读取中…'
      : (S.records
        ? (activeFilters ? '筛选 <b>' + fmtInt(S.records.total) + '</b> / 共 ' + fmtInt(S.records.all_total) + ' 条' : '共 <b>' + fmtInt(S.records.all_total) + '</b> 条记录')
        : '');
    const toolbar = '<div class="records-toolbar">' +
      '<div class="search-box">' + icon('search') + '<input id="record-search" type="search" autocomplete="off" placeholder="搜索角色 / 武器名称" value="' + esc(f.q) + '" aria-label="搜索角色或武器名称"></div>' +
      '<div class="filter-select"><select id="record-pool" aria-label="按卡池筛选">' + poolOpts + '</select></div>' +
      '<div class="seg" role="group" aria-label="按星级筛选">' + segs + '</div>' +
      '<div class="records-toolbar-right">' + (activeFilters ? '<button class="clear-filter" data-action="clear-record-filters">' + icon('x') + '清除筛选</button>' : '') + '<span class="records-count">' + countHtml + '</span></div>' +
      '</div>';
    let body;
    if (S.recordsError) {
      body = '<div class="global-error" style="margin:14px 0 0">' + icon('alert') + '<div><b>读取记录失败：</b>' + esc(S.recordsError) + '<div style="margin-top:8px"><button class="btn btn-sm" data-action="retry-records">' + icon('refresh') + '重试</button></div></div></div>';
    } else if (S.recordsLoading && !S.records) {
      body = '<div class="records-loading"><span class="spinner sm"></span>正在读取本地记录…</div>';
    } else if (S.records && S.records.total === 0) {
      if (activeFilters) {
        body = '<div class="records-empty"><strong>没有符合筛选条件的记录</strong>换一个关键词，或者清除筛选条件再试试。<br><button class="btn btn-sm" data-action="clear-record-filters" style="margin-top:13px">' + icon('x') + '清除筛选</button></div>';
      } else {
        body = '<div class="records-empty"><strong>还没有本地抽卡记录</strong>导入官方链接或云鸣潮 JSON，记录会自动归档到这里。<br><button class="btn btn-primary btn-sm" data-action="open-import" style="margin-top:13px">' + icon('upload') + '导入抽卡记录</button></div>';
      }
    } else if (S.records) {
      const rows = S.records.items.map(renderRecordRow).join('');
      const header = '<div class="record-row is-head"><span>物品</span><span>星级</span><span>卡池</span><span>保底</span><span>结果</span><span>时间</span></div>';
      body = '<div class="records-table-wrap' + (S.recordsLoading ? ' is-loading' : '') + '"><div class="records-table">' + header + rows + '</div></div>';
      if (S.recordsLoading) body += '<div class="records-loading" style="padding:12px 0 2px"><span class="spinner sm"></span>正在更新记录…</div>';
    } else {
      body = '<div class="records-loading"><span class="spinner sm"></span>正在读取本地记录…</div>';
    }
    const pager = S.records && S.records.pages > 1 ? renderPager(S.records.page, S.records.pages, S.records.total) : '';
    const foot = '<div class="records-foot">' +
      '<span class="records-tip">' + icon('info') + '「歪」表示小保底抽到常驻五星角色；大保底必出的 UP 不重复计入歪率分母。</span>' +
      pager +
      '</div>';
    return '<div class="records-panel">' + renderRecordSourceTabs() + fullHint + toolbar + body + (S.records && S.records.total > 0 ? foot : '') + '</div>';
  }

  function renderRecordRow(rec) {
    const q = Number(rec.quality) || 3;
    const off = Boolean(rec.is_off_banner);
    const starsCls = q === 5 ? 'stars-5' : (q === 4 ? 'stars-4' : 'stars-3');
    const stars = '★'.repeat(q);
    const rarityWord = q === 5 ? '五星' : (q === 4 ? '四星' : '三星');
    const typeName = rarityWord + (rec.resource_type || '');
    let outcome;
    if (q === 5) outcome = outcomeBadge(rec);
    else if (q === 4) outcome = '<span class="badge badge-purple">四星</span>';
    else outcome = '<span class="badge badge-ghost">三星</span>';
    let pity = '<span class="record-pity is-empty">—</span>';
    if (q === 5) {
      const hardCls = off || rec.outcome === 'guaranteed_up' ? ' is-hard' : '';
      pity = '<span class="record-pity' + hardCls + '">第 ' + fmtInt(rec.pity) + ' 抽</span>';
    }
    const time = rec.time ? String(rec.time) : '';
    return '<div class="record-row' + (off ? ' is-off' : '') + '">' +
      '<div class="record-item">' + avatarHtml(rec) + '<div class="record-name-wrap"><span class="record-name">' + esc(rec.name) + '</span><span class="record-type">' + esc(typeName) + '</span></div></div>' +
      '<span class="record-stars ' + starsCls + '">' + stars + '</span>' +
      '<span class="record-pool">' + esc(rec.pool_name || '') + '</span>' +
      pity +
      '<div class="record-outcome">' + outcome + '</div>' +
      '<span class="record-time">' + esc(time.slice(0, 10)) + '<small>' + esc(time.slice(11, 16)) + '</small></span>' +
      '</div>';
  }

  function renderPager(page, pages, total) {
    const items = [];
    const nums = [];
    if (pages <= 7) {
      for (let i = 1; i <= pages; i++) nums.push(i);
    } else {
      const set = new Set([1, pages, page, page - 1, page + 1]);
      if (page <= 3) { set.add(2); set.add(3); set.add(4); }
      if (page >= pages - 2) { set.add(pages - 1); set.add(pages - 2); set.add(pages - 3); }
      const sorted = Array.from(set).filter(n => n >= 1 && n <= pages).sort((a, b) => a - b);
      let prev = 0;
      for (const n of sorted) {
        if (n - prev > 1) nums.push('…');
        nums.push(n);
        prev = n;
      }
    }
    let html = '<div class="pager"><span class="pager-info">第 ' + page + ' / ' + pages + ' 页</span>';
    html += '<button class="pager-btn" data-action="records-page" data-page="' + (page - 1) + '"' + (page <= 1 ? ' disabled' : '') + ' aria-label="上一页">' + icon('chevronLeft') + '</button>';
    for (const n of nums) {
      if (n === '…') html += '<span class="pager-ellipsis">…</span>';
      else html += '<button class="pager-btn' + (n === page ? ' active' : '') + '" data-action="records-page" data-page="' + n + '">' + n + '</button>';
    }
    html += '<button class="pager-btn" data-action="records-page" data-page="' + (page + 1) + '"' + (page >= pages ? ' disabled' : '') + ' aria-label="下一页">' + icon('chevronRight') + '</button></div>';
    return html;
  }

  // ================================================================ data page
  function renderData() {
    const d = S.data;
    const accounts = d.accounts || [];
    const current = activeAccount();
    const totalRecords = accounts.reduce((s, a) => s + a.record_count, 0);
    const totalScreenshots = accounts.reduce((s, a) => s + (Number(a.screenshot_count) || 0), 0);
    const dir = d.data_dir || '';
    let actions = '<button class="btn btn-sm" data-action="open-data-dir">' + icon('folder') + '打开数据目录</button>';
    if (current) actions += '<button class="btn btn-sm" data-action="export-account" data-uid="' + esc(current.uid) + '">' + icon('download') + '导出当前账号</button>';
    actions += '<button class="btn btn-sm" data-action="export-all">' + icon('download') + '导出全部账号</button>';
    actions += '<button class="btn btn-sm btn-teal" data-action="import-backup">' + icon('upload') + '导入本地存档 JSON</button>';
    actions += '<button class="btn btn-sm" data-action="open-import-screenshot">' + icon('image') + '导入截图补充</button>';
    if (d.can_shutdown) actions += '<button class="btn btn-sm btn-danger" data-action="shutdown-app">' + icon('power') + '退出程序</button>';
    const archiveCard = '<div class="data-card">' +
      '<div class="data-card-head"><span class="data-icon">' + icon('database') + '</span><div><h3 class="data-card-title">本地存档</h3><p class="data-card-sub">所有记录都保存在程序目录的 data 文件夹内</p></div></div>' +
      '<div class="data-dir" title="' + esc(dir) + '">' + icon('folder') + '<code>' + esc(dir) + '</code></div>' +
      '<div class="data-stats">' +
      '<div class="data-stat"><span>本地账号</span><strong>' + fmtInt(accounts.length) + '<small>个</small></strong></div>' +
      '<div class="data-stat"><span>官方逐抽</span><strong>' + fmtInt(totalRecords) + '<small>条</small></strong></div>' +
      '<div class="data-stat"><span>截图补充</span><strong>' + fmtInt(totalScreenshots) + '<small>张</small></strong></div>' +
      '<div class="data-stat"><span>自动备份</span><strong>' + fmtInt(d.backup_count || 0) + '<small>份</small></strong></div>' +
      '</div>' +
      '<div class="data-actions">' + actions + '</div>' +
      '<p class="data-hint">数据库为 <code>data/gacha.db</code>，每次导入前自动备份到 <code>data/backups</code>（每个账号最多保留 20 份）；备份与导出同时包含官方逐抽记录、截图补充五星与完整截图历史。将整个程序文件夹复制到其他盘或电脑，记录会一起带走。</p>' +
      '</div>';
    const importsCard = '<div class="data-card">' +
      '<div class="data-card-head"><span class="data-icon teal">' + icon('clock') + '</span><div><h3 class="data-card-title">最近导入</h3><p class="data-card-sub">' + (current ? 'UID ' + esc(current.uid) + ' 的导入与合并记录' : '导入记录会在合并后显示在这里') + '</p></div></div>' +
      (d.recent_imports && d.recent_imports.length ? '<div class="import-list">' + d.recent_imports.map(renderImportRow).join('') + '</div>' : '<div class="summary-empty">还没有导入记录。每次通过链接或本地存档导入后，都会在这里留下记录。</div>') +
      '</div>';
    const left = archiveCard + importsCard;

    const releasePages = (d.update && d.update.release_pages) || {};
    const giteeReleasePage = releasePages.gitee || UPDATE_RELEASE_URLS.gitee;
    const githubReleasePage = releasePages.github || UPDATE_RELEASE_URLS.github;
    const updateCard = '<div class="data-card update-card">' +
      '<div class="data-card-head"><span class="data-icon teal">' + icon('refresh') + '</span><div><h3 class="data-card-title">版本与更新</h3><p class="data-card-sub">每 3 天首次启动自动检查 · 也支持手动检查 Gitee / GitHub</p></div></div>' +
      '<div class="update-current-row"><div><span>当前版本</span><strong>v' + esc(d.version || '1.0.0') + '</strong></div><span class="pill">自动检查</span></div>' +
      '<p class="update-policy">距最近一次成功检查满 3 天后，首次启动会自动检查一次；手动检查成功也会重新计时。发现新版本后默认优先从 Gitee（码云）下载，也可以在更新弹窗中手动切换到 GitHub；更新包会校验 SHA-256，确认无误后再由本机安装脚本替换程序文件；<code>data</code> 文件夹中的抽卡记录、备份与日志会保留。</p>' +
      '<div class="data-actions">' +
      '<button class="btn btn-sm btn-primary" data-action="check-update">' + icon('refresh') + '检查更新</button>' +
      '<a class="btn btn-sm" href="' + esc(giteeReleasePage) + '" target="_blank" rel="noopener noreferrer">' + icon('external') + 'Gitee 发布页</a>' +
      '<a class="btn btn-sm" href="' + esc(githubReleasePage) + '" target="_blank" rel="noopener noreferrer">' + icon('external') + 'GitHub 发布页</a>' +
      '</div>' +
      '</div>';
    const accountsCard = '<div class="data-card">' +
      '<div class="data-card-head"><span class="data-icon blue">' + icon('users') + '</span><div><h3 class="data-card-title">账号列表</h3><p class="data-card-sub">不同 UID 的抽卡记录分开保存在同一个本地数据库中</p></div></div>' +
      (accounts.length ? '<div class="account-list">' + accounts.map(renderAccountRow).join('') + '</div>' : '<div class="summary-empty">还没有账号记录。导入官方链接或云鸣潮 JSON 后，会自动建立本地账号。</div>') +
      '</div>';
    const defsCard = '<div class="data-card">' +
      '<div class="data-card-head"><span class="data-icon">' + icon('info') + '</span><div><h3 class="data-card-title">计算口径与数据说明</h3><p class="data-card-sub">看懂每一个数字是怎么算出来的</p></div></div>' +
      '<ol class="defs">' +
      '<li><span class="def-dot">1</span><div><b>小保底：</b>距离下一位五星的硬保底抽数。角色 / 武器池为 80 抽，新手池为 50 抽，感恩定向为 1 抽。</div></li>' +
      '<li><span class="def-dot">2</span><div><b>大保底：</b>从现在起最坏情况下必得限定 UP 的抽数。小保底未歪时 = 小保底剩余 + 80；歪到常驻后进入大保底，下一位五星必为 UP，此时大保底 = 小保底剩余。只有 50/50 角色池显示。</div></li>' +
      '<li><span class="def-dot">3</span><div><b>抽卡中位数 / 平均抽数：</b>该池每个五星（包括歪到的常驻五星）从上一个五星之后到本次出货所花费的抽数，取中位数或平均值。</div></li>' +
      '<li><span class="def-dot">4</span><div><b>平均每 UP 抽数：</b>该池总抽数 ÷ 获得的 UP 五星数。武器 UP 池显示为「平均每金抽数」（总抽数 ÷ 五星武器数）；常驻 / 新手池没有 UP，因此显示「五星平均」。</div></li>' +
      '<li><span class="def-dot">5</span><div><b>歪常驻概率：</b>歪到常驻五星的次数 ÷ 小保底次数。触发大保底后必出的 UP 不计入分母。角色活动、角色新旅、角色联动、角色忆旅为 50/50 角色池；常驻、新手、武器池没有「歪」的概念，因此不标歪也不计算歪率。总览的「歪出常驻总计」汇总全部 50/50 角色池，限定角色卡上的「歪出常驻 · 本池总计」只统计角色活动池。</div></li>' +
      '<li><span class="def-dot">6</span><div><b>歪的标注：</b>只有在 50/50 角色池中抽到常驻五星（维里奈、安可、卡卡罗、鉴心、凌阳）才会标记「歪」。抽到当期 UP 标记「UP」，大保底必出的 UP 标记「大保底」。</div></li>' +
      '<li><span class="def-dot">7</span><div><b>起点周期说明：</b>每个卡池最早的一位五星，其花费抽数从本地最早记录开始计算。如果本地记录并非从账号第一抽开始，这个起点周期可能不完整；之后的周期与当前保底计数仍按已导入记录精确计算。</div></li>' +
      '<li><span class="def-dot">8</span><div><b>欧非统计：</b>最欧 / 最非角色只统计限定角色池（角色活动唤取）中的限定五星角色（UP），<b>不含歪出的常驻五星</b>。同一角色的所有获得合并计算，累计花费包含为获得这些 UP 而歪到常驻的抽数（例如歪 80 抽后大保底 80 抽，合计 160 抽），再除以获得的 UP 数量，按平均每个 UP 花费比较；平均并列时比较累计总花费，仍并列取较早出货的角色。卡片显示累计花费（含歪）、出货次数和平均每个 UP（含歪）。最欧 / 最非限定武器按同名武器累计花费 ÷ 出货把数后的平均每把花费比较。新增的「花费最多抽的角色」按同名角色的累计总花费（含歪）最高选择，与按平均选择的最非角色不同。「歪得最多的常驻角色」统计限定角色池中歪出次数最多的常驻五星，显示歪出次数与平均每次歪出的抽数（该角色所有歪出记录的出货抽数平均）。「每次五星平均」= 每次五星出货周期的平均花费；「平均每 UP」= 卡池总抽数 ÷ UP 数量；这两个平均值都按每次出货计算，不按角色累计。</div></li>' +
      '<li><span class="def-dot">9</span><div><b>导出长图：</b>顶部「导出长图」会先打开系统「另存为」窗口，默认位置为桌面，默认文件名为 <code>抽卡统计_日期.png</code>（例如 抽卡统计_2026-12-22.png），可以自行选择其他文件夹。保存成功后弹窗会直接显示长图预览，并可点击「查看长图」放大查看，不依赖系统的图片关联程序。若浏览器无法打开另存为窗口，或写入所选位置失败，会自动改由本地程序保存到桌面；桌面也不可写时改存到程序目录的 <code>data/exports</code>。长图不包含三星、四星的逐条记录。</div></li>' +
      '<li class="warn"><span class="def-dot">!</span><div><b>官方接口一般只保留最近约 180 天的记录。</b>建议定期导入归档；旧记录会一直留在本地，新导入只补充新增部分，不会删除或覆盖旧记录。</div></li>' +
      '</ol>' +
      '<div class="privacy-card">' + icon('shield') + '<div><strong>数据只在本机</strong><p>导入抽卡链接或云鸣潮 JSON 时，程序只把其中的必要参数发送给库洛官方的抽卡记录接口来读取数据，不经过任何第三方服务器。云鸣潮凭证只含 playerId / recordId，程序会自动补全国服接口所需的固定卡池与区服参数。当前 UP 卡池读取鸣潮官方游戏内公告的公开内容，只保存在本机的 <code>data/banner_cache.json</code>；不会上传本地抽卡记录。角色头像、武器图标与全部抽卡记录都保存在这个文件夹里，断网也能查看（卡池卡片会显示上次缓存）。</p></div></div>' +
      '</div>';
    const right = updateCard + accountsCard + defsCard;
    return '<div class="data-grid"><div>' + left + '</div><div>' + right + '</div></div>';
  }

  function renderImportRow(item) {
    const isBackup = item.source === 'backup';
    const breakdown = (item.by_pool || []).filter(p => p.incoming > 0).map(p => p.name + ' +' + p.added + (p.duplicates ? '（跳过 ' + p.duplicates + '）' : '')).join(' · ');
    return '<div class="import-row">' +
      '<span class="import-icon' + (isBackup ? ' backup' : '') + '">' + icon(isBackup ? 'fileText' : 'upload') + '</span>' +
      '<div class="import-main"><div class="import-title"><span>' + (isBackup ? '导入本地存档' : '官方链接 / 云鸣潮导入') + '</span><span class="import-time">' + esc(fmtLocalIso(item.imported_at)) + '</span></div>' +
      '<div class="import-counts">新增 <b class="add">' + fmtInt(item.new_count) + '</b> 条 · 跳过重复 <b class="dup">' + fmtInt(item.duplicate_count) + '</b> 条 · 本次读取 ' + fmtInt(item.incoming_count) + ' 条</div>' +
      (breakdown ? '<div class="import-breakdown">' + esc(breakdown) + '</div>' : '') +
      '</div></div>';
  }

  function renderAccountRow(acc) {
    const isActive = acc.uid === S.data.active_uid;
    const shotCount = Number(acc.screenshot_count) || 0;
    const sourceLabel = acc.last_source === 'backup' ? '本地存档' : (acc.last_source === 'screenshot' ? '截图补充' : '官方链接');
    return '<div class="account-row' + (isActive ? ' is-active' : '') + '">' +
      '<div class="account-top"><div class="account-uid">UID ' + esc(acc.uid) + (isActive ? '<span class="tag-current">当前</span>' : '') + '</div><span class="records-count"><b>' + fmtInt(acc.record_count) + '</b> 条官方' + (shotCount ? ' · <b>' + fmtInt(shotCount) + '</b> 张截图' : '') + '</span></div>' +
      '<div class="account-meta">最早记录 <b>' + esc(fmtDateTime(acc.first_time)) + '</b> · 最近记录 <b>' + esc(fmtDateTime(acc.last_time)) + '</b><br>最近导入 <b>' + esc(fmtLocalIso(acc.last_import_at)) + '</b> · 来源 ' + sourceLabel + '</div>' +
      '<div class="account-actions">' +
      (isActive ? '' : '<button class="btn btn-sm btn-teal" data-action="switch-account" data-uid="' + esc(acc.uid) + '">' + icon('refresh') + '切换到此账号</button>') +
      '<button class="btn btn-sm" data-action="export-account" data-uid="' + esc(acc.uid) + '">' + icon('download') + '导出</button>' +
      '<button class="btn btn-sm btn-danger" data-action="wipe-account" data-uid="' + esc(acc.uid) + '">' + icon('trash') + '清空</button>' +
      '</div></div>';
  }

  // ================================================================ modal root
  function renderModal() {
    const root = document.getElementById('modal-root');
    const modal = S.modal;
    if (!modal) {
      root.innerHTML = '';
      document.body.classList.remove('modal-open');
      return;
    }
    document.body.classList.add('modal-open');
    let inner = '';
    let sizeClass = '';
    if (modal.type === 'import') inner = renderImportModal(modal);
    else if (modal.type === 'poster') inner = renderPosterModal(modal);
    else if (modal.type === 'result') { inner = renderResultModal(modal); sizeClass = ' modal-sm'; }
    else if (modal.type === 'wipe') { inner = renderWipeModal(modal); sizeClass = ' modal-sm'; }
    else if (modal.type === 'update') { inner = renderUpdateModal(modal); sizeClass = ' modal-update'; }
    // 更新弹窗在检查结果 / 错误 / 进度阶段之间切换时不要每次重新播放
    // 淡入和滑入动画；否则页面会随着轮询不断“闪”。
    const reuseUpdateModal = modal.type === 'update' && Boolean(root.querySelector('.modal.modal-update'));
    const enterClass = reuseUpdateModal ? ' no-enter' : '';
    root.innerHTML = '<div class="modal-backdrop' + enterClass + '" data-action="close-modal"><div class="modal' + sizeClass + enterClass + '" role="dialog" aria-modal="true">' + inner + '</div></div>';
  }

  function renderImportTabs(modal) {
    const mode = modal.mode === 'screenshot' ? 'screenshot' : 'link';
    return '<div class="import-modes" role="tablist" aria-label="导入方式">' +
      '<button class="import-mode' + (mode === 'link' ? ' active' : '') + '" data-action="import-mode" data-mode="link">' + icon('link') + '<span><b>官方逐抽</b><small>官方链接 / 云鸣潮 JSON</small></span></button>' +
      '<button class="import-mode' + (mode === 'screenshot' ? ' active' : '') + '" data-action="import-mode" data-mode="screenshot">' + icon('image') + '<span><b>截图补充五星</b><small>鸣潮工坊 / Q群机器人长截图</small></span></button>' +
      '</div>';
  }

  function renderImportModal(modal) {
    const mode = modal.mode === 'screenshot' ? 'screenshot' : 'link';
    let body;
    if (modal.loading) {
      if (mode === 'screenshot') {
        const reviewBusy = modal.loadingKind === 'review';
        const busyTitle = modal.loadingKind === 'commit' ? '正在写入截图历史' : (reviewBusy ? '正在匹配正式素材并继续识别' : '正在识别截图');
        const busyDetail = modal.loadingKind === 'commit'
          ? '正在核对特征码并写入截图历史、合并完整五星记录与总抽数；官方逐抽明细不会改写。'
          : (reviewBusy
            ? '正在按你填写的正式名称匹配官方五星素材，并继续核对尚未确认的卡片…'
            : '正在本地读取特征码、当前页签、每张五星的抽数与当前保底，默认不上传网络。<br>首次识别会加载本地 OCR 模型，请稍候几秒到十几秒。');
        body = '<div class="import-loading"><span class="spinner"></span><strong>' + busyTitle + '</strong><span>' + busyDetail + '</span><div class="import-loading-bar"><i></i></div></div>';
      } else {
        body = '<div class="import-loading"><span class="spinner"></span><strong>正在读取官方抽卡记录</strong><span>正在向库洛官方接口查询全部 13 个卡池…<br>读取完成后，新记录会自动增量写入本地存档，重复部分不会重复计入。</span><div class="import-loading-bar"><i></i></div></div>';
      }
    } else if (modal.result) {
      body = mode === 'screenshot' ? renderScreenshotResult(modal) : renderLinkResult(modal.result);
    } else if (mode === 'screenshot' && modal.review) {
      body = renderScreenshotReview(modal);
    } else if (mode === 'screenshot' && modal.screenshot) {
      body = renderScreenshotPreview(modal);
    } else {
      body = renderImportTabs(modal) + (mode === 'screenshot' ? renderScreenshotForm(modal) : renderImportForm(modal));
    }
    const closable = !modal.loading;
    const subtitle = mode === 'screenshot'
      ? (modal.review
        ? '有五星图标无法可靠识别；填写正式名称后会匹配官方素材并继续核对，尚未写入任何数据。'
        : '支持旧版 Q群面板与新版鸣潮工坊「抽卡总结」长截图；特征码决定写入账号，本地没有该特征码时可新建账号，每个卡池页签需分别截图。当前垫抽为 0 时没有“已垫 N 抽”行也可以识别。')
      : '支持官方抽卡链接与云鸣潮复制的 JSON 凭证。读取全部卡池并增量保存到本地，不经过第三方。';
    return '<div class="modal-head">' +
      '<div class="modal-logo"><img src="/assets/logo_256.png" alt="秧秧"></div>' +
      '<div class="modal-head-text"><h2>导入抽卡记录</h2><p>' + subtitle + '</p></div>' +
      (closable ? '<button class="modal-close" data-action="close-modal" aria-label="关闭">' + icon('x') + '</button>' : '') +
      '</div>' +
      '<div class="modal-body">' + body + '</div>';
  }

  function renderImportForm(modal) {
    let err = '';
    if (modal.error) {
      err = '<div class="alert alert-error" style="margin-bottom:13px">' + icon('alert') + '<div><strong>' + esc(modal.error.message || '导入失败') + '</strong>' + (modal.error.detail ? '<div class="alert-detail">' + esc(modal.error.detail) + '</div>' : '') + (modal.error.code === 'link_expired' ? '<div class="alert-detail">小提示：抽卡凭证过期后，请重新打开「唤取记录」，获取最新的官方链接或云鸣潮 JSON 再导入。</div>' : '') + '</div></div>';
    }
    return err +
      '<div class="guide-strip">' +
      '<div class="guide-step"><span class="guide-no">1</span><p><b>打开抽卡记录</b><br>游戏内「唤取 → 唤取记录」，或云·鸣潮的「唤取记录」。</p></div>' +
      '<div class="guide-step"><span class="guide-no">2</span><p><b>复制链接或 JSON</b><br>官方长链接、云鸣潮 JSON 均可；PC 端也可从 Client.log 提取。</p></div>' +
      '<div class="guide-step"><span class="guide-no">3</span><p><b>粘贴并导入</b><br>自动识别格式与区服；重复记录跳过，旧记录不受影响。</p></div>' +
      '</div>' +
      '<div class="guide-detail">支持两种凭证：<b>① 官方长链接</b> <code>https://aki-gm-resources...</code>（PC 端可在 <code>Client.log</code> 中查找，或点「从 Client.log 提取」自动处理）；<b>② 云鸣潮复制的 JSON</b> <code>{"playerId": 123456789, "recordId": "..."}</code>，程序会自动补全国服卡池与区服参数。凭证过期后，重新打开「唤取记录」再获取即可。</div>' +
      '<form id="import-form" autocomplete="off">' +
      '<div class="import-label"><label for="import-url">官方抽卡链接 / 云鸣潮 JSON</label><span>自动识别 · 支持国服 / 国际服</span></div>' +
      '<textarea id="import-url" class="import-textarea" spellcheck="false" placeholder="粘贴官方抽卡链接，或云鸣潮复制的 JSON，例如：&#10;{&quot;playerId&quot;: 123456789, &quot;recordId&quot;: &quot;xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx&quot;}&#10;或 https://aki-gm-resources.aki-game.com/aki/gacha/index.html#/record?...">' + esc(modal.url || '') + '</textarea>' +
      '<div class="import-tools">' +
      '<button type="button" class="btn btn-sm" data-action="paste-clipboard">' + icon('clipboard') + '从剪贴板粘贴</button>' +
      '<button type="button" class="btn btn-sm" data-action="extract-log">' + icon('fileText') + '从 Client.log 提取</button>' +
      '</div>' +
      '<p class="import-note">' + icon('shield') + '<span>链接或 JSON 中的必要参数只会发送给库洛官方的抽卡记录接口；返回的记录保存在本机，不会上传到任何其他服务器。</span></p>' +
      '<div class="import-actions"><button type="button" class="btn" data-action="close-modal">取消</button><button type="submit" class="btn btn-primary">' + icon('upload') + '读取并导入</button></div>' +
      '</form>';
  }

  function renderScreenshotForm(modal) {
    const current = activeAccount();
    let err = '';
    if (modal.error) {
      err = '<div class="alert alert-error" style="margin-bottom:13px">' + icon('alert') + '<div><strong>' + esc(modal.error.message || '识别失败') + '</strong>' + (modal.error.detail ? '<div class="alert-detail">' + esc(modal.error.detail) + '</div>' : '') + '</div></div>';
    }
    const hasFile = Boolean(modal.file || modal.fileName);
    const fileName = modal.fileName || (modal.file && modal.file.name) || '';
    const sizeText = modal.file && modal.file.size ? fmtFileSize(modal.file.size) : '';
    const dropInner = fileName
      ? icon('image') + '<strong>' + esc(fileName) + '</strong><span>' + esc(sizeText) + ' · 点击可重新选择截图</span>'
      : icon('image') + '<strong>选择完整长截图</strong><span>PNG / JPG / WebP，需包含顶部特征码与卡池页签；可分批上传不同页签</span>';
    const accountBlock = current
      ? '<div class="shot-account">' + icon('shield') + '<div><span>当前账号 UID</span><strong>' + esc(current.uid) + '</strong></div><div class="shot-account-tip">截图的特征码决定写入哪个本地账号；如果本地没有该特征码，确认后会新建独立账号。如果该特征码属于另一个已存在账号，请先切换账号再导入。</div></div>'
      : '<div class="shot-account">' + icon('user') + '<div><span>还没有本地账号</span><strong>可直接用截图新建账号</strong></div><div class="shot-account-tip">确认识别结果后会以截图顶部特征码作为账号 UID，新建本地账号并写入当前页签。</div></div>';
    return err +
      '<div class="shot-steps">' +
      '<div class="shot-step"><span>1</span><p><b>生成完整长图</b><br>在 Q群机器人或鸣潮工坊导出包含顶部资料区的五星历史长图。新版鸣潮工坊请停留在「抽卡总结」，武器 / 常驻 / 联动 / 新手等每个页签分别截图，并让当前选中的页签完整显示，避免被横向滚动裁掉。</p></div>' +
      '<div class="shot-step"><span>2</span><p><b>核对特征码</b><br>截图顶部特征码将作为账号 UID；本地没有对应账号时，可在识别结果中确认新建。</p></div>' +
      '<div class="shot-step"><span>3</span><p><b>补全完整历史</b><br>旧五星与总抽数并入完整历史；新版总结页没有日期，时间按识别时间估算。已有五星全部跳过，官方逐抽明细不变。</p></div>' +
      '</div>' +
      '<form id="screenshot-form" autocomplete="off">' +
      accountBlock +
      '<input id="screenshot-file" class="shot-file-input" type="file" accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp">' +
      '<label class="shot-drop' + (hasFile ? ' has-file' : '') + '" for="screenshot-file">' + dropInner + '</label>' +
      '<p class="import-note">' + icon('info') + '<span>截图只包含五星卡图、每张五星的抽数、当前保底与汇总（旧版含日期范围），没有单条五星的精确时间或三/四星明细。新版鸣潮工坊一张截图只显示一个卡池页签，其他页签需要分别上传；当前垫抽为 0 时页面可能不显示“已垫 N 抽”行，程序会按 0 抽处理。导入后会补全完整五星历史，但四星 / 三星数量与四星保底仍只按官方逐抽记录统计。</span></p>' +
      '<div class="import-actions"><button type="button" class="btn" data-action="close-modal">取消</button><button type="submit" class="btn btn-primary">' + icon('search') + '开始识别</button></div>' +
      '</form>';
  }

  function renderScreenshotReview(modal) {
    const review = modal.review || {};
    const unresolved = review.unresolved || [];
    const manual = modal.manual || {};
    let err = '';
    if (modal.error) {
      err = '<div class="alert alert-error" style="margin-bottom:13px">' + icon('alert') + '<div><strong>' + esc(modal.error.message || '名称确认失败') + '</strong>' + (modal.error.detail ? '<div class="alert-detail">' + esc(modal.error.detail) + '</div>' : '') + '</div></div>';
    }
    const targetUid = review.target_uid || review.feature_code || '';
    const isNewAccount = Boolean(review.new_account);
    const total = Number(review.total_cards) || 0;
    const count = unresolved.length;
    const meta = '<div class="result-meta">' +
      '<span class="pill pill-ok">' + icon('shield') + '特征码 ' + esc(review.feature_code || '') + (isNewAccount ? ' · 将新建账号' : ' · 与 UID 一致') + '</span>' +
      '<span class="pill">' + icon('user') + (isNewAccount ? '新建账号 UID ' : '写入账号 UID ') + esc(targetUid) + '</span>' +
      '<span class="pill">' + icon('image') + esc(review.source_name || modal.fileName || '完整截图') + '</span>' +
      '<span class="pill">' + icon('lock') + '本地识别 · 不上传</span>' +
      '</div>';
    const items = unresolved.map((item, index) => {
      const kind = item.kind === 'weapon' ? 'weapon' : 'character';
      const kindName = kind === 'weapon' ? '武器' : '角色';
      const key = String(item.key || '');
      const current = String(manual[key] || '');
      const ordinal = Number(item.ordinal) || 0;
      const pity = item.pity != null ? Number(item.pity) : null;
      let desc = String(item.description || '');
      if (!desc) {
        desc = '第 ' + fmtInt(ordinal) + ' 个' + kindName + (pity != null ? '（' + fmtInt(pity) + ' 抽）' : '');
      }
      const image = item.image
        ? '<img src="' + esc(item.image) + '" alt="第 ' + fmtInt(ordinal) + ' 个待确认的五星' + kindName + '图标" draggable="false">'
        : '<span class="shot-review-noimg">' + icon('image') + '</span>';
      return '<div class="shot-review-item">' +
        '<div class="shot-review-thumb">' + image + '</div>' +
        '<div class="shot-review-body">' +
        '<div class="shot-review-position">' + esc(desc) + '</div>' +
        '<div class="shot-review-label-row"><label for="shot-review-name-' + index + '">正式' + kindName + '名称</label><span>需与官方五星素材名称完全一致</span></div>' +
        '<input id="shot-review-name-' + index + '" class="shot-review-input" type="text" autocomplete="off" spellcheck="false" ' +
        'list="shot-candidates-' + kind + '" data-review-key="' + esc(key) + '" data-review-kind="' + kind + '" ' +
        'value="' + esc(current) + '" placeholder="输入或从候选列表中选择官方五星' + kindName + '名称">' +
        '<div class="shot-review-match" data-review-match="' + esc(key) + '">' + manualMatchMarkup(kind, current) + '</div>' +
        '</div></div>';
    }).join('');
    const kinds = Array.from(new Set(unresolved.map(item => item.kind === 'weapon' ? 'weapon' : 'character')));
    const datalists = kinds.map(kind => {
      const options = manualCandidates(kind).map(candidate =>
        '<option value="' + esc(candidate.name) + '" label="' + esc(candidate.sub) + '"></option>'
      ).join('');
      return '<datalist id="shot-candidates-' + kind + '">' + options + '</datalist>';
    }).join('');
    return err +
      '<div class="result-hero"><span class="result-icon gold">' + icon('search') + '</span><div><h3>还有 ' + fmtInt(count) + ' 张五星需要手动确认</h3><p>这些卡片无法可靠匹配到官方素材。请根据图片和位置填写正式名称；名称匹配后会继续识别，尚未写入任何数据。</p></div></div>' +
      meta +
      '<div class="shot-review-summary">本次共识别 ' + fmtInt(total) + ' 张五星，其中 ' + fmtInt(count) + ' 张待确认。确认后会使用对应的官方素材图片继续生成预览。</div>' +
      '<div class="shot-review-guide">' + icon('link') + '<div><b>不确定正式名称？</b>可点击 <a href="https://mcguide.kurogames.com/" target="_blank" rel="noopener noreferrer" title="在新窗口打开鸣潮官方攻略站查询">鸣潮官方攻略站' + icon('arrowUpRight') + '</a> 查询角色 / 武器名称，再回到这里填写。链接将在新窗口打开。</div></div>' +
      '<form id="screenshot-review-form" autocomplete="off">' +
      datalists +
      '<div class="shot-review-list">' + items + '</div>' +
      '<div class="shot-policy-note">' + icon('info') + '<div>名称只在本机与五星图鉴匹配，不会上传网络。全部确认后仍需在最终预览中点击确认才会写入存档；如果名称不在官方五星素材库中，不会写入猜测数据。</div></div>' +
      '<div class="result-actions"><button type="button" class="btn" data-action="screenshot-reset">' + icon('refresh') + '重新选择截图</button>' +
      '<button type="button" class="btn" data-action="close-modal">取消</button>' +
      '<button type="submit" class="btn btn-primary">' + icon('check') + '确认名称并继续识别</button></div>' +
      '</form>';
  }

  function renderScreenshotPreview(modal) {
    const shot = modal.screenshot || {};
    const p = shot.preview || {};
    const nNew = Number(p.new_count) || 0;
    const nDup = Number(p.duplicate_count) || 0;
    const total = Number(p.total_cards) || 0;
    const poolsWithNew = (p.pools || []).filter(pool => Number(pool.new) > 0);
    const poolCount = poolsWithNew.length;
    let err = '';
    if (modal.error) {
      err = '<div class="alert alert-error" style="margin-bottom:13px">' + icon('alert') + '<div><strong>' + esc(modal.error.message || '保存失败') + '</strong>' + (modal.error.detail ? '<div class="alert-detail">' + esc(modal.error.detail) + '</div>' : '') + '</div></div>';
    }
    const isNewAccount = Boolean(p.new_account);
    const targetUid = p.target_uid || p.uid || p.feature_code || '';
    const title = isNewAccount
      ? '将新建账号并导入 ' + fmtInt(nNew) + ' 张五星'
      : (nNew > 0 ? '识别完成，发现 ' + fmtInt(nNew) + ' 张可补充五星' : '本地已经包含这些五星');
    const subtitle = isNewAccount
      ? '本地没有特征码为 ' + targetUid + ' 的账号。确认后会以此 UID 新建独立账号，并把当前页签的五星、总抽数与当前保底写入完整历史；官方逐抽明细可稍后补充。'
      : (nNew > 0
        ? '会把本地没有的五星写入截图历史，并合并完整五星记录与总抽数；已在官方记录或以往截图中的 ' + fmtInt(nDup) + ' 张会被跳过，官方逐抽明细不会被修改。'
        : '共识别到 ' + fmtInt(total) + ' 张五星，本地官方记录与截图补充中全部已有；仍可更新这份截图的完整历史与总抽数。');
    let html = '<div class="result-hero"><span class="result-icon ' + (nNew > 0 ? 'gold' : 'neutral') + '">' + icon(nNew > 0 ? 'check' : 'shield') + '</span><div><h3>' + esc(title) + '</h3><p>' + esc(subtitle) + '</p></div></div>' +
      '<div class="result-meta">' +
      '<span class="pill pill-ok">' + icon('shield') + '特征码 ' + esc(p.feature_code || '') + (isNewAccount ? ' · 将新建账号' : ' · 与 UID 一致') + '</span>' +
      '<span class="pill">' + icon('user') + (isNewAccount ? '新建账号 UID ' : '写入账号 UID ') + esc(targetUid) + '</span>' +
      '<span class="pill">' + icon('image') + esc(p.source_name || '完整截图') + '</span>' +
      '<span class="pill">' + icon('lock') + '本地识别 · 不上传</span>' +
      '</div>' +
      '<div class="result-stats">' +
      '<div class="result-stat"><span>新增补充</span><strong class="teal">' + fmtInt(nNew) + '</strong></div>' +
      '<div class="result-stat"><span>已存在跳过</span><strong class="gold">' + fmtInt(nDup) + '</strong></div>' +
      '<div class="result-stat"><span>本次识别</span><strong>' + fmtInt(total) + '</strong></div>' +
      '<div class="result-stat"><span>新增涉及卡池</span><strong>' + fmtInt(poolCount) + '</strong></div>' +
      '</div>';
    if (p.duplicate_official != null || p.duplicate_screenshot != null) {
      html += '<div class="shot-skip-line">' + icon('info') + '<span>按官方记录跳过 ' + fmtInt(p.duplicate_official || 0) + ' 张，按以往截图补充跳过 ' + fmtInt(p.duplicate_screenshot || 0) + ' 张。</span></div>';
    }
    const totalParts = (p.pools || []).filter(pool => Number(pool.screenshot_total_pulls) > 0)
      .map(pool => esc(pool.name) + ' ' + fmtInt(pool.screenshot_total_pulls) + ' 抽');
    if (totalParts.length) {
      html += '<div class="shot-skip-line">' + icon('chart') + '<span>本图总抽数：' + totalParts.join(' · ') + '</span></div>';
    }
    if (p.warnings && p.warnings.length) {
      html += '<div class="result-warnings">' + p.warnings.map(w => '<div class="alert alert-warn">' + icon('alert') + '<div>' + esc(w) + '</div></div>').join('') + '</div>';
    }
    if (poolsWithNew.length) {
      html += '<div class="result-section-title">本次将新增的五星（按截图顺序）</div>';
      html += poolsWithNew.map(pool => {
        const range = screenshotRangeText({ pool_start: pool.start, pool_end: pool.end });
        const rows = (pool.new_cards || []).map(card => screenshotFiveRow(card, { sub: '截图顺序：全历史第 ' + fmtInt(card.order_no) + ' 张五星' })).join('');
        return '<div class="shot-pool-block"><div class="shot-pool-head">' +
          '<div class="shot-pool-title">' + icon(Number(pool.pool_id) % 2 === 0 ? 'sword' : 'users') + '<span>' + esc(pool.name) + '</span>' +
          '<span class="shot-add-count">+' + fmtInt(pool.new) + '</span>' +
          (Number(pool.duplicates) ? '<span class="shot-skip-count">已跳过 ' + fmtInt(pool.duplicates) + '</span>' : '') +
          '</div>' + (range ? '<span class="shot-pool-range">截图范围 ' + esc(range) + '</span>' : '') + '</div>' +
          '<div class="five-list tall">' + rows + '</div></div>';
      }).join('');
      const dupOnly = (p.pools || []).filter(pool => Number(pool.total) > 0 && !(Number(pool.new) > 0));
      if (dupOnly.length) {
        html += '<div class="shot-dup-only">' + icon('shield') + '<div><b>无需新增的卡池</b>' + dupOnly.map(pool => esc(pool.name) + '（已跳过 ' + fmtInt(pool.duplicates) + ' 张）').join(' · ') + '</div></div>';
      }
    }
    html += '<div class="shot-policy-note">' + icon('info') + '<div>确认后只新增缺失的五星；完整五星记录与总抽数会按本次截图更新，官方逐抽明细不会被修改。四星 / 三星与四星保底仍只按官方逐抽记录统计。</div></div>';
    html += '<div class="result-actions"><button type="button" class="btn" data-action="screenshot-reset">' + icon('refresh') + '重新选择</button>' +
      '<button type="button" class="btn" data-action="close-modal">取消</button>' +
      '<button type="button" class="btn btn-primary" data-action="screenshot-commit">' + icon('check') + (isNewAccount
        ? '新建账号并导入 ' + fmtInt(nNew) + ' 张五星'
        : (nNew > 0 ? '确认补充 ' + fmtInt(nNew) + ' 张并更新历史' : '更新截图历史与总抽数')) + '</button></div>';
    return err + html;
  }

  function renderScreenshotResult(modal) {
    const r = modal.result || {};
    const added = Number(r.added) || 0;
    const duplicates = Number(r.duplicates) || 0;
    const incoming = Number(r.incoming) || 0;
    const newAccount = Boolean(r.new_account);
    const title = newAccount ? '账号已新建，截图导入完成' : (added > 0 ? '截图补充完成' : '截图历史已更新');
    const subtitle = newAccount
      ? '已用截图特征码新建独立账号，并将当前页签的五星、总抽数与当前保底写入完整历史；官方逐抽明细可稍后补充。'
      : (added > 0
        ? '缺失的五星已写入截图历史，完整五星记录与总抽数已合并；官方逐抽明细保持原样。'
        : '本次识别到的五星在本地都已经存在，已用这份截图更新完整五星历史与总抽数；官方逐抽明细保持原样。');
    const pools = (r.by_pool || []).filter(p => Number(p.incoming) > 0);
    const poolsHtml = pools.length
      ? '<div class="result-section-title">各卡池识别结果</div><div class="result-pools">' + pools.map(p => '<div class="result-pool"><span>' + esc(p.name) + '</span><span><b>+' + fmtInt(p.added) + '</b> 张<small>识别 ' + fmtInt(p.incoming) + ' · 跳过 ' + fmtInt(p.duplicates) + ' · 原图 ' + fmtInt(p.screenshot_total_pulls) + ' 抽</small></span></div>').join('') + '</div>'
      : '';
    const meta = '<div class="result-meta">' +
      (r.feature_code ? '<span class="pill pill-ok">' + icon('shield') + '特征码 ' + esc(r.feature_code) + '</span>' : '') +
      '<span class="pill">' + icon('user') + 'UID ' + esc(r.uid || '') + '</span>' +
      (r.source_name ? '<span class="pill">' + icon('image') + esc(r.source_name) + '</span>' : '') +
      '<span class="pill">' + icon('list') + '官方逐抽明细未改动</span>' +
      '</div>';
    let html = '<div class="result-hero"><span class="result-icon ' + (added > 0 ? 'gold' : 'neutral') + '">' + icon(added > 0 ? 'check' : 'shield') + '</span><div><h3>' + esc(title) + '</h3><p>' + esc(subtitle) + '</p></div></div>' + meta +
      '<div class="result-stats">' +
      '<div class="result-stat"><span>新增截图五星</span><strong class="teal">' + fmtInt(added) + '</strong></div>' +
      '<div class="result-stat"><span>跳过已存在</span><strong class="gold">' + fmtInt(duplicates) + '</strong></div>' +
      '<div class="result-stat"><span>本次识别</span><strong>' + fmtInt(incoming) + '</strong></div>' +
      '<div class="result-stat"><span>截图补充总数</span><strong>' + fmtInt(r.total_screenshot_records) + '</strong></div>' +
      '</div>';
    if ((r.warnings || []).length) {
      html += '<div class="result-warnings">' + r.warnings.map(w => '<div class="alert alert-warn">' + icon('alert') + '<div>' + esc(w) + '</div></div>').join('') + '</div>';
    }
    const resultTotals = (r.by_pool || []).filter(p => Number(p.screenshot_total_pulls) > 0)
      .map(p => esc(p.name) + ' ' + fmtInt(p.screenshot_total_pulls) + ' 抽');
    if (resultTotals.length) {
      html += '<div class="shot-skip-line">' + icon('chart') + '<span>本图总抽数：' + resultTotals.join(' · ') + '</span></div>';
    }
    html += poolsHtml;
    html += '<div class="shot-policy-note">' + icon('info') + '<div>完整五星历史已经合并到总览、卡池详情与“完整五星历史”页签；截图补充列表仅用于核对来源。四星 / 三星与四星保底仍只按官方逐抽记录统计。</div></div>';
    html += '<div class="result-actions">' +
      '<button class="btn" data-action="import-screenshot-again">' + icon('image') + '再导入一张</button>' +
      '<button class="btn btn-primary" data-action="finish-screenshot-import">' + icon('star') + '查看完整五星历史</button>' +
      '</div>';
    return html;
  }

  function renderResultCore(result, options) {
    options = options || {};
    const added = Number(result.added) || 0;
    const duplicates = Number(result.duplicates) || 0;
    const incoming = Number(result.incoming) || 0;
    const title = options.title || (added > 0 ? '导入完成，已写入本地存档' : (incoming > 0 ? '本地存档已是最新' : '没有读取到新的记录'));
    const subtitle = options.subtitle || (added > 0 ? '新记录已自动合并，重复部分已跳过，旧记录保持不变。' : (incoming > 0 ? '本次读取到的记录本地都已经有了，无需重复保存。' : '官方接口没有返回任何记录。'));
    const iconCls = added > 0 ? 'gold' : 'neutral';
    const iconName = added > 0 ? 'check' : (incoming > 0 ? 'shield' : 'info');
    let html = '<div class="result-hero"><span class="result-icon ' + iconCls + '">' + icon(iconName) + '</span><div><h3>' + esc(title) + '</h3><p>' + esc(subtitle) + '</p></div></div>';
    if (options.meta) html += options.meta;
    html += '<div class="result-stats">' +
      '<div class="result-stat"><span>新增记录</span><strong class="teal">' + fmtInt(added) + '</strong></div>' +
      '<div class="result-stat"><span>跳过重复</span><strong class="gold">' + fmtInt(duplicates) + '</strong></div>' +
      '<div class="result-stat"><span>本次读取</span><strong>' + fmtInt(incoming) + '</strong></div>' +
      '<div class="result-stat"><span>' + (options.totalLabel || '当前总记录') + '</span><strong>' + fmtInt(options.total != null ? options.total : added + duplicates) + '</strong></div>' +
      '</div>';
    if (incoming === 0) {
      html += '<div class="alert alert-info">' + icon('info') + '<div><strong>没有读取到任何记录。</strong>如果这是新账号可以忽略；如果账号确实有抽卡记录，请确认抽卡凭证尚未过期，并在游戏内或云·鸣潮重新打开「唤取记录」后获取最新链接 / JSON 再试。</div></div>';
    }
    if (options.poolsHtml) html += options.poolsHtml;
    if (options.warnings && options.warnings.length) {
      html += '<div class="result-warnings">' + options.warnings.map(w => '<div class="alert alert-warn">' + icon('alert') + '<div>' + esc(w) + '</div></div>').join('') + '</div>';
    }
    return html;
  }

  function renderLinkResult(result) {
    const warnings = result.warnings || [];
    const pools = (result.by_pool || []).filter(p => p.incoming > 0);
    const sourcePill = result.cloud
      ? '<span class="pill">' + icon('cloud') + '云鸣潮 JSON' + (result.region === 'global' ? ' · 国际服' : ' · 国服') + '</span>'
      : '<span class="pill">' + icon('compass') + (result.region === 'global' ? '国际服' : '国服') + '</span>';
    const meta = '<div class="result-meta">' +
      '<span class="pill">' + icon('user') + 'UID ' + esc(result.uid) + '</span>' +
      sourcePill +
      '<span class="pill">' + icon('database') + '数据已保存到本机</span>' +
      '</div>';
    const poolsHtml = pools.length
      ? '<div class="result-section-title">各卡池新增</div><div class="result-pools">' + pools.map(p => '<div class="result-pool"><span>' + esc(p.name) + '</span><span><b>+' + fmtInt(p.added) + '</b> 条<small>读取 ' + fmtInt(p.incoming) + ' · 跳过 ' + fmtInt(p.duplicates) + '</small></span></div>').join('') + '</div>'
      : '';
    return renderResultCore(result, { meta, poolsHtml, warnings, total: result.total_records, totalLabel: '当前总记录' }) +
      '<div class="result-actions"><button class="btn" data-action="import-again">' + icon('refresh') + '继续导入</button>' +
      (result.added > 0 ? '<button class="btn btn-primary" data-action="finish-import-overview">' + icon('check') + '查看总览</button>' : '<button class="btn btn-primary" data-action="close-modal">完成</button>') +
      '</div>';
  }

  function renderResultModal(modal) {
    const result = modal.result || {};
    const isBackup = modal.source === 'backup';
    let meta = '';
    let total = 0;
    let poolsHtml = '';
    if (isBackup) {
      const accs = result.accounts || [];
      total = accs.reduce((s, a) => s + (Number(a.total_records) || 0) + (Number(a.total_screenshot_records) || 0), 0);
      meta = '<div class="result-meta"><span class="pill">' + icon('archive') + '本地存档合并</span><span class="pill">' + icon('users') + fmtInt(accs.length) + ' 个账号</span>' + (accs.length ? '<span class="pill">' + icon('user') + 'UID ' + esc(accs[0].uid) + '</span>' : '') + '</div>';
      if (accs.length) {
        poolsHtml = '<div class="result-section-title">账号合并结果</div><div class="result-pools">' + accs.map(a => {
          const detail = (a.by_pool || []).filter(p => p.incoming > 0).map(p => p.name + ' +' + p.added).join(' · ');
          const offAdded = Number(a.added) || 0;
          const shotAdded = Number(a.screenshot_added) || 0;
          const offTotal = Number(a.total_records) || 0;
          const shotTotal = Number(a.total_screenshot_records) || 0;
          const addedTotal = offAdded + shotAdded;
          const totalCount = offTotal + shotTotal;
          const detail2 = [detail, shotTotal || shotAdded ? '截图补充 +' + fmtInt(shotAdded) + ' · 共 ' + fmtInt(shotTotal) + ' 张' : ''].filter(Boolean).join(' · ');
          return '<div class="result-pool"><span>UID ' + esc(a.uid) + (detail2 ? '<br><small style="display:block;margin-top:2px;color:var(--muted)">' + esc(detail2) + '</small>' : '') + '</span><span><b>+' + fmtInt(addedTotal) + '</b> 条<small>官方 +' + fmtInt(offAdded) + ' · 截图 +' + fmtInt(shotAdded) + ' · 共 ' + fmtInt(totalCount) + ' 条</small></span></div>';
        }).join('') + '</div>';
      }
    }
    const title = modal.title || (isBackup ? '本地存档导入完成' : '导入完成');
    const subtitle = isBackup ? '存档中的官方记录与截图补充已按增量方式合并；重复记录已跳过，旧记录保持不变。' : '新记录已自动合并，重复部分已跳过，旧记录保持不变。';
    const coreResult = isBackup
      ? Object.assign({}, result, {
          added: (Number(result.added) || 0) + (Number(result.screenshot_added) || 0),
          duplicates: (Number(result.duplicates) || 0) + (Number(result.screenshot_duplicates) || 0),
          incoming: (Number(result.incoming) || 0) + (Number(result.screenshot_incoming) || 0),
        })
      : result;
    const core = renderResultCore(coreResult, { title, subtitle, meta, poolsHtml, warnings: modal.warnings || [], total, totalLabel: isBackup ? '合并后总记录' : '当前总记录' });
    return '<div class="modal-head"><div class="modal-logo"><img src="/assets/logo_256.png" alt="秧秧"></div><div class="modal-head-text"><h2>' + (isBackup ? '导入本地存档' : esc(title)) + '</h2><p>' + (isBackup ? '增量合并 · 重复记录自动跳过 · 旧记录保持不变' : '官方抽卡链接导入') + '</p></div><button class="modal-close" data-action="close-modal" aria-label="关闭">' + icon('x') + '</button></div>' +
      '<div class="modal-body">' + core + '<div class="result-actions"><button class="btn btn-primary" data-action="close-modal">完成</button></div></div>';
  }

  function renderPosterModal(modal) {
    if (modal.error) {
      const message = modal.error.message || '保存长图失败';
      return '<div class="modal-head"><div class="modal-logo"><img src="/assets/logo_256.png" alt="秧秧"></div><div class="modal-head-text"><h2>导出长图失败</h2><p>PNG 长图没有保存成功，请查看下方提示。</p></div><button class="modal-close" data-action="close-modal" aria-label="关闭">' + icon('x') + '</button></div>' +
        '<div class="modal-body">' +
        '<div class="alert alert-error">' + icon('alert') + '<div><strong>' + esc(message) + '</strong>' + (modal.error.detail ? '<div class="alert-detail">' + esc(modal.error.detail) + '</div>' : '') + '<div class="alert-detail">请检查磁盘空间、Windows「受控文件夹访问」、杀毒软件或保存位置的写入权限，也可以重新导出并选择其他位置。</div></div></div>' +
        '<div class="result-actions"><button class="btn" data-action="close-modal">关闭</button><button class="btn btn-primary" data-action="export-poster">' + icon('refresh') + '重新导出</button></div>' +
        '</div>';
    }
    const sizeText = modal.size ? ' · ' + fmtFileSize(modal.size) : '';
    const viaPicker = modal.savedVia === 'browser';
    const preview = modal.previewUrl
      ? '<button type="button" class="poster-preview-btn" data-action="open-poster-preview" title="点击查看完整长图"><img class="poster-preview" src="' + esc(modal.previewUrl) + '" alt="抽卡统计长图预览"><span class="poster-preview-tip">' + icon('image') + '点击查看完整长图</span></button>'
      : '';
    const fallbackNotice = modal.fallbackReason
      ? '<div class="alert alert-info" style="margin-bottom:12px">' + icon('info') + '<div><strong>' + esc(modal.fallbackReason) + '</strong></div></div>'
      : '';
    const serverFallback = modal.serverFallback
      ? '<div class="alert alert-info" style="margin-bottom:12px">' + icon('info') + '<div><strong>默认保存位置不可写，已改存到程序目录的 <code>data/exports</code>。</strong>下次导出仍会优先尝试桌面文件夹。</div></div>'
      : '';
    const pathBlock = modal.path
      ? '<div class="poster-path">' + icon('folder') + '<div><span>保存位置</span><code>' + esc(modal.path) + '</code></div></div>'
      : '';
    const folderButton = modal.path
      ? '<button class="btn" data-action="reveal-poster" data-path="' + esc(modal.path) + '">' + icon('folder') + '打开文件夹</button>'
      : '';
    const viewButton = modal.previewUrl
      ? '<button class="btn btn-primary" data-action="open-poster-preview">' + icon('image') + '查看长图</button>'
      : '';
    return '<div class="modal-head"><div class="modal-logo"><img src="/assets/logo_256.png" alt="秧秧"></div><div class="modal-head-text"><h2>长图已保存</h2><p>' + (viaPicker ? 'PNG 长图已保存到你在保存窗口中选择的位置。' : 'PNG 长图已保存到本机。') + '</p></div><button class="modal-close" data-action="close-modal" aria-label="关闭">' + icon('x') + '</button></div>' +
      '<div class="modal-body">' +
      '<div class="result-hero"><span class="result-icon gold">' + icon('check') + '</span><div><h3>PNG 长图已保存</h3><p>' + esc(modal.fileName || '') + sizeText + '</p></div></div>' +
      fallbackNotice +
      serverFallback +
      preview +
      pathBlock +
      '<div class="result-actions"><button class="btn" data-action="close-modal">关闭</button>' + folderButton + viewButton + '</div>' +
      '</div>';
  }

  function renderWipeModal(modal) {
    const uid = modal.uid;
    const canConfirm = modal.input && modal.input.trim() === uid && !modal.busy;
    return '<div class="modal-head"><div class="modal-logo"><img src="/assets/logo_256.png" alt="秧秧"></div><div class="modal-head-text"><h2>清空账号本地记录</h2><p>此操作只会删除本机存档，不会影响游戏内数据。</p></div><button class="modal-close" data-action="close-modal" aria-label="关闭">' + icon('x') + '</button></div>' +
      '<div class="modal-body wipe-body">' +
      (modal.error ? '<div class="alert alert-error" style="margin-bottom:12px">' + icon('alert') + '<div>' + esc(modal.error) + '</div></div>' : '') +
      '<p>即将清空 <b>UID ' + esc(uid) + '</b> 的全部本地抽卡记录、导入历史与账号信息。清空前会自动在 <code>data/backups</code> 生成一份备份，但页面上的统计会被清空。</p>' +
      '<p>请输入完整 UID <b>' + esc(uid) + '</b> 以确认：</p>' +
      '<input id="wipe-confirm-input" class="wipe-input" autocomplete="off" spellcheck="false" placeholder="输入 ' + esc(uid) + '" value="' + esc(modal.input || '') + '">' +
      '<div class="wipe-actions"><button class="btn" data-action="close-modal"' + (modal.busy ? ' disabled' : '') + '>取消</button><button id="wipe-confirm-btn" class="btn btn-danger"' + (canConfirm ? '' : ' disabled') + ' data-action="confirm-wipe">' + icon('trash') + (modal.busy ? '正在清空…' : '确认清空') + '</button></div>' +
      '</div>';
  }

  // ================================================================ update modal
  function updateInlineMarkup(text) {
    let out = esc(text);
    out = out.replace(/`([^`]+)`/g, '<code>$1</code>');
    out = out.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    return out;
  }

  function renderReleaseNotes(raw) {
    const lines = String(raw || '').replace(/\r/g, '').split('\n');
    let out = '';
    let emitted = 0;
    for (const line of lines) {
      const t = line.trim();
      if (!t) {
        if (out && !out.endsWith('update-notes-gap"></div>')) out += '<div class="update-notes-gap"></div>';
        continue;
      }
      if (emitted >= 120) break;
      if (/^#{1,6}\s+/.test(t)) {
        out += '<h4>' + updateInlineMarkup(t.replace(/^#{1,6}\s+/, '')) + '</h4>';
      } else if (/^[-*•]\s+/.test(t)) {
        out += '<div class="update-notes-li">' + icon('chevronRight') + '<span>' + updateInlineMarkup(t.replace(/^[-*•]\s+/, '')) + '</span></div>';
      } else if (/^\d+\.\s+/.test(t)) {
        out += '<div class="update-notes-li">' + icon('chevronRight') + '<span>' + updateInlineMarkup(t) + '</span></div>';
      } else {
        out += '<div>' + updateInlineMarkup(t) + '</div>';
      }
      emitted++;
    }
    return out || '<div>这个版本没有附带更新说明，可前往发布页查看。</div>';
  }

  const UPDATE_PROGRESS_LABELS = {
    downloading: '下载更新包',
    verifying: '校验更新包',
    extracting: '解压更新包',
    ready: '准备安装',
    applying: '重启并安装'
  };
  const UPDATE_PROGRESS_PHASES = ['downloading', 'verifying', 'extracting', 'ready', 'applying'];

  function updateSourceLabel(source) {
    return UPDATE_SOURCE_LABELS[source] || UPDATE_SOURCE_LABELS.gitee;
  }

  function updateSourceFromState() {
    const preference = S.data && S.data.update && S.data.update.source_preference;
    return preference === 'github' ? 'github' : UPDATE_DEFAULT_SOURCE;
  }

  function updateReleasePages() {
    const pages = (S.data && S.data.update && S.data.update.release_pages) || {};
    return {
      gitee: pages.gitee || UPDATE_RELEASE_URLS.gitee,
      github: pages.github || UPDATE_RELEASE_URLS.github
    };
  }

  function renderUpdateSourceBar(modal) {
    const info = modal.info || {};
    const preferred = modal.preferredSource || info.source_preference || updateSourceFromState();
    const preferredLabel = updateSourceLabel(preferred);
    const used = modal.sourceUsed || info.source_used || (modal.release && modal.release.provider) || (info.release && info.release.provider) || '';
    const fallback = Boolean(modal.sourceFallback || info.source_fallback || (used && used !== preferred));
    let effective = '';
    if (used) {
      effective = fallback
        ? '<span class="update-source-effective is-fallback">本次实际使用 ' + esc(updateSourceLabel(used)) + '：' + esc(preferredLabel) + ' 检查失败，已自动回退</span>'
        : '<span class="update-source-effective">本次使用 ' + esc(updateSourceLabel(used)) + '</span>';
    }
    return '<div class="update-source-bar" data-update-source-bar>' +
      '<div class="update-source-head"><span class="update-source-title">更新来源</span>' + effective + '</div>' +
      '<div class="update-source-switch" role="group" aria-label="更新来源">' +
      '<button type="button" class="update-source-btn' + (preferred === 'gitee' ? ' active' : '') + '" data-action="update-source" data-source="gitee" aria-pressed="' + (preferred === 'gitee' ? 'true' : 'false') + '">Gitee <small>优先</small></button>' +
      '<button type="button" class="update-source-btn' + (preferred === 'github' ? ' active' : '') + '" data-action="update-source" data-source="github" aria-pressed="' + (preferred === 'github' ? 'true' : 'false') + '">GitHub</button>' +
      '</div>' +
      '<p class="update-source-hint">默认优先从 Gitee（码云）检查和下载；需要时可手动切换到 GitHub，切换后会重新检查更新。</p>' +
      '</div>';
  }

  function updateProgressView(modal) {
    const phase = modal.phase || 'downloading';
    const status = modal.updateState || {};
    const progress = modal.progress || status.progress || {};
    const downloaded = Number(progress.downloaded) || 0;
    const total = Number(progress.total) || 0;
    const hasPercent = progress.percent !== null && progress.percent !== undefined && !Number.isNaN(Number(progress.percent));
    const percent = hasPercent ? clamp(Number(progress.percent), 0, 100) : null;
    const label = UPDATE_PROGRESS_LABELS[phase] || '处理更新';
    const indeterminate = ['verifying', 'extracting', 'ready', 'applying'].includes(phase) || percent === null;
    const message = status.message || (phase === 'downloading' ? '正在下载更新包…' : (phase === 'applying' ? '程序即将退出并自动重启…' : '正在处理更新包…'));
    const stageNote = phase === 'applying'
      ? '正在退出程序并安装更新，完成后会自动重新启动。请稍候，不要重复打开程序。'
      : '下载完成后会自动校验 SHA-256、解压并重启安装。请保持程序运行，无需手动操作。';
    const sizeText = phase === 'downloading'
      ? '已下载 ' + fmtFileSize(downloaded) + (total ? ' / ' + fmtFileSize(total) : '')
      : '';
    const info = modal.info || {};
    const release = modal.release || info.release || {};
    const latestVersion = info.latest_version || release.version || (S.data && S.data.version) || '';
    return { phase, label, indeterminate, message, stageNote, percent, sizeText, latestVersion };
  }

  function refreshUpdateProgress(modal) {
    if (!modal || !S.modal || S.modal !== modal) return false;
    const root = document.getElementById('modal-root');
    if (!root) return false;
    const title = root.querySelector('[data-update-progress-title]');
    const message = root.querySelector('[data-update-progress-message]');
    const labelEl = root.querySelector('[data-update-progress-label]');
    const percentEl = root.querySelector('[data-update-progress-percent]');
    const bar = root.querySelector('[data-update-progress-bar]');
    const sizeEl = root.querySelector('[data-update-progress-size]');
    const noteEl = root.querySelector('[data-update-progress-note]');
    if (!title || !message || !labelEl || !percentEl || !bar || !sizeEl || !noteEl) return false;
    const view = updateProgressView(modal);
    title.textContent = view.label + ' v' + view.latestVersion;
    message.textContent = view.message;
    labelEl.innerHTML = icon('download') + esc(view.label);
    percentEl.textContent = view.percent !== null ? view.percent.toFixed(0) + '%' : '';
    bar.classList.toggle('is-indeterminate', view.indeterminate);
    const barInner = bar.querySelector('i');
    if (barInner) barInner.style.width = (view.percent !== null ? view.percent : 100) + '%';
    sizeEl.style.display = view.phase === 'downloading' ? '' : 'none';
    sizeEl.textContent = view.sizeText;
    noteEl.textContent = view.stageNote;
    return true;
  }

  function renderUpdateModal(modal) {
    const phase = modal.phase || 'checking';
    const busy = Boolean(modal.busy);
    const info = modal.info || {};
    const release = modal.release || info.release || {};
    const preferredSource = modal.preferredSource || info.source_preference || updateSourceFromState();
    const preferredLabel = updateSourceLabel(preferredSource);
    const alternateLabel = preferredSource === 'gitee' ? 'GitHub' : 'Gitee';
    const releasePages = updateReleasePages();
    const currentVersion = info.current_version || (S.data && S.data.version) || '';
    const latestVersion = info.latest_version || release.version || currentVersion;
    const releasesHome = info.releases_url || releasePages[preferredSource] || (S.data && S.data.update && S.data.update.release_page) || releasePages.gitee;
    const releasePage = release.html_url || releasesHome;
    const fallbackVideo = info.fallback_video_url || (S.data && S.data.update && S.data.update.fallback_video_url) || UPDATE_FALLBACK_VIDEO;
    const sourceBar = (!busy && phase !== 'checking') ? renderUpdateSourceBar(modal) : '';
    const fallbackNotice = '<div class="update-fallback">' + icon('info') + '<div><strong>Gitee / GitHub 无法下载？</strong><span>可以在 B 站视频简介中获取本软件新版本的蓝奏云下载链接。</span></div>' +
      '<a class="btn btn-sm" href="' + esc(fallbackVideo) + '" target="_blank" rel="noopener noreferrer">' + icon('playCircle') + 'B站视频（蓝奏云下载）</a></div>';
    const closeButton = busy ? '' : '<button class="modal-close" data-action="close-modal" aria-label="关闭">' + icon('x') + '</button>';
    const autoBadge = modal.auto ? '<span class="update-auto-badge">' + icon('sparkles') + '自动检查</span>' : '';
    const head = '<div class="modal-head"><div class="modal-logo"><img src="/assets/logo_256.png" alt="秧秧"></div><div class="modal-head-text"><h2>检查更新' + autoBadge + '</h2><p>每 3 天首次启动自动检查；也可随时手动检查 Gitee / GitHub。</p></div>' + closeButton + '</div>';
    const releaseLink = '<a class="btn" href="' + esc(releasePage) + '" target="_blank" rel="noopener noreferrer">' + icon('external') + '打开发布页</a>';
    let body = '';

    if (phase === 'checking') {
      body = '<div class="import-loading"><span class="spinner"></span><strong>正在检查 ' + esc(preferredLabel) + ' 发布页</strong><span>正在读取最新稳定版本、更新说明与 Windows 更新包信息…<br>' + (preferredSource === 'gitee' ? '默认优先使用 Gitee；如果 Gitee 暂时无法访问，会自动尝试 GitHub。' : '你已手动选择 GitHub；如果 GitHub 暂时无法访问，会自动尝试 Gitee。') + '程序每 3 天首次启动会自动检查一次，手动检查成功也会重新计时。</span></div>';
    } else if (phase === 'latest') {
      body = '<div class="result-hero"><span class="result-icon">' + icon('check') + '</span><div><h3>当前已是最新版本</h3><p>当前版本 v' + esc(currentVersion) + ' · 最新版本 v' + esc(latestVersion) + '</p></div></div>' +
        '<div class="alert alert-info">' + icon('info') + '<div><strong>检查完成。</strong>程序会在距上次成功检查满 3 天后的首次启动时自动检查；手动检查成功也会刷新计时。</div></div>' +
        '<div class="result-actions"><button class="btn" data-action="update-retry-check">' + icon('refresh') + '重新检查</button>' + releaseLink + '<button class="btn btn-primary" data-action="close-modal">关闭</button></div>';
    } else if (phase === 'available') {
      const canInstall = Boolean(info.install_supported && release.downloadable);
      const reason = !info.install_supported
        ? '当前为源码运行方式，不支持一键自动安装。可以打开发布页下载 Windows 发布包，解压后手动替换程序文件（请保留 data 文件夹）。'
        : (release.download_note || '这个版本没有可自动安装的 Windows 更新包，请打开发布页手动下载。');
      const metaParts = [];
      if (release.published_at) metaParts.push('<span class="pill">' + icon('calendar') + '发布于 ' + esc(fmtLocalIso(release.published_at)) + '</span>');
      if (release.zip_size) metaParts.push('<span class="pill">' + icon('download') + fmtFileSize(release.zip_size) + '</span>');
      metaParts.push('<span class="pill">' + icon('shield') + 'SHA-256 校验</span>');
      const notes = release.notes ? '<div class="update-notes"><div class="update-notes-title">更新内容</div><div class="update-notes-body">' + renderReleaseNotes(release.notes) + '</div></div>' : '';
      const actions = canInstall
        ? '<button class="btn" data-action="close-modal">稍后再说</button><a class="btn" href="' + esc(releasePage) + '" target="_blank" rel="noopener noreferrer">' + icon('external') + '发布页</a><button class="btn btn-primary" data-action="update-download">' + icon('download') + '立即更新</button>'
        : '<button class="btn" data-action="close-modal">关闭</button>' + releaseLink;
      body = '<div class="result-hero"><span class="result-icon gold">' + icon('download') + '</span><div><h3>发现新版本 <span class="update-version-strong">v' + esc(latestVersion) + '</span></h3><p>' + esc(release.name || ('鸣潮抽卡记录器 v' + latestVersion)) + '</p></div></div>' +
        '<div class="update-version-flow"><div><span>当前版本</span><strong>v' + esc(currentVersion) + '</strong></div><span class="update-arrow">' + icon('chevronRight') + '</span><div><span>最新版本</span><strong class="gold">v' + esc(latestVersion) + '</strong></div></div>' +
        (metaParts.length ? '<div class="update-meta">' + metaParts.join('') + '</div>' : '') +
        (!canInstall ? '<div class="alert alert-warn" style="margin-top:12px">' + icon('info') + '<div>' + esc(reason) + '</div></div>' : '') +
        (!canInstall ? fallbackNotice : '') +
        notes +
        '<div class="result-actions">' + actions + '</div>' +
        (canInstall ? '<p class="update-install-hint">' + icon('info') + '<span>点击「立即更新」后会下载更新包，校验 SHA-256 并解压；随后程序会自动关闭、替换文件并重新启动。本地 <code>data</code> 文件夹中的记录会保留。</span></p>' : '');
    } else if (UPDATE_PROGRESS_PHASES.includes(phase)) {
      const view = updateProgressView(modal);
      const percentText = view.percent !== null ? view.percent.toFixed(0) + '%' : '';
      const progressWidth = view.percent !== null ? view.percent : 100;
      body = '<div class="update-progress-head"><span class="spinner"></span><div><h3 data-update-progress-title>' + esc(view.label) + ' v' + esc(latestVersion) + '</h3><p data-update-progress-message>' + esc(view.message) + '</p></div></div>' +
        '<div class="update-progress-meta"><span data-update-progress-label>' + icon('download') + esc(view.label) + '</span><span data-update-progress-percent>' + percentText + '</span></div>' +
        '<div class="update-progress' + (view.indeterminate ? ' is-indeterminate' : '') + '" data-update-progress-bar><i style="width:' + progressWidth + '%"></i></div>' +
        '<div class="update-progress-size" data-update-progress-size' + (view.phase === 'downloading' ? '' : ' style="display:none"') + '>' + esc(view.sizeText) + '</div>' +
        '<p class="update-install-hint">' + icon('info') + '<span data-update-progress-note>' + esc(view.stageNote) + '</span></p>';
    } else {
      const err = modal.error || {};
      const isCheck = modal.errorKind === 'check';
      const isApply = modal.errorKind === 'apply';
      const canRetryDownload = !isCheck && !isApply && info.install_supported && release.downloadable;
      let buttons = '<button class="btn" data-action="close-modal">关闭</button>' + releaseLink;
      if (isCheck) buttons += '<button class="btn btn-primary" data-action="update-retry-check">' + icon('refresh') + '重新检查</button>';
      else if (isApply) buttons += '<button class="btn btn-primary" data-action="update-apply">' + icon('refresh') + '重试安装</button>';
      else if (canRetryDownload) buttons += '<button class="btn btn-primary" data-action="update-download">' + icon('refresh') + '重试下载</button>';
      body = '<div class="alert alert-error">' + icon('alert') + '<div><strong>' + esc(err.message || '检查更新失败') + '</strong>' +
        (err.detail ? '<div class="alert-detail">' + esc(err.detail) + '</div>' : '') +
        '<div class="alert-detail">也可以切换更新来源后重试，或点击「打开发布页」手动下载；B 站视频简介中也提供蓝奏云下载链接。更新时请保留 data 文件夹。</div></div></div>' +
        fallbackNotice +
        '<p class="update-install-hint">' + icon('info') + '<span>自动检查失败不会推进三天计时；网络恢复后可在下次启动再试，也可以现在手动重新检查。</span></p>' +
        '<div class="result-actions">' + buttons + '</div>';
    }

    return head + '<div class="modal-body">' + sourceBar + body + '</div>';
  }

  // ================================================================ PNG poster
  const POSTER_W = 1200;
  const POSTER_M = 54;
  const POSTER_INNER = POSTER_W - POSTER_M * 2;
  const POSTER_FONT = '"Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Noto Sans SC", sans-serif';
  const POSTER_NUM = '"Bahnschrift", "DIN Alternate", "Segoe UI", "Microsoft YaHei UI", sans-serif';
  const PC = {
    bgTop: '#06111c', bgBot: '#0a1b2c', text: '#f4f9fc', text2: '#b9ccd9', muted: '#8198aa', faint: '#5e7689',
    gold: '#f4d392', gold2: '#e8c27b', teal: '#86e7dc', teal2: '#5fd6c8', red: '#ff9099', blue: '#b5d6ff',
    purple: '#d7baff', panelLine: 'rgba(163,199,222,0.16)', lineSoft: 'rgba(163,199,222,0.09)'
  };

  function posterFont(ctx, size, weight, numeric) {
    ctx.font = String(weight || 500) + ' ' + String(size) + 'px ' + (numeric ? POSTER_NUM : POSTER_FONT);
  }

  function pWidth(ctx, text, size, weight, numeric) {
    posterFont(ctx, size, weight, numeric);
    return ctx.measureText(String(text == null ? '' : text)).width;
  }

  function pText(ctx, text, x, y, opts) {
    opts = opts || {};
    posterFont(ctx, opts.size || 16, opts.weight || 500, !!opts.num);
    ctx.fillStyle = opts.color || PC.text;
    ctx.textAlign = opts.align || 'left';
    ctx.textBaseline = opts.baseline || 'alphabetic';
    ctx.fillText(String(text == null ? '' : text), x, y);
    ctx.textAlign = 'left';
    ctx.textBaseline = 'alphabetic';
  }

  function pFit(ctx, text, maxWidth, size, weight, numeric) {
    let value = String(text == null ? '' : text);
    if (maxWidth <= 0) return '';
    if (pWidth(ctx, value, size, weight, numeric) <= maxWidth) return value;
    while (value.length > 1 && pWidth(ctx, value + '…', size, weight, numeric) > maxWidth) value = value.slice(0, -1);
    return value + '…';
  }

  function pFitText(ctx, text, x, y, maxWidth, opts) {
    opts = opts || {};
    const fitted = pFit(ctx, text, maxWidth, opts.size || 16, opts.weight || 500, !!opts.num);
    pText(ctx, fitted, x, y, opts);
    return fitted;
  }

  function pRoundPath(ctx, x, y, w, h, r) {
    const radius = Math.max(0, Math.min(r, w / 2, h / 2));
    ctx.beginPath();
    ctx.moveTo(x + radius, y);
    ctx.lineTo(x + w - radius, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
    ctx.lineTo(x + w, y + h - radius);
    ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
    ctx.lineTo(x + radius, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
    ctx.lineTo(x, y + radius);
    ctx.quadraticCurveTo(x, y, x + radius, y);
    ctx.closePath();
  }

  function pFillRound(ctx, x, y, w, h, r, fill, stroke, lineWidth) {
    pRoundPath(ctx, x, y, w, h, r);
    if (fill) {
      ctx.fillStyle = fill;
      ctx.fill();
    }
    if (stroke) {
      ctx.strokeStyle = stroke;
      ctx.lineWidth = lineWidth || 1;
      ctx.stroke();
    }
  }

  function pGrad(ctx, x, y, w, h, top, bottom) {
    const g = ctx.createLinearGradient(x, y, x + w * 0.45, y + h);
    g.addColorStop(0, top);
    g.addColorStop(1, bottom);
    return g;
  }

  function pPanel(ctx, x, y, w, h, r, fill, stroke, lineWidth) {
    pFillRound(ctx, x, y, w, h, r, fill || pGrad(ctx, x, y, w, h, 'rgba(21,42,62,0.92)', 'rgba(11,25,41,0.94)'), stroke || PC.panelLine, lineWidth || 1);
  }

  function pDrawValueUnit(ctx, value, unit, xRight, baseline, opts) {
    opts = opts || {};
    const unitSize = opts.unitSize || 12;
    const unitW = unit ? pWidth(ctx, unit, unitSize, opts.unitWeight || 600, false) : 0;
    if (unit) pText(ctx, unit, xRight, baseline, { size: unitSize, weight: opts.unitWeight || 600, color: opts.unitColor || PC.muted, align: 'right' });
    pText(ctx, value, xRight - (unit ? unitW + 4 : 0), baseline, { size: opts.size || 28, weight: opts.weight || 700, color: opts.color || PC.text, align: 'right', num: true });
  }

  function pDrawValueUnitLeft(ctx, value, unit, x, baseline, opts) {
    opts = opts || {};
    const size = opts.size || 26;
    const unitSize = opts.unitSize || 12;
    pText(ctx, value, x, baseline, { size, weight: opts.weight || 700, color: opts.color || PC.text, num: true });
    const valueW = pWidth(ctx, value, size, opts.weight || 700, true);
    let cursor = x + valueW + 4;
    if (unit) {
      pText(ctx, unit, cursor, baseline, { size: unitSize, weight: 600, color: opts.unitColor || PC.muted });
      cursor += pWidth(ctx, unit, unitSize, 600, false);
    }
    return cursor - x;
  }

  function pDrawPill(ctx, text, x, y, opts) {
    opts = opts || {};
    const size = opts.size || 11.5;
    const weight = opts.weight || 700;
    const h = opts.height || 22;
    const padX = opts.padX != null ? opts.padX : 8;
    const w = pWidth(ctx, text, size, weight, false) + padX * 2;
    pFillRound(ctx, x, y, w, h, h / 2, opts.bg || 'rgba(255,255,255,0.05)', opts.stroke || PC.panelLine, 1);
    pText(ctx, text, x + w / 2, y + h / 2 + 0.5, { size, weight, color: opts.color || PC.text2, align: 'center', baseline: 'middle' });
    return w;
  }

  function pOutcomeStyle(rec) {
    switch (rec && rec.outcome) {
      case 'off_banner': return { label: '歪', fg: '#fff1f2', bg: '#b62f42', stroke: 'rgba(255,164,172,0.85)' };
      case 'guaranteed_up': return { label: '大保底', fg: '#f7dca4', bg: 'rgba(232,194,123,0.16)', stroke: 'rgba(232,194,123,0.4)' };
      case 'up_win':
      case 'up': return { label: 'UP', fg: '#88ebdf', bg: 'rgba(95,214,200,0.13)', stroke: 'rgba(95,214,200,0.3)' };
      case 'selected': return { label: '定向', fg: '#c3ddff', bg: 'rgba(126,182,245,0.13)', stroke: 'rgba(126,182,245,0.3)' };
      case 'standard':
      case 'five_star': return { label: '常驻', fg: '#c3d3df', bg: 'rgba(160,190,210,0.09)', stroke: 'rgba(160,190,210,0.2)' };
      default: return { label: '五星', fg: '#c3d3df', bg: 'rgba(160,190,210,0.09)', stroke: 'rgba(160,190,210,0.2)' };
    }
  }

  function pOutcomePill(ctx, rec, x, y, opts) {
    opts = opts || {};
    const style = pOutcomeStyle(rec);
    return pDrawPill(ctx, style.label, x, y, Object.assign({ size: 11, weight: 800, height: 20, padX: 7, bg: style.bg, stroke: style.stroke, color: style.fg }, opts));
  }

  function pDrawAvatar(ctx, item, x, y, size, images, opts) {
    opts = opts || {};
    const v = resolveVisual(item);
    const quality = Number(item.quality != null ? item.quality : v.quality) || 3;
    const off = opts.off != null ? opts.off : Boolean(item.is_off_banner);
    const radius = Math.round(size * 0.27);
    let bg;
    if (quality === 5) bg = pGrad(ctx, x, y, size, size, '#5a4520', '#1c2c3d');
    else if (quality === 4) bg = pGrad(ctx, x, y, size, size, '#473566', '#18263b');
    else bg = pGrad(ctx, x, y, size, size, '#274a68', '#122334');
    if (off) bg = pGrad(ctx, x, y, size, size, '#6a2633', '#2a1a2a');
    pFillRound(ctx, x, y, size, size, radius, bg);
    const img = v.iconPath ? images[v.iconPath] : null;
    ctx.save();
    pRoundPath(ctx, x + 1, y + 1, size - 2, size - 2, Math.max(2, radius - 1));
    ctx.clip();
    if (img) {
      const scale = Math.max((size - 2) / img.naturalWidth, (size - 2) / img.naturalHeight);
      const dw = img.naturalWidth * scale;
      const dh = img.naturalHeight * scale;
      ctx.drawImage(img, x + 1 + (size - 2 - dw) / 2, y + 1 + (size - 2 - dh) / 2, dw, dh);
    } else {
      pText(ctx, (Array.from(v.name || '?')[0] || '?'), x + size / 2, y + size / 2 + 1, {
        size: Math.round(size * 0.42), weight: 800,
        color: off ? '#ffd0d4' : (quality === 5 ? '#f5dba7' : (quality === 4 ? '#dec7ff' : '#c0dcff')),
        align: 'center', baseline: 'middle'
      });
    }
    ctx.restore();
    const border = off ? 'rgba(255,116,128,0.95)' : (quality === 5 ? 'rgba(232,194,123,0.78)' : (quality === 4 ? 'rgba(197,155,255,0.62)' : 'rgba(126,182,245,0.48)'));
    pFillRound(ctx, x, y, size, size, radius, null, border, Math.max(1.2, size * 0.035));
    if (off && opts.stamp !== false) {
      const sw = Math.max(22, Math.round(size * 0.5));
      const sh = Math.max(17, Math.round(size * 0.36));
      const sx = x + size - sw + Math.round(size * 0.08);
      const sy = y + size - sh + Math.round(size * 0.08);
      pFillRound(ctx, sx, sy, sw, sh, 6, '#b62c3e', 'rgba(255,204,208,0.85)', 1);
      pText(ctx, '歪', sx + sw / 2, sy + sh / 2 + 0.5, { size: Math.round(sh * 0.62), weight: 800, color: '#fff4f5', align: 'center', baseline: 'middle' });
    }
  }

  function pDrawPosterBackground(ctx, height) {
    const g = ctx.createLinearGradient(0, 0, 0, height);
    g.addColorStop(0, PC.bgTop);
    g.addColorStop(0.52, '#091726');
    g.addColorStop(1, PC.bgBot);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, POSTER_W, height);
    const glow = (cx, cy, r, color) => {
      const rg = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
      rg.addColorStop(0, color);
      rg.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = rg;
      ctx.fillRect(cx - r, cy - r, r * 2, r * 2);
    };
    glow(50, 40, 540, 'rgba(45,137,150,0.24)');
    glow(POSTER_W - 40, 180, 560, 'rgba(201,150,85,0.13)');
    glow(POSTER_W * 0.5, height * 0.62, 760, 'rgba(31,91,132,0.16)');
    ctx.lineWidth = 1.2;
    ctx.strokeStyle = 'rgba(232,194,123,0.075)';
    ctx.beginPath(); ctx.arc(POSTER_W - 80, 72, 250, 0, Math.PI * 2); ctx.stroke();
    ctx.strokeStyle = 'rgba(232,194,123,0.045)';
    ctx.beginPath(); ctx.arc(POSTER_W - 80, 72, 332, 0, Math.PI * 2); ctx.stroke();
    ctx.strokeStyle = 'rgba(95,214,200,0.05)';
    ctx.beginPath(); ctx.arc(0, height - 80, 300, 0, Math.PI * 2); ctx.stroke();
  }

  function pSectionHeading(ctx, title, en, y, rightText) {
    const mark = pGrad(ctx, POSTER_M, y + 2, 5, 23, PC.gold, PC.teal2);
    pFillRound(ctx, POSTER_M, y + 2, 5, 23, 2.5, mark);
    pText(ctx, title, POSTER_M + 16, y + 22, { size: 26, weight: 800, color: PC.text });
    const tw = pWidth(ctx, title, 26, 800, false);
    pText(ctx, String(en || '').toUpperCase(), POSTER_M + 16 + tw + 13, y + 21, { size: 11.5, weight: 600, color: PC.faint, num: true });
    if (rightText) pFitText(ctx, rightText, POSTER_W - POSTER_M, y + 21, 430, { size: 12.5, weight: 500, color: PC.muted, align: 'right' });
    return y + 38;
  }

  function pDrawPoster(ctx, opts) {
    const d = S.data;
    const o = d.overall;
    const p1 = poolOf(1);
    const p2 = poolOf(2);
    const images = opts.images || {};
    const dry = !!opts.dry;
    const M = POSTER_M;
    const innerW = POSTER_INNER;
    const right = POSTER_W - M;

    if (!dry) pDrawPosterBackground(ctx, opts.height);

    // ---------- header ----------
    const top = 46;
    const logoSize = 96;
    pFillRound(ctx, M - 5, top - 5, logoSize + 10, logoSize + 10, 29, pGrad(ctx, M, top, 110, 110, '#f3d391', '#6ec9c5'));
    const logo = images['logo.png'];
    if (logo) {
      ctx.save();
      pRoundPath(ctx, M, top, logoSize, logoSize, 24);
      ctx.clip();
      ctx.drawImage(logo, M, top, logoSize, logoSize);
      ctx.restore();
    } else {
      pFillRound(ctx, M, top, logoSize, logoSize, 24, '#17324a');
      pText(ctx, '秧', M + logoSize / 2, top + logoSize / 2 + 2, { size: 40, weight: 800, color: PC.gold, align: 'center', baseline: 'middle' });
    }
    pText(ctx, '鸣潮抽卡记录器', M + 120, top + 38, { size: 34, weight: 800, color: PC.text });
    pText(ctx, '抽卡记录长图  ·  WUTHERING WAVES GACHA ARCHIVE', M + 121, top + 67, { size: 13.5, weight: 700, color: PC.gold });
    let latest = '';
    for (const pool of d.pools) if (pool.last_time && pool.last_time > latest) latest = pool.last_time;
    const now = new Date();
    const pad2 = n => String(n).padStart(2, '0');
    const stamp = now.getFullYear() + '-' + pad2(now.getMonth() + 1) + '-' + pad2(now.getDate()) + ' ' + pad2(now.getHours()) + ':' + pad2(now.getMinutes());
    pFitText(ctx, 'UID ' + (d.active_uid || '—') + '  ·  记录截至 ' + (latest ? latest.slice(0, 16) : '—') + '  ·  导出于 ' + stamp, M + 121, top + 92, 560, { size: 12.5, weight: 500, color: PC.muted });
    pText(ctx, '本地存档 · 仅保存在本机', right, top + 44, { size: 13, weight: 700, color: PC.text2, align: 'right' });
    pText(ctx, '鸣潮抽卡记录器 v' + (d.version || '1.5.0'), right, top + 68, { size: 12, weight: 500, color: PC.muted, align: 'right' });
    const dg = ctx.createLinearGradient(M, 0, right, 0);
    dg.addColorStop(0, 'rgba(232,194,123,0.6)');
    dg.addColorStop(0.45, 'rgba(95,214,200,0.32)');
    dg.addColorStop(1, 'rgba(163,199,222,0.05)');
    ctx.strokeStyle = dg;
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(M, 164); ctx.lineTo(right, 164); ctx.stroke();
    let y = 190;

    // ---------- KPI ----------
    const offTotal = offBannerTotalCount();
    const offLimited = Number(o.off_banner_limited_character != null ? o.off_banner_limited_character : (p1 ? p1.off_banner_count : 0)) || 0;
    const offOther = Math.max(0, offTotal - offLimited);
    const charFive = d.pools.filter(p => p.kind === 'character').reduce((sum, p) => sum + p.five_stars, 0);
    const weaponFive = d.pools.filter(p => p.kind === 'weapon').reduce((sum, p) => sum + p.five_stars, 0);
    const kpiList = [
      { label: '累计抽数', value: fmtInt(o.total_pulls), unit: '抽', sub: '角色池 ' + fmtInt(o.character_pulls) + ' · 武器池 ' + fmtInt(o.weapon_pulls), accent: PC.teal },
      { label: '五星总数', value: fmtInt(o.five_stars), unit: '个', sub: '五星角色 ' + fmtInt(charFive) + ' · 五星武器 ' + fmtInt(weaponFive), accent: PC.blue },
      { label: '限定角色 UP', value: fmtInt(o.limited_character.up_count), unit: '位', sub: '限定池共出 ' + fmtInt(o.limited_character.five_stars) + ' 位五星 · 歪 ' + fmtInt(o.limited_character.off_banner_count) + ' 次', accent: PC.gold },
      { label: '歪出常驻总计', value: fmtInt(offTotal), unit: '次', sub: '限定池 ' + fmtInt(offLimited) + ' 次 · 其他池 ' + fmtInt(offOther) + ' 次', accent: PC.red },
      { label: '歪常驻概率', value: fmtPct(p1 ? p1.loss_rate : null), unit: '', sub: p1 && p1.fifty_attempts ? fmtInt(p1.off_banner_count) + ' / ' + fmtInt(p1.fifty_attempts) + ' 次小保底' : '还没有小保底记录', accent: PC.purple }
    ];
    const kpiGap = 12;
    const kpiW = (innerW - kpiGap * 4) / 5;
    const kpiH = 104;
    kpiList.forEach((k, i) => {
      const x = M + i * (kpiW + kpiGap);
      pPanel(ctx, x, y, kpiW, kpiH, 18);
      ctx.fillStyle = k.accent;
      ctx.beginPath(); ctx.arc(x + 20, y + 25, 3.5, 0, Math.PI * 2); ctx.fill();
      pFitText(ctx, k.label, x + 31, y + 29, kpiW - 44, { size: 12.5, weight: 600, color: PC.text2 });
      const vw = pWidth(ctx, k.value, 29, 700, true);
      pText(ctx, k.value, x + 18, y + 69, { size: 29, weight: 700, color: PC.text, num: true });
      if (k.unit) pText(ctx, k.unit, x + 18 + vw + 5, y + 69, { size: 12, weight: 600, color: PC.muted });
      pFitText(ctx, k.sub, x + 18, y + 91, kpiW - 32, { size: 11, weight: 500, color: PC.muted });
    });
    y += kpiH + 30;

    // ---------- sections ----------
    y = pDrawLuckSection(ctx, y, images);
    if (p1 && p1.total_pulls > 0) {
      y = pSectionHeading(ctx, '限定角色池', 'LIMITED CHARACTER CONVENE', y, '角色活动唤取 · 全部限定角色活动共享保底');
      y = pDrawHeroPoolCard(ctx, p1, y, images);
    }
    y = pDrawOffBannerSection(ctx, y, images);
    if (p2 && p2.total_pulls > 0) {
      y = pSectionHeading(ctx, '限定武器池', 'LIMITED WEAPON CONVENE', y, '武器活动唤取 · 出金必为 UP');
      y = pDrawHeroPoolCard(ctx, p2, y, images);
    }
    y = pDrawOtherPoolsSection(ctx, y, images);

    // ---------- footer ----------
    ctx.strokeStyle = PC.panelLine;
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(M, y); ctx.lineTo(right, y); ctx.stroke();
    y += 28;
    pText(ctx, '数据保存在本机 · 由「鸣潮抽卡记录器 v' + (d.version || '1.5.0') + '」生成', M, y, { size: 12, weight: 600, color: PC.muted });
    pFitText(ctx, '非官方工具 · 角色头像与游戏素材版权归库洛游戏所有', right, y, 520, { size: 11.5, weight: 500, color: PC.faint, align: 'right' });
    y += 21;
    pFitText(ctx, '统计说明：小保底 = 下一金硬保底剩余；大保底 = 最坏必得限定 UP 剩余；歪率 = 歪次数 ÷ 小保底次数（大保底 UP 不计入分母）。', M, y, innerW, { size: 11, weight: 500, color: PC.faint });
    return y + 34;
  }

  function pDrawLuckPerson(ctx, x, y, w, h, item, good, images, opts) {
    opts = opts || {};
    const type = opts.type || 'character';
    const isWeapon = type === 'weapon';
    const isOff = type === 'off';
    const isSpend = type === 'spend';
    const noun = isWeapon ? '武器' : '角色';
    const goldStyle = !isOff && good;
    let title;
    let hint;
    let seal;
    if (isSpend) {
      title = '花费最多抽的角色';
      hint = '同名角色累计总花费最高 · 含歪常驻与大保底';
      seal = '耗';
    } else if (isOff) {
      title = '歪得最多的常驻角色';
      hint = '限定角色池中歪出次数最多';
      seal = '歪';
    } else if (isWeapon) {
      title = good ? '最欧限定武器' : '最非限定武器';
      hint = good ? '平均每把花费最少' : '平均每把花费最多';
      seal = good ? '欧' : '非';
    } else {
      title = good ? '最欧角色' : '最非角色';
      hint = good ? '每个 UP 平均花费最少（含歪）' : '每个 UP 平均花费最多（含歪）';
      seal = good ? '欧' : '非';
    }
    const tintTop = isOff || !good ? 'rgba(76,32,42,0.5)' : 'rgba(66,52,27,0.56)';
    const border = isOff ? 'rgba(255,102,115,0.3)' : good ? 'rgba(232,194,123,0.3)' : 'rgba(255,102,115,0.3)';
    pPanel(ctx, x, y, w, h, 20, pGrad(ctx, x, y, w, h, tintTop, 'rgba(11,25,40,0.94)'), border, 1);
    pText(ctx, title, x + 18, y + 27, { size: 14.5, weight: 800, color: goldStyle ? '#f7dca4' : '#ffb1b7' });
    const tw = pWidth(ctx, title, 14.5, 800, false);
    pFitText(ctx, hint, x + 18 + tw + 9, y + 27, w - 36 - tw - 9 - 42, { size: 10.5, weight: 500, color: PC.muted });
    pFillRound(ctx, x + w - 48, y + 13, 30, 30, 10, goldStyle ? 'rgba(232,194,123,0.14)' : 'rgba(255,102,115,0.13)', goldStyle ? 'rgba(232,194,123,0.38)' : 'rgba(255,102,115,0.4)', 1);
    pText(ctx, seal, x + w - 33, y + 29, { size: 15, weight: 800, color: goldStyle ? PC.gold : PC.red, align: 'center', baseline: 'middle' });

    if (!item) {
      const message = isWeapon ? '限定武器池还没有五星记录' : isOff ? '还没有歪出常驻角色' : '限定角色池还没有限定五星角色';
      pText(ctx, message, x + w / 2, y + 110, { size: 12, weight: 500, color: PC.muted, align: 'center', baseline: 'middle' });
      return;
    }

    pDrawAvatar(ctx, item, x + 18, y + 46, 64, images);
    const nameX = x + 94;
    const nameMax = w - 94 - 18 - (isWeapon ? 0 : 88);
    pFitText(ctx, item.name, nameX, y + 76, nameMax, { size: 23, weight: 800, color: PC.text });
    if (!isWeapon) {
      const nameW = Math.min(pWidth(ctx, item.name, 23, 800, false), nameMax);
      pOutcomePill(ctx, item, nameX + nameW + 8, y + 58, { height: 21, size: 11 });
    }
    const copies = Number(item.copies) || 1;
    const lost = Number(item.lost_pulls) || 0;
    const lostMeta = !isWeapon && !isOff && lost > 0 ? ' · 含歪 ' + fmtInt(lost) + ' 抽' : '';
    const recentMeta = item.last_time ? ' · 最近 ' + fmtDateTime(item.last_time) : '';
    let meta;
    if (isWeapon) meta = '限定武器池 · 出货 ' + fmtInt(copies) + ' 把' + recentMeta;
    else if (isOff) meta = '限定角色池' + recentMeta;
    else meta = '限定角色池 · 出货 ' + fmtInt(copies) + ' 次' + lostMeta + recentMeta;
    pFitText(ctx, meta, nameX, y + 101, w - 94 - 18, { size: 11, weight: 500, color: PC.muted });

    const numsY = y + 120;
    const totalW = w - 36 - 8;
    const w1 = totalW * (isOff ? 0.46 : 0.52);
    const w2 = totalW - w1;
    pFillRound(ctx, x + 18, numsY, w1, 66, 13, 'rgba(5,14,25,0.4)', good ? 'rgba(232,194,123,0.22)' : 'rgba(255,102,115,0.26)', 1);
    pFillRound(ctx, x + 18 + w1 + 8, numsY, w2, 66, 13, 'rgba(5,14,25,0.4)', PC.lineSoft, 1);
    if (isOff) {
      const count = Number(item.count != null ? item.count : item.copies) || 0;
      pText(ctx, '歪出次数', x + 29, numsY + 21, { size: 10.5, weight: 500, color: PC.muted });
      pDrawValueUnitLeft(ctx, fmtInt(count), '次', x + 29, numsY + 51, { size: 27, unitSize: 11, color: '#ffc4c9', unitColor: PC.muted });
      pText(ctx, '平均每次歪出', x + 18 + w1 + 19, numsY + 21, { size: 10.5, weight: 500, color: PC.muted });
      pDrawValueUnitLeft(ctx, fmtStat(item.avg_pity), '抽', x + 18 + w1 + 19, numsY + 51, { size: 27, unitSize: 11, color: PC.text, unitColor: PC.muted });
    } else {
      const totalLabel = isWeapon ? '累计花费' : (isSpend ? '累计总花费（含歪）' : '累计花费（含歪）');
      const avgLabel = isWeapon ? '平均每把' : '平均每个 UP（含歪）';
      pText(ctx, totalLabel, x + 29, numsY + 21, { size: 10.5, weight: 500, color: PC.muted });
      pDrawValueUnitLeft(ctx, fmtInt(item.cumulative_pulls), '抽', x + 29, numsY + 51, { size: 27, unitSize: 11, color: good ? PC.gold : '#ffc4c9', unitColor: PC.muted });
      pText(ctx, avgLabel, x + 18 + w1 + 19, numsY + 21, { size: 10.5, weight: 500, color: PC.muted });
      pDrawValueUnitLeft(ctx, fmtStat(item.avg_pity), '抽', x + 18 + w1 + 19, numsY + 51, { size: 27, unitSize: 11, color: PC.text, unitColor: PC.muted });
    }
  }

  function pDrawLuckAvg(ctx, x, y, w, h, pool) {
    pPanel(ctx, x, y, w, h, 20, pGrad(ctx, x, y, w, h, 'rgba(26,66,72,0.46)', 'rgba(11,25,40,0.94)'), 'rgba(95,214,200,0.28)', 1);
    const title = '平均抽数';
    pText(ctx, title, x + 18, y + 27, { size: 14.5, weight: 800, color: '#a9f0e8' });
    const tw = pWidth(ctx, title, 14.5, 800, false);
    pFitText(ctx, '限定角色池 · 每次五星出货', x + 18 + tw + 9, y + 27, w - 36 - tw - 9 - 42, { size: 10.5, weight: 500, color: PC.muted });
    pFillRound(ctx, x + w - 48, y + 13, 30, 30, 10, 'rgba(95,214,200,0.13)', 'rgba(95,214,200,0.35)', 1);
    pText(ctx, '均', x + w - 33, y + 29, { size: 15, weight: 800, color: PC.teal, align: 'center', baseline: 'middle' });

    const boxW = (w - 36 - 8) / 2;
    const boxY = y + 44;
    const boxH = 84;
    const defs = [
      { label: '每次五星平均', value: fmtStat(pool.avg_pity_5), unit: '抽', sub: '按每次五星出货周期计算', color: PC.teal },
      { label: '平均每 UP', value: fmtStat(pool.avg_pulls_per_up), unit: '抽', sub: '卡池总抽数 ÷ UP 数量', color: PC.text }
    ];
    defs.forEach((item, idx) => {
      const bx = x + 18 + idx * (boxW + 8);
      pFillRound(ctx, bx, boxY, boxW, boxH, 13, 'rgba(5,14,25,0.36)', PC.lineSoft, 1);
      pText(ctx, item.label, bx + 12, boxY + 21, { size: 11, weight: 500, color: PC.muted });
      pDrawValueUnitLeft(ctx, item.value, item.unit, bx + 12, boxY + 54, { size: 30, unitSize: 11, color: item.color });
      pFitText(ctx, item.sub, bx + 12, boxY + 73, boxW - 20, { size: 10, weight: 500, color: PC.faint });
    });
    pFitText(ctx, '共 ' + fmtInt(pool.five_stars) + ' 位五星（含歪出的常驻五星）· 中位数 ' + fmtStat(pool.median_pity_5) + ' 抽', x + 18, y + 152, w - 36, { size: 11, weight: 600, color: PC.text2 });
    pFitText(ctx, '最欧/最非按每个 UP 平均花费（含歪）比较；平均每 UP = 总抽数 ÷ UP 数量', x + 18, y + 172, w - 36, { size: 10.5, weight: 500, color: PC.muted });
  }

  function pDrawLuckSection(ctx, y, images) {
    const pool = poolOf(1);
    const p2 = poolOf(2);
    const hasWeaponLuck = Boolean(p2 && (p2.luckiest_weapon || p2.unluckiest_weapon));
    if (!pool || !(pool.luckiest_character || pool.most_expensive_character || pool.most_off_banner_character || hasWeaponLuck)) return y;
    y = pSectionHeading(ctx, '欧非统计', 'LUCK INSIGHTS', y, '平均花费含歪常驻与大保底 · 歪出常驻另行统计');
    const gap = 14;
    const cw = (POSTER_INNER - gap * 2) / 3;
    const ch = 202;
    if (pool.most_expensive_character) {
      pDrawLuckPerson(ctx, POSTER_M, y, POSTER_INNER, ch, pool.most_expensive_character, true, images, { type: 'spend' });
      y += ch + gap;
    }
    pDrawLuckPerson(ctx, POSTER_M, y, cw, ch, pool.luckiest_character, true, images);
    pDrawLuckPerson(ctx, POSTER_M + cw + gap, y, cw, ch, pool.unluckiest_character, false, images);
    pDrawLuckAvg(ctx, POSTER_M + (cw + gap) * 2, y, cw, ch, pool);
    const row2Y = y + ch + gap;
    pDrawLuckPerson(ctx, POSTER_M, row2Y, cw, ch, pool.most_off_banner_character, false, images, { type: 'off' });
    pDrawLuckPerson(ctx, POSTER_M + cw + gap, row2Y, cw, ch, p2 ? p2.luckiest_weapon : null, true, images, { type: 'weapon' });
    pDrawLuckPerson(ctx, POSTER_M + (cw + gap) * 2, row2Y, cw, ch, p2 ? p2.unluckiest_weapon : null, false, images, { type: 'weapon' });
    return row2Y + ch + 28;
  }

  function pDrawPityBox(ctx, x, y, w, h, label, tag, value, tone, pct, foot) {
    const gold = tone === 'gold';
    pFillRound(ctx, x, y, w, h, 13, gold ? 'rgba(82,61,29,0.28)' : 'rgba(28,72,77,0.26)', gold ? 'rgba(232,194,123,0.25)' : 'rgba(95,214,200,0.2)', 1);
    pText(ctx, label, x + 12, y + 20, { size: 12, weight: 700, color: PC.text2 });
    pFitText(ctx, tag, x + w - 12, y + 20, w * 0.56, { size: 10.5, weight: 500, color: PC.muted, align: 'right' });
    pDrawValueUnitLeft(ctx, fmtInt(value), '抽', x + 12, y + 51, { size: 29, unitSize: 12, color: gold ? '#f7dca4' : '#a7efe5', unitColor: PC.muted });
    const bw = w - 24;
    const by = y + h - 22;
    pFillRound(ctx, x + 12, by, bw, 5, 2.5, 'rgba(255,255,255,0.08)');
    const fillW = Math.max(0, Math.min(1, (Number(pct) || 0) / 100)) * bw;
    if (fillW > 2) pFillRound(ctx, x + 12, by, fillW, 5, 2.5, gold ? PC.gold : PC.teal2);
    pFitText(ctx, foot, x + 12, y + h - 7, bw, { size: 10.5, weight: 500, color: PC.muted });
  }

  function pDrawPityPanel(ctx, pool, x, y, w, h) {
    const guaranteed = !!pool.guaranteed;
    const activeTint = pool.has_5050 && guaranteed;
    pFillRound(ctx, x, y, w, h, 16, activeTint ? pGrad(ctx, x, y, w, h, 'rgba(44,33,17,0.55)', 'rgba(9,22,36,0.62)') : pGrad(ctx, x, y, w, h, 'rgba(7,18,31,0.62)', 'rgba(11,26,42,0.45)'), activeTint ? 'rgba(232,194,123,0.3)' : PC.panelLine, 1);
    const p = 14;
    if (pool.has_5050) {
      const pw = pDrawPill(ctx, guaranteed ? '大保底已触发' : '小保底', x + p, y + 11, {
        size: 11, weight: 800, height: 22, padX: 9,
        bg: guaranteed ? '#e6be78' : 'rgba(95,214,200,0.13)',
        stroke: guaranteed ? 'rgba(255,238,202,0.55)' : 'rgba(95,214,200,0.3)',
        color: guaranteed ? '#231909' : '#88ebdf'
      });
      pFitText(ctx, guaranteed ? '下一位五星必为 UP' : '下一位五星 50% 概率为 UP', x + w - p, y + 27, w - p * 2 - pw - 18, { size: 11.5, weight: 500, color: PC.muted, align: 'right' });
      const boxY = y + 40;
      const boxH = h - 40 - 12;
      const boxW = (w - p * 2 - 10) / 2;
      const hard = Number(pool.hard_pity) || 80;
      pDrawPityBox(ctx, x + p, boxY, boxW, boxH, '小保底', '下一金', pool.remaining_small, 'teal', (pool.current_pity / hard) * 100,
        '已垫 ' + fmtInt(pool.current_pity) + ' / ' + hard + ' 抽 · 再抽 ' + fmtInt(pool.remaining_small) + ' 抽必出五星');
      pDrawPityBox(ctx, x + p + boxW + 10, boxY, boxW, boxH, '大保底', guaranteed ? '下一位必为 UP' : '必得限定 UP', pool.remaining_big, 'gold', (1 - (Number(pool.remaining_big) || 0) / (hard * 2)) * 100,
        guaranteed ? '大保底已就绪 · 最坏再抽 ' + fmtInt(pool.remaining_big) + ' 抽' : '现在起最坏再抽 ' + fmtInt(pool.remaining_big) + ' 抽必得 UP');
    } else {
      const isWeaponUp = pool.up_policy === 'weapon_up';
      const pw = pDrawPill(ctx, isWeaponUp ? '出金必为 UP' : '常驻池 · 无 UP', x + p, y + 11, {
        size: 11, weight: 800, height: 22, padX: 9,
        bg: 'rgba(95,214,200,0.13)', stroke: 'rgba(95,214,200,0.3)', color: '#88ebdf'
      });
      pFitText(ctx, isWeaponUp ? '没有 50/50，出金即为 UP 武器' : '常驻池不计算歪', x + w - p, y + 27, w - p * 2 - pw - 18, { size: 11.5, weight: 500, color: PC.muted, align: 'right' });
      const boxY = y + 40;
      const boxH = h - 40 - 12;
      const hard = Number(pool.hard_pity) || 80;
      pDrawPityBox(ctx, x + p, boxY, w - p * 2, boxH, '距离下一金', hard + ' 抽保底', pool.remaining_next, 'teal', (pool.current_pity / hard) * 100,
        '已垫 ' + fmtInt(pool.current_pity) + ' / ' + hard + ' 抽 · 再抽 ' + fmtInt(pool.remaining_next) + ' 抽必出五星' + (isWeaponUp ? '武器' : ''));
    }
  }

  function pDrawMetricBoxes(ctx, metrics, x, y, w, h) {
    const n = metrics.length;
    const gap = 10;
    const bw = (w - gap * (n - 1)) / n;
    metrics.forEach((m, i) => {
      const bx = x + i * (bw + gap);
      pFillRound(ctx, bx, y, bw, h, 13, 'rgba(255,255,255,0.032)', 'rgba(163,199,222,0.09)', 1);
      pFitText(ctx, m.label, bx + 12, y + 21, bw - 20, { size: 11.5, weight: 500, color: PC.muted });
      const valText = m.value != null ? String(m.value) : '—';
      const vw = pWidth(ctx, valText, 23, 700, true);
      pText(ctx, valText, bx + 12, y + 48, { size: 23, weight: 700, color: m.tone || PC.text, num: true });
      if (m.unit) pText(ctx, m.unit, bx + 12 + vw + 4, y + 48, { size: 11, weight: 600, color: PC.muted });
      pFitText(ctx, m.sub || '', bx + 12, y + 63, bw - 20, { size: 10.5, weight: 500, color: PC.muted });
    });
  }

  function pDrawFiveRow(ctx, rec, x, y, w, h, images, kind) {
    const off = !!rec.is_off_banner;
    pFillRound(ctx, x, y, w, h, 12, off ? pGrad(ctx, x, y, w, h, 'rgba(140,40,53,0.36)', 'rgba(58,25,37,0.22)') : 'rgba(255,255,255,0.032)', off ? 'rgba(255,105,118,0.45)' : 'rgba(163,199,222,0.09)', 1);
    if (off) pFillRound(ctx, x, y + 8, 3, h - 16, 1.5, '#ff6f7c');
    pDrawAvatar(ctx, rec, x + 10, y + 10, 40, images);
    const nameX = x + 60;
    pFitText(ctx, rec.name, nameX, y + 25, w - 60 - 88, { size: 15, weight: 800, color: off ? '#fff2f3' : PC.text });
    const nameW = Math.min(pWidth(ctx, rec.name, 15, 800, false), w - 60 - 88);
    pOutcomePill(ctx, rec, nameX + nameW + 7, y + 11, { height: 20, size: 11 });
    pFitText(ctx, '第 ' + fmtInt(rec.order_no) + ' ' + (kind === 'weapon' ? '把' : '位') + '五星 · ' + recordTimeLabel(rec), nameX, y + 44, w - 60 - 80, { size: 11, weight: 500, color: PC.muted });
    pDrawValueUnit(ctx, fmtInt(rec.pity), '抽', x + w - 12, y + 36, { size: 20, unitSize: 11, color: off ? '#ffc4c9' : PC.text });
  }

  function pDrawHeroPoolCard(ctx, pool, y, images) {
    const pad = 22;
    const cx = POSTER_M + pad;
    const cw = POSTER_INNER - pad * 2;
    const records = pool.five_star_records || [];
    const rowH = 60;
    const rowGap = 8;
    const colGap = 10;
    const colW = (cw - colGap) / 2;
    const rows = Math.ceil(records.length / 2);
    const listH = records.length ? rows * rowH + Math.max(0, rows - 1) * rowGap : 44;
    const rowsOffset = 20 + 58 + 12 + 134 + 14 + 68 + 16 + 26;
    const cardH = rowsOffset + listH + 20;
    pPanel(ctx, POSTER_M, y, POSTER_INNER, cardH, 22);
    let c = y + 20;
    const isWeapon = pool.kind === 'weapon';
    pFillRound(ctx, cx, c, 46, 46, 14, isWeapon ? 'rgba(126,182,245,0.13)' : 'rgba(232,194,123,0.13)', isWeapon ? 'rgba(126,182,245,0.3)' : 'rgba(232,194,123,0.3)', 1);
    pText(ctx, isWeapon ? '武' : '角', cx + 23, c + 24, { size: 19, weight: 800, color: isWeapon ? PC.blue : PC.gold, align: 'center', baseline: 'middle' });
    pText(ctx, pool.name, cx + 58, c + 23, { size: 24, weight: 800, color: PC.text });
    let px = cx + 58;
    const badges = isWeapon
      ? [['限定武器池', 'rgba(255,255,255,0.05)', 'rgba(163,199,222,0.16)', PC.text2], ['出金必 UP', 'rgba(95,214,200,0.13)', 'rgba(95,214,200,0.3)', '#88ebdf']]
      : [['限定角色池', 'rgba(255,255,255,0.05)', 'rgba(163,199,222,0.16)', PC.text2], ['50/50 大小保底', 'rgba(232,194,123,0.14)', 'rgba(232,194,123,0.28)', '#f7dca4']];
    badges.forEach(b => {
      px += pDrawPill(ctx, b[0], px, c + 32, { size: 10.5, weight: 700, height: 21, padX: 8, bg: b[1], stroke: b[2], color: b[3] }) + 6;
    });
    pDrawValueUnit(ctx, fmtInt(pool.total_pulls), '抽', cx + cw, c + 25, { size: 29, unitSize: 12, color: PC.text });
    pText(ctx, '卡池累计', cx + cw, c + 43, { size: 10.5, weight: 500, color: PC.muted, align: 'right' });
    c += 58 + 12;
    pDrawPityPanel(ctx, pool, cx, c, cw, 134);
    c += 134 + 14;
    let metrics;
    if (pool.has_5050) {
      metrics = [
        { label: '抽卡中位数', value: fmtStat(pool.median_pity_5), unit: '抽', sub: '每个五星所需抽数' },
        { label: '平均每 UP', value: fmtStat(pool.avg_pulls_per_up), unit: '抽', sub: '总抽数 ÷ UP 数', tone: PC.gold },
        { label: '歪常驻概率', value: fmtPct(pool.loss_rate), unit: '', sub: fmtInt(pool.off_banner_count) + ' / ' + fmtInt(pool.fifty_attempts) + ' 次小保底', tone: pool.off_banner_count ? '#ff9ba3' : PC.text },
        { label: 'UP 角色', value: fmtInt(pool.up_count), unit: '位', sub: '歪 ' + fmtInt(pool.off_banner_count) + ' 次', tone: PC.teal }
      ];
    } else {
      metrics = [
        { label: '抽卡中位数', value: fmtStat(pool.median_pity_5), unit: '抽', sub: '每个五星所需抽数' },
        { label: '平均每金', value: fmtStat(pool.avg_pulls_per_up), unit: '抽', sub: '总抽数 ÷ 五星武器数', tone: PC.gold },
        { label: '五星武器', value: fmtInt(pool.five_stars), unit: '把', sub: '出金必为 UP', tone: PC.teal },
        { label: '当前已垫', value: fmtInt(pool.current_pity), unit: '抽', sub: '距下一金 ' + fmtInt(pool.remaining_next) + ' 抽' }
      ];
    }
    pDrawMetricBoxes(ctx, metrics, cx, c, cw, 68);
    c += 68 + 16;
    ctx.fillStyle = PC.gold;
    ctx.beginPath(); ctx.arc(cx + 5, c + 9, 3, 0, Math.PI * 2); ctx.fill();
    pText(ctx, isWeapon ? '五星武器花费' : '五星角色花费', cx + 15, c + 14, { size: 14.5, weight: 800, color: PC.text });
    pText(ctx, '共 ' + fmtInt(records.length) + ' ' + (isWeapon ? '把' : '位') + ' · 最新在前', cx + cw, c + 14, { size: 11, weight: 500, color: PC.muted, align: 'right' });
    c += 26;
    if (!records.length) {
      pFillRound(ctx, cx, c, cw, 44, 12, 'rgba(255,255,255,0.025)', PC.lineSoft, 1);
      pText(ctx, '还没有五星记录', cx + cw / 2, c + 23, { size: 12, weight: 500, color: PC.muted, align: 'center', baseline: 'middle' });
    } else {
      records.forEach((rec, idx) => {
        const row = Math.floor(idx / 2);
        const col = idx % 2;
        pDrawFiveRow(ctx, rec, cx + col * (colW + colGap), c + row * (rowH + rowGap), colW, rowH, images, pool.kind);
      });
    }
    return y + cardH + 28;
  }

  function pDrawOffBannerSection(ctx, y, images) {
    const offTotal = offBannerTotalCount();
    const counts = offBannerCounts();
    const o = S.data.overall || {};
    const p1 = poolOf(1);
    const limited = Number(o.off_banner_limited_character != null ? o.off_banner_limited_character : (p1 ? p1.off_banner_count : 0)) || 0;
    const other = Math.max(0, offTotal - limited);
    y = pSectionHeading(ctx, '歪出常驻统计', 'OFF-BANNER SUMMARY', y, '全部 50/50 角色池合计');
    const pad = 20;
    const cx = POSTER_M + pad;
    const cw = POSTER_INNER - pad * 2;
    const leftW = 286;
    const chipsX = cx + leftW + 16;
    const chipsMaxW = cw - leftW - 16;
    const chipH = 38;
    const chipGap = 8;
    const rowGap = 8;
    const laid = [];
    let curX = 0;
    let curRow = 0;
    let rows = 0;
    counts.forEach(item => {
      const ch = findCharacterByName(item.name);
      const pseudo = { name: item.name, quality: 5, resource_type: '角色', resource_id: ch ? ch.id : '', is_off_banner: false };
      const text = item.name + ' ×' + fmtInt(item.count);
      const tw = pWidth(ctx, text, 12.5, 700, false);
      const chipW = 8 + 28 + 7 + tw + 12;
      if (curX > 0 && curX + chipW > chipsMaxW) {
        curRow += 1;
        curX = 0;
      }
      laid.push({ x: chipsX + curX, row: curRow, w: chipW, pseudo, text });
      curX += chipW + chipGap;
      rows = curRow + 1;
    });
    const chipsH = counts.length ? rows * chipH + Math.max(0, rows - 1) * rowGap : 40;
    const cardH = Math.max(112, chipsH + 36);
    pPanel(ctx, POSTER_M, y, POSTER_INNER, cardH, 20, pGrad(ctx, POSTER_M, y, POSTER_INNER, cardH, 'rgba(63,28,38,0.38)', 'rgba(11,25,42,0.94)'), 'rgba(255,102,115,0.25)', 1);
    pText(ctx, '歪出常驻总计', cx, y + 30, { size: 13.5, weight: 700, color: '#ffb1b7' });
    pDrawValueUnitLeft(ctx, fmtInt(offTotal), '次', cx, y + 78, { size: 42, unitSize: 14, color: '#ffb1b7', unitColor: PC.muted });
    pFitText(ctx, '限定角色池 ' + fmtInt(limited) + ' 次 · 其他角色池 ' + fmtInt(other) + ' 次', cx, y + 101, leftW - 10, { size: 11.5, weight: 500, color: PC.muted });
    ctx.strokeStyle = 'rgba(255,102,115,0.16)';
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(cx + leftW, y + 18); ctx.lineTo(cx + leftW, y + cardH - 18); ctx.stroke();
    if (!counts.length) {
      pText(ctx, '还没有歪到常驻五星', chipsX, y + cardH / 2 + 1, { size: 13, weight: 500, color: PC.muted, baseline: 'middle' });
    } else {
      const startY = y + (cardH - chipsH) / 2;
      laid.forEach(item => {
        const chipY = startY + item.row * (chipH + rowGap);
        pFillRound(ctx, item.x, chipY, item.w, chipH, 12, 'rgba(5,14,25,0.45)', 'rgba(255,110,122,0.25)', 1);
        pDrawAvatar(ctx, item.pseudo, item.x + 5, chipY + 5, 28, images, { off: true, stamp: false });
        pText(ctx, item.text, item.x + 8 + 28 + 7, chipY + chipH / 2 + 0.5, { size: 12.5, weight: 700, color: '#ffd7da', baseline: 'middle' });
      });
    }
    return y + cardH + 28;
  }

  function pDrawOtherPoolsSection(ctx, y, images) {
    const pools = OTHER_POOLS.map(id => poolOf(id)).filter(p => p && p.total_pulls > 0);
    if (!pools.length) return y;
    y = pSectionHeading(ctx, '其他卡池', 'OTHER CONVENES', y, '常驻 / 新手 / 新旅 / 联动 / 忆旅分别统计');
    const pad = 20;
    const cx0 = POSTER_M + pad;
    const cw = POSTER_INNER - pad * 2;
    const rowH = 50;
    const rowGap = 6;
    const colGap = 10;
    const colW = (cw - colGap) / 2;
    pools.forEach(pool => {
      const records = pool.five_star_records || [];
      const rows = Math.ceil(records.length / 2);
      const listH = records.length ? rows * rowH + Math.max(0, rows - 1) * rowGap : 0;
      const cardH = 16 + 36 + 24 + (records.length ? 6 : 0) + listH + 14;
      pPanel(ctx, POSTER_M, y, POSTER_INNER, cardH, 18, pGrad(ctx, POSTER_M, y, POSTER_INNER, cardH, 'rgba(19,39,58,0.88)', 'rgba(10,23,38,0.94)'), PC.panelLine, 1);
      let c = y + 16;
      const isWeapon = pool.kind === 'weapon';
      pFillRound(ctx, cx0, c, 34, 34, 10, isWeapon ? 'rgba(126,182,245,0.12)' : 'rgba(95,214,200,0.1)', isWeapon ? 'rgba(126,182,245,0.26)' : 'rgba(95,214,200,0.22)', 1);
      pText(ctx, isWeapon ? '武' : '角', cx0 + 17, c + 18, { size: 14, weight: 800, color: isWeapon ? PC.blue : PC.teal, align: 'center', baseline: 'middle' });
      pText(ctx, pool.name, cx0 + 46, c + 23, { size: 18, weight: 800, color: PC.text });
      pDrawValueUnit(ctx, fmtInt(pool.total_pulls), '抽', cx0 + cw, c + 24, { size: 22, unitSize: 11, color: PC.text });
      c += 36;
      let statsText;
      if (pool.has_5050) {
        statsText = '五星 ' + fmtInt(pool.five_stars) + ' ' + fiveUnit(pool) + '  ·  中位数 ' + fmtStat(pool.median_pity_5) + ' 抽  ·  平均每 UP ' + fmtStat(pool.avg_pulls_per_up) + ' 抽  ·  歪率 ' + fmtPct(pool.loss_rate) + '（' + fmtInt(pool.off_banner_count) + '/' + fmtInt(pool.fifty_attempts) + '）  ·  小保底剩 ' + fmtInt(pool.remaining_small) + ' 抽 / 大保底剩 ' + fmtInt(pool.remaining_big) + ' 抽';
      } else if (pool.up_policy === 'weapon_up') {
        statsText = '五星武器 ' + fmtInt(pool.five_stars) + ' 把  ·  中位数 ' + fmtStat(pool.median_pity_5) + ' 抽  ·  平均每金 ' + fmtStat(pool.avg_pulls_per_up) + ' 抽  ·  出金必为 UP  ·  距下一金 ' + fmtInt(pool.remaining_next) + ' 抽';
      } else {
        statsText = '五星 ' + fmtInt(pool.five_stars) + ' ' + fiveUnit(pool) + '  ·  中位数 ' + fmtStat(pool.median_pity_5) + ' 抽  ·  五星平均 ' + fmtStat(pool.avg_pity_5) + ' 抽  ·  ' + (pool.closed ? '该唤取已完成' : '距下一金 ' + fmtInt(pool.remaining_next) + ' 抽');
      }
      pFitText(ctx, statsText, cx0, c + 14, cw, { size: 11.5, weight: 500, color: PC.muted });
      c += 24;
      if (records.length) {
        c += 6;
        records.forEach((rec, idx) => {
          const row = Math.floor(idx / 2);
          const col = idx % 2;
          const rx = cx0 + col * (colW + colGap);
          const ry = c + row * (rowH + rowGap);
          const off = !!rec.is_off_banner;
          pFillRound(ctx, rx, ry, colW, rowH, 11, off ? pGrad(ctx, rx, ry, colW, rowH, 'rgba(140,40,53,0.34)', 'rgba(58,25,37,0.2)') : 'rgba(255,255,255,0.028)', off ? 'rgba(255,105,118,0.42)' : 'rgba(163,199,222,0.08)', 1);
          if (off) pFillRound(ctx, rx, ry + 7, 3, rowH - 14, 1.5, '#ff6f7c');
          pDrawAvatar(ctx, rec, rx + 8, ry + 9, 32, images);
          const nameX = rx + 48;
          pFitText(ctx, rec.name, nameX, ry + 22, colW - 48 - 78, { size: 13.5, weight: 800, color: off ? '#fff2f3' : PC.text });
          const nameW = Math.min(pWidth(ctx, rec.name, 13.5, 800, false), colW - 48 - 78);
          pOutcomePill(ctx, rec, nameX + nameW + 6, ry + 8, { height: 19, size: 10.5, padX: 6 });
          pFitText(ctx, '第 ' + fmtInt(rec.order_no) + ' ' + fiveUnit(pool) + '五星 · ' + recordTimeLabel(rec), nameX, ry + 39, colW - 48 - 72, { size: 10.5, weight: 500, color: PC.muted });
          pDrawValueUnit(ctx, fmtInt(rec.pity), '抽', rx + colW - 10, ry + 31, { size: 18, unitSize: 10.5, color: off ? '#ffc4c9' : PC.text });
        });
      }
      y += cardH + 12;
    });
    return y + 16;
  }

  async function loadPosterImages() {
    const paths = new Set(['logo.png']);
    for (const pool of S.data.pools) {
      for (const rec of (pool.five_star_records || [])) {
        const v = resolveVisual(rec);
        if (v.iconPath) paths.add(v.iconPath);
      }
    }
    for (const item of offBannerCounts()) {
      const ch = findCharacterByName(item.name);
      if (ch && ch.icon) paths.add(ch.icon);
    }
    const map = {};
    await Promise.all(Array.from(paths).map(path => new Promise(resolve => {
      const img = new Image();
      img.onload = () => { map[path] = img; resolve(); };
      img.onerror = () => resolve();
      img.src = '/assets/' + path.split('/').map(encodeURIComponent).join('/');
    })));
    return map;
  }

  function blobToBase64(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const text = String(reader.result || '');
        const comma = text.indexOf(',');
        resolve(comma >= 0 ? text.slice(comma + 1) : text);
      };
      reader.onerror = () => reject(reader.error || new Error('读取长图数据失败'));
      reader.readAsDataURL(blob);
    });
  }

  function posterDefaultFileName() {
    const now = new Date();
    const pad2 = n => String(n).padStart(2, '0');
    return '抽卡统计_' + now.getFullYear() + '-' + pad2(now.getMonth() + 1) + '-' + pad2(now.getDate()) + '.png';
  }

  async function revealSavedPoster(path) {
    if (!path) return;
    try {
      await api('/api/poster/reveal', {
        method: 'POST',
        body: JSON.stringify({ path })
      });
    } catch (err) {
      showToast(err && err.message ? err.message : '无法打开文件夹', 'error');
    }
  }

  function showPosterError(message, detail) {
    clearToasts();
    S.modal = {
      type: 'poster',
      error: {
        message: message || '保存长图失败',
        detail: detail || ''
      }
    };
    renderModal();
  }

  async function savePosterWithServer(blob, filename, fallbackReason) {
    const saved = await api('/api/poster/save', {
      method: 'POST',
      body: JSON.stringify({ filename, data: await blobToBase64(blob) })
    });
    clearToasts();
    S.modal = {
      type: 'poster',
      savedVia: 'server',
      path: saved.path,
      fileName: saved.file_name || filename,
      size: saved.size || blob.size,
      serverFallback: !!saved.fallback,
      fallbackReason: fallbackReason || '',
      previewUrl: URL.createObjectURL(blob)
    };
    renderModal();
  }

  function openPosterLightbox(url) {
    if (!url) return;
    const root = document.getElementById('lightbox-root');
    if (!root) return;
    root.innerHTML = '<div class="lightbox" data-action="close-lightbox">' +
      '<div class="lightbox-bar"><strong>抽卡统计长图</strong><button type="button" class="btn btn-sm" data-action="close-lightbox">' + icon('x') + '关闭</button></div>' +
      '<div class="lightbox-scroll"><img src="' + esc(url) + '" alt="抽卡统计长图"></div>' +
      '</div>';
  }

  function closePosterLightbox() {
    const root = document.getElementById('lightbox-root');
    if (root) root.innerHTML = '';
  }

  async function renderPosterBlob() {
    const images = await loadPosterImages();
    const measure = document.createElement('canvas');
    measure.width = POSTER_W;
    measure.height = 10;
    const mctx = measure.getContext('2d');
    const height = Math.ceil(pDrawPoster(mctx, { images, dry: true }));
    if (!height || height < 600) throw new Error('生成内容为空');
    const scale = height > 5200 ? 1 : (height > 3500 ? 1.25 : 1.5);
    if (height * scale > 32000) throw new Error('抽卡记录过多，超出长图高度限制');
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(POSTER_W * scale);
    canvas.height = Math.round(height * scale);
    const ctx = canvas.getContext('2d');
    ctx.scale(scale, scale);
    pDrawPoster(ctx, { images, dry: false, height });
    return await new Promise((resolve, reject) => {
      canvas.toBlob(b => b ? resolve(b) : reject(new Error('PNG 编码失败')), 'image/png');
    });
  }

  async function exportPoster() {
    if (!hasAnyData() || S.exportingPoster) return;
    S.exportingPoster = true;
    const filename = posterDefaultFileName();
    let handle = null;
    let pickerError = '';
    try {
      if (typeof window.showSaveFilePicker === 'function') {
        try {
          // 必须在用户点击的同步调用链中先打开系统“另存为”窗口，保留用户激活状态。
          handle = await window.showSaveFilePicker({
            suggestedName: filename,
            startIn: 'desktop',
            types: [{ description: 'PNG 图片', accept: { 'image/png': ['.png'] } }],
            excludeAcceptAllOption: true
          });
        } catch (err) {
          if (err && err.name === 'AbortError') {
            showToast('已取消保存长图', 'info');
            return;
          }
          pickerError = (err && err.message) || '无法打开保存位置选择窗口';
        }
      } else {
        pickerError = '当前浏览器不支持选择保存位置';
      }

      showToast('正在生成抽卡长图…', 'info');
      const blob = await renderPosterBlob();

      if (handle) {
        try {
          const writable = await handle.createWritable();
          await writable.write(blob);
          await writable.close();
          clearToasts();
          S.modal = {
            type: 'poster',
            savedVia: 'browser',
            fileName: handle.name || filename,
            size: blob.size,
            previewUrl: URL.createObjectURL(blob)
          };
          renderModal();
          return;
        } catch (err) {
          if (err && err.name === 'AbortError') {
            clearToasts();
            showToast('已取消保存长图', 'info');
            return;
          }
          console.error(err);
          try {
            await savePosterWithServer(blob, filename, '写入所选位置失败，已改为由程序保存到默认位置。');
          } catch (fallbackErr) {
            console.error(fallbackErr);
            showPosterError(fallbackErr && fallbackErr.message, fallbackErr && fallbackErr.detail);
          }
          return;
        }
      }

      try {
        await savePosterWithServer(
          blob,
          filename,
          pickerError ? '无法打开保存位置选择窗口，已改为由程序保存到默认位置。' : ''
        );
      } catch (err) {
        console.error(err);
        showPosterError(err && err.message, err && err.detail);
      }
    } catch (err) {
      console.error(err);
      showPosterError(err && err.message, err && err.detail);
    } finally {
      S.exportingPoster = false;
    }
  }

  // ================================================================ focus helpers
  function captureFocus() {
    const el = document.activeElement;
    if (!el || !el.id) return null;
    const info = { id: el.id };
    try {
      if (typeof el.selectionStart === 'number') {
        info.start = el.selectionStart;
        info.end = el.selectionEnd;
      }
    } catch (err) { /* ignore */ }
    return info;
  }

  function restoreFocus(info) {
    if (!info) return;
    const el = document.getElementById(info.id);
    if (!el) return;
    try {
      el.focus({ preventScroll: true });
      if (typeof info.start === 'number' && typeof el.setSelectionRange === 'function') {
        el.setSelectionRange(info.start, info.end == null ? info.start : info.end);
      }
    } catch (err) { /* ignore */ }
  }

  // ================================================================ actions
  function goPage(page) {
    if (!PAGE_META[page]) page = 'overview';
    S.page = page;
    S.summaryAll = false;
    render();
    window.scrollTo(0, 0);
    if (page === 'records') {
      if (S.recordSource === 'screenshot') {
        if (!S.screenshots || S.screenshots.uid !== S.data.active_uid) loadScreenshots();
      } else if (!S.records || S.records.uid !== S.data.active_uid) {
        loadRecords();
      }
    }
  }

  function openPoolDetail(poolId) {
    S.page = 'pools';
    S.selectedPool = Number(poolId) || 1;
    S.summaryAll = false;
    render();
    window.scrollTo(0, 0);
  }

  function selectPool(poolId) {
    S.selectedPool = Number(poolId) || 1;
    S.summaryAll = false;
    render();
  }

  async function loadRecords(opts) {
    opts = opts || {};
    if (!S.data || !S.data.active_uid) {
      S.records = null;
      S.recordsLoading = false;
      S.recordsError = null;
      render();
      return;
    }
    const f = S.recordFilters;
    const page = Math.max(1, Number(f.page) || 1);
    const seq = ++S.recordsSeq;
    const requestQ = f.q;
    S.recordsLoading = true;
    S.recordsError = null;
    let focusInfo = opts.focusInfo || (opts.preserveFocus ? captureFocus() : null);
    render();
    if (focusInfo) restoreFocus(focusInfo);
    try {
      const params = new URLSearchParams();
      params.set('uid', S.data.active_uid);
      if (f.pool) params.set('pool', f.pool);
      if (f.rarity) params.set('rarity', f.rarity);
      if (requestQ) params.set('q', requestQ);
      params.set('page', String(page));
      params.set('page_size', '20');
      const resp = await api('/api/records?' + params.toString());
      if (seq !== S.recordsSeq) return;
      if (S.recordFilters.q !== requestQ) return; // 用户还在输入，等下一次防抖请求
      S.records = resp;
      S.recordsLoading = false;
      S.recordsError = null;
      if (S.page === 'records') {
        const liveFocus = captureFocus();
        render();
        restoreFocus(liveFocus);
      }
    } catch (err) {
      if (seq !== S.recordsSeq) return;
      if (S.recordFilters.q !== requestQ) return;
      S.recordsLoading = false;
      S.recordsError = err && err.message ? err.message : '读取记录失败';
      render();
    }
  }

  async function loadScreenshots() {
    if (!S.data || !S.data.active_uid) {
      S.screenshots = null;
      S.screenshotsLoading = false;
      S.screenshotsError = null;
      render();
      return;
    }
    const seq = ++S.screenshotsSeq;
    S.screenshotsLoading = true;
    S.screenshotsError = null;
    render();
    try {
      const resp = await api('/api/screenshots?uid=' + encodeURIComponent(S.data.active_uid));
      if (seq !== S.screenshotsSeq) return;
      S.screenshots = resp;
      S.screenshotsLoading = false;
      S.screenshotsError = null;
      if (S.page === 'records') render();
    } catch (err) {
      if (seq !== S.screenshotsSeq) return;
      S.screenshotsLoading = false;
      S.screenshotsError = err && err.message ? err.message : '读取截图补充失败';
      render();
    }
  }

  function cancelScreenshotsWork(clearData) {
    S.screenshotsSeq++;
    S.screenshotsLoading = false;
    S.screenshotsError = null;
    if (clearData) S.screenshots = null;
  }

  function switchRecordSource(source) {
    if (!['official', 'full', 'screenshot'].includes(source)) source = 'official';
    if (source === 'full' && !(S.data && S.data.full_history_available)) source = 'official';
    if (S.recordSource === source) {
      if (source === 'screenshot' && (!S.screenshots || S.screenshots.uid !== S.data.active_uid)) loadScreenshots();
      else if (source === 'official' && (!S.records || S.records.uid !== S.data.active_uid)) loadRecords();
      return;
    }
    S.recordSource = source;
    render();
    if (source === 'screenshot') {
      if (!S.screenshots || S.screenshots.uid !== S.data.active_uid) loadScreenshots();
    } else if (source === 'official' && (!S.records || S.records.uid !== S.data.active_uid)) {
      loadRecords();
    }
  }

  function cancelRecordsWork(clearData) {
    if (S.recordDebounce) {
      clearTimeout(S.recordDebounce);
      S.recordDebounce = null;
    }
    S.recordsSeq++;
    S.recordsLoading = false;
    S.recordsError = null;
    if (clearData) S.records = null;
  }

  function retryRecords() {
    S.recordsError = null;
    loadRecords({ preserveFocus: false });
  }

  function onRecordSearchInput(value) {
    S.recordFilters.q = value;
    S.recordFilters.page = 1;
    if (S.recordDebounce) clearTimeout(S.recordDebounce);
    S.recordDebounce = setTimeout(() => {
      S.recordDebounce = null;
      loadRecords({ preserveFocus: true, focusInfo: captureFocus() });
    }, 260);
  }

  function clearRecordFilters() {
    S.recordFilters = { pool: '', rarity: '', q: '', page: 1 };
    S.records = null;
    loadRecords({ preserveFocus: false });
  }

  async function switchAccount(uid) {
    if (!uid || uid === S.data.active_uid) return;
    // 若当前在下拉框中选了别的账号，先保持视觉反馈；失败时会重新 render 恢复
    try {
      const resp = await api('/api/state?uid=' + encodeURIComponent(uid));
      cancelRecordsWork(true);
      cancelScreenshotsWork(true);
      S.recordFilters = { pool: '', rarity: '', q: '', page: 1 };
      S.data = resp.state;
      render();
      showToast('已切换到 UID ' + uid, 'success');
      if (S.page === 'records') {
        if (S.recordSource === 'screenshot') loadScreenshots();
        else loadRecords();
      }
    } catch (err) {
      showToast('切换账号失败：' + (err.message || err), 'error');
      render();
    }
  }

  // ---------------------------------------------------------------- update check / modal
  let updatePollTimer = null;
  let updateCheckRetryTimer = null;
  let autoUpdatePollTimer = null;
  let autoUpdateAttempts = 0;
  let autoUpdatePendingInfo = null;

  function stopUpdatePolling() {
    if (updatePollTimer !== null) {
      window.clearTimeout(updatePollTimer);
      updatePollTimer = null;
    }
    if (updateCheckRetryTimer !== null) {
      window.clearTimeout(updateCheckRetryTimer);
      updateCheckRetryTimer = null;
    }
  }

  function stopAutoUpdatePolling() {
    if (autoUpdatePollTimer !== null) {
      window.clearTimeout(autoUpdatePollTimer);
      autoUpdatePollTimer = null;
    }
  }

  function scheduleAutoUpdatePoll(delay) {
    stopAutoUpdatePolling();
    autoUpdatePollTimer = window.setTimeout(pollAutoUpdateStatus, delay == null ? 650 : delay);
  }

  function clearAutoUpdatePending() {
    stopAutoUpdatePolling();
    autoUpdatePendingInfo = null;
  }

  function handleAutoUpdateStatus(auto) {
    auto = auto || {};
    if (auto.pending_notice && auto.check) {
      autoUpdatePendingInfo = auto.check;
      stopAutoUpdatePolling();
      maybeShowAutoUpdatePrompt();
      return;
    }
    if (auto.in_progress) {
      autoUpdateAttempts += 1;
      if (autoUpdateAttempts <= 100) {
        scheduleAutoUpdatePoll(700);
        return;
      }
    }
    stopAutoUpdatePolling();
  }

  async function pollAutoUpdateStatus() {
    autoUpdatePollTimer = null;
    try {
      const resp = await api('/api/update/auto/status');
      handleAutoUpdateStatus(resp.auto || {});
    } catch (err) {
      autoUpdatePollTimer = null;
    }
  }

  async function startAutoUpdateCheck() {
    stopAutoUpdatePolling();
    autoUpdateAttempts = 0;
    try {
      const resp = await api('/api/update/auto/start', { method: 'POST', body: JSON.stringify({}) });
      handleAutoUpdateStatus(resp.auto || {});
    } catch (err) {
      // 自动检查失败不能影响正常使用；下次启动会按三天计时继续判断。
    }
  }

  async function acknowledgeAutoUpdateNotice() {
    try {
      await api('/api/update/auto/ack', { method: 'POST', body: JSON.stringify({}) });
    } catch (err) {
      // 确认失败时下次启动会再次检查。
    }
  }

  function maybeShowAutoUpdatePrompt() {
    if (!autoUpdatePendingInfo) return;
    if (S.modal) return;
    const info = autoUpdatePendingInfo;
    autoUpdatePendingInfo = null;
    openUpdateModalFromInfo(info, true);
    acknowledgeAutoUpdateNotice();
  }

  function openUpdateModal() {
    stopUpdatePolling();
    closePosterLightbox();
    S.modal = {
      type: 'update',
      phase: 'checking',
      busy: true,
      auto: false,
      preferredSource: updateSourceFromState(),
      sourceUsed: null,
      sourceFallback: false,
      checkRetryCount: 0,
      info: null,
      release: null,
      progress: null,
      updateState: null,
      error: null,
      errorKind: null
    };
    // runUpdateCheck 会立刻渲染“正在检查”状态；不要先渲染一次再被覆盖，
    // 否则刚打开的弹窗入口动画会闪一下就被替换。
    runUpdateCheck();
  }

  function applyUpdateCheckInfo(info) {
    if (!S.modal || S.modal.type !== 'update') return;
    info = info || {};
    S.modal.info = info;
    S.modal.release = info.release || null;
    S.modal.preferredSource = info.source_preference || S.modal.preferredSource || updateSourceFromState();
    S.modal.sourceUsed = info.source_used || (info.release && info.release.provider) || null;
    S.modal.sourceFallback = Boolean(info.source_fallback);
    S.modal.busy = false;
    S.modal.phase = info.has_update ? 'available' : 'latest';
    S.modal.checkRetryCount = 0;
    if (S.data && S.data.update) {
      S.data.update.source_preference = S.modal.preferredSource;
      if (info.release_pages) S.data.update.release_pages = info.release_pages;
      if (info.sources) S.data.update.sources = info.sources;
      if (info.releases_url) S.data.update.release_page = info.releases_url;
    }
  }

  function openUpdateModalFromInfo(info, isAuto) {
    if (!info || !info.has_update) return;
    stopUpdatePolling();
    closePosterLightbox();
    S.modal = {
      type: 'update',
      phase: 'available',
      busy: false,
      auto: Boolean(isAuto),
      preferredSource: info.source_preference || updateSourceFromState(),
      sourceUsed: info.source_used || (info.release && info.release.provider) || null,
      sourceFallback: Boolean(info.source_fallback),
      checkRetryCount: 0,
      info: info,
      release: info.release || null,
      progress: null,
      updateState: null,
      error: null,
      errorKind: null
    };
    applyUpdateCheckInfo(info);
    renderModal();
  }

  async function runUpdateCheck() {
    if (!S.modal || S.modal.type !== 'update') return;
    stopUpdatePolling();
    S.modal.phase = 'checking';
    S.modal.busy = true;
    S.modal.sourceUsed = null;
    S.modal.sourceFallback = false;
    S.modal.info = null;
    S.modal.release = null;
    S.modal.progress = null;
    S.modal.updateState = null;
    S.modal.error = null;
    S.modal.errorKind = null;
    const preferredSource = S.modal.preferredSource || updateSourceFromState();
    S.modal.preferredSource = preferredSource;
    renderModal();
    try {
      const resp = await api('/api/update/check', { method: 'POST', body: JSON.stringify({ source: preferredSource }) });
      if (!S.modal || S.modal.type !== 'update') return;
      const info = resp.update || {};
      applyUpdateCheckInfo(info);
      // 手动检查已经得到结果，后端会同时推进自动检查计时；停止后台轮询避免重复弹窗。
      clearAutoUpdatePending();
      renderModal();
    } catch (err) {
      if (!S.modal || S.modal.type !== 'update') return;
      if (err.code === 'busy') {
        const retries = Number(S.modal.checkRetryCount || 0) + 1;
        S.modal.checkRetryCount = retries;
        if (retries <= 80) {
          // 启动自动检查正在使用同一个更新状态机，等它结束后再重试手动检查。
          if (updateCheckRetryTimer !== null) window.clearTimeout(updateCheckRetryTimer);
          updateCheckRetryTimer = window.setTimeout(() => {
            updateCheckRetryTimer = null;
            if (S.modal && S.modal.type === 'update') runUpdateCheck();
          }, 750);
          return;
        }
      }
      S.modal.phase = 'error';
      S.modal.busy = false;
      S.modal.errorKind = 'check';
      S.modal.error = {
        message: err.message || '检查更新失败',
        code: err.code || 'check_failed',
        detail: err.detail || ''
      };
      renderModal();
    }
  }

  function switchUpdateSource(source) {
    if (!S.modal || S.modal.type !== 'update' || S.modal.busy) return;
    if (source !== 'gitee' && source !== 'github') return;
    if ((S.modal.preferredSource || updateSourceFromState()) === source) return;
    S.modal.preferredSource = source;
    S.modal.checkRetryCount = 0;
    if (S.data && S.data.update) S.data.update.source_preference = source;
    runUpdateCheck();
  }

  function updateModalFromStatus(st) {
    if (!S.modal || S.modal.type !== 'update') return;
    st = st || {};
    S.modal.updateState = st;
    if (st.source_preference) S.modal.preferredSource = st.source_preference;
    if (st.source_used || (st.release && st.release.provider)) {
      S.modal.sourceUsed = st.source_used || st.release.provider;
    }
    if (typeof st.source_fallback === 'boolean') S.modal.sourceFallback = st.source_fallback;
    if (S.data && S.data.update) {
      if (st.source_preference) S.data.update.source_preference = st.source_preference;
      if (st.release_pages) S.data.update.release_pages = st.release_pages;
      if (st.sources) S.data.update.sources = st.sources;
    }
    if (st.release) {
      S.modal.release = st.release;
      S.modal.info = Object.assign({}, S.modal.info || {}, {
        current_version: st.current_version || (S.modal.info && S.modal.info.current_version) || '',
        latest_version: st.release.version,
        has_update: Boolean(st.has_update),
        install_supported: Boolean(st.install_supported),
        releases_url: st.releases_url || (S.modal.info && S.modal.info.releases_url) || '',
        fallback_video_url: st.fallback_video_url || (S.modal.info && S.modal.info.fallback_video_url) || (S.data && S.data.update && S.data.update.fallback_video_url) || UPDATE_FALLBACK_VIDEO,
        source_preference: st.source_preference || (S.modal.info && S.modal.info.source_preference) || '',
        source_used: st.source_used || st.release.provider || (S.modal.info && S.modal.info.source_used) || '',
        source_fallback: Boolean(st.source_fallback),
        sources: st.sources || (S.modal.info && S.modal.info.sources) || [],
        release_pages: st.release_pages || (S.modal.info && S.modal.info.release_pages) || {},
        release: st.release
      });
    }
    if (st.progress) S.modal.progress = st.progress;
    const phase = st.phase || 'idle';
    if (phase === 'error') {
      S.modal.phase = 'error';
      S.modal.busy = false;
      S.modal.errorKind = 'download';
      S.modal.error = st.error || { message: st.message || '更新失败', detail: '' };
    } else if (phase === 'idle') {
      S.modal.phase = 'latest';
      S.modal.busy = false;
    } else if (phase === 'available') {
      S.modal.phase = 'available';
      S.modal.busy = false;
    } else {
      S.modal.phase = phase;
      S.modal.busy = true;
    }
  }

  function scheduleUpdatePoll(delay) {
    stopUpdatePolling();
    updatePollTimer = window.setTimeout(pollUpdateStatus, delay == null ? 500 : delay);
  }

  async function pollUpdateStatus() {
    updatePollTimer = null;
    if (!S.modal || S.modal.type !== 'update') return;
    try {
      const resp = await api('/api/update/status');
      if (!S.modal || S.modal.type !== 'update') return;
      updateModalFromStatus(resp.update || {});
      if (S.modal.phase === 'error') {
        renderModal();
        return;
      }
      if (!refreshUpdateProgress(S.modal)) renderModal();
      if (S.modal.phase === 'ready') {
        await applyUpdate();
        return;
      }
      if (S.modal.phase === 'applying') return;
      scheduleUpdatePoll();
    } catch (err) {
      if (!S.modal || S.modal.type !== 'update') return;
      // 安装完成时本地服务会主动退出；此时不必把正常的重启显示成错误。
      if (S.modal.phase === 'applying' || S.modal.phase === 'ready') return;
      S.modal.phase = 'error';
      S.modal.busy = false;
      S.modal.errorKind = 'download';
      S.modal.error = {
        message: '读取更新状态失败',
        code: err.code || 'status_failed',
        detail: err.message || ''
      };
      renderModal();
    }
  }

  async function startUpdateDownload() {
    if (!S.modal || S.modal.type !== 'update' || S.modal.busy) return;
    stopUpdatePolling();
    S.modal.phase = 'downloading';
    S.modal.busy = true;
    S.modal.error = null;
    S.modal.errorKind = null;
    S.modal.progress = { downloaded: 0, total: 0, percent: null };
    S.modal.updateState = { phase: 'downloading', message: '正在准备下载更新包…' };
    renderModal();
    try {
      const resp = await api('/api/update/download', { method: 'POST', body: JSON.stringify({}) });
      if (!S.modal || S.modal.type !== 'update') return;
      updateModalFromStatus(resp.update || {});
      if (S.modal.phase === 'error') {
        renderModal();
        return;
      }
      if (!refreshUpdateProgress(S.modal)) renderModal();
      if (S.modal.phase === 'ready') {
        await applyUpdate();
        return;
      }
      scheduleUpdatePoll(350);
    } catch (err) {
      if (!S.modal || S.modal.type !== 'update') return;
      S.modal.phase = 'error';
      S.modal.busy = false;
      S.modal.errorKind = 'download';
      S.modal.error = {
        message: err.message || '启动更新失败',
        code: err.code || 'download_failed',
        detail: err.detail || ''
      };
      renderModal();
    }
  }

  async function applyUpdate() {
    if (!S.modal || S.modal.type !== 'update') return;
    stopUpdatePolling();
    S.modal.phase = 'applying';
    S.modal.busy = true;
    S.modal.error = null;
    S.modal.errorKind = null;
    S.modal.updateState = { phase: 'applying', message: '正在退出并安装更新，程序完成后会自动重新启动。' };
    if (!refreshUpdateProgress(S.modal)) renderModal();
    try {
      const resp = await api('/api/update/apply', { method: 'POST', body: JSON.stringify({}) });
      if (!S.modal || S.modal.type !== 'update') return;
      if (resp.update) {
        S.modal.updateState = resp.update;
        S.modal.progress = resp.update.progress || S.modal.progress;
        if (!refreshUpdateProgress(S.modal)) renderModal();
      }
    } catch (err) {
      if (!S.modal || S.modal.type !== 'update') return;
      S.modal.phase = 'error';
      S.modal.busy = false;
      S.modal.errorKind = 'apply';
      S.modal.error = {
        message: err.message || '启动安装失败',
        code: err.code || 'apply_failed',
        detail: err.detail || ''
      };
      renderModal();
    }
  }

  // ---------------------------------------------------------------- modals actions
  function openImportModal(prefill, mode) {
    const m = mode === 'screenshot' ? 'screenshot' : 'link';
    S.modal = {
      type: 'import',
      mode: m,
      url: prefill || '',
      loading: false,
      result: null,
      error: null,
      file: null,
      fileName: '',
      screenshot: null,
      review: null,
      manual: {}
    };
    renderModal();
    if (m === 'link') {
      requestAnimationFrame(() => {
        const ta = document.getElementById('import-url');
        if (ta) { ta.focus(); if (ta.value) ta.setSelectionRange(ta.value.length, ta.value.length); }
      });
    }
  }

  function closeModal() {
    if (!S.modal) return;
    if (S.modal.loading || (S.modal.type === 'wipe' && S.modal.busy) || (S.modal.type === 'update' && S.modal.busy)) return;
    stopUpdatePolling();
    const previewUrl = S.modal.previewUrl;
    closePosterLightbox();
    S.modal = null;
    renderModal();
    if (previewUrl) window.setTimeout(() => URL.revokeObjectURL(previewUrl), 1000);
    // 如果启动自动检查发现更新时恰好在看其他弹窗，等弹窗关闭后再提示。
    window.setTimeout(maybeShowAutoUpdatePrompt, 0);
  }

  async function handleImportSubmit(event) {
    event.preventDefault();
    if (!S.modal || S.modal.type !== 'import' || S.modal.loading) return;
    const ta = document.getElementById('import-url');
    const url = String((ta && ta.value) || S.modal.url || '').trim();
    S.modal.url = url;
    if (!url) {
      S.modal.error = { message: '请先粘贴官方抽卡链接或云鸣潮抽卡 JSON。', code: 'empty_url', detail: '' };
      renderModal();
      return;
    }
    S.modal.error = null;
    S.modal.loading = true;
    S.modal.loadingKind = null;
    S.modal.result = null;
    renderModal();
    try {
      const resp = await api('/api/import/link', { method: 'POST', body: JSON.stringify({ url }) });
      S.data = resp.state;
      cancelRecordsWork(true);
      cancelScreenshotsWork(true);
      S.modal = { type: 'import', mode: 'link', url, loading: false, result: resp.result, error: null };
      render();
      renderModal();
      if (S.page === 'records') {
        if (S.recordSource === 'screenshot') loadScreenshots();
        else loadRecords();
      }
    } catch (err) {
      S.modal = {
        type: 'import',
        mode: 'link',
        url,
        loading: false,
        result: null,
        error: { message: err.message || '导入失败', code: err.code || 'import_failed', detail: err.detail || '' }
      };
      renderModal();
    }
  }

  function handleImportMode(mode) {
    if (!S.modal || S.modal.type !== 'import' || S.modal.loading || S.modal.result) return;
    const next = mode === 'screenshot' ? 'screenshot' : 'link';
    if ((S.modal.mode || 'link') === next) return;
    S.modal.mode = next;
    S.modal.error = null;
    S.modal.screenshot = null;
    S.modal.review = null;
    S.modal.manual = {};
    renderModal();
    if (next === 'link') {
      requestAnimationFrame(() => {
        const ta = document.getElementById('import-url');
        if (ta) { ta.focus(); }
      });
    }
  }

  function handleScreenshotFile(file) {
    if (!S.modal || S.modal.type !== 'import' || (S.modal.mode || 'link') !== 'screenshot' || !file) return;
    const name = String(file.name || '截图');
    const okExt = /\.(png|jpe?g|webp)$/i.test(name) || /^image\/(png|jpeg|webp)$/i.test(String(file.type || ''));
    if (!okExt) {
      S.modal.error = { message: '只支持 PNG / JPG / WebP 截图', code: 'invalid_image_type', detail: '请选择鸣潮工坊或 Q 群机器人生成的完整长图文件。' };
      renderModal();
      return;
    }
    if (file.size > 40 * 1024 * 1024) {
      S.modal.error = { message: '截图文件过大', code: 'image_too_large', detail: '请选择 40MB 以内的完整长截图。' };
      renderModal();
      return;
    }
    S.modal.file = file;
    S.modal.fileName = name;
    S.modal.error = null;
    S.modal.screenshot = null;
    S.modal.review = null;
    S.modal.manual = {};
    renderModal();
  }

  function readFileAsDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ''));
      reader.onerror = () => reject(new Error('读取截图文件失败，请检查文件是否被其他程序占用。'));
      reader.readAsDataURL(file);
    });
  }

  function collectReviewInputs() {
    if (!S.modal || !S.modal.review) return;
    const inputs = document.querySelectorAll('.shot-review-input[data-review-key]');
    for (const input of inputs) {
      const key = String(input.dataset.reviewKey || '');
      if (!key) continue;
      S.modal.manual = S.modal.manual || {};
      S.modal.manual[key] = String(input.value || '').trim();
    }
  }

  function reviewValidationError() {
    if (!S.modal || !S.modal.review) return null;
    const unresolved = S.modal.review.unresolved || [];
    for (const item of unresolved) {
      const key = String(item.key || '');
      const kind = item.kind === 'weapon' ? 'weapon' : 'character';
      const kindName = kind === 'weapon' ? '武器' : '角色';
      const name = String((S.modal.manual || {})[key] || '').trim();
      if (!name) {
        return {
          message: '请为第 ' + fmtInt(Number(item.ordinal) || 0) + ' 个' + kindName + '填写正式名称。',
          code: 'manual_name_required',
          detail: item.description || ''
        };
      }
      if (!manualCandidateFor(kind, name)) {
        return {
          message: '手动填写的「' + name + '」不是官方五星' + kindName + '名称。',
          code: 'manual_name_invalid',
          detail: '请在候选列表中选择正式名称。' + (item.description ? ' ' + item.description : '')
        };
      }
    }
    return null;
  }

  async function handleScreenshotSubmit(event) {
    event.preventDefault();
    if (!S.modal || S.modal.type !== 'import' || S.modal.loading) return;
    if ((S.modal.mode || 'link') !== 'screenshot') return;
    const inReview = Boolean(S.modal.review);
    let manualPayload = null;
    if (inReview) {
      collectReviewInputs();
      const validation = reviewValidationError();
      if (validation) {
        S.modal.error = validation;
        renderModal();
        requestAnimationFrame(() => {
          const first = document.querySelector('.shot-review-input');
          if (first) first.focus();
        });
        return;
      }
      manualPayload = { ...(S.modal.manual || {}) };
    }
    const input = document.getElementById('screenshot-file');
    let file = S.modal.file;
    if (!inReview && input && input.files && input.files[0]) file = input.files[0];
    if (!file) {
      S.modal.error = { message: inReview ? '请重新选择完整长截图' : '请先选择完整长截图', code: 'empty_image', detail: '需要包含顶部特征码和五星卡池的完整长图。' };
      renderModal();
      return;
    }
    S.modal.file = file;
    S.modal.fileName = file.name;
    S.modal.error = null;
    S.modal.result = null;
    if (!inReview) {
      S.modal.review = null;
      S.modal.manual = {};
      S.modal.screenshot = null;
    }
    S.modal.loading = true;
    S.modal.loadingKind = inReview ? 'review' : 'recognize';
    renderModal();
    try {
      const dataUrl = await readFileAsDataUrl(file);
      const payload = {
        uid: S.data && S.data.active_uid ? S.data.active_uid : '',
        filename: file.name,
        data: dataUrl
      };
      if (inReview && manualPayload) payload.manual_cards = manualPayload;
      const resp = await api('/api/import/screenshot/preview', {
        method: 'POST',
        body: JSON.stringify(payload)
      });
      if (!S.modal || S.modal.type !== 'import') return;
      S.modal.loading = false;
      S.modal.loadingKind = null;
      if (resp && resp.needs_review) {
        S.modal.review = resp.review || {};
        S.modal.manual = { ...(S.modal.manual || {}), ...(manualPayload || {}) };
        S.modal.screenshot = null;
        S.modal.error = null;
        renderModal();
        requestAnimationFrame(() => {
          const first = document.querySelector('.shot-review-input');
          if (first) first.focus();
        });
        return;
      }
      S.modal.review = null;
      S.modal.manual = {};
      S.modal.screenshot = { previewId: resp.preview_id, preview: resp.preview };
      S.modal.error = null;
      renderModal();
    } catch (err) {
      if (!S.modal || S.modal.type !== 'import') return;
      S.modal.loading = false;
      S.modal.loadingKind = null;
      if (!inReview) S.modal.screenshot = null;
      S.modal.error = { message: err.message || '截图识别失败', code: err.code || 'screenshot_failed', detail: err.detail || '' };
      renderModal();
    }
  }

  async function commitScreenshot() {
    if (!S.modal || S.modal.type !== 'import' || S.modal.loading) return;
    if ((S.modal.mode || 'link') !== 'screenshot' || !S.modal.screenshot) return;
    const shot = S.modal.screenshot;
    S.modal.loading = true;
    S.modal.loadingKind = 'commit';
    S.modal.error = null;
    renderModal();
    try {
      const resp = await api('/api/import/screenshot/commit', {
        method: 'POST',
        body: JSON.stringify({ preview_id: shot.previewId })
      });
      S.data = resp.state;
      cancelRecordsWork(true);
      cancelScreenshotsWork(true);
      S.recordSource = S.data.full_history_available ? 'full' : 'screenshot';
      S.modal = {
        type: 'import',
        mode: 'screenshot',
        loading: false,
        result: resp.result,
        error: null,
        url: '',
        file: null,
        fileName: '',
        screenshot: null
      };
      render();
      renderModal();
      if (S.page === 'records' && S.recordSource === 'screenshot') loadScreenshots();
    } catch (err) {
      if (!S.modal || S.modal.type !== 'import') return;
      S.modal.loading = false;
      S.modal.loadingKind = null;
      S.modal.error = { message: err.message || '写入截图补充失败', code: err.code || 'screenshot_commit_failed', detail: err.detail || '' };
      renderModal();
    }
  }

  function resetScreenshotModal() {
    if (!S.modal || S.modal.type !== 'import') return;
    S.modal = {
      type: 'import',
      mode: 'screenshot',
      url: '',
      loading: false,
      result: null,
      error: null,
      file: null,
      fileName: '',
      screenshot: null,
      review: null,
      manual: {}
    };
    renderModal();
  }

  function finishScreenshotImport() {
    S.modal = null;
    renderModal();
    S.recordSource = S.data.full_history_available ? 'full' : 'screenshot';
    S.screenshots = null;
    goPage('records');
  }

  async function reloadScreenshots() {
    S.screenshotsError = null;
    await loadScreenshots();
  }

  async function pasteFromClipboard() {
    if (!S.modal || S.modal.type !== 'import') return;
    try {
      if (!navigator.clipboard || !navigator.clipboard.readText) throw new Error('unsupported');
      const text = await navigator.clipboard.readText();
      if (!text || !text.trim()) { showToast('剪贴板里没有文本内容', 'info'); return; }
      S.modal.url = text.trim();
      S.modal.error = null;
      renderModal();
      requestAnimationFrame(() => {
        const ta = document.getElementById('import-url');
        if (ta) { ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); }
      });
      showToast('已粘贴剪贴板内容', 'success');
    } catch (err) {
      showToast('无法直接读取剪贴板，请点击输入框后按 Ctrl+V 粘贴', 'info');
      const ta = document.getElementById('import-url');
      if (ta) ta.focus();
    }
  }

  const LOG_URL_RE = /https:\/\/aki-gm-resources(?:[.-]oversea)?\.aki-game\.(?:com|net)\/aki\/gacha\/index\.html#\/record\?[^\s"'<>]+/g;

  function findLogUrl(text) {
    LOG_URL_RE.lastIndex = 0;
    const matches = String(text || '').match(LOG_URL_RE);
    return matches && matches.length ? matches[matches.length - 1] : null;
  }

  function extractGachaUrlFromLog(buffer) {
    const bytes = new Uint8Array(buffer);
    const dec = new TextDecoder('utf-8', { fatal: false });
    let found = findLogUrl(dec.decode(bytes));
    if (found) return found;
    // 3.4+ 客户端日志：按字节奇偶进行 XOR 混淆（社区公开的还原方式）
    for (const mode of ['schemeA', 'xor55']) {
      const copy = new Uint8Array(bytes);
      if (mode === 'schemeA') {
        for (let i = 0; i < copy.length; i++) copy[i] ^= (copy[i] & 1) ? 0xA5 : 0xEF;
      } else {
        for (let i = 0; i < copy.length; i++) copy[i] ^= 0x55;
      }
      found = findLogUrl(dec.decode(copy));
      if (found) return found;
    }
    return null;
  }

  function pickClientLog() {
    if (!S.modal || S.modal.type !== 'import') return;
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.log,.txt,text/plain';
    input.style.display = 'none';
    input.addEventListener('change', async () => {
      const file = input.files && input.files[0];
      input.remove();
      if (!file) return;
      try {
        const maxTail = 8 * 1024 * 1024;
        const blob = file.size > maxTail ? file.slice(file.size - maxTail) : file;
        const buffer = await blob.arrayBuffer();
        const url = extractGachaUrlFromLog(buffer);
        if (!S.modal || S.modal.type !== 'import') return;
        if (!url) {
          S.modal.error = { message: '没有在文件中找到官方抽卡链接', code: 'log_not_found', detail: '请确认选择的是最新的 Client.log，并且已经在游戏内打开过「唤取记录」让记录加载完成；也可以直接粘贴抽卡链接或云鸣潮 JSON。' };
          renderModal();
          return;
        }
        S.modal.url = url;
        S.modal.error = null;
        renderModal();
        requestAnimationFrame(() => {
          const ta = document.getElementById('import-url');
          if (ta) { ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); }
        });
        showToast('已从日志中提取到最新抽卡链接', 'success');
      } catch (err) {
        if (!S.modal || S.modal.type !== 'import') return;
        S.modal.error = { message: '读取日志文件失败', code: 'log_read_failed', detail: String(err && err.message ? err.message : err) };
        renderModal();
      }
    });
    document.body.appendChild(input);
    input.click();
  }

  function importAgain() {
    S.modal = { type: 'import', mode: 'link', url: '', loading: false, result: null, error: null };
    renderModal();
    requestAnimationFrame(() => { const ta = document.getElementById('import-url'); if (ta) ta.focus(); });
  }

  function finishImportOverview() {
    S.modal = null;
    renderModal();
    goPage('overview');
  }

  // ---------------------------------------------------------------- data actions
  function triggerDownload(url) {
    const a = document.createElement('a');
    a.href = url;
    a.download = '';
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  async function openDataDir() {
    try {
      await api('/api/open-data-dir', { method: 'POST', body: JSON.stringify({}) });
      showToast('已打开数据目录', 'success');
    } catch (err) {
      showToast(err.message || '无法打开数据目录', 'error');
    }
  }

  function importBackupFile() {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.json,application/json';
    input.style.display = 'none';
    input.addEventListener('change', async () => {
      const file = input.files && input.files[0];
      input.remove();
      if (!file) return;
      try {
        const text = await file.text();
        let payload;
        try { payload = JSON.parse(text); } catch (err) { throw new ApiRequestError('选择的文件不是有效的 JSON 存档。', 'invalid_backup'); }
        showToast('正在合并本地存档…', 'info');
        const resp = await api('/api/import/backup', { method: 'POST', body: JSON.stringify({ payload }) });
        S.data = resp.state;
        cancelRecordsWork(true);
        cancelScreenshotsWork(true);
        S.recordFilters = { pool: '', rarity: '', q: '', page: 1 };
        S.summaryAll = false;
        S.modal = { type: 'result', source: 'backup', title: '本地存档导入完成', result: resp.result, warnings: [] };
        if (S.page === 'records') {
          if (S.recordSource === 'screenshot') loadScreenshots();
          else loadRecords();
        }
        render();
        renderModal();
      } catch (err) {
        showToast('导入本地存档失败：' + (err.message || err), 'error');
      }
    });
    document.body.appendChild(input);
    input.click();
  }

  function openWipeModal(uid) {
    S.modal = { type: 'wipe', uid, input: '', busy: false, error: null };
    renderModal();
    requestAnimationFrame(() => { const el = document.getElementById('wipe-confirm-input'); if (el) el.focus(); });
  }

  async function confirmWipe() {
    if (!S.modal || S.modal.type !== 'wipe' || S.modal.busy) return;
    const inputEl = document.getElementById('wipe-confirm-input');
    const confirmation = String((inputEl && inputEl.value) || S.modal.input || '').trim();
    S.modal.input = confirmation;
    if (confirmation !== S.modal.uid) {
      S.modal.error = '输入的 UID 不匹配，未清空任何数据。';
      renderModal();
      return;
    }
    const uid = S.modal.uid;
    S.modal.busy = true;
    S.modal.error = null;
    renderModal();
    requestAnimationFrame(() => {
      const btn = document.getElementById('wipe-confirm-btn');
      if (btn) btn.disabled = true;
    });
    try {
      const resp = await api('/api/wipe', { method: 'POST', body: JSON.stringify({ uid, confirmation }) });
      S.data = resp.state;
      cancelRecordsWork(true);
      cancelScreenshotsWork(true);
      S.recordFilters = { pool: '', rarity: '', q: '', page: 1 };
      S.modal = null;
      renderModal();
      render();
      if (S.page === 'records') {
        if (S.recordSource === 'screenshot') loadScreenshots();
        else loadRecords();
      }
      showToast('已清空 UID ' + uid + ' 的本地记录（清空前备份已保存）', 'success');
    } catch (err) {
      S.modal = { type: 'wipe', uid, input: confirmation, busy: false, error: err.message || '清空失败' };
      renderModal();
    }
  }

  async function shutdownApp() {
    if (S.data.can_shutdown && !window.confirm('确定要退出鸣潮抽卡记录器吗？退出后本地服务会停止，需要重新启动程序才能再次打开。')) return;
    try {
      await api('/api/shutdown', { method: 'POST', body: JSON.stringify({}) });
    } catch (err) { /* 服务可能已停止 */ }
    S.modal = null;
    renderModal();
    document.getElementById('app').innerHTML = '<div class="splash"><div class="splash-logo"><img src="/assets/logo_256.png" alt="秧秧"></div><div class="splash-title">鸣潮抽卡记录器已退出</div><div class="splash-sub">本地服务已停止，现在可以关闭这个页面。</div></div>';
  }

  // ================================================================ events
  function handleNav(page) {
    if (S.page === 'records' && page !== 'records') {
      cancelRecordsWork(true);
      cancelScreenshotsWork(true);
    }
    goPage(page);
  }

  async function handleAction(action, el) {
    switch (action) {
      case 'nav': handleNav(el.dataset.page); break;
      case 'open-import': openImportModal(''); break;
      case 'refresh-banners': await loadBanners(true); break;
      case 'check-update': openUpdateModal(); break;
      case 'update-retry-check':
        if (S.modal && S.modal.type === 'update') S.modal.checkRetryCount = 0;
        await runUpdateCheck();
        break;
      case 'update-source': switchUpdateSource(el.dataset.source); break;
      case 'update-download': await startUpdateDownload(); break;
      case 'update-apply': await applyUpdate(); break;
      case 'open-import-screenshot': openImportModal('', 'screenshot'); break;
      case 'import-mode': handleImportMode(el.dataset.mode); break;
      case 'screenshot-reset': resetScreenshotModal(); break;
      case 'screenshot-commit': await commitScreenshot(); break;
      case 'import-screenshot-again': resetScreenshotModal(); break;
      case 'finish-screenshot-import': finishScreenshotImport(); break;
      case 'record-source': switchRecordSource(el.dataset.source); break;
      case 'reload-screenshots': await reloadScreenshots(); break;
      case 'export-poster': await exportPoster(); break;
      case 'open-poster-preview': openPosterLightbox(S.modal && S.modal.previewUrl); break;
      case 'close-lightbox': closePosterLightbox(); break;
      case 'reveal-poster': await revealSavedPoster(el.dataset.path); break;
      case 'open-pool': openPoolDetail(el.dataset.pool); break;
      case 'select-pool': selectPool(el.dataset.pool); break;
      case 'toggle-summary': S.summaryAll = !S.summaryAll; render(); break;
      case 'close-modal': closeModal(); break;
      case 'import-again': importAgain(); break;
      case 'finish-import-overview': finishImportOverview(); break;
      case 'paste-clipboard': await pasteFromClipboard(); break;
      case 'extract-log': pickClientLog(); break;
      case 'record-rarity': {
        const r = el.dataset.rarity || '';
        if (String(S.recordFilters.rarity) === r) break;
        S.recordFilters.rarity = r;
        S.recordFilters.page = 1;
        loadRecords({ preserveFocus: true });
        break;
      }
      case 'records-page': {
        const p = Number(el.dataset.page); if (!p) break;
        S.recordFilters.page = p;
        loadRecords({ preserveFocus: false });
        break;
      }
      case 'clear-record-filters': clearRecordFilters(); break;
      case 'retry-records': retryRecords(); break;
      case 'clear-filters': clearRecordFilters(); break;
      case 'switch-account': await switchAccount(el.dataset.uid); break;
      case 'export-account': triggerDownload('/api/export?uid=' + encodeURIComponent(el.dataset.uid || S.data.active_uid || '')); break;
      case 'export-all': triggerDownload('/api/export?uid=all'); break;
      case 'import-backup': importBackupFile(); break;
      case 'open-data-dir': await openDataDir(); break;
      case 'wipe-account': openWipeModal(el.dataset.uid); break;
      case 'confirm-wipe': await confirmWipe(); break;
      case 'shutdown-app': await shutdownApp(); break;
      case 'reload-app': location.reload(); break;
      default: break;
    }
  }

  function bindEvents() {
    document.addEventListener('click', async (event) => {
      const el = event.target.closest('[data-action]');
      if (!el) return;
      if (el.classList.contains('modal-backdrop')) {
        if (event.target === el) closeModal();
        return;
      }
      if (el.classList.contains('lightbox')) {
        if (event.target === el) closePosterLightbox();
        return;
      }
      // 不在弹窗内部穿透到背景动作
      if (el.closest('.modal') && !el.closest('.modal').contains(el)) return;
      event.preventDefault();
      try {
        await handleAction(el.dataset.action, el);
      } catch (err) {
        console.error(err);
        showToast(err && err.message ? err.message : '操作失败', 'error');
      }
    });

    document.addEventListener('change', async (event) => {
      const el = event.target;
      if (el.id === 'account-select') {
        await switchAccount(el.value);
      } else if (el.id === 'screenshot-file') {
        handleScreenshotFile(el.files && el.files[0]);
      } else if (el.id === 'record-pool') {
        S.recordFilters.pool = el.value || '';
        S.recordFilters.page = 1;
        loadRecords({ preserveFocus: true });
      }
    });

    document.addEventListener('input', (event) => {
      const el = event.target;
      if (el.id === 'record-search') {
        onRecordSearchInput(el.value);
      } else if (el.id === 'import-url') {
        if (S.modal && S.modal.type === 'import') S.modal.url = el.value;
      } else if (el.id === 'wipe-confirm-input') {
        if (S.modal && S.modal.type === 'wipe') {
          S.modal.input = el.value;
          const btn = document.getElementById('wipe-confirm-btn');
          if (btn) btn.disabled = el.value.trim() !== S.modal.uid;
        }
      } else if (el.classList && el.classList.contains('shot-review-input')) {
        if (S.modal && S.modal.type === 'import' && S.modal.review) {
          const key = String(el.dataset.reviewKey || '');
          if (key) {
            S.modal.manual = S.modal.manual || {};
            S.modal.manual[key] = String(el.value || '');
            const kind = el.dataset.reviewKind === 'character' ? 'character' : 'weapon';
            const holder = Array.from(document.querySelectorAll('[data-review-match]'))
              .find(node => node.dataset.reviewMatch === key);
            if (holder) holder.innerHTML = manualMatchMarkup(kind, el.value);
          }
        }
      }
    });

    document.addEventListener('submit', async (event) => {
      if (event.target && event.target.id === 'import-form') {
        await handleImportSubmit(event);
      } else if (event.target && event.target.id === 'screenshot-form') {
        await handleScreenshotSubmit(event);
      } else if (event.target && event.target.id === 'screenshot-review-form') {
        await handleScreenshotSubmit(event);
      }
    });

    document.addEventListener('keydown', (event) => {
      if (event.key !== 'Escape') return;
      const lightboxRoot = document.getElementById('lightbox-root');
      if (lightboxRoot && lightboxRoot.childElementCount > 0) {
        closePosterLightbox();
        return;
      }
      if (S.modal) {
        const busy = S.modal.loading || (S.modal.type === 'wipe' && S.modal.busy) || (S.modal.type === 'update' && S.modal.busy);
        if (!busy) closeModal();
      }
    });

    // 图片加载失败时显示文字头像占位（不影响布局）
    document.addEventListener('error', (event) => {
      const t = event.target;
      if (t && t.tagName === 'IMG') {
        const wrap = t.closest('.avatar');
        if (wrap) wrap.classList.add('is-broken');
      }
    }, true);
  }

  // ================================================================ page lifecycle
  const CLIENT_TOKEN = (() => {
    try {
      if (window.crypto && typeof window.crypto.randomUUID === 'function') return window.crypto.randomUUID();
    } catch (err) { /* fall through to a simple token */ }
    return 'client-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2);
  })();

  function registerClientSession() {
    try {
      fetch('/api/client/active', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: CLIENT_TOKEN }),
        cache: 'no-store'
      }).then((response) => response.text()).catch(() => {});
    } catch (err) { /* page is closing */ }
  }

  function closeClientSession() {
    // 页面关闭/刷新/跳转时用 sendBeacon：即使页面进程正在结束，本地服务也能收到关闭信号。
    const endpoint = '/api/client/closed?token=' + encodeURIComponent(CLIENT_TOKEN);
    try {
      if (navigator.sendBeacon && navigator.sendBeacon(endpoint)) return;
    } catch (err) { /* fall through to fetch */ }
    try {
      fetch(endpoint, { method: 'POST', keepalive: true, cache: 'no-store' }).catch(() => {});
    } catch (err) { /* page is closing */ }
  }

  window.addEventListener('pagehide', closeClientSession);
  window.addEventListener('pageshow', (event) => {
    if (event.persisted) registerClientSession();
  });
  registerClientSession();

  // ================================================================ boot
  async function boot() {
    bindEvents();
    try {
      const [catalogRes, stateResp] = await Promise.all([
        fetch('/assets/data/catalog.json', { cache: 'no-cache' }),
        api('/api/state')
      ]);
      if (!catalogRes.ok) throw new Error('角色与武器资料加载失败（HTTP ' + catalogRes.status + '）');
      const catalog = await catalogRes.json();
      S.catalog = catalog;
      indexCatalog();
      S.data = stateResp.state;
      // 有截图补全的完整历史时，默认先展示完整五星历史，避免只看到最近半年的官方记录。
      if (S.data.full_history_available) S.recordSource = 'full';
      // 如果上次选择的卡池不存在，回退到限定角色池
      if (!poolOf(S.selectedPool)) S.selectedPool = 1;
      render();
      // 首页渲染完成后再请求卡池与启动自动更新检查，不阻塞首屏。
      loadBanners();
      startAutoUpdateCheck();
    } catch (err) {
      S.bootError = err;
      render();
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
