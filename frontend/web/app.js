'use strict';

const appEl = document.getElementById('app');
const modalRoot = document.getElementById('modal-root');
const toastRoot = document.getElementById('toast-root');

const SESSION_KEY = 'waimai_web_session';
const DISH_NAME_MAX = 30;
const DISH_NAME_MAX_TEXT = '三十';
const USER = { __user__: true };
const DEMO_PASSWORD = '123456';
const DEMO_ACCOUNTS = {
  '顾客': ['customer1', 'customer2'],
  '商家': ['merchant1', 'merchant2', 'merchant3', 'merchant4'],
  '配送人员': ['courier1', 'courier2'],
  '平台管理员': ['admin', 'admin2'],
};

const NAV = {
  '顾客': [
    { id: 'menu', label: '点餐' },
    { id: 'cart', label: '购物车与下单' },
    { id: 'orders', label: '我的订单' },
  ],
  '商家': [
    { id: 'store', label: '店铺信息' },
    { id: 'dishes', label: '菜品管理' },
    { id: 'orders', label: '订单处理' },
  ],
  '配送人员': [
    { id: 'hall', label: '抢单大厅' },
    { id: 'tasks', label: '我的配送任务' },
    { id: 'profile', label: '个人资料' },
  ],
  '平台管理员': [
    { id: 'accounts', label: '账号管理' },
    { id: 'approvals', label: '资料审核' },
    { id: 'supervision', label: '店铺与菜品监管' },
    { id: 'audit', label: '订单与日志' },
    { id: 'stats', label: '统计汇总' },
  ],
};

const ROLE_TITLE = {
  '顾客': '顾客端 · 点餐',
  '商家': '商家端 · 经营',
  '配送人员': '配送端 · 履约',
  '平台管理员': '平台管理后台',
};

const state = {
  token: null,
  user: null,
  authView: 'login',
  nav: [],
  current: '',
  viewToken: 0,
  routeParam: null,
  loginRole: '顾客',
  stores: [],
  storeMap: {},
  categories: [],
  menu: { storeKeyword: '', keyword: '', categoryId: '', sort: 'default' },
  menuDishes: [],
  carts: [],
  addresses: [],
  selectedCartId: null,
  selectedAddressId: null,
  customerOrders: { keyword: '', status: '', from: '', to: '' },
  merchantOrders: { keyword: '', status: '' },
  merchantStores: [],
  merchantStore: null,
  merchantDishes: [],
  merchantCategories: [],
  merchantCouriers: [],
  hall: { area: '', sort: 'distance' },
  taskFilter: '',
  admin: { storeKeyword: '', dishKeyword: '', shelf: '', userKeyword: '', userRole: '' },
  adminStores: [],  adminDishes: [],
  adminAccountRequests: [],
  adminApprovals: [],
  adminUsers: [],
  audit: { keyword: '', status: '', from: '', to: '' },
  stats: { from: '', to: '' },
};

/* ------------------------------------------------------------------ */
/* 基础工具                                                            */
/* ------------------------------------------------------------------ */

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[char]));
}

function decode(value) {
  if (Array.isArray(value)) return value.map(decode);
  if (value && typeof value === 'object') {
    if ('__enum__' in value) return value.value;
    if ('__datetime__' in value) return value.__datetime__;
    if ('__map__' in value) {
      const result = {};
      for (const [key, item] of value.__map__) result[decode(key)] = decode(item);
      return result;
    }
    const result = {};
    for (const [key, item] of Object.entries(value)) {
      if (key === '__type__') continue;
      result[key] = decode(item);
    }
    return result;
  }
  return value;
}

function encodeArg(value) {
  if (value === null || value === undefined) return null;
  if (Array.isArray(value)) return value.map(encodeArg);
  if (typeof value === 'object') {
    if (value.__user__ || value.__enum__ || value.__type__ === 'Money') return value;
    const result = {};
    for (const [key, item] of Object.entries(value)) result[key] = encodeArg(item);
    return result;
  }
  return value;
}

function enumArg(name, value) {
  return { __enum__: name, value };
}

function moneyArg(cents) {
  return { __type__: 'Money', cents: Math.max(0, Math.round(cents)) };
}

function money(value) {
  if (value === null || value === undefined) return '-';
  if (typeof value === 'object' && value.cents !== undefined) {
    return `¥${(Number(value.cents) / 100).toFixed(2)}`;
  }
  if (typeof value === 'number') return `¥${(value / 100).toFixed(2)}`;
  return String(value);
}

function moneyYuan(value) {
  if (value && typeof value === 'object' && value.cents !== undefined) {
    return (Number(value.cents) / 100).toFixed(2);
  }
  return '';
}

function dishThumb(dish) {
  if (!dish.image_url) return '';
  return `<span class="dish-thumb"><img src="${escapeHtml(dish.image_url)}" alt="" loading="lazy" onerror="this.parentElement.remove()"></span>`;
}

function dishCover(dish) {
  if (!dish.image_url) return '';
  const img = `<img src="${escapeHtml(dish.image_url)}" alt="${escapeHtml(dish.name)}" loading="lazy" onerror="this.parentElement.remove()">`;
  return `<div class="dish-cover">${img}</div>`;
}

function formatTime(value, seconds = false) {
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  const pad = (num) => String(num).padStart(2, '0');
  const base = `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
  return seconds ? `${base}:${pad(date.getSeconds())}` : base;
}

function isoDate(date) {
  const pad = (num) => String(num).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function defaultRange(days = 30) {
  const end = new Date();
  const start = new Date();
  start.setDate(end.getDate() - days + 1);
  return [isoDate(start), isoDate(end)];
}

function badge(value) {
  const text = String(value ?? '');
  let cls = 'badge-gray';
  if (['已完成', '已支付', '营业中', '已上架', '可售', '已退款', '已送达', '成功', '正常'].includes(text)) cls = 'badge-green';
  else if (['已取消', '支付失败', '已关店', '售罄', '配送失败', '退款失败', '失败', '已下架', '已注销'].includes(text)) cls = 'badge-red';
  else if (['暂停营业', '待接单', '待支付', '待退款', '退款中', '待配送', '待分配', '配送异常', '待取餐', '制作中', '待确认'].includes(text)) cls = 'badge-amber';
  else if (['配送中', '营业中'].includes(text)) cls = 'badge-coral';
  return `<span class="badge ${cls}">${escapeHtml(text || '-')}</span>`;
}

function displayName(name) {
  if (!name) return '';
  return name.length > 1 ? `${name[0]}${'*'.repeat(name.length - 1)}` : name;
}

function addressText(address) {
  if (!address) return '';
  const detail = String(address.detail || '');
  const region = String(address.region_code || '');
  return detail.startsWith(region) ? detail : `${region}${detail}`;
}

function selected(current, value) {
  return String(current) === String(value) ? 'selected' : '';
}

function checked(value) {
  return value ? 'checked' : '';
}

function loadingHtml(label = '加载中…') {
  return `<div class="loading"><span class="spinner"></span>${escapeHtml(label)}</div>`;
}

function emptyHtml(title, subtitle = '') {
  return `<div class="empty"><strong>${escapeHtml(title)}</strong>${escapeHtml(subtitle)}</div>`;
}

function toast(message, type = 'info') {
  const node = document.createElement('div');
  node.className = `toast toast-${type}`;
  node.textContent = message;
  toastRoot.appendChild(node);
  window.setTimeout(() => node.remove(), 3200);
}

function handleError(error) {
  console.error(error);
  if (error && error.type === 'AuthenticationError') {
    if (state.token) {
      clearSession();
      renderLogin();
    }
    toast(error.message || '登录状态已失效，请重新登录', 'error');
    return;
  }
  toast(error && error.message ? error.message : '操作失败', 'error');
}

function isDishAvailable(dish) {
  return dish.shelf_status === '已上架'
    && !dish.sold_out
    && dish.store_status === '营业中';
}

function availabilityText(dish) {
  if (dish.shelf_status === '已下架') return '已下架';
  if (dish.sold_out) return '售罄';
  if (dish.store_status !== '营业中') return dish.store_status || '不可售';
  return '可售';
}

/* ------------------------------------------------------------------ */
/* HTTP / 会话                                                         */
/* ------------------------------------------------------------------ */

async function request(path, options = {}) {
  const headers = { Accept: 'application/json' };
  const opts = { ...options, headers };
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json; charset=utf-8';
    opts.body = JSON.stringify(options.body);
  }
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  let response;
  try {
    response = await fetch(path, opts);
  } catch (error) {
    const failure = new Error('无法连接后端服务，请确认 python -m backend 已启动。');
    failure.type = 'BackendUnavailableError';
    throw failure;
  }
  let data = null;
  try {
    data = await response.json();
  } catch (error) {
    throw new Error('后端返回了无法解析的数据');
  }
  if (!response.ok) {
    const error = new Error(data && data.error ? data.error : `请求失败（HTTP ${response.status}）`);
    error.type = data && data.type ? data.type : 'Error';
    if (response.status === 401) clearSession();
    throw error;
  }
  return data;
}

async function rpc(service, method, args = [], kwargs = {}) {
  const payload = {
    service,
    method,
    args: args.map(encodeArg),
    kwargs: Object.fromEntries(Object.entries(kwargs).map(([key, value]) => [key, encodeArg(value)])),
  };
  const response = await request('/api/rpc', { method: 'POST', body: payload });
  return decode(response.result);
}

async function loginRequest(account, password, role) {
  const response = await request('/api/login', {
    method: 'POST',
    body: { account, password, role },
  });
  state.token = response.token;
  state.user = decode(response.user);
  persistSession();
}

function persistSession() {
  if (state.token && state.user) {
    sessionStorage.setItem(SESSION_KEY, JSON.stringify({ token: state.token, user: state.user }));
  }
}

function restoreSession() {
  try {
    const saved = sessionStorage.getItem(SESSION_KEY);
    if (!saved) return false;
    const payload = JSON.parse(saved);
    if (!payload.token || !payload.user) return false;
    state.token = payload.token;
    state.user = payload.user;
    return true;
  } catch (error) {
    return false;
  }
}

function clearSession() {
  state.token = null;
  state.user = null;
  state.merchantStores = [];
  state.merchantStore = null;
  sessionStorage.removeItem(SESSION_KEY);
}

async function logout() {
  try {
    if (state.token) await request('/api/logout', { method: 'POST', body: {} });
  } catch (error) {
    // 退出时忽略网络错误
  } finally {
    clearSession();
    renderLogin();
  }
}

/* ------------------------------------------------------------------ */
/* 弹窗与提示                                                          */
/* ------------------------------------------------------------------ */

let modalOnClose = null;

function openModal(title, body, options = {}) {
  const hasSubmit = typeof options.onSubmit === 'function';
  const wide = options.wide ? ' modal-wide' : '';
  const formOpen = hasSubmit ? '<form id="modal-form">' : '';
  const formClose = hasSubmit ? '</form>' : '';
  const footer = hasSubmit
    ? `<div class="modal-actions"><button type="button" class="btn" data-close>取消</button><button type="submit" class="btn btn-primary">${escapeHtml(options.submitText || '保存')}</button></div>`
    : `<div class="modal-actions"><button type="button" class="btn" data-close>关闭</button></div>`;
  modalRoot.innerHTML = `
    <div class="modal-backdrop">
      <div class="modal${wide}" role="dialog" aria-modal="true">
        <div class="modal-head">
          <div class="modal-title">${escapeHtml(title)}</div>
          <button type="button" class="modal-close" data-close aria-label="关闭">×</button>
        </div>
        ${formOpen}
        <div class="modal-body">${body}</div>
        ${footer}
        ${formClose}
      </div>
    </div>`;
  modalOnClose = options.onClose || null;
  const backdrop = modalRoot.querySelector('.modal-backdrop');
  backdrop.addEventListener('click', (event) => {
    if (event.target === backdrop) closeModal();
  });
  modalRoot.querySelectorAll('[data-close]').forEach((button) => {
    button.addEventListener('click', () => closeModal());
  });
  if (hasSubmit) {
    const form = document.getElementById('modal-form');
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const submit = form.querySelector('button[type="submit"]');
      if (submit) submit.disabled = true;
      try {
        await options.onSubmit(new FormData(form));
      } catch (error) {
        handleError(error);
      } finally {
        if (submit) submit.disabled = false;
      }
    });
  }
}

function closeModal() {
  const callback = modalOnClose;
  modalOnClose = null;
  modalRoot.innerHTML = '';
  if (callback) callback();
}

function promptText(title, label, value = '') {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (result) => {
      if (settled) return;
      settled = true;
      closeModal();
      resolve(result);
    };
    openModal(
      title,
      `<div class="form-field"><label>${escapeHtml(label)}</label><textarea class="textarea" name="value" required>${escapeHtml(value)}</textarea></div>`,
      {
        submitText: '确定',
        onSubmit: (form) => {
          const text = String(form.get('value') || '').trim();
          if (!text) {
            toast('请填写内容', 'error');
            return;
          }
          finish(text);
        },
        onClose: () => finish(null),
      },
    );
  });
}

/* ------------------------------------------------------------------ */
/* 登录与外壳                                                          */
/* ------------------------------------------------------------------ */

function renderLogin() {
  state.user = null;
  state.token = null;
  state.nav = [];
  const view = state.authView || 'login';
  const panel = view === 'register'
    ? renderRegisterPanel()
    : view === 'apply'
      ? renderApplyPanel()
      : renderLoginPanel();
  appEl.innerHTML = `
    <div class="login-page">
      <section class="brand-panel">
        <div class="brand-inner">
          <div class="logo-mark">食</div>
          <div class="eyebrow">外卖 · 一站式履约</div>
          <h1 class="brand-title">外卖点餐<br>与配送系统</h1>
        </div>
      </section>
      <section class="login-side">
        <div class="login-card">
          <div class="accent-line"></div>
          <div class="login-card-inner">${panel}</div>
        </div>
      </section>
    </div>`;
  if (view === 'register') {
    document.getElementById('register-form').addEventListener('submit', submitRegister);
  } else if (view === 'apply') {
    document.getElementById('apply-form').addEventListener('submit', submitApply);
  } else {
    document.getElementById('login-form').addEventListener('submit', submitLogin);
  }
}

function renderLoginPanel() {
  return `
    <h1>欢迎回来</h1>
    <form id="login-form">
      <div class="form-field">
        <label for="login-account">账号</label>
        <input class="input" id="login-account" name="account" autocomplete="username" value="${escapeHtml(DEMO_ACCOUNTS[state.loginRole][0] || '')}">
      </div>
      <div class="form-field">
        <label for="login-password">密码</label>
        <input class="input" id="login-password" name="password" type="password" autocomplete="current-password" value="${DEMO_PASSWORD}">
      </div>
      <div class="form-field">
        <label>登录角色</label>
        <div class="role-grid" id="role-grid">
          ${Object.keys(NAV).map((role) => `
            <button type="button" class="role-option ${role === state.loginRole ? 'active' : ''}" data-action="select-role" data-role="${escapeHtml(role)}">${escapeHtml(role)}</button>
          `).join('')}
        </div>
      </div>
      <button type="submit" class="btn btn-primary btn-wide">登 录</button>
    </form>
    <p class="auth-switch">还没有顾客账号？<button type="button" class="link-btn" data-action="auth-register">立即注册</button></p>
    <p class="auth-switch">商家 / 骑手？<button type="button" class="link-btn" data-action="auth-apply">提交入驻申请</button></p>
    <div class="demo-box">
      <strong>演示账号</strong>
      <p class="demo-tip">点击账号自动填入 · 统一密码 ${DEMO_PASSWORD}</p>
      ${Object.entries(DEMO_ACCOUNTS).map(([role, accounts]) => `
        <div class="demo-row">
          <span class="demo-role">${escapeHtml(role)}</span>
          <div class="demo-accounts">
            ${accounts.map((account) => `<button type="button" class="demo-account" data-action="demo-account" data-role="${escapeHtml(role)}" data-account="${escapeHtml(account)}">${escapeHtml(account)}</button>`).join('')}
          </div>
        </div>`).join('')}
    </div>`;
}

function renderRegisterPanel() {
  return `
    <h1>注册顾客账号</h1>
    <form id="register-form">
      <div class="form-field">
        <label for="reg-account">账号</label>
        <input class="input" id="reg-account" name="account" maxlength="20" pattern="[a-z0-9_]{4,20}" title="4-20 位小写字母、数字或下划线" placeholder="4-20 位小写字母、数字或下划线" autocomplete="username" required>
      </div>
      <div class="form-field">
        <label for="reg-name">姓名</label>
        <input class="input" id="reg-name" name="name" maxlength="20" required>
      </div>
      <div class="form-field">
        <label for="reg-phone">手机号</label>
        <input class="input" id="reg-phone" name="phone" maxlength="11" pattern="1[0-9]{10}" title="请输入 11 位手机号" required>
      </div>
      <div class="form-field">
        <label for="reg-password">密码</label>
        <input class="input" id="reg-password" name="password" type="password" minlength="6" maxlength="32" required>
      </div>
      <div class="form-field">
        <label for="reg-confirm">确认密码</label>
        <input class="input" id="reg-confirm" name="confirm" type="password" minlength="6" maxlength="32" required>
      </div>
      <button type="submit" class="btn btn-primary btn-wide">注册并登录</button>
    </form>
    <p class="auth-switch">已有账号？<button type="button" class="link-btn" data-action="auth-login">返回登录</button></p>`;
}

function renderApplyPanel() {
  return `
    <h1>商家 / 骑手入驻申请</h1>
    <form id="apply-form">
      <div class="form-field">
        <label for="apply-role">申请角色</label>
        <select class="select" id="apply-role" name="role">
          <option value="商家">商家</option>
          <option value="配送人员">配送人员</option>
        </select>
      </div>
      <div class="form-field">
        <label for="apply-account">账号</label>
        <input class="input" id="apply-account" name="account" maxlength="20" pattern="[a-z0-9_]{4,20}" title="4-20 位小写字母、数字或下划线" placeholder="4-20 位小写字母、数字或下划线" required>
      </div>
      <div class="form-field">
        <label for="apply-name">姓名 / 店铺联系人</label>
        <input class="input" id="apply-name" name="name" maxlength="20" required>
      </div>
      <div class="form-field">
        <label for="apply-phone">手机号</label>
        <input class="input" id="apply-phone" name="phone" maxlength="11" pattern="1[0-9]{10}" title="请输入 11 位手机号" required>
      </div>
      <div class="form-field">
        <label for="apply-password">初始密码</label>
        <input class="input" id="apply-password" name="password" type="password" minlength="6" maxlength="32" required>
      </div>
      <div class="form-field">
        <label for="apply-confirm">确认密码</label>
        <input class="input" id="apply-confirm" name="confirm" type="password" minlength="6" maxlength="32" required>
      </div>
      <button type="submit" class="btn btn-primary btn-wide">提交申请</button>
    </form>
    <p class="auth-switch">已有账号？<button type="button" class="link-btn" data-action="auth-login">返回登录</button></p>`;
}

async function submitLogin(event) {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const submit = event.currentTarget.querySelector('button[type="submit"]');
  submit.disabled = true;
  try {
    await loginRequest(String(form.get('account') || ''), String(form.get('password') || ''), state.loginRole);
    state.nav = NAV[state.user.role] || [];
    state.current = state.nav[0] ? state.nav[0].id : '';
    location.hash = state.current;
    renderShell();
  } catch (error) {
    handleError(error);
  } finally {
    submit.disabled = false;
  }
}

async function submitRegister(event) {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const password = String(form.get('password') || '');
  if (password !== String(form.get('confirm') || '')) {
    toast('两次输入的密码不一致', 'error');
    return;
  }
  const submit = event.currentTarget.querySelector('button[type="submit"]');
  submit.disabled = true;
  try {
    const payload = await request('/api/register', {
      method: 'POST',
      body: {
        account: String(form.get('account') || '').trim(),
        password,
        name: String(form.get('name') || '').trim(),
        phone: String(form.get('phone') || '').trim(),
      },
    });
    state.token = payload.token;
    state.user = decode(payload.user);
    persistSession();
    state.authView = 'login';
    state.nav = NAV[state.user.role] || [];
    state.current = state.nav[0] ? state.nav[0].id : '';
    location.hash = state.current;
    renderShell();
    toast('注册成功，已自动登录', 'success');
  } catch (error) {
    handleError(error);
  } finally {
    submit.disabled = false;
  }
}

async function submitApply(event) {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const password = String(form.get('password') || '');
  if (password !== String(form.get('confirm') || '')) {
    toast('两次输入的密码不一致', 'error');
    return;
  }
  const role = String(form.get('role') || '商家');
  const account = String(form.get('account') || '').trim();
  const submit = event.currentTarget.querySelector('button[type="submit"]');
  submit.disabled = true;
  try {
    await request('/api/apply', {
      method: 'POST',
      body: {
        account,
        password,
        name: String(form.get('name') || '').trim(),
        phone: String(form.get('phone') || '').trim(),
        role,
      },
    });
    state.loginRole = role;
    state.authView = 'login';
    renderLogin();
    const accountInput = document.getElementById('login-account');
    const passwordInput = document.getElementById('login-password');
    if (accountInput) accountInput.value = account;
    if (passwordInput) passwordInput.value = password;
    toast('申请已提交，审批通过后即可登录', 'success');
  } catch (error) {
    handleError(error);
  } finally {
    submit.disabled = false;
  }
}

function renderShell() {
  if (!state.user) {
    renderLogin();
    return;
  }
  state.nav = NAV[state.user.role] || [];
  const view = getCurrentView();
  state.current = view;
  const navHtml = state.nav.map((item) => (
    `<a class="nav-link ${item.id === view ? 'active' : ''}" href="#${item.id}">${escapeHtml(item.label)}</a>`
  )).join('');
  appEl.innerHTML = `
    <div class="shell">
      <header class="topbar">
        <div class="topbar-left">
          <div class="brand-mini">
            <div class="brand-mini-mark">食</div>
            <div>
              <div class="topbar-title">${escapeHtml(ROLE_TITLE[state.user.role] || '外卖系统')}</div>
            </div>
          </div>
        </div>
        <div class="topbar-right">
          ${state.user.role === '商家' ? '<div class="store-switcher" id="store-switcher"></div>' : ''}
          <span class="user-chip">${escapeHtml(state.user.role)} · ${escapeHtml(displayName(state.user.name))}</span>
          <button class="btn btn-ghost btn-sm" data-action="logout">退出登录</button>
        </div>
      </header>
      <nav class="nav">${navHtml}</nav>
      <main class="main" id="main"></main>
      <footer class="footer-bar">
        <span>外卖点餐与配送系统 · Web 前端</span>
        <span>Python · HTTP · SQLite</span>
      </footer>
    </div>`;
  document.querySelectorAll('.brand-mini-mark').forEach((node) => {
    node.addEventListener('click', () => { location.hash = ''; });
  });
  renderCurrentView();
  void refreshStoreSwitcher();
}

function parseRoute() {
  const raw = location.hash.replace(/^#\/?/, '');
  const [base, ...rest] = raw.split('/');
  return { base, param: rest.filter(Boolean).join('/') || null };
}

function getCurrentView() {
  const { base } = parseRoute();
  if (state.nav.some((item) => item.id === base)) return base;
  return state.nav[0] ? state.nav[0].id : '';
}

async function renderCurrentView() {
  if (!state.user) return;
  const { base, param } = parseRoute();
  const view = getCurrentView();
  state.current = view;
  state.routeParam = base === view ? param : null;
  document.querySelectorAll('.nav-link').forEach((node) => {
    node.classList.toggle('active', node.getAttribute('href') === `#${view}`);
  });
  const main = document.getElementById('main');
  if (!main) return;
  const token = ++state.viewToken;
  main.innerHTML = loadingHtml();
  try {
    await VIEW_RENDERERS[state.user.role][view]();
    if (token !== state.viewToken) return;
  } catch (error) {
    if (token !== state.viewToken) return;
    main.innerHTML = `<div class="page">${emptyHtml('页面加载失败', error.message || '请稍后重试')}</div>`;
    handleError(error);
  }
}

function setMain(html) {
  const main = document.getElementById('main');
  if (main) main.innerHTML = html;
}

/* ------------------------------------------------------------------ */
/* 顾客 - 菜品                                                         */
/* ------------------------------------------------------------------ */

async function loadCustomerMenu() {
  if (state.routeParam) {
    await loadCustomerStore(state.routeParam);
    return;
  }
  const stores = await rpc('catalog', 'list_stores', [state.menu.storeKeyword]);
  state.stores = stores;
  state.storeMap = Object.fromEntries(stores.map((store) => [store.store_id, store]));
  const cards = stores.length
    ? stores.map((store) => {
      const open = store.status === '营业中';
      return `
        <article class="card store-card">
          <div class="store-head">
            <div class="store-mark">${escapeHtml(store.name.slice(0, 1))}</div>
            <div class="store-title-wrap">
              <div class="store-title">${escapeHtml(store.name)}</div>
              <div class="store-sub">${escapeHtml(store.business_hours || '营业时间待更新')} · 累计销量 ${store.sales}</div>
            </div>
            ${badge(store.status)}
          </div>
          <div class="store-meta">${escapeHtml(store.address)}</div>
          <div class="store-desc">${escapeHtml(store.description || '这家店还没有填写简介')}</div>
          <div class="card-actions">
            <span class="muted small">${open ? '可进店点餐' : '暂不接单'}</span>
            <button class="btn btn-primary btn-sm" data-action="open-store" data-id="${escapeHtml(store.store_id)}">进入店铺</button>
          </div>
        </article>`;
    }).join('')
    : emptyHtml('没有找到符合条件的商家', '试试更换关键词，或清空搜索条件');
  setMain(`
    <div class="page">
      <div class="page-head">
        <div><h1 class="page-title">选择商家</h1></div>
      </div>
      <form class="toolbar" data-form="store-filter">
        <span class="toolbar-label">搜索商家</span>
        <input class="input grow" name="keyword" placeholder="店铺名称或地址" value="${escapeHtml(state.menu.storeKeyword)}">
        <button class="btn btn-primary" type="submit">查询</button>
        <button class="btn" type="button" data-action="reset-stores">重置</button>
      </form>
      <div class="grid grid-3">${cards}</div>
    </div>`);
}

async function loadCustomerStore(storeId) {
  const [store, categories, dishes] = await Promise.all([
    rpc('catalog', 'get_store', [storeId]),
    rpc('catalog', 'list_categories', [storeId]),
    rpc('catalog', 'search_dishes', [state.menu.keyword, state.menu.categoryId || null, state.menu.sort, storeId]),
  ]);
  state.categories = categories;
  state.menuDishes = dishes;
  if (store.status === '已关店') {
    setMain(`
      <div class="page">
        <div class="crumbs"><button class="btn btn-sm btn-ghost" data-action="back-stores">← 返回商家列表</button></div>
        ${emptyHtml('该店铺已关闭', '请返回商家列表选择其他店铺')}
      </div>`);
    return;
  }
  const categoryOptions = [
    '<option value="">全部分类</option>',
    ...categories.map((category) => (
      `<option value="${escapeHtml(category.category_id)}" ${selected(state.menu.categoryId, category.category_id)}>${escapeHtml(category.name)}</option>`
    )),
  ].join('');
  const sortOptions = [
    ['default', '综合排序'],
    ['price_asc', '价格从低到高'],
    ['price_desc', '价格从高到低'],
    ['sales', '销量优先'],
  ].map(([value, label]) => `<option value="${value}" ${selected(state.menu.sort, value)}>${label}</option>`).join('');
  const cards = dishes.length
    ? dishes.map((dish) => {
      const available = isDishAvailable(dish);
      return `
        <article class="card dish-card">
          ${dishCover(dish)}
          <div class="dish-head">
            <div>
              <div class="dish-title">${escapeHtml(dish.name)}</div>
              <div class="dish-store">${escapeHtml(dish.category_name || '')}</div>
            </div>
            ${badge(availabilityText(dish))}
          </div>
          <div class="price">${money(dish.price)}</div>
          <div class="dish-meta">销量 ${dish.sales}</div>
          <div class="dish-desc">${escapeHtml(dish.description || '暂无描述')}</div>
          <div class="card-actions">
            <button class="btn btn-sm" data-action="dish-detail" data-id="${escapeHtml(dish.dish_id)}">查看详情</button>
            <button class="btn btn-primary btn-sm" data-action="add-dish" data-id="${escapeHtml(dish.dish_id)}" ${available ? '' : 'disabled'}>加入购物车</button>
          </div>
        </article>`;
    }).join('')
    : emptyHtml('这家店暂时没有符合条件的菜品', '试试更换关键词或分类');
  setMain(`
    <div class="page">
      <div class="crumbs">
        <button class="btn btn-sm btn-ghost" data-action="back-stores">← 返回商家列表</button>
        <span class="muted small">${escapeHtml(store.name)}</span>
      </div>
      <div class="card card-pad store-hero">
        <div class="store-head">
          <div class="store-mark store-mark-lg">${escapeHtml(store.name.slice(0, 1))}</div>
          <div class="store-title-wrap">
            <div class="store-title store-title-lg">${escapeHtml(store.name)}</div>
            <div class="store-sub">${escapeHtml(store.business_hours || '营业时间待更新')} · 累计销量 ${store.sales}</div>
          </div>
          ${badge(store.status)}
        </div>
        <div class="store-meta">${escapeHtml(store.address)}</div>
        <div class="store-desc">${escapeHtml(store.description || '这家店还没有填写简介')}</div>
        ${store.status === '营业中' ? '' : '<p class="store-tip">该店铺当前不接单，菜品暂时无法下单。</p>'}
      </div>
      <form class="toolbar" data-form="store-menu-filter">
        <span class="toolbar-label">搜索菜品</span>
        <input class="input grow" name="keyword" placeholder="菜品名称" value="${escapeHtml(state.menu.keyword)}">
        <span class="toolbar-label">分类</span>
        <select class="select" name="category">${categoryOptions}</select>
        <span class="toolbar-label">排序</span>
        <select class="select" name="sort">${sortOptions}</select>
        <button class="btn btn-primary" type="submit">查询</button>
        <button class="btn" type="button" data-action="reset-menu">重置</button>
      </form>
      <div class="grid grid-3">${cards}</div>
    </div>`);
}

/* ------------------------------------------------------------------ */
/* 顾客 - 购物车                                                       */
/* ------------------------------------------------------------------ */

async function loadCustomerCart() {
  const [carts, addresses, stores] = await Promise.all([
    rpc('cart', 'list_carts', [state.user.user_id]),
    rpc('account', 'list_addresses', [state.user.user_id]),
    rpc('catalog', 'list_stores'),
  ]);
  state.carts = carts;
  state.addresses = addresses;
  state.storeMap = Object.fromEntries(stores.map((store) => [store.store_id, store]));
  if (!state.selectedCartId || !carts.some((cart) => cart.cart_id === state.selectedCartId)) {
    state.selectedCartId = carts[0] ? carts[0].cart_id : null;
  }
  const selectedAddress = addresses.find((item) => item.address_id === state.selectedAddressId)
    || addresses.find((item) => item.is_default)
    || addresses[0];
  if (!state.selectedAddressId && selectedAddress) state.selectedAddressId = selectedAddress.address_id;
  const currentAddress = addresses.find((item) => item.address_id === state.selectedAddressId) || selectedAddress;
  let lines = [];
  let quote = null;
  if (state.selectedCartId) {
    lines = await rpc('cart', 'lines', [state.selectedCartId]);
    if (currentAddress) {
      try {
        quote = await rpc('cart', 'quote', [state.user.user_id, state.selectedCartId, currentAddress.address_id]);
      } catch (error) {
        quote = { errors: [error.message], goods_amount: { cents: 0 }, delivery_fee: { cents: 0 }, total_amount: { cents: 0 } };
      }
    }
  }
  const cartCards = carts.length
    ? carts.map((cart) => {
      const store = state.storeMap[cart.store_id];
      return `
        <button class="card card-pad ${cart.cart_id === state.selectedCartId ? 'address-card active' : ''}" style="text-align:left;border-width:1px" data-action="select-cart" data-id="${escapeHtml(cart.cart_id)}">
          <div class="between"><strong>${escapeHtml(store ? store.name : cart.store_id)}</strong><span class="muted small">${formatTime(cart.created_at)}</span></div>
          <div class="muted small mt-8">购物车 ${escapeHtml(cart.cart_id)}</div>
        </button>`;
    }).join('')
    : emptyHtml('购物车还是空的', '先去菜品查询页挑几样喜欢的菜品吧');
  const addressCards = addresses.length
    ? addresses.map((address) => `
      <div class="address-card ${address.address_id === state.selectedAddressId ? 'active' : ''}">
        <button class="between" style="border:0;background:none;padding:0;width:100%;text-align:left" data-action="select-address" data-id="${escapeHtml(address.address_id)}">
          <span class="address-top"><strong>${escapeHtml(address.contact)}</strong><span>${escapeHtml(address.phone)}</span></span>
        </button>
        <div class="address-text">${escapeHtml(addressText(address))}${address.is_default ? ' · 默认' : ''}</div>
        <div class="address-actions">
          <button class="btn btn-sm btn-ghost" data-action="edit-address" data-id="${escapeHtml(address.address_id)}">编辑</button>
          <button class="btn btn-sm btn-ghost" data-action="default-address" data-id="${escapeHtml(address.address_id)}">设为默认</button>
          <button class="btn btn-sm btn-ghost" data-action="delete-address" data-id="${escapeHtml(address.address_id)}">删除</button>
        </div>
      </div>
    `).join('')
    : emptyHtml('还没有收货地址', '添加一个地址后才能下单');
  const lineHtml = lines.length
    ? lines.map((line) => {
      const dish = line.dish;
      return `
        <div class="cart-item">
          <div class="cart-item-main">
            <div class="cart-item-name">${escapeHtml(dish.name)}</div>
            <div class="cart-item-meta">${money(dish.price)} × ${line.quantity}　${escapeHtml(dish.category_name || '')}</div>
          </div>
          <div class="qty">
            <button data-action="cart-minus" data-cart="${escapeHtml(state.selectedCartId)}" data-dish="${escapeHtml(dish.dish_id)}" data-qty="${line.quantity}">−</button>
            <span>${line.quantity}</span>
            <button data-action="cart-plus" data-cart="${escapeHtml(state.selectedCartId)}" data-dish="${escapeHtml(dish.dish_id)}" data-qty="${line.quantity}">+</button>
          </div>
          <strong>${money({ cents: dish.price.cents * line.quantity })}</strong>
          <button class="btn btn-sm btn-ghost" data-action="remove-cart-item" data-cart="${escapeHtml(state.selectedCartId)}" data-dish="${escapeHtml(dish.dish_id)}">删除</button>
        </div>`;
    }).join('')
    : emptyHtml('这个购物车还没有菜品', '回到菜单添加菜品');
  const errors = quote && Array.isArray(quote.errors) ? quote.errors : [];
  setMain(`
    <div class="page">
      <div class="page-head">
        <div><h1 class="page-title">购物车与下单</h1></div>
        <div class="page-actions"><button class="btn" data-action="new-address">新增地址</button></div>
      </div>
      <div class="cart-layout">
        <div class="cart-list">
          <div class="card card-pad">
            <div class="section-title">我的购物车</div>
            <div class="grid grid-2">${cartCards}</div>
          </div>
          <div class="card">
            <div class="cart-store-head">
              <div>
                <div class="cart-store-name">${escapeHtml(state.storeMap[(carts.find((cart) => cart.cart_id === state.selectedCartId) || {}).store_id]?.name || '购物车明细')}</div>
                <div class="muted small">${lines.length} 种菜品</div>
              </div>
              ${state.selectedCartId ? `<button class="btn btn-sm btn-danger" data-action="clear-cart" data-cart="${escapeHtml(state.selectedCartId)}">清空</button>` : ''}
            </div>
            ${lineHtml}
          </div>
          <div class="card card-pad">
            <div class="between"><div class="section-title">收货地址</div><button class="btn btn-sm" data-action="new-address">新增地址</button></div>
            <div class="address-list">${addressCards}</div>
          </div>
        </div>
        <aside class="card summary">
          <div class="section-title">订单试算</div>
          ${errors.length ? `<ul class="error-list">${errors.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>` : ''}
          <div class="summary-row"><span>商品金额</span><span>${money(quote ? quote.goods_amount : { cents: 0 })}</span></div>
          <div class="summary-row"><span>配送费</span><span>${money(quote ? quote.delivery_fee : { cents: 0 })}</span></div>
          <div class="summary-row"><span>配送距离</span><span>${quote ? `${Number(quote.distance_km || 0).toFixed(2)} km` : '-'}</span></div>
          <div class="summary-total"><span>合计</span><span class="price">${money(quote ? quote.total_amount : { cents: 0 })}</span></div>
          <div class="form-field mt-16"><label>支付方式</label><select class="select" id="pay-channel"><option>微信支付</option><option>支付宝</option><option>银行卡</option></select></div>
          <div class="form-field"><label>订单备注</label><input class="input" id="order-remark" placeholder="例如：少辣、不要香菜"></div>
          <button class="btn btn-primary btn-wide" data-action="place-order" data-cart="${escapeHtml(state.selectedCartId || '')}" ${!quote || errors.length || !state.selectedAddressId ? 'disabled' : ''}>提交订单</button>
        </aside>
      </div>
    </div>`);
}

/* ------------------------------------------------------------------ */
/* 顾客 - 订单                                                         */
/* ------------------------------------------------------------------ */

async function loadCustomerOrders() {
  if (!state.customerOrders.from) {
    const [from, to] = defaultRange(30);
    state.customerOrders.from = from;
    state.customerOrders.to = to;
  }
  const status = state.customerOrders.status ? enumArg('OrderStatus', state.customerOrders.status) : null;
  const orders = await rpc('order', 'list_customer_orders', [
    USER,
    state.customerOrders.keyword,
    status,
    state.customerOrders.from,
    state.customerOrders.to,
  ]);
  const statusOptions = ['', '待接单', '制作中', '待配送', '待取餐', '配送中', '已完成', '已取消']
    .map((item) => `<option value="${item}" ${selected(state.customerOrders.status, item)}>${item || '全部状态'}</option>`).join('');
  const rows = orders.length ? orders.map((order) => `
    <tr>
      <td class="mono">${escapeHtml(order.order_no)}</td>
      <td>${formatTime(order.created_at)}</td>
      <td>${escapeHtml(order.store_name || '')}</td>
      <td class="price-sm">${money(order.total_amount)}</td>
      <td>${badge(order.status)}</td>
      <td>${badge(order.payment_status)}</td>
      <td>${escapeHtml(order.refund_status || '无')}</td>
      <td>
        <button class="btn btn-sm" data-action="order-detail" data-order="${escapeHtml(order.order_no)}">详情</button>
        ${order.payment_status === '待支付' ? `<button class="btn btn-sm btn-soft" data-action="pay-order" data-order="${escapeHtml(order.order_no)}">支付</button>` : ''}
        ${order.status === '待接单' ? `<button class="btn btn-sm btn-danger" data-action="cancel-order" data-order="${escapeHtml(order.order_no)}">取消</button>` : ''}
      </td>
    </tr>`).join('') : `<tr><td colspan="8" class="table-empty">没有符合条件的订单</td></tr>`;
  setMain(`
    <div class="page">
      <div class="page-head"><div><h1 class="page-title">我的订单</h1></div></div>
      <form class="toolbar" data-form="customer-orders-filter">
        <input class="input" name="keyword" placeholder="订单号 / 店铺" value="${escapeHtml(state.customerOrders.keyword)}">
        <select class="select" name="status">${statusOptions}</select>
        <label class="toolbar-label">从</label><input class="input" type="date" name="from" value="${escapeHtml(state.customerOrders.from)}">
        <label class="toolbar-label">至</label><input class="input" type="date" name="to" value="${escapeHtml(state.customerOrders.to)}">
        <button class="btn btn-primary" type="submit">查询</button>
      </form>
      <div class="table-wrap"><table>
        <thead><tr><th>订单号</th><th>下单时间</th><th>店铺</th><th>金额</th><th>状态</th><th>支付</th><th>退款</th><th>操作</th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div>
    </div>`);
}

/* ------------------------------------------------------------------ */
/* 商家 - 店铺                                                         */
/* ------------------------------------------------------------------ */

async function refreshMerchantStores() {
  const currentId = state.merchantStore ? state.merchantStore.store_id : '';
  state.merchantStores = await rpc('catalog', 'merchant_stores', [state.user.user_id]);
  state.merchantStore = state.merchantStores.find((item) => item.store_id === currentId)
    || state.merchantStores[0]
    || null;
  return state.merchantStores;
}

async function ensureMerchantStores() {
  if (!state.merchantStores.length) {
    await refreshMerchantStores();
  }
  return state.merchantStores;
}

async function ensureMerchantStore() {
  await ensureMerchantStores();
  if (!state.merchantStore) throw new Error('当前商家尚未创建店铺');
  return state.merchantStore;
}

async function refreshStoreSwitcher() {
  if (!state.user || state.user.role !== '商家') return;
  try {
    await ensureMerchantStores();
  } catch (error) {
    handleError(error);
    return;
  }
  const host = document.getElementById('store-switcher');
  if (!host) return;
  if (!state.merchantStores.length) {
    host.innerHTML = '<span class="muted small">尚未创建店铺</span>';
    return;
  }
  host.innerHTML = `
    <label class="muted small" for="merchant-store-select">当前店铺</label>
    <select class="select select-sm" id="merchant-store-select">
      ${state.merchantStores.map((store) => `<option value="${escapeHtml(store.store_id)}" ${selected(state.merchantStore ? state.merchantStore.store_id : '', store.store_id)}>${escapeHtml(store.name)}</option>`).join('')}
    </select>`;
}

async function loadMerchantStore() {
  await refreshMerchantStores();
  const store = await ensureMerchantStore();
  const [ranges, pending] = await Promise.all([
    rpc('catalog', 'list_ranges', [store.store_id]),
    rpc('approval', 'store_pending', [USER, store.store_id]),
  ]);
  const view = pending ? { ...store, ...pending.payload } : store;
  const pendingNotice = pending ? `
    <div class="card card-pad mb-12 between">
      <div>
        <div class="section-title" style="margin:0">资料变更等待管理员审核</div>
        <div class="muted small">${formatTime(pending.created_at)} 提交 · 审核通过后才会写入店铺档案并同步配送范围</div>
      </div>
      ${badge(pending.status)}
    </div>` : '';
  const statusOptions = ['营业中', '暂停营业', '已关店']
    .map((item) => `<option ${selected(store.status, item)}>${item}</option>`).join('');
  const rangeRows = ranges.length ? ranges.map((item) => `
    <tr>
      <td>${escapeHtml(item.area_name)}</td><td>${escapeHtml(item.region_code)}</td>
      <td>${Number(item.max_distance_km).toFixed(1)} km</td>
      <td><button class="btn btn-sm btn-danger" data-action="delete-range" data-id="${escapeHtml(item.range_id)}">删除</button></td>
    </tr>`).join('') : `<tr><td colspan="4" class="table-empty">还没有配置配送范围</td></tr>`;
  setMain(`
    <div class="page">
      <div class="page-head">
        <div><h1 class="page-title">店铺信息</h1></div>
      </div>
      ${pendingNotice}
      <div class="grid grid-2">
        <form class="card card-pad" data-form="store-save" data-store="${escapeHtml(store.store_id)}">
          <div class="section-title">店铺档案</div>
          <div class="form-field"><label>店铺名称</label><input class="input" name="name" value="${escapeHtml(view.name)}" required></div>
          <div class="form-field"><label>营业时间</label><input class="input" name="hours" value="${escapeHtml(view.business_hours)}"></div>
          <div class="form-field"><label>联系方式</label><input class="input" name="contact" value="${escapeHtml(view.contact)}"></div>
          <div class="form-field"><label>店铺地址</label><input class="input" name="address" value="${escapeHtml(view.address)}" required></div>
          <div class="grid grid-2">
            <div class="form-field"><label>区域</label><input class="input" name="region" value="${escapeHtml(view.region_code)}" required></div>
            <div class="form-field"><label>片区</label><input class="input" name="area" value="${escapeHtml(view.area_name || '')}" required></div>
            <div class="form-field"><label>经度</label><input class="input" name="longitude" type="number" step="0.0001" value="${view.longitude || ''}"></div>
            <div class="form-field"><label>纬度</label><input class="input" name="latitude" type="number" step="0.0001" value="${view.latitude || ''}"></div>
          </div>
          <div class="form-field"><label>店铺简介</label><textarea class="textarea" name="description">${escapeHtml(view.description || '')}</textarea></div>
          <button class="btn btn-primary" type="submit">提交修改审核</button>
        </form>
        <div>
          <form class="card card-pad" data-form="store-status" data-store="${escapeHtml(store.store_id)}">
            <div class="section-title">营业状态</div>
            <div class="flex mt-12"><select class="select" name="status" style="max-width:180px">${statusOptions}</select><button class="btn btn-primary" type="submit">更新状态</button></div>
          </form>
          <div class="card mt-16">
            <div class="card-pad between"><div><div class="section-title" style="margin:0">配送范围</div><div class="muted small">区域相同且距离不超过上限时可下单</div></div><button class="btn btn-sm" data-action="add-range">新增范围</button></div>
            <div class="table-wrap" style="border:0;border-top:1px solid var(--border);border-radius:0"><table><thead><tr><th>片区</th><th>区域</th><th>最大距离</th><th>操作</th></tr></thead><tbody>${rangeRows}</tbody></table></div>
          </div>
        </div>
      </div>
    </div>`);
}

/* ------------------------------------------------------------------ */
/* 商家 - 菜品                                                         */
/* ------------------------------------------------------------------ */

async function loadMerchantDishes() {
  const store = await ensureMerchantStore();
  const [categories, dishes] = await Promise.all([
    rpc('catalog', 'list_categories', [store.store_id]),
    rpc('catalog', 'list_merchant_dishes', [state.user.user_id, store.store_id]),
  ]);
  state.merchantCategories = categories;
  state.merchantDishes = dishes;
  const rows = dishes.length ? dishes.map((dish) => `
    <tr>
      <td><div class="dish-cell">${dishThumb(dish)}<span>${escapeHtml(dish.name)}</span></div></td>
      <td>${escapeHtml(dish.category_name || '')}</td>
      <td class="price-sm">${money(dish.price)}</td>
      <td>${badge(dish.shelf_status)}</td>
      <td>${dish.sold_out ? badge('售罄') : '<span class="muted">否</span>'}</td>
      <td>${dish.sales}</td>
      <td>
        <button class="btn btn-sm" data-action="dish-edit" data-id="${escapeHtml(dish.dish_id)}">编辑</button>
        <button class="btn btn-sm" data-action="dish-shelf" data-id="${escapeHtml(dish.dish_id)}" data-value="${dish.shelf_status === '已上架' ? '已下架' : '已上架'}">${dish.shelf_status === '已上架' ? '下架' : '上架'}</button>
        <button class="btn btn-sm" data-action="dish-soldout" data-id="${escapeHtml(dish.dish_id)}" data-value="${dish.sold_out ? '0' : '1'}">${dish.sold_out ? '恢复可售' : '标记售罄'}</button>
        <button class="btn btn-sm btn-danger" data-action="dish-delete" data-id="${escapeHtml(dish.dish_id)}">删除</button>
      </td>
    </tr>`).join('') : `<tr><td colspan="7" class="table-empty">还没有菜品，先添加一道吧</td></tr>`;
  setMain(`
    <div class="page">
      <div class="page-head">
        <div><h1 class="page-title">菜品管理</h1></div>
        <div class="page-actions"><button class="btn btn-primary" data-action="dish-new">新增菜品</button></div>
      </div>
      <div class="table-wrap"><table>
        <thead><tr><th>菜品</th><th>分类</th><th>单价</th><th>上架</th><th>售罄</th><th>销量</th><th>操作</th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div>
    </div>`);
}

/* ------------------------------------------------------------------ */
/* 商家 - 订单                                                         */
/* ------------------------------------------------------------------ */

async function loadMerchantOrders() {
  const store = await ensureMerchantStore();
  const status = state.merchantOrders.status ? enumArg('OrderStatus', state.merchantOrders.status) : null;
  const [orders, counts] = await Promise.all([
    rpc('order', 'list_store_orders', [USER, store.store_id, status, state.merchantOrders.keyword]),
    rpc('order', 'counts_for_store', [store.store_id]),
  ]);
  const countItems = [
    ['待接单', counts['待接单'] || 0],
    ['制作中', counts['制作中'] || 0],
    ['待配送', counts['待配送'] || 0],
    ['配送中', counts['配送中'] || 0],
  ].map(([label, value]) => `<div class="card card-pad stat-card" style="padding:16px 18px"><div class="stat-label">${label}</div><div class="stat-value" style="font-size:26px">${value}</div></div>`).join('');
  const statusOptions = ['', '待接单', '制作中', '待配送', '待取餐', '配送中', '已完成', '已取消']
    .map((item) => `<option value="${item}" ${selected(state.merchantOrders.status, item)}>${item || '全部状态'}</option>`).join('');
  const rows = orders.length ? orders.map((order) => `
    <tr>
      <td class="mono">${escapeHtml(order.order_no)}</td>
      <td>${formatTime(order.created_at)}</td>
      <td class="price-sm">${money(order.total_amount)}</td>
      <td>${badge(order.status)}</td>
      <td>${badge(order.payment_status)}</td>
      <td>${escapeHtml(order.contact_snapshot || '')}</td>
      <td>${escapeHtml(order.address_snapshot || '')}</td>
      <td>
        ${order.status === '待接单' ? `<button class="btn btn-sm btn-primary" data-action="accept-order" data-order="${escapeHtml(order.order_no)}">接单</button><button class="btn btn-sm btn-danger" data-action="reject-order" data-order="${escapeHtml(order.order_no)}">拒单</button>` : ''}
        ${order.status === '制作中' ? `<button class="btn btn-sm btn-primary" data-action="ready-order" data-order="${escapeHtml(order.order_no)}">出餐 / 安排配送</button>` : ''}
        <button class="btn btn-sm" data-action="order-detail" data-order="${escapeHtml(order.order_no)}">详情</button>
      </td>
    </tr>`).join('') : `<tr><td colspan="8" class="table-empty">没有符合条件的订单</td></tr>`;
  setMain(`
    <div class="page">
      <div class="page-head"><div><h1 class="page-title">订单处理</h1></div></div>
      <div class="grid grid-4 mb-12">${countItems}</div>
      <form class="toolbar" data-form="merchant-orders-filter">
        <input class="input" name="keyword" placeholder="订单号 / 收货人" value="${escapeHtml(state.merchantOrders.keyword)}">
        <select class="select" name="status">${statusOptions}</select>
        <button class="btn btn-primary" type="submit">查询</button>
      </form>
      <div class="table-wrap"><table>
        <thead><tr><th>订单号</th><th>下单时间</th><th>金额</th><th>状态</th><th>支付</th><th>收货人</th><th>地址</th><th>操作</th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div>
    </div>`);
}

/* ------------------------------------------------------------------ */
/* 骑手                                                                */
/* ------------------------------------------------------------------ */

async function loadCourierHall() {
  const activeStatuses = [
    enumArg('DeliveryStatus', '待接单'),
    enumArg('DeliveryStatus', '待取餐'),
    enumArg('DeliveryStatus', '配送中'),
  ];
  const [areas, board, activeTasks] = await Promise.all([
    rpc('delivery', 'list_areas'),
    rpc('delivery', 'board', [USER, state.hall.area || null, state.hall.sort]),
    rpc('delivery', 'my_tasks', [USER, activeStatuses]),
  ]);
  const busy = activeTasks.length > 0;
  const areaOptions = ['', ...areas].map((item) => `<option value="${escapeHtml(item)}" ${selected(state.hall.area, item)}>${item || '全部区域'}</option>`).join('');
  const sortOptions = [['distance', '距离优先'], ['amount', '金额优先'], ['newest', '最新发布']]
    .map(([value, label]) => `<option value="${value}" ${selected(state.hall.sort, value)}>${label}</option>`).join('');
  const cards = board.length ? board.map((item) => `
    <article class="card task-card">
      <div class="task-head"><div><div class="task-title mono">${escapeHtml(item.order.order_no)}</div><div class="muted small">${escapeHtml(item.store.name)}</div></div><div class="price-sm">${money(item.order.total_amount)}</div></div>
      <div class="task-meta">取餐：${escapeHtml(item.store.address)}</div>
      <div class="task-meta">送达：${escapeHtml(item.order.address_snapshot)}</div>
      <div class="task-actions"><span class="muted small">${Number(item.task.distance_km).toFixed(2)} km · ${item.item_count} 件 · ${formatTime(item.order.created_at)}</span><button class="btn btn-primary btn-sm" data-action="grab-task" data-order="${escapeHtml(item.order.order_no)}" ${busy ? 'disabled' : ''}>抢单</button></div>
    </article>`).join('') : emptyHtml('当前没有开放抢单的订单', '稍后再来看看');
  const busyNotice = busy
    ? '<div class="card card-pad mb-12"><strong>你还有进行中的配送任务</strong></div>'
    : '';
  setMain(`
    <div class="page">
      <div class="page-head"><div><h1 class="page-title">抢单大厅</h1></div></div>
      ${busyNotice}
      <form class="toolbar" data-form="hall-filter">
        <span class="toolbar-label">区域</span><select class="select" name="area">${areaOptions}</select>
        <span class="toolbar-label">排序</span><select class="select" name="sort">${sortOptions}</select>
        <button class="btn btn-primary" type="submit">刷新</button>
      </form>
      <div class="task-grid">${cards}</div>
    </div>`);
}

async function loadCourierTasks() {
  const statuses = state.taskFilter ? [enumArg('DeliveryStatus', state.taskFilter)] : null;
  const tasks = await rpc('delivery', 'my_tasks', [USER, statuses]);
  const statusOptions = ['', '待接单', '待取餐', '配送中', '已完成', '配送失败']
    .map((item) => `<option value="${item}" ${selected(state.taskFilter, item)}>${item || '全部任务'}</option>`).join('');
  const cards = tasks.length ? tasks.map((item) => {
    const task = item.task;
    return `
      <article class="card task-card">
        <div class="task-head"><div><div class="task-title mono">${escapeHtml(item.order.order_no)}</div><div class="muted small">${escapeHtml(item.store.name)}</div></div>${badge(task.status)}</div>
        <div class="task-meta">取餐：${escapeHtml(item.store.address)}</div>
        <div class="task-meta">送达：${escapeHtml(item.order.address_snapshot)}</div>
        <div class="task-meta">${Number(task.distance_km || 0).toFixed(2)} km · 接单 ${formatTime(task.accepted_at)} · 取餐 ${formatTime(task.picked_at)}</div>
        <div class="task-actions">
          <button class="btn btn-sm" data-action="order-detail" data-order="${escapeHtml(item.order.order_no)}">订单详情</button>
          <div class="flex">
            ${task.status === '待取餐' ? `<button class="btn btn-primary btn-sm" data-action="pickup-task" data-order="${escapeHtml(item.order.order_no)}">确认取餐</button>` : ''}
            ${task.status === '配送中' ? `<button class="btn btn-primary btn-sm" data-action="deliver-task" data-order="${escapeHtml(item.order.order_no)}">确认送达</button><button class="btn btn-danger btn-sm" data-action="fail-task" data-order="${escapeHtml(item.order.order_no)}">配送失败</button>` : ''}
          </div>
        </div>
      </article>`;
  }).join('') : emptyHtml('还没有配送任务', '去抢单大厅看看');
  setMain(`
    <div class="page">
      <div class="page-head"><div><h1 class="page-title">我的配送任务</h1></div></div>
      <form class="toolbar" data-form="task-filter"><span class="toolbar-label">状态</span><select class="select" name="status">${statusOptions}</select><button class="btn btn-primary" type="submit">筛选</button></form>
      <div class="task-grid">${cards}</div>
    </div>`);
}

/* ------------------------------------------------------------------ */
/* 骑手 - 个人资料                                                     */
/* ------------------------------------------------------------------ */

async function loadCourierProfile() {
  const [profile, pending] = await Promise.all([
    rpc('approval', 'current_profile', [USER]),
    rpc('approval', 'courier_pending', [USER]),
  ]);
  state.user = { ...state.user, name: profile.name, phone: profile.phone };
  const chip = document.querySelector('.user-chip');
  if (chip) chip.textContent = `${profile.role} · ${displayName(profile.name)}`;
  const view = pending ? { ...profile, ...pending.payload } : profile;
  const pendingNotice = pending ? `
    <div class="card card-pad mb-12 between">
      <div>
        <div class="section-title" style="margin:0">资料变更等待管理员审核</div>
        <div class="muted small">${formatTime(pending.created_at)} 提交 · 审核通过后才会更新为：${escapeHtml(pending.payload.name)} / ${escapeHtml(pending.payload.phone)}</div>
      </div>
      ${badge(pending.status)}
    </div>` : '';
  setMain(`
    <div class="page">
      <div class="page-head"><div><h1 class="page-title">个人资料</h1></div></div>
      ${pendingNotice}
      <form class="card card-pad" data-form="courier-profile-save">
        <div class="section-title">基本信息</div>
        <div class="grid grid-2 mt-12">
          <div class="form-field"><label>账号</label><input class="input" value="${escapeHtml(profile.account)}" disabled></div>
          <div class="form-field"><label>角色</label><input class="input" value="${escapeHtml(profile.role)}" disabled></div>
          <div class="form-field"><label>姓名</label><input class="input" name="name" maxlength="20" value="${escapeHtml(view.name)}" required></div>
          <div class="form-field"><label>手机号</label><input class="input" name="phone" maxlength="11" pattern="1[0-9]{10}" value="${escapeHtml(view.phone)}" required></div>
        </div>
        <button class="btn btn-primary" type="submit">提交修改审核</button>
      </form>
    </div>`);
}

/* ------------------------------------------------------------------ */
/* 管理员 - 监管                                                       */
/* ------------------------------------------------------------------ */

/* ------------------------------------------------------------------ */
/* 管理员 - 账号管理                                                   */
/* ------------------------------------------------------------------ */

async function loadAdminAccounts() {
  const [requests, users] = await Promise.all([
    rpc('registration', 'list_requests', [USER, null]),
    rpc('admin', 'list_users', [USER, state.admin.userKeyword, state.admin.userRole || null]),
  ]);
  state.adminAccountRequests = requests;
  state.adminUsers = users;
  const pending = requests.filter((item) => item.status === '待审批');
  const reviewed = requests.filter((item) => item.status !== '待审批').slice(0, 12);
  const pendingRows = pending.length ? pending.map((item) => `
      <tr>
        <td>${formatTime(item.created_at)}</td>
        <td class="mono">${escapeHtml(item.account)}</td>
        <td>${escapeHtml(item.name)}</td>
        <td>${escapeHtml(item.role)}</td>
        <td>${escapeHtml(item.phone)}</td>
        <td>${badge(item.status)}</td>
        <td>
          <button class="btn btn-sm btn-primary" data-action="account-request-approve" data-id="${escapeHtml(item.request_id)}">通过</button>
          <button class="btn btn-sm btn-danger" data-action="account-request-reject" data-id="${escapeHtml(item.request_id)}">拒绝</button>
        </td>
      </tr>`).join('') : `<tr><td colspan="7" class="table-empty">没有待审批的入驻申请</td></tr>`;
  const reviewedRows = reviewed.length ? reviewed.map((item) => `
    <tr>
      <td>${formatTime(item.reviewed_at)}</td>
      <td class="mono">${escapeHtml(item.account)}</td>
      <td>${escapeHtml(item.role)}</td>
      <td>${badge(item.status)}</td>
      <td>${escapeHtml(item.reviewed_by_name || '—')}</td>
      <td>${escapeHtml(item.review_note || '—')}</td>
    </tr>`).join('') : `<tr><td colspan="6" class="table-empty">还没有已处理的申请</td></tr>`;
  const userRows = users.length ? users.map((item) => `
    <tr>
      <td class="mono">${escapeHtml(item.account)}</td>
      <td>${escapeHtml(item.name)}</td>
      <td>${escapeHtml(item.phone)}</td>
      <td>${escapeHtml(item.role)}</td>
      <td>${badge(item.is_active ? '正常' : '已注销')}</td>
      <td>${item.is_active
        ? (item.user_id === state.user.user_id
          ? '<span class="muted small">当前登录账号</span>'
          : `<button class="btn btn-sm btn-danger" data-action="user-deactivate" data-id="${escapeHtml(item.user_id)}">注销</button>`)
        : `<button class="btn btn-sm" data-action="user-reactivate" data-id="${escapeHtml(item.user_id)}">恢复</button>`}</td>
    </tr>`).join('') : `<tr><td colspan="6" class="table-empty">没有符合条件的账号</td></tr>`;
  const roleOptions = ['', '顾客', '商家', '配送人员', '平台管理员']
    .map((role) => `<option value="${role}" ${selected(state.admin.userRole, role)}>${role || '全部角色'}</option>`).join('');
  setMain(`
    <div class="page">
      <div class="page-head"><div><h1 class="page-title">账号管理</h1></div></div>
      <form class="card card-pad mb-12" data-form="account-request-create">
        <div class="section-title">创建管理员账号</div>
        <div class="grid grid-2 mt-12">
          <div class="form-field"><label>账号</label><input class="input" name="account" maxlength="20" pattern="[a-z0-9_]{4,20}" placeholder="4-20 位小写字母、数字或下划线" required></div>
          <div class="form-field"><label>姓名</label><input class="input" name="name" maxlength="20" required></div>
          <div class="form-field"><label>手机号</label><input class="input" name="phone" maxlength="11" pattern="1[0-9]{10}" required></div>
          <div class="form-field"><label>初始密码</label><input class="input" name="password" type="password" minlength="6" maxlength="32" required></div>
        </div>
        <button class="btn btn-primary" type="submit">创建账号</button>
      </form>
      <form class="toolbar mb-12" data-form="admin-user-filter">
        <input class="input" name="keyword" placeholder="账号 / 姓名 / 手机号" value="${escapeHtml(state.admin.userKeyword)}">
        <span class="toolbar-label">角色</span><select class="select" name="role">${roleOptions}</select>
        <button class="btn btn-primary" type="submit">查询</button>
      </form>
      <div class="card card-pad mb-12">
        <div class="section-title">账号列表</div>
        <div class="table-wrap" style="border:0"><table>
          <thead><tr><th>账号</th><th>姓名</th><th>手机号</th><th>角色</th><th>状态</th><th>操作</th></tr></thead>
          <tbody>${userRows}</tbody>
        </table></div>
      </div>
      <div class="card card-pad mb-12">
        <div class="section-title">待审批入驻申请</div>
        <div class="table-wrap" style="border:0"><table>
          <thead><tr><th>提交时间</th><th>账号</th><th>姓名</th><th>角色</th><th>手机号</th><th>状态</th><th>操作</th></tr></thead>
          <tbody>${pendingRows}</tbody>
        </table></div>
      </div>
      <div class="card card-pad">
        <div class="section-title">最近处理记录</div>
        <div class="table-wrap" style="border:0"><table>
          <thead><tr><th>处理时间</th><th>账号</th><th>角色</th><th>结果</th><th>审批人</th><th>备注</th></tr></thead>
          <tbody>${reviewedRows}</tbody>
        </table></div>
      </div>
    </div>`);
}

/* ------------------------------------------------------------------ */
/* 管理员 - 资料审核                                                   */
/* ------------------------------------------------------------------ */

const PROFILE_FIELD_LABELS = {
  name: '名称',
  business_hours: '营业时间',
  contact: '联系方式',
  address: '地址',
  region_code: '区域',
  area_name: '片区',
  longitude: '经度',
  latitude: '纬度',
  description: '简介',
  phone: '手机号',
};

function profileDiff(item) {
  const payload = item.payload || {};
  const before = item.before || {};
  const lines = Object.keys(payload)
    .filter((key) => String(before[key] ?? '') !== String(payload[key] ?? ''))
    .map((key) => `${PROFILE_FIELD_LABELS[key] || key}：${escapeHtml(before[key] ?? '—')} → ${escapeHtml(payload[key] ?? '—')}`);
  return lines.length ? lines.join('<br>') : '无字段差异';
}

async function loadAdminApprovals() {
  const requests = await rpc('approval', 'list_requests', [USER, null]);
  state.adminApprovals = requests;
  const pending = requests.filter((item) => item.status === '待审核');
  const reviewed = requests.filter((item) => item.status !== '待审核').slice(0, 12);
  const pendingRows = pending.length ? pending.map((item) => `
      <tr>
        <td>${formatTime(item.created_at)}</td>
        <td>${escapeHtml(item.target_type)}</td>
        <td>${escapeHtml(item.target_name)}</td>
        <td>${escapeHtml(item.requester_name)}</td>
        <td class="small">${profileDiff(item)}</td>
        <td>
          <button class="btn btn-sm btn-primary" data-action="approval-approve" data-id="${escapeHtml(item.request_id)}">通过</button>
          <button class="btn btn-sm btn-danger" data-action="approval-reject" data-id="${escapeHtml(item.request_id)}">驳回</button>
        </td>
      </tr>`).join('') : `<tr><td colspan="6" class="table-empty">没有待审核的资料变更</td></tr>`;
  const reviewedRows = reviewed.length ? reviewed.map((item) => `
      <tr>
        <td>${formatTime(item.reviewed_at)}</td>
        <td>${escapeHtml(item.target_type)}</td>
        <td>${escapeHtml(item.target_name)}</td>
        <td>${badge(item.status)}</td>
        <td>${escapeHtml(item.reviewed_by_name || '—')}</td>
        <td class="small">${escapeHtml(item.review_note || '—')}</td>
      </tr>`).join('') : `<tr><td colspan="6" class="table-empty">还没有已处理的资料变更</td></tr>`;
  setMain(`
    <div class="page">
      <div class="page-head"><div><h1 class="page-title">资料审核</h1></div></div>
      <div class="card card-pad mb-12">
        <div class="section-title">待审核的店铺与骑手资料</div>
        <div class="table-wrap" style="border:0"><table>
          <thead><tr><th>提交时间</th><th>类型</th><th>对象</th><th>申请人</th><th>变更内容</th><th>操作</th></tr></thead>
          <tbody>${pendingRows}</tbody>
        </table></div>
      </div>
      <div class="card card-pad">
        <div class="section-title">最近处理记录</div>
        <div class="table-wrap" style="border:0"><table>
          <thead><tr><th>处理时间</th><th>类型</th><th>对象</th><th>结果</th><th>审批人</th><th>备注</th></tr></thead>
          <tbody>${reviewedRows}</tbody>
        </table></div>
      </div>
    </div>`);
}

async function loadAdminSupervision() {
  if (state.routeParam) {
    await loadAdminStoreDetail(state.routeParam);
    return;
  }
  const stores = await rpc('admin', 'list_stores', [state.admin.storeKeyword]);
  state.adminStores = stores;
  const storeRows = stores.length ? stores.map((store) => `
    <tr>
      <td>${escapeHtml(store.name)}</td><td>${escapeHtml(store.merchant_id)}</td><td>${badge(store.status)}</td>
      <td>${store.sales}</td><td>${store.violation_count}</td><td>${escapeHtml(store.address)}</td>
      <td>
        <button class="btn btn-sm" data-action="admin-store-dishes" data-id="${escapeHtml(store.store_id)}">查看菜品</button>
        <button class="btn btn-sm" data-action="supervise-store" data-id="${escapeHtml(store.store_id)}" data-value="暂停营业">暂停</button>
        <button class="btn btn-sm btn-danger" data-action="supervise-store" data-id="${escapeHtml(store.store_id)}" data-value="关闭店铺">关店</button>
        <button class="btn btn-sm" data-action="supervise-store" data-id="${escapeHtml(store.store_id)}" data-value="恢复营业">恢复</button>
      </td>
    </tr>`).join('') : `<tr><td colspan="7" class="table-empty">没有店铺</td></tr>`;
  setMain(`
    <div class="page">
      <div class="page-head"><div><h1 class="page-title">店铺与菜品监管</h1></div></div>
      <form class="toolbar" data-form="admin-supervision-filter">
        <span class="toolbar-label">店铺关键词</span><input class="input" name="store_keyword" value="${escapeHtml(state.admin.storeKeyword)}">
        <button class="btn btn-primary" type="submit">查询</button>
      </form>
      <div class="card card-pad"><div class="section-title">店铺监管</div><div class="table-wrap" style="border:0"><table><thead><tr><th>店铺</th><th>商家</th><th>状态</th><th>累计销量</th><th>违规次数</th><th>地址</th><th>操作</th></tr></thead><tbody>${storeRows}</tbody></table></div></div>
    </div>`);
}

async function loadAdminStoreDetail(storeId) {
  const shelf = state.admin.shelf ? enumArg('ShelfStatus', state.admin.shelf) : null;
  const [store, dishes] = await Promise.all([
    rpc('catalog', 'get_store', [storeId]),
    rpc('admin', 'list_dishes', [state.admin.dishKeyword, storeId, shelf]),
  ]);
  state.adminDishes = dishes;
  const dishRows = dishes.length ? dishes.map((dish) => `
    <tr>
      <td><div class="dish-cell">${dishThumb(dish)}<span>${escapeHtml(dish.name)}</span></div></td><td>${escapeHtml(dish.category_name || '')}</td>
      <td class="price-sm">${money(dish.price)}</td><td>${badge(dish.shelf_status)}</td><td>${dish.sold_out ? badge('售罄') : '否'}</td>
      <td>${dish.sales}</td>
      <td><button class="btn btn-sm" data-action="supervise-dish" data-id="${escapeHtml(dish.dish_id)}" data-value="${dish.shelf_status === '已上架' ? '下架菜品' : '恢复上架'}">${dish.shelf_status === '已上架' ? '下架' : '上架'}</button></td>
    </tr>`).join('') : `<tr><td colspan="7" class="table-empty">该店铺还没有菜品</td></tr>`;
  const shelfOptions = ['', '已上架', '已下架']
    .map((item) => `<option value="${item}" ${selected(state.admin.shelf, item)}>${item || '全部'}</option>`).join('');
  setMain(`
    <div class="page">
      <div class="page-head">
        <div class="flex"><h1 class="page-title">${escapeHtml(store.name)}</h1>${badge(store.status)}</div>
        <button class="btn" type="button" data-action="admin-store-back">返回店铺列表</button>
      </div>
      <div class="card card-pad mb-12">
        <div class="section-title">店铺信息</div>
        <div class="grid grid-2 mt-12">
          <div><div class="muted small">商家账号</div><div class="mono">${escapeHtml(store.merchant_id)}</div></div>
          <div><div class="muted small">区域 / 片区</div><div>${escapeHtml(store.region_code || '—')} · ${escapeHtml(store.area_name || '—')}</div></div>
          <div><div class="muted small">店铺地址</div><div>${escapeHtml(store.address)}</div></div>
          <div><div class="muted small">营业时间</div><div>${escapeHtml(store.business_hours || '—')}</div></div>
          <div><div class="muted small">累计销量 / 违规次数</div><div>${store.sales} / ${store.violation_count}</div></div>
          <div><div class="muted small">店铺处置</div><div class="flex">
            <button class="btn btn-sm" data-action="supervise-store" data-id="${escapeHtml(store.store_id)}" data-value="暂停营业">暂停</button>
            <button class="btn btn-sm btn-danger" data-action="supervise-store" data-id="${escapeHtml(store.store_id)}" data-value="关闭店铺">关店</button>
            <button class="btn btn-sm" data-action="supervise-store" data-id="${escapeHtml(store.store_id)}" data-value="恢复营业">恢复</button>
          </div></div>
        </div>
      </div>
      <form class="toolbar" data-form="admin-store-dishes-filter">
        <span class="toolbar-label">菜品关键词</span><input class="input" name="dish_keyword" value="${escapeHtml(state.admin.dishKeyword)}">
        <span class="toolbar-label">上架状态</span><select class="select" name="shelf">${shelfOptions}</select>
        <button class="btn btn-primary" type="submit">筛选</button>
      </form>
      <div class="card card-pad">
        <div class="section-title">菜品监管</div>
        <div class="table-wrap" style="border:0"><table><thead><tr><th>菜品</th><th>分类</th><th>单价</th><th>上架</th><th>售罄</th><th>销量</th><th>操作</th></tr></thead><tbody>${dishRows}</tbody></table></div>
      </div>
    </div>`);
}

/* ------------------------------------------------------------------ */
/* 管理员 - 订单与日志                                                 */
/* ------------------------------------------------------------------ */

async function loadAdminAudit() {
  if (!state.audit.from) {
    const [from, to] = defaultRange(30);
    state.audit.from = from;
    state.audit.to = to;
  }
  const status = state.audit.status ? enumArg('OrderStatus', state.audit.status) : null;
  const [orders, logs] = await Promise.all([
    rpc('order', 'search_orders', [USER, state.audit.keyword, status, state.audit.from, state.audit.to]),
    rpc('admin', 'list_logs', [state.audit.keyword, state.audit.from, state.audit.to, 200]),
  ]);
  const statusOptions = ['', '待接单', '制作中', '待配送', '待取餐', '配送中', '已完成', '已取消']
    .map((item) => `<option value="${item}" ${selected(state.audit.status, item)}>${item || '全部状态'}</option>`).join('');
  const orderRows = orders.length ? orders.map((order) => `
    <tr><td class="mono">${escapeHtml(order.order_no)}</td><td>${formatTime(order.created_at)}</td><td>${escapeHtml(order.store_name || '')}</td><td>${escapeHtml(order.customer_name || '')}</td><td class="price-sm">${money(order.total_amount)}</td><td>${badge(order.status)}</td><td><button class="btn btn-sm" data-action="order-detail" data-order="${escapeHtml(order.order_no)}">详情</button></td></tr>
  `).join('') : `<tr><td colspan="7" class="table-empty">没有符合条件的订单</td></tr>`;
  const logRows = logs.length ? logs.map((log) => `
    <tr><td>${formatTime(log.operated_at, true)}</td><td>${escapeHtml(log.operator_name)}</td><td>${escapeHtml(log.target)}</td><td>${escapeHtml(log.action)}</td><td>${escapeHtml(log.result)}</td><td>${escapeHtml(log.reason || '')}</td></tr>
  `).join('') : `<tr><td colspan="6" class="table-empty">没有日志</td></tr>`;
  setMain(`
    <div class="page">
      <div class="page-head"><div><h1 class="page-title">订单查询与日志</h1></div></div>
      <form class="toolbar" data-form="admin-audit-filter">
        <input class="input" name="keyword" placeholder="订单号 / 店铺 / 操作对象" value="${escapeHtml(state.audit.keyword)}">
        <select class="select" name="status">${statusOptions}</select>
        <label class="toolbar-label">从</label><input class="input" type="date" name="from" value="${escapeHtml(state.audit.from)}">
        <label class="toolbar-label">至</label><input class="input" type="date" name="to" value="${escapeHtml(state.audit.to)}">
        <button class="btn btn-primary" type="submit">查询</button>
      </form>
      <div class="card card-pad mb-12"><div class="section-title">订单查询</div><div class="table-wrap" style="border:0"><table><thead><tr><th>订单号</th><th>下单时间</th><th>店铺</th><th>顾客</th><th>金额</th><th>状态</th><th>操作</th></tr></thead><tbody>${orderRows}</tbody></table></div></div>
      <div class="card card-pad"><div class="section-title">操作日志</div><div class="table-wrap" style="border:0"><table><thead><tr><th>时间</th><th>操作人</th><th>对象</th><th>动作</th><th>结果</th><th>原因</th></tr></thead><tbody>${logRows}</tbody></table></div></div>
    </div>`);
}

/* ------------------------------------------------------------------ */
/* 管理员 - 统计                                                       */
/* ------------------------------------------------------------------ */

async function loadAdminStats() {
  if (!state.stats.from) {
    const [from, to] = defaultRange(30);
    state.stats.from = from;
    state.stats.to = to;
  }
  const summary = await rpc('stats', 'summary', [state.stats.from, state.stats.to]);
  const storeRows = summary.store_rankings.length ? summary.store_rankings.map((row) => `
    <tr><td>${row.rank}</td><td>${escapeHtml(row.store_name)}</td><td>${row.order_count}</td><td class="price-sm">${money(row.sales_amount)}</td></tr>
  `).join('') : `<tr><td colspan="4" class="table-empty">暂无数据</td></tr>`;
  const dishRows = summary.dish_rankings.length ? summary.dish_rankings.map((row) => `
    <tr><td>${row.rank}</td><td>${escapeHtml(row.dish_name)}</td><td>${escapeHtml(row.store_name)}</td><td>${row.quantity}</td></tr>
  `).join('') : `<tr><td colspan="4" class="table-empty">暂无数据</td></tr>`;
  setMain(`
    <div class="page">
      <div class="page-head"><div><h1 class="page-title">统计汇总</h1></div></div>
      <form class="toolbar" data-form="admin-stats-filter">
        <label class="toolbar-label">统计时间</label><input class="input" type="date" name="from" value="${escapeHtml(state.stats.from)}">
        <label class="toolbar-label">至</label><input class="input" type="date" name="to" value="${escapeHtml(state.stats.to)}">
        <button class="btn btn-primary" type="submit">查询</button>
      </form>
      <div class="grid grid-4 mb-12">
        <div class="card stat-card"><div class="stat-label">订单量</div><div class="stat-value">${summary.order_count}</div></div>
        <div class="card stat-card"><div class="stat-label">销售额</div><div class="stat-value">${money(summary.sales_amount)}</div></div>
        <div class="card stat-card"><div class="stat-label">退款量</div><div class="stat-value">${summary.refund_count}</div></div>
        <div class="card stat-card"><div class="stat-label">有效订单</div><div class="stat-value">${summary.valid_order_count}</div></div>
      </div>
      <div class="grid grid-2">
        <div class="card card-pad"><div class="section-title">店铺销量排行</div><div class="table-wrap" style="border:0"><table><thead><tr><th>排名</th><th>店铺</th><th>订单量</th><th>销售额</th></tr></thead><tbody>${storeRows}</tbody></table></div></div>
        <div class="card card-pad"><div class="section-title">菜品销量 Top 5</div><div class="table-wrap" style="border:0"><table><thead><tr><th>排名</th><th>菜品</th><th>店铺</th><th>销量</th></tr></thead><tbody>${dishRows}</tbody></table></div></div>
      </div>
    </div>`);
}

/* ------------------------------------------------------------------ */
/* 订单详情                                                            */
/* ------------------------------------------------------------------ */

async function showOrderDetail(orderNo) {
  const detail = await rpc('order', 'get_detail', [orderNo, USER]);
  const order = detail.order;
  const items = detail.items.length ? detail.items.map((item) => `
    <tr><td>${escapeHtml(item.dish_name)}</td><td>${money(item.unit_price)}</td><td>${item.quantity}</td><td class="price-sm">${money(item.amount)}</td></tr>
  `).join('') : `<tr><td colspan="4" class="table-empty">没有明细</td></tr>`;
  const timeline = detail.status_changes.length ? detail.status_changes.map((change) => `
    <div class="timeline-item"><div class="timeline-dot"></div><div><div class="timeline-title">${escapeHtml(change.to_status)}</div><div class="timeline-meta">${formatTime(change.changed_at, true)} · ${escapeHtml(change.operator_name)}${change.reason ? ` · ${escapeHtml(change.reason)}` : ''}</div></div></div>
  `).join('') : '<p class="muted">暂无状态轨迹</p>';
  const delivery = detail.delivery ? `
    <div class="summary-row"><span>任务状态</span><span>${badge(detail.delivery.status)}</span></div>
    <div class="summary-row"><span>骑手</span><span>${escapeHtml(detail.courier ? detail.courier.name : '待分配')}</span></div>
    <div class="summary-row"><span>距离</span><span>${Number(detail.delivery.distance_km || 0).toFixed(2)} km</span></div>
  ` : '<p class="muted">尚未创建配送任务</p>';
  openModal(
    `订单详情 · ${order.order_no}`,
    `
      <div class="between mb-12"><div>${badge(order.status)} ${badge(order.payment_status)}</div><div class="price">${money(order.total_amount)}</div></div>
      <div class="grid grid-2 mb-12">
        <div class="muted small">店铺<br><strong style="color:var(--text)">${escapeHtml(order.store_name || '')}</strong></div>
        <div class="muted small">下单时间<br><strong style="color:var(--text)">${formatTime(order.created_at, true)}</strong></div>
        <div class="muted small">收货人<br><strong style="color:var(--text)">${escapeHtml(order.contact_snapshot)} ${escapeHtml(order.phone_snapshot)}</strong></div>
        <div class="muted small">地址<br><strong style="color:var(--text)">${escapeHtml(order.address_snapshot)}</strong></div>
      </div>
      ${order.remark ? `<p class="muted small">备注：${escapeHtml(order.remark)}</p>` : ''}
      <div class="card card-pad mt-12"><div class="section-title">菜品明细</div><div class="table-wrap" style="border:0"><table><thead><tr><th>菜品</th><th>单价</th><th>数量</th><th>金额</th></tr></thead><tbody>${items}</tbody></table></div></div>
      <div class="grid grid-2 mt-12">
        <div class="card card-pad"><div class="section-title">支付</div>
          ${detail.payment ? `<div class="summary-row"><span>渠道</span><span>${escapeHtml(detail.payment.channel)}</span></div><div class="summary-row"><span>状态</span><span>${badge(detail.payment.status)}</span></div><div class="summary-row"><span>支付时间</span><span>${formatTime(detail.payment.paid_at)}</span></div>` : '<p class="muted">无支付记录</p>'}
          ${detail.refund ? `<div class="summary-row"><span>退款</span><span>${badge(detail.refund.status)} ${money(detail.refund.amount)}</span></div>` : ''}
        </div>
        <div class="card card-pad"><div class="section-title">配送</div>${delivery}</div>
      </div>
      <div class="card card-pad mt-12"><div class="section-title">状态时间线</div><div class="timeline">${timeline}</div></div>
    `,
    { wide: true },
  );
}

/* ------------------------------------------------------------------ */
/* 弹窗表单                                                            */
/* ------------------------------------------------------------------ */

function openAddressEditor(address = null) {
  const item = address || {};
  openModal(
    address ? '编辑收货地址' : '新增收货地址',
    `<input type="hidden" name="address_id" value="${escapeHtml(item.address_id || '')}">
     <div class="grid grid-2">
       <div class="form-field"><label>联系人</label><input class="input" name="contact" value="${escapeHtml(item.contact || '')}" required></div>
       <div class="form-field"><label>电话</label><input class="input" name="phone" value="${escapeHtml(item.phone || '')}" required></div>
     </div>
     <div class="form-field"><label>详细地址</label><input class="input" name="detail" value="${escapeHtml(item.detail || '')}" required></div>
     <div class="grid grid-2">
       <div class="form-field"><label>区域编码</label><input class="input" name="region" value="${escapeHtml(item.region_code || '朝阳区')}" required></div>
       <div class="form-field"><label>经度</label><input class="input" type="number" step="0.0001" name="longitude" value="${item.longitude ?? 116.3975}"></div>
       <div class="form-field"><label>纬度</label><input class="input" type="number" step="0.0001" name="latitude" value="${item.latitude ?? 39.9088}"></div>
     </div>
     <label class="flex"><input type="checkbox" name="is_default" ${checked(item.is_default)}> 设为默认地址</label>`,
    {
      submitText: '保存地址',
      onSubmit: async (form) => {
        const payload = [
          state.user.user_id,
          String(form.get('contact') || '').trim(),
          String(form.get('phone') || '').trim(),
          String(form.get('detail') || '').trim(),
          String(form.get('region') || '').trim(),
          Number(form.get('longitude') || 0),
          Number(form.get('latitude') || 0),
          form.get('is_default') === 'on',
        ];
        if (form.get('address_id')) {
          await rpc('account', 'update_address', [
            state.user.user_id,
            form.get('address_id'),
            ...payload.slice(1),
          ]);
        } else {
          await rpc('account', 'add_address', payload);
        }
        closeModal();
        toast('地址已保存', 'success');
        await loadCustomerCart();
      },
    },
  );
}

function openDishEditor(dish = null) {
  const store = state.merchantStore;
  const categories = state.merchantCategories;
  if (!store) {
    toast('店铺信息未加载', 'error');
    return;
  }
  const categoryOptions = categories.map((category) => `<option value="${escapeHtml(category.category_id)}" ${selected(dish ? dish.category_id : '', category.category_id)}>${escapeHtml(category.name)}</option>`).join('');
  openModal(
    dish ? '编辑菜品' : '新增菜品',
    `<input type="hidden" name="dish_id" value="${escapeHtml(dish ? dish.dish_id : '')}">
     <div class="form-field"><label>菜品名称 最多${DISH_NAME_MAX_TEXT}个字</label><input class="input" name="name" maxlength="${DISH_NAME_MAX}" value="${escapeHtml(dish ? dish.name : '')}" required></div>
     <div class="grid grid-2">
       <div class="form-field"><label>分类</label><select class="select" name="category_id">${categoryOptions}</select></div>
       <div class="form-field"><label>单价（元）</label><input class="input" name="price" type="number" min="0.01" step="0.01" value="${moneyYuan(dish ? dish.price : null)}" required></div>
       <div class="form-field"><label>上架状态</label><select class="select" name="shelf"><option ${selected(dish ? dish.shelf_status : '已上架', '已上架')}>已上架</option><option ${selected(dish ? dish.shelf_status : '已上架', '已下架')}>已下架</option></select></div>
     </div>
     <div class="form-field"><label>菜品描述</label><textarea class="textarea" name="description">${escapeHtml(dish ? dish.description || '' : '')}</textarea></div>
     <div class="form-field">
       <label>菜品图片</label>
       <div class="dish-image-preview-wrap">
         <img id="dish-image-preview" class="dish-image-preview" alt="菜品图片预览"${dish && dish.image_url ? ` src="${escapeHtml(dish.image_url)}"` : ' hidden'}>
         <div id="dish-image-empty" class="dish-image-empty"${dish && dish.image_url ? ' hidden' : ''}>暂无图片</div>
       </div>
       <input type="hidden" name="image_url" id="dish-image-value" value="${escapeHtml(dish ? dish.image_url || '' : '')}">
       <input class="input" id="dish-image-url" placeholder="粘贴图片链接，例如 https://..." value="${escapeHtml(dish && dish.image_url && !dish.image_url.startsWith('data:') ? dish.image_url : '')}">
       <div class="flex mt-12">
         <input type="file" id="dish-image-file" accept="image/*">
         <button type="button" class="btn btn-sm" id="dish-image-clear">清除图片</button>
       </div>
       <div class="muted small mt-12">支持图片链接，或选择本地图片（不超过 500KB）</div>
     </div>`,
    {
      submitText: '保存菜品',
      onSubmit: async (form) => {
        const name = String(form.get('name') || '').trim();
        if (!name) {
          toast('请填写菜品名称', 'error');
          return;
        }
        if (name.length > DISH_NAME_MAX) {
          toast(`菜品名称最多${DISH_NAME_MAX_TEXT}个字`, 'error');
          return;
        }
        const price = Math.round(Number(form.get('price') || 0) * 100);
        await rpc('catalog', 'save_dish', [
          USER,
          store.store_id,
          String(form.get('category_id') || ''),
          name,
          moneyArg(price),
          String(form.get('description') || '').trim(),
          enumArg('ShelfStatus', String(form.get('shelf') || '已上架')),
          form.get('dish_id') || null,
          String(form.get('image_url') || '').trim(),
        ]);
        closeModal();
        toast('菜品已保存', 'success');
        await loadMerchantDishes();
      },
    },
  );
  const valueInput = document.getElementById('dish-image-value');
  const urlInput = document.getElementById('dish-image-url');
  const fileInput = document.getElementById('dish-image-file');
  const preview = document.getElementById('dish-image-preview');
  const empty = document.getElementById('dish-image-empty');
  const clearButton = document.getElementById('dish-image-clear');
  const renderPreview = () => {
    const url = String(valueInput.value || '').trim();
    if (!url) {
      preview.hidden = true;
      preview.removeAttribute('src');
      empty.hidden = false;
      empty.textContent = '暂无图片';
      return;
    }
    empty.hidden = true;
    preview.hidden = false;
    preview.onerror = () => {
      preview.hidden = true;
      empty.hidden = false;
      empty.textContent = '图片无法加载';
    };
    preview.src = url;
  };
  if (valueInput && urlInput && fileInput && preview && empty && clearButton) {
    urlInput.addEventListener('input', () => {
      valueInput.value = urlInput.value.trim();
      renderPreview();
    });
    fileInput.addEventListener('change', () => {
      const file = fileInput.files && fileInput.files[0];
      if (!file) return;
      if (!file.type.startsWith('image/')) {
        toast('请选择图片文件', 'error');
        fileInput.value = '';
        return;
      }
      if (file.size > 500 * 1024) {
        toast('图片不能超过 500KB', 'error');
        fileInput.value = '';
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        valueInput.value = String(reader.result || '');
        urlInput.value = '';
        renderPreview();
      };
      reader.readAsDataURL(file);
    });
    clearButton.addEventListener('click', () => {
      valueInput.value = '';
      urlInput.value = '';
      fileInput.value = '';
      renderPreview();
    });
    renderPreview();
  }
}

async function openReadyOrder(orderNo) {
  const couriers = await rpc('catalog', 'list_couriers');
  state.merchantCouriers = couriers;
  openModal(
    `出餐并安排配送 · ${orderNo}`,
    `<div class="form-field"><label>配送方式</label><select class="select" name="method"><option value="抢单">开放抢单</option><option value="商家指派">指派骑手</option></select></div>
     <div class="form-field" id="courier-field" style="display:none"><label>指派骑手</label><select class="select" name="courier_id">${couriers.map((courier) => `<option value="${escapeHtml(courier.user_id)}">${escapeHtml(courier.name)}</option>`).join('')}</select></div>`,
    {
      submitText: '确认出餐',
      onSubmit: async (form) => {
        const method = String(form.get('method') || '抢单');
        await rpc('order', 'mark_ready', [
          USER,
          orderNo,
          enumArg('AllocationMethod', method),
          method === '抢单' ? null : String(form.get('courier_id') || ''),
        ]);
        closeModal();
        toast('已出餐并创建配送任务', 'success');
        await loadMerchantOrders();
      },
    },
  );
  const methodSelect = document.querySelector('#modal-form select[name="method"]');
  const courierField = document.getElementById('courier-field');
  const syncCourierField = () => {
    if (!methodSelect || !courierField) return;
    courierField.style.display = methodSelect.value === '抢单' ? 'none' : '';
  };
  if (methodSelect) {
    methodSelect.addEventListener('change', syncCourierField);
    syncCourierField();
  }
}

function openRangeEditor() {
  const store = state.merchantStore;
  if (!store) return;
  openModal(
    '新增配送范围',
    `<div class="form-field"><label>区域</label><input class="input" name="region" value="${escapeHtml(store.region_code)}" required></div>
     <div class="form-field"><label>片区</label><input class="input" name="area" value="${escapeHtml(store.area_name || '')}" required></div>
     <div class="form-field"><label>最大距离（km）</label><input class="input" name="distance" type="number" min="0.1" max="50" step="0.1" value="5" required></div>`,
    {
      submitText: '保存范围',
      onSubmit: async (form) => {
        await rpc('catalog', 'add_range', [
          USER,
          store.store_id,
          String(form.get('region') || '').trim(),
          String(form.get('area') || '').trim(),
          Number(form.get('distance') || 0),
        ]);
        closeModal();
        toast('配送范围已新增', 'success');
        await loadMerchantStore();
      },
    },
  );
}

async function openTaskFailure(orderNo) {
  openModal(
    `登记配送失败 · ${orderNo}`,
    `<div class="form-field"><label>失败原因</label><textarea class="textarea" name="reason" required placeholder="例如：联系不上顾客"></textarea></div>
     <div class="form-field"><label>处理方式</label><select class="select" name="action"><option value="重新派单">重新派单</option><option value="取消并退款">取消并退款</option></select></div>`,
    {
      submitText: '提交',
      onSubmit: async (form) => {
        const reason = String(form.get('reason') || '').trim();
        if (!reason) {
          toast('请填写失败原因', 'error');
          return;
        }
        await rpc('delivery', 'fail', [USER, orderNo, reason, enumArg('RefundAction', String(form.get('action') || '重新派单'))]);
        closeModal();
        toast('配送失败已登记', 'success');
        await loadCourierTasks();
      },
    },
  );
}

/* ------------------------------------------------------------------ */
/* 交互分发                                                            */
/* ------------------------------------------------------------------ */

const ACTIONS = {
  'select-role': (data) => {
    state.loginRole = data.role;
    document.querySelectorAll('.role-option').forEach((node) => node.classList.toggle('active', node.dataset.role === data.role));
    const account = document.getElementById('login-account');
    if (account) account.value = (DEMO_ACCOUNTS[data.role] || [''])[0];
  },
  'demo-account': (data) => {
    state.loginRole = data.role;
    document.querySelectorAll('.role-option').forEach((node) => node.classList.toggle('active', node.dataset.role === data.role));
    const account = document.getElementById('login-account');
    const password = document.getElementById('login-password');
    if (account) account.value = data.account;
    if (password) password.value = DEMO_PASSWORD;
  },
  'auth-register': () => {
    state.authView = 'register';
    renderLogin();
  },
  'auth-apply': () => {
    state.authView = 'apply';
    renderLogin();
  },
  'auth-login': () => {
    state.authView = 'login';
    renderLogin();
  },
  'logout': async () => { await logout(); },
  'open-store': async (data) => {
    state.menu.keyword = '';
    state.menu.categoryId = '';
    state.menu.sort = 'default';
    location.hash = `menu/${data.id}`;
  },
  'back-stores': async () => {
    location.hash = 'menu';
  },
  'reset-stores': async () => {
    state.menu.storeKeyword = '';
    await loadCustomerMenu();
  },
  'reset-menu': async () => {
    state.menu.keyword = '';
    state.menu.categoryId = '';
    state.menu.sort = 'default';
    await loadCustomerMenu();
  },
  'dish-detail': async (data) => {
    const dish = state.menuDishes.find((item) => item.dish_id === data.id);
    if (!dish) return;
    openModal(
      dish.name,
      `${dish.image_url ? `<img class="dish-detail-image" src="${escapeHtml(dish.image_url)}" alt="${escapeHtml(dish.name)}" onerror="this.remove()">` : ''}
       <div class="between mb-12"><div>${badge(availabilityText(dish))}</div><div class="price">${money(dish.price)}</div></div>
       <p class="muted">${escapeHtml(dish.store_name || '')} · ${escapeHtml(dish.category_name || '')}</p>
       <p class="mt-12">${escapeHtml(dish.description || '暂无描述')}</p>
       <div class="muted small mt-16">销量<br><strong style="color:var(--text)">${dish.sales}</strong></div>`,
    );
  },
  'add-dish': async (data) => {
    const cart = await rpc('cart', 'add_dish', [state.user.user_id, data.id, 1]);
    state.selectedCartId = cart.cart_id;
    toast('已加入购物车', 'success');
  },
  'select-cart': async (data) => {
    state.selectedCartId = data.id;
    await loadCustomerCart();
  },
  'select-address': async (data) => {
    state.selectedAddressId = data.id;
    await loadCustomerCart();
  },
  'new-address': () => openAddressEditor(null),
  'edit-address': (data) => {
    const address = state.addresses.find((item) => item.address_id === data.id);
    if (address) openAddressEditor(address);
  },
  'delete-address': async (data) => {
    if (!window.confirm('确定删除这个收货地址吗？')) return;
    await rpc('account', 'delete_address', [state.user.user_id, data.id]);
    toast('地址已删除', 'success');
    await loadCustomerCart();
  },
  'default-address': async (data) => {
    await rpc('account', 'set_default', [state.user.user_id, data.id]);
    toast('已设为默认地址', 'success');
    await loadCustomerCart();
  },
  'cart-plus': async (data) => {
    await rpc('cart', 'set_quantity', [state.user.user_id, data.cart, data.dish, Number(data.qty) + 1]);
    await loadCustomerCart();
  },
  'cart-minus': async (data) => {
    const next = Number(data.qty) - 1;
    if (next <= 0) await rpc('cart', 'remove_item', [state.user.user_id, data.cart, data.dish]);
    else await rpc('cart', 'set_quantity', [state.user.user_id, data.cart, data.dish, next]);
    await loadCustomerCart();
  },
  'remove-cart-item': async (data) => {
    await rpc('cart', 'remove_item', [state.user.user_id, data.cart, data.dish]);
    await loadCustomerCart();
  },
  'clear-cart': async (data) => {
    if (!window.confirm('确定清空这个购物车吗？')) return;
    await rpc('cart', 'clear', [state.user.user_id, data.cart]);
    await loadCustomerCart();
  },
  'place-order': async (data) => {
    if (!data.cart) return;
    const channel = document.getElementById('pay-channel')?.value || '微信支付';
    const remark = document.getElementById('order-remark')?.value || '';
    await rpc('order', 'place_order', [USER, data.cart, state.selectedAddressId, remark, channel, true]);
    toast('下单成功，等待商家接单', 'success');
    state.selectedCartId = null;
    location.hash = 'orders';
    await renderCurrentView();
  },
  'order-detail': async (data) => showOrderDetail(data.order),
  'pay-order': async (data) => {
    openModal(
      '支付订单',
      `<div class="form-field"><label>支付方式</label><select class="select" name="channel"><option>微信支付</option><option>支付宝</option><option>银行卡</option></select></div>`,
      {
        submitText: '确认支付',
        onSubmit: async (form) => {
          await rpc('order', 'pay_order', [USER, data.order, String(form.get('channel') || '微信支付')]);
          closeModal();
          toast('支付成功', 'success');
          await loadCustomerOrders();
        },
      },
    );
  },
  'cancel-order': async (data) => {
    const reason = await promptText('取消订单', '取消原因', '不想要了');
    if (reason === null) return;
    await rpc('order', 'cancel_order', [USER, data.order, reason]);
    toast('订单已取消', 'success');
    await loadCustomerOrders();
  },
  'accept-order': async (data) => {
    await rpc('order', 'accept_order', [USER, data.order]);
    toast('已接单', 'success');
    await loadMerchantOrders();
  },
  'reject-order': async (data) => {
    const reason = await promptText('拒单', '拒单原因', '菜品售罄');
    if (reason === null) return;
    await rpc('order', 'reject_order', [USER, data.order, reason]);
    toast('已拒单并退款', 'success');
    await loadMerchantOrders();
  },
  'ready-order': async (data) => openReadyOrder(data.order),
  'dish-new': () => openDishEditor(null),
  'dish-edit': (data) => {
    const dish = state.merchantDishes.find((item) => item.dish_id === data.id);
    if (dish) openDishEditor(dish);
  },
  'dish-shelf': async (data) => {
    await rpc('catalog', 'set_dish_shelf', [USER, data.id, enumArg('ShelfStatus', data.value)]);
    toast('上架状态已更新', 'success');
    await loadMerchantDishes();
  },
  'dish-soldout': async (data) => {
    await rpc('catalog', 'set_dish_sold_out', [USER, data.id, data.value === '1']);
    toast('售罄状态已更新', 'success');
    await loadMerchantDishes();
  },
  'dish-delete': async (data) => {
    const dish = state.merchantDishes.find((item) => item.dish_id === data.id);
    if (!dish) return;
    const confirmed = window.confirm(`确认删除菜品「${dish.name}」？\n删除后会从菜单和顾客购物车中移除，历史订单不受影响。`);
    if (!confirmed) return;
    await rpc('catalog', 'delete_dish', [USER, data.id]);
    toast('菜品已删除', 'success');
    await loadMerchantDishes();
  },
  'add-range': () => openRangeEditor(),
  'delete-range': async (data) => {
    if (!window.confirm('确定删除这个配送范围吗？')) return;
    await rpc('catalog', 'delete_range', [USER, state.merchantStore.store_id, data.id]);
    toast('配送范围已删除', 'success');
    await loadMerchantStore();
  },
  'grab-task': async (data) => {
    if (!window.confirm(`确认抢单 ${data.order} 吗？`)) return;
    await rpc('delivery', 'grab', [USER, data.order]);
    toast('抢单成功，请及时取餐', 'success');
    await loadCourierHall();
  },
  'pickup-task': async (data) => {
    await rpc('delivery', 'pickup', [USER, data.order]);
    toast('已确认取餐', 'success');
    await loadCourierTasks();
  },
  'deliver-task': async (data) => {
    if (!window.confirm('确认已经送达吗？')) return;
    await rpc('delivery', 'deliver', [USER, data.order]);
    toast('订单已送达', 'success');
    await loadCourierTasks();
  },
  'fail-task': (data) => openTaskFailure(data.order),
  'supervise-store': async (data) => {
    const reason = await promptText(`处置店铺 · ${data.value}`, '处置原因', '');
    if (reason === null) return;
    await rpc('admin', 'supervise_store', [USER, data.id, enumArg('SupervisionAction', data.value), reason]);
    toast('店铺处置完成', 'success');
    await loadAdminSupervision();
  },
  'supervise-dish': async (data) => {
    const reason = await promptText(`菜品处置 · ${data.value}`, '处置原因', '');
    if (reason === null) return;
    await rpc('admin', 'supervise_dish', [USER, data.id, enumArg('DishSupervisionAction', data.value), reason]);
    toast('菜品处置完成', 'success');
    await loadAdminSupervision();
  },
  'admin-store-dishes': (data) => {
    location.hash = `supervision/${data.id}`;
  },
  'admin-store-back': () => {
    location.hash = 'supervision';
  },
  'account-request-approve': async (data) => {
    const item = state.adminAccountRequests.find((request) => request.request_id === data.id);
    if (!item) return;
    if (!window.confirm(`确认通过账号「${item.account}」的申请？`)) return;
    const user = await rpc('registration', 'approve_request', [USER, data.id]);
    toast(`账号 ${user.account} 已创建`, 'success');
    await loadAdminAccounts();
  },
  'account-request-reject': async (data) => {
    const item = state.adminAccountRequests.find((request) => request.request_id === data.id);
    if (!item) return;
    const reason = await promptText(`拒绝账号申请 · ${item.account}`, '拒绝原因', '');
    if (reason === null) return;
    if (!reason.trim()) {
      toast('请填写拒绝原因', 'error');
      return;
    }
    await rpc('registration', 'reject_request', [USER, data.id, reason.trim()]);
    toast('申请已拒绝', 'success');
    await loadAdminAccounts();
  },
  'user-deactivate': async (data) => {
    const item = state.adminUsers.find((row) => row.user_id === data.id);
    if (!item) return;
    const reason = await promptText(`注销账号 · ${item.account}`, '注销原因', '');
    if (reason === null) return;
    if (!reason.trim()) {
      toast('请填写注销原因', 'error');
      return;
    }
    await rpc('admin', 'deactivate_user', [USER, data.id, reason.trim()]);
    toast(`账号 ${item.account} 已注销`, 'success');
    await loadAdminAccounts();
  },
  'user-reactivate': async (data) => {
    const item = state.adminUsers.find((row) => row.user_id === data.id);
    if (!item) return;
    if (!window.confirm(`确认恢复账号「${item.account}」？`)) return;
    await rpc('admin', 'reactivate_user', [USER, data.id]);
    toast(`账号 ${item.account} 已恢复`, 'success');
    await loadAdminAccounts();
  },
  'approval-approve': async (data) => {
    const item = state.adminApprovals.find((row) => row.request_id === data.id);
    if (!item) return;
    if (!window.confirm(`确认通过${item.target_type}「${item.target_name}」的资料变更？`)) return;
    await rpc('approval', 'approve_request', [USER, data.id]);
    toast('资料变更已通过', 'success');
    await loadAdminApprovals();
  },
  'approval-reject': async (data) => {
    const item = state.adminApprovals.find((row) => row.request_id === data.id);
    if (!item) return;
    const reason = await promptText(`驳回${item.target_type}资料变更 · ${item.target_name}`, '驳回原因', '');
    if (reason === null) return;
    if (!reason.trim()) {
      toast('请填写驳回原因', 'error');
      return;
    }
    await rpc('approval', 'reject_request', [USER, data.id, reason.trim()]);
    toast('资料变更已驳回', 'success');
    await loadAdminApprovals();
  },
};

const FORMS = {
  'store-filter': async (form) => {
    state.menu.storeKeyword = String(form.get('keyword') || '').trim();
    await loadCustomerMenu();
  },
  'store-menu-filter': async (form) => {
    state.menu.keyword = String(form.get('keyword') || '').trim();
    state.menu.categoryId = String(form.get('category') || '');
    state.menu.sort = String(form.get('sort') || 'default');
    await loadCustomerMenu();
  },
  'customer-orders-filter': async (form) => {
    state.customerOrders.keyword = String(form.get('keyword') || '').trim();
    state.customerOrders.status = String(form.get('status') || '');
    state.customerOrders.from = String(form.get('from') || '');
    state.customerOrders.to = String(form.get('to') || '');
    await loadCustomerOrders();
  },
  'store-save': async (form, node) => {
    const storeId = node.dataset.store;
    await rpc('approval', 'submit_store_change', [
      USER,
      storeId,
      String(form.get('name') || '').trim(),
      String(form.get('hours') || '').trim(),
      String(form.get('contact') || '').trim(),
      String(form.get('address') || '').trim(),
      String(form.get('region') || '').trim(),
      String(form.get('area') || '').trim(),
      Number(form.get('longitude') || 0),
      Number(form.get('latitude') || 0),
      String(form.get('description') || '').trim(),
    ]);
    toast('已提交，等待平台管理员审核', 'success');
    await loadMerchantStore();
    await refreshStoreSwitcher();
  },
  'courier-profile-save': async (form) => {
    await rpc('approval', 'submit_courier_change', [
      USER,
      String(form.get('name') || '').trim(),
      String(form.get('phone') || '').trim(),
    ]);
    toast('已提交，等待平台管理员审核', 'success');
    await loadCourierProfile();
  },
  'store-status': async (form, node) => {
    await rpc('catalog', 'set_business_status', [USER, node.dataset.store, enumArg('BusinessStatus', String(form.get('status') || '营业中'))]);
    toast('营业状态已更新', 'success');
    await loadMerchantStore();
  },
  'merchant-orders-filter': async (form) => {
    state.merchantOrders.keyword = String(form.get('keyword') || '').trim();
    state.merchantOrders.status = String(form.get('status') || '');
    await loadMerchantOrders();
  },
  'hall-filter': async (form) => {
    state.hall.area = String(form.get('area') || '');
    state.hall.sort = String(form.get('sort') || 'distance');
    await loadCourierHall();
  },
  'task-filter': async (form) => {
    state.taskFilter = String(form.get('status') || '');
    await loadCourierTasks();
  },
  'account-request-create': async (form) => {
    const password = String(form.get('password') || '');
    if (password.length < 6) {
      toast('密码至少 6 位', 'error');
      return;
    }
    const user = await rpc('registration', 'create_admin_account', [
      USER,
      String(form.get('account') || '').trim(),
      password,
      String(form.get('name') || '').trim(),
      String(form.get('phone') || '').trim(),
    ]);
    toast(`管理员账号 ${user.account} 已创建`, 'success');
    await loadAdminAccounts();
  },
  'admin-user-filter': async (form) => {
    state.admin.userKeyword = String(form.get('keyword') || '').trim();
    state.admin.userRole = String(form.get('role') || '');
    await loadAdminAccounts();
  },
  'admin-supervision-filter': async (form) => {
    state.admin.storeKeyword = String(form.get('store_keyword') || '').trim();
    await loadAdminSupervision();
  },
  'admin-store-dishes-filter': async (form) => {
    state.admin.dishKeyword = String(form.get('dish_keyword') || '').trim();
    state.admin.shelf = String(form.get('shelf') || '');
    await loadAdminSupervision();
  },
  'admin-audit-filter': async (form) => {
    state.audit.keyword = String(form.get('keyword') || '').trim();
    state.audit.status = String(form.get('status') || '');
    state.audit.from = String(form.get('from') || '');
    state.audit.to = String(form.get('to') || '');
    await loadAdminAudit();
  },
  'admin-stats-filter': async (form) => {
    state.stats.from = String(form.get('from') || '');
    state.stats.to = String(form.get('to') || '');
    await loadAdminStats();
  },
};

const VIEW_RENDERERS = {
  '顾客': { menu: loadCustomerMenu, cart: loadCustomerCart, orders: loadCustomerOrders },
  '商家': { store: loadMerchantStore, dishes: loadMerchantDishes, orders: loadMerchantOrders },
  '配送人员': { hall: loadCourierHall, tasks: loadCourierTasks, profile: loadCourierProfile },
  '平台管理员': { accounts: loadAdminAccounts, approvals: loadAdminApprovals, supervision: loadAdminSupervision, audit: loadAdminAudit, stats: loadAdminStats },
};

/* ------------------------------------------------------------------ */
/* 事件与启动                                                          */
/* ------------------------------------------------------------------ */

document.addEventListener('click', (event) => {
  const closeTrigger = event.target.closest('[data-close]');
  if (closeTrigger) {
    event.preventDefault();
    closeModal();
    return;
  }
  const trigger = event.target.closest('[data-action]');
  if (!trigger) return;
  event.preventDefault();
  const action = trigger.dataset.action;
  const handler = ACTIONS[action];
  if (!handler) return;
  Promise.resolve(handler(trigger.dataset, trigger)).catch(handleError);
});

document.addEventListener('submit', (event) => {
  const form = event.target.closest('form[data-form]');
  if (!form) return;
  event.preventDefault();
  const handler = FORMS[form.dataset.form];
  if (!handler) return;
  const submit = form.querySelector('button[type="submit"]');
  if (submit) submit.disabled = true;
  Promise.resolve(handler(new FormData(form), form))
    .catch(handleError)
    .finally(() => { if (submit) submit.disabled = false; });
});

document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && modalRoot.innerHTML) closeModal();
});

document.addEventListener('change', (event) => {
  const target = event.target;
  if (!target) return;
  if (target.id === 'merchant-store-select') {
    const store = state.merchantStores.find((item) => item.store_id === target.value);
    if (!store) return;
    state.merchantStore = store;
    void renderCurrentView();
    return;
  }
  const hallFilter = target.closest('form[data-form="hall-filter"]');
  if (hallFilter && (target.name === 'area' || target.name === 'sort')) {
    hallFilter.requestSubmit();
  }
});

window.addEventListener('hashchange', () => {
  if (state.user) renderCurrentView();
});

async function boot() {
  if (!restoreSession()) {
    renderLogin();
    return;
  }
  try {
    await rpc('catalog', 'list_stores');
    state.nav = NAV[state.user.role] || [];
    state.current = getCurrentView();
    renderShell();
  } catch (error) {
    clearSession();
    renderLogin();
    if (error.type !== 'AuthenticationError') handleError(error);
  }
}

boot();
