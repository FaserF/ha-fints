const state = {
  data: null,
  historyDays: 30,
  charts: {},
};

const eur = (v) =>
  new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(Number(v || 0));

const pct = (v) => `${Number(v || 0) >= 0 ? '+' : ''}${Number(v || 0).toFixed(2)}%`;

function showToast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.style.display = 'block';
  setTimeout(() => { el.style.display = 'none'; }, 3200);
}

async function apiGet(action) {
  const res = await fetch(`./api.php?action=${encodeURIComponent(action)}`);
  return res.json();
}

async function apiPost(action, body) {
  const res = await fetch(`./api.php?action=${encodeURIComponent(action)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  return res.json();
}

function setTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  localStorage.setItem('wealth_hub_theme', theme);
}

function renderStatus(data) {
  const ha = document.getElementById('status-ha');
  const db = document.getElementById('status-db');
  ha.textContent = data.ha_connected ? 'HA: Connected' : 'HA: Disconnected';
  ha.className = `status-pill ${data.ha_connected ? 'ok' : 'warn'}`;
  db.textContent = data.mariadb_connected ? 'MariaDB: Connected' : 'MariaDB: Not Configured';
  db.className = `status-pill ${data.mariadb_connected ? 'ok' : 'warn'}`;
  document.getElementById('last-sync').textContent = `Updated ${new Date().toLocaleTimeString()}`;
}

function renderDisabledBanner(data) {
  const container = document.getElementById('disabled-banner-container');
  const disabled = (data.disabled_entities || []).filter((e) => e.required || !e.enabled);
  const requiredMissing = disabled.filter((e) => e.required);
  const optionalDisabled = disabled.filter((e) => !e.required);

  if (requiredMissing.length === 0 && optionalDisabled.length === 0) {
    container.innerHTML = '';
    return;
  }

  let html = '';
  if (requiredMissing.length > 0) {
    html += `<div class="notice-banner">
      <strong>Required Home Assistant entities unavailable/disabled:</strong>
      ${requiredMissing.map((e) => `<code>${e.entity_id}</code>`).join(', ')}.
      Enable them in <em>Settings &rarr; Devices &amp; Services &rarr; FinTS</em>.
    </div>`;
  } else if (optionalDisabled.length > 0) {
    html += `<div class="notice-banner">
      <strong>Optional features available:</strong> Enable
      ${optionalDisabled.map((e) => `<code>${e.entity_id}</code> (${e.unlocks})`).join(' &bull; ')}
      in Home Assistant to show those metrics here.
    </div>`;
  }
  container.innerHTML = html;
}

function renderOverview(data) {
  const e = data.entities || {};
  const nw = e.aggregated_net_worth || {};
  const cash = e.total_cash || {};
  const depot = e.aggregated_depot || {};
  const sr = e.savings_rate_30d || {};
  const inf = e.inflation_adjusted || {};

  const kpis = [
    {
      label: 'Total Net Worth',
      value: nw.enabled ? eur(nw.state) : 'Entity Disabled',
      sub: inf.enabled ? `Real (inflation-adj.): ${eur(inf.state)}` : `Enable ${inf.entity_id} for real net worth`,
    },
    {
      label: 'Total Liquidity & Cash',
      value: cash.enabled ? eur(cash.state) : 'Entity Disabled',
      sub: `${(cash.attributes?.cash_accounts || []).length} cash accounts`,
    },
    {
      label: 'Total Depot Value',
      value: depot.enabled ? eur(depot.state) : 'Entity Disabled',
      sub: depot.enabled ? `Unrealized PnL: ${eur(depot.attributes?.unrealized_pnl)} (${pct(depot.attributes?.unrealized_pnl_percent)})` : '',
    },
    {
      label: 'Savings Rate (30d)',
      value: sr.enabled ? `${Number(sr.state || 0).toFixed(1)}%` : 'Entity Disabled',
      sub: e.net_cashflow_30d?.enabled ? `Net 30d: ${eur(e.net_cashflow_30d.state)}` : '',
    },
  ];

  document.getElementById('overview-kpis').innerHTML = kpis
    .map(
      (k) => `<div class="kpi-card">
        <div class="kpi-label">${k.label}</div>
        <div class="kpi-value">${k.value}</div>
        <div class="kpi-sub">${k.sub}</div>
      </div>`
    )
    .join('');

  renderNetWorthChart(data);
  renderAllocationChart(data);

  const byBroker = nw.attributes?.by_broker || {};
  document.getElementById('broker-breakdown').innerHTML =
    Object.entries(byBroker)
      .map(([name, val]) => `<div class="row-item"><span>${name}</span><strong>${eur(val)}</strong></div>`)
      .join('') || '<p class="subtitle">No broker positions available.</p>';

  const cashAccs = cash.attributes?.cash_accounts || [];
  document.getElementById('cash-breakdown').innerHTML =
    cashAccs
      .map(
        (a) => `<div class="row-item">
          <span>${a.name} <small class="badge">${a.broker}</small></span>
          <strong>${eur(a.balance)}</strong>
        </div>`
      )
      .join('') || '<p class="subtitle">No cash accounts available.</p>';
}

function renderNetWorthChart(data) {
  let snaps = data.snapshots || [];
  if (snaps.length === 0) {
    snaps = (data.entities?.aggregated_net_worth?.attributes?.daily_history_30d || []).map((s) => ({
      snapshot_date: s.date,
      net_worth: s.net_worth,
      total_cash: s.total_cash,
      total_depot: s.total_depot,
    }));
  }
  const sliced = snaps.slice(-state.historyDays);
  const ctx = document.getElementById('networth-chart');
  if (state.charts.nw) state.charts.nw.destroy();
  state.charts.nw = new Chart(ctx, {
    type: 'line',
    data: {
      labels: sliced.map((s) => s.snapshot_date),
      datasets: [
        { label: 'Net Worth', data: sliced.map((s) => Number(s.net_worth)), borderColor: '#6366f1', tension: 0.3, fill: false },
        { label: 'Depot', data: sliced.map((s) => Number(s.total_depot)), borderColor: '#10b981', tension: 0.3, fill: false },
        { label: 'Cash', data: sliced.map((s) => Number(s.total_cash)), borderColor: '#06b6d4', tension: 0.3, fill: false },
      ],
    },
    options: { responsive: true, maintainAspectRatio: false },
  });
}

function renderAllocationChart(data) {
  const e = data.entities || {};
  const vals = [
    Number(e.etfs_total?.state || 0),
    Number(e.stocks_total?.state || 0),
    Number(e.crypto_total?.state || 0),
    Number(e.total_cash?.state || 0),
  ];
  const ctx = document.getElementById('allocation-chart');
  if (state.charts.alloc) state.charts.alloc.destroy();
  state.charts.alloc = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels: ['ETFs', 'Stocks', 'Crypto', 'Cash'],
      datasets: [{ data: vals, backgroundColor: ['#6366f1', '#10b981', '#f59e0b', '#06b6d4'] }],
    },
    options: { responsive: true, maintainAspectRatio: false },
  });
}

function getAllPositions(data) {
  if (data.positions && data.positions.length > 0) return data.positions;
  const e = data.entities || {};
  return [
    ...(e.etfs_total?.attributes?.positions || []),
    ...(e.stocks_total?.attributes?.positions || []),
    ...(e.crypto_total?.attributes?.positions || []),
  ];
}

function renderPortfolio(data) {
  const e = data.entities || {};
  const top5 = e.top_stock?.attributes?.top_5 || [];
  const flop5 = e.flop_stock?.attributes?.flop_5 || [];

  const renderMoverList = (list) =>
    list
      .map(
        (m) => `<div class="row-item">
          <span>${m.name} <small class="badge">${m.broker}</small></span>
          <strong class="${Number(m.profit_loss_percent) >= 0 ? 'pos' : 'neg'}">${pct(m.profit_loss_percent)} (${eur(m.profit_loss)})</strong>
        </div>`
      )
      .join('') || '<p class="subtitle">No data yet.</p>';

  document.getElementById('top-movers').innerHTML = renderMoverList(top5);
  document.getElementById('flop-movers').innerHTML = renderMoverList(flop5);

  const positions = getAllPositions(data);
  const brokerSelect = document.getElementById('pos-broker');
  const currentBroker = brokerSelect.value;
  const brokers = [...new Set(positions.map((p) => p.broker).filter(Boolean))];
  brokerSelect.innerHTML = '<option value="">All Brokers</option>' + brokers.map((b) => `<option value="${b}">${b}</option>`).join('');
  brokerSelect.value = currentBroker;

  const q = document.getElementById('pos-search').value.toLowerCase();
  const cls = document.getElementById('pos-class').value;
  const filtered = positions.filter(
    (p) =>
      (!brokerSelect.value || p.broker === brokerSelect.value) &&
      (!cls || p.asset_class === cls) &&
      (!q || `${p.name} ${p.isin} ${p.ticker}`.toLowerCase().includes(q))
  );

  document.querySelector('#positions-table tbody').innerHTML = filtered
    .map(
      (p) => `<tr>
        <td><strong>${p.name}</strong><br><small class="subtitle">${p.isin || p.ticker || ''}</small></td>
        <td><span class="badge">${p.broker}</span></td>
        <td>${(p.asset_class || '').toUpperCase()}</td>
        <td>${Number(p.quantity || 0).toFixed(2)}</td>
        <td>${eur(p.market_value)}</td>
        <td>${eur(p.invested)}</td>
        <td class="${Number(p.profit_loss) >= 0 ? 'pos' : 'neg'}">${eur(p.profit_loss)}</td>
        <td class="${Number(p.profit_loss_percent) >= 0 ? 'pos' : 'neg'}">${pct(p.profit_loss_percent)}</td>
      </tr>`
    )
    .join('');
}

function renderCashflow(data) {
  const e = data.entities || {};
  const kpis = [
    { label: 'Income (30d)', value: e.income_30d?.enabled ? eur(e.income_30d.state) : 'Disabled' },
    { label: 'Expenses (30d)', value: e.expenses_30d?.enabled ? eur(e.expenses_30d.state) : 'Disabled' },
    { label: 'Net Cashflow (30d)', value: e.net_cashflow_30d?.enabled ? eur(e.net_cashflow_30d.state) : 'Disabled' },
    { label: 'Excluded Internal Transfers', value: e.expenses_30d?.attributes?.excluded_internal_transfers ?? 0 },
  ];
  document.getElementById('cashflow-kpis').innerHTML = kpis
    .map((k) => `<div class="kpi-card"><div class="kpi-label">${k.label}</div><div class="kpi-value">${k.value}</div></div>`)
    .join('');

  const byCat = e.expenses_30d?.attributes?.by_category || {};
  const ctx = document.getElementById('category-chart');
  if (state.charts.cat) state.charts.cat.destroy();
  state.charts.cat = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: Object.keys(byCat),
      datasets: [{ label: 'EUR', data: Object.values(byCat), backgroundColor: '#6366f1' }],
    },
    options: { responsive: true, maintainAspectRatio: false, indexAxis: 'y' },
  });

  const txs = (data.transactions && data.transactions.length > 0)
    ? data.transactions
    : (e.expenses_30d?.attributes?.recent_transactions || []).map((t) => ({
        tx_date: t.date,
        applicant_name: t.applicant_name,
        purpose: t.purpose,
        category: t.category || '—',
        amount: t.amount,
        is_internal: 0,
      }));

  const q = document.getElementById('tx-search').value.toLowerCase();
  const showInt = document.getElementById('tx-show-internal').checked;
  const filtered = txs.filter(
    (t) =>
      (showInt || !Number(t.is_internal)) &&
      (!q || `${t.applicant_name} ${t.purpose} ${t.category}`.toLowerCase().includes(q))
  );

  document.querySelector('#transactions-table tbody').innerHTML = filtered
    .map(
      (t) => `<tr>
        <td>${t.tx_date}</td>
        <td>${t.applicant_name || '—'}</td>
        <td>${(t.purpose || '').slice(0, 60)}</td>
        <td><span class="badge">${t.category || 'Other'}</span></td>
        <td class="${Number(t.amount) >= 0 ? 'pos' : 'neg'}">${eur(t.amount)}</td>
      </tr>`
    )
    .join('');
}

function renderBudgetsAndSubs(data) {
  const e = data.entities || {};
  const budgetEnt = e.budget_remaining || {};
  const buckets = budgetEnt.attributes?.buckets || {};
  const budgetsHtml = Object.entries(buckets).map(([cat, b]) => {
    const pctUsed = b.limit > 0 ? Math.min(100, (b.spent / b.limit) * 100) : 0;
    return `<div style="margin-bottom:12px;">
      <div class="row-item" style="border:none;padding:0;">
        <span><strong>${cat}</strong></span>
        <span>${eur(b.spent)} / ${eur(b.limit)}</span>
      </div>
      <div class="progress-bar"><div class="progress-fill ${b.spent > b.limit ? 'over' : ''}" style="width:${pctUsed}%"></div></div>
    </div>`;
  }).join('');

  document.getElementById('budgets-list').innerHTML = budgetEnt.enabled
    ? (budgetsHtml || '<p class="subtitle">No budgets configured yet. Add one below.</p>')
    : `<div class="notice-banner">Enable <code>${budgetEnt.entity_id}</code> in Home Assistant for live budget tracking.</div>`;

  const subEnt = e.subscriptions_cost || {};
  const subs = subEnt.attributes?.subscriptions || [];
  document.getElementById('subscriptions-list').innerHTML = subEnt.enabled
    ? (subs.map((s) => `<div class="row-item"><span>${s.name} <small class="badge">${s.cadence}</small></span><strong>${eur(s.monthly_cost)}/mo</strong></div>`).join('') || '<p class="subtitle">No recurring subscriptions detected yet.</p>')
    : `<div class="notice-banner">Enable <code>${subEnt.entity_id}</code> in Home Assistant to view detected recurring subscriptions.</div>`;
}

function renderAccountsAndRules(data) {
  const accounts = data.manual_accounts || [];
  document.getElementById('manual-accounts-list').innerHTML =
    accounts.map((a) => `<div class="row-item"><span>${a.name} <small class="badge">${a.account_type}</small></span><strong>${eur(a.balance)}</strong></div>`).join('') ||
    '<p class="subtitle">No manual accounts yet.</p>';

  const rules = data.rules || [];
  document.getElementById('rules-list').innerHTML =
    rules.map((r) => `<div class="row-item"><code>${r.pattern}</code><span>&rarr; ${r.category}</span></div>`).join('') ||
    '<p class="subtitle">Using built-in category rules.</p>';
}

function renderEntities(data) {
  const rows = Object.values(data.entities || {}).map((ent) => {
    const badge = ent.enabled
      ? '<span class="badge ok">Enabled</span>'
      : '<span class="badge disabled">Disabled</span>';
    return `<tr>
      <td>${badge}</td>
      <td>${ent.label}</td>
      <td><code>${ent.entity_id}</code></td>
      <td>${ent.enabled ? ent.state : '—'}</td>
      <td>${ent.enabled ? 'Active' : 'Enable in HA FinTS integration'}</td>
    </tr>`;
  });
  document.querySelector('#entities-table tbody').innerHTML = rows.join('');
}

function renderAll() {
  if (!state.data) return;
  renderStatus(state.data);
  renderDisabledBanner(state.data);
  renderOverview(state.data);
  renderPortfolio(state.data);
  renderCashflow(state.data);
  renderBudgetsAndSubs(state.data);
  renderAccountsAndRules(state.data);
  renderEntities(state.data);
}

async function loadData() {
  try {
    state.data = await apiGet('overview');
    renderAll();
  } catch (err) {
    showToast('Failed to load dashboard data');
  }
}

document.querySelectorAll('.nav-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.nav-btn').forEach((b) => b.classList.remove('active'));
    document.querySelectorAll('.tab-panel').forEach((p) => p.classList.remove('active'));
    btn.classList.add('active');
    const tab = btn.dataset.tab;
    document.getElementById(`tab-${tab}`).classList.add('active');
    document.getElementById('page-title').textContent = btn.textContent;
  });
});

document.querySelectorAll('#history-range .pill').forEach((btn) => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('#history-range .pill').forEach((b) => b.classList.remove('active'));
    btn.classList.add('active');
    state.historyDays = Number(btn.dataset.days);
    if (state.data) renderNetWorthChart(state.data);
  });
});

document.getElementById('theme-toggle').addEventListener('click', () => {
  const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
  setTheme(next);
});

document.getElementById('refresh-btn').addEventListener('click', loadData);
['pos-search', 'pos-broker', 'pos-class'].forEach((id) =>
  document.getElementById(id).addEventListener('input', () => state.data && renderPortfolio(state.data))
);
['tx-search', 'tx-show-internal'].forEach((id) =>
  document.getElementById(id).addEventListener('input', () => state.data && renderCashflow(state.data))
);

document.getElementById('budget-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const res = await apiPost('set_budget', {
    category: document.getElementById('budget-cat').value,
    monthly_limit: Number(document.getElementById('budget-limit').value),
  });
  showToast(res.ok ? 'Budget saved' : `Error: ${res.error}`);
  await loadData();
});

document.getElementById('manual-account-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const res = await apiPost('upsert_manual_account', {
    account_id: document.getElementById('ma-id').value,
    name: document.getElementById('ma-name').value,
    balance: Number(document.getElementById('ma-balance').value),
    account_type: document.getElementById('ma-type').value,
    iban: document.getElementById('ma-iban').value,
  });
  showToast(res.ok ? 'Manual account saved' : `Error: ${res.error}`);
  await loadData();
});

document.getElementById('import-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const res = await apiPost('import_transactions', {
    account_id: document.getElementById('imp-account').value,
    source_type: document.getElementById('imp-source').value,
    csv_content: document.getElementById('imp-content').value,
  });
  showToast(res.ok ? 'Transactions imported' : `Error: ${res.error}`);
  await loadData();
});

document.getElementById('rule-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const res = await apiPost('set_category_rule', {
    pattern: document.getElementById('rule-pattern').value,
    category: document.getElementById('rule-category').value,
  });
  showToast(res.ok ? 'Category rule saved' : `Error: ${res.error}`);
  await loadData();
});

document.getElementById('override-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const res = await apiPost('set_asset_override', {
    identifier: document.getElementById('ov-id').value,
    asset_class: document.getElementById('ov-class').value,
  });
  showToast(res.ok ? 'Asset override saved' : `Error: ${res.error}`);
  await loadData();
});

setTheme(localStorage.getItem('wealth_hub_theme') || 'dark');
loadData();
