// The server owns query plans. The client keeps a short per-workspace history
// of immutable snapshots so a question can branch from an earlier answer.
const $ = id => document.getElementById(id);
const ui = {spaces: [], history: new Map(), active: null, editing: false, pending: null};
const mobile = matchMedia('(max-width: 840px)');
const number = new Intl.NumberFormat('en-US', {maximumFractionDigits: 2});
const money = new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'});
const date = new Intl.DateTimeFormat('en-US', {
  month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC'
});

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function icon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  const use = document.createElementNS(ns, 'use');
  use.setAttribute('href', '#i-' + name);
  svg.setAttribute('aria-hidden', 'true');
  svg.append(use);
  return svg;
}

function action(text, click, symbol) {
  const button = node('button');
  button.type = 'button';
  if (symbol) button.append(icon(symbol));
  button.append(node('span', text));
  button.addEventListener('click', click);
  return button;
}

function workspace() {
  return ui.spaces.find(space => space.id === $('workspace').value);
}

function formatValue(value, unit, includeUnit = false) {
  if (value === null || value === undefined) return '—';
  if (unit === 'USD') return money.format(value);
  return number.format(value) + (includeUnit && unit ? ' ' + unit : '');
}

function change(current, previous) {
  if (previous == null || current == null) return '—';
  if (previous === 0) return current === 0 ? '0%' : '—';
  const percentage = (current - previous) / Math.abs(previous) * 100;
  return (percentage > 0 ? '+' : '') + number.format(percentage) + '%';
}

async function request(path, body, signal) {
  const response = await fetch('/api/' + path, {
    signal, cache: 'no-store',
    ...(body ? {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    } : {})
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not complete the request.');
  }
  return data;
}

function drawer(show) {
  const open = mobile.matches && show;
  $('sidebar').classList.toggle('open', open);
  $('sidebar').inert = mobile.matches && !open;
  $('page').inert = open;
  $('shade').hidden = !open;
  $('open-sidebar').setAttribute('aria-expanded', String(open));
  if (open) $('close-sidebar').focus();
}

function setExportMenu(open) {
  $('downloads').hidden = !open;
  $('export').setAttribute('aria-expanded', String(open));
}

function busy(controller = null) {
  ui.pending?.abort();
  ui.pending = controller;
  $('submit').disabled = Boolean(controller);
  $('prompt').disabled = Boolean(controller);
  $('ask').classList.toggle('busy', Boolean(controller));
  $('result').setAttribute('aria-busy', String(Boolean(controller)));
  $('edit').disabled = Boolean(controller);
  $('cancel').disabled = Boolean(controller);
}

function renderHistory() {
  const items = ui.history.get(workspace().id);
  const list = $('history');
  list.replaceChildren();
  if (!items.length) list.append(node('p', 'Your questions will appear here.'));
  for (const item of items) {
    const button = action(item.data.question, () => show(item), 'chat');
    if (item === ui.active) button.setAttribute('aria-current', 'true');
    button.title = item.data.question;
    list.append(button);
  }
}

function examples(space) {
  const questions = [...new Set([space.starter, ...space.examples])];
  const start = question => query(question, null);
  $('starters').replaceChildren(...questions.map(q => action(q, () => start(q), 'arrow')));
  $('samples').replaceChildren(...questions.slice(1, 4).map(q => action(q, () => start(q), 'arrow')));
  $('examples-panel').hidden = questions.length < 2;
}

function renderCatalog(space) {
  const panel = $('catalog-body');
  panel.replaceChildren(node('h3', space.name), node('p', space.description),
    node('p', 'Scope · ' + space.scope), node('h3', 'Metrics'));
  for (const metric of space.metrics) {
    panel.append(node('strong', metric.label), node('p', metric.definition));
  }
  panel.append(node('h3', 'Dimensions'));
  for (const dimension of space.dimensions) {
    panel.append(node('strong', dimension.label), node('p', dimension.values.join(' · ')));
  }
}

function switchSpace() {
  const space = workspace();
  $('workspace-name').textContent = space.name;
  $('as-of').textContent = 'As of ' + date.format(new Date(space.as_of));
  $('description').textContent = space.description;
  $('welcome-title').textContent = 'Explore ' + space.name;
  examples(space);
  renderCatalog(space);
  const recent = ui.history.get(space.id);
  show(recent[0] || null);
  if (ui.demo && !ui.model && !recent.length) query(space.starter, null);
}

function renderContext(data) {
  function badge(symbol, text) {
    const element = node('span');
    element.append(icon(symbol), node('span', text));
    return element;
  }
  $('context').replaceChildren(
    badge('calendar', data.period.label),
    badge('eye', data.scope),
    ...data.filters.map(filter => badge('filter', filter.label + ' · ' + filter.value))
  );
  $('changes').replaceChildren(...(data.changes || []).map(c => node('span', c)));
}

function renderMetric(data) {
  const unit = data.metric.unit;
  $('metric-label').textContent = data.metric.label +
    (data.group_by ? ' by ' + data.group_by.label.toLowerCase() : '');
  $('amount').textContent = formatValue(data.total, unit);
  if (unit && unit !== 'USD') $('amount').append(node('small', ' ' + unit));
  const delta = change(data.total, data.previous_total);
  $('diff').textContent = data.comparison && delta !== '—' ? delta : '';
  $('diff').classList.toggle('negative', data.previous_total > data.total);
  $('comparison').textContent = data.comparison
    ? 'Compared with ' + data.comparison.label + ' · ' + formatValue(data.previous_total, unit, true)
    : '';
  $('movement').textContent = data.movement || '';
  $('limit').textContent = data.limited
    ? 'Showing the top ' + data.rows.length + ' groups. Totals include all groups.'
    : '';
  $('definition').textContent = data.metric.definition;
}

// Every bar shares the same zero and scale, including comparison and negative values.
function renderChart(data) {
  const chart = $('chart');
  chart.replaceChildren();
  if (!data.rows.length) {
    chart.append(node('p', 'No matching records. Try another period or filter.', 'empty'));
    return;
  }
  const legend = node('div', undefined, 'legend');
  if (data.comparison) {
    legend.append(node('span', data.period.label), node('span', data.comparison.label, 'previous'));
    chart.append(legend);
  }
  const values = data.rows.flatMap(row => [row.value, row.previous ?? 0]);
  const low = Math.min(0, ...values), high = Math.max(0, ...values);
  const scale = 100 / (high - low || 1);
  const grid = node('div', undefined, 'bars');
  grid.style.setProperty('--zero', (-low * scale) + '%');

  function series(value, name, period) {
    const track = node('div', undefined, 'track ' + name);
    const bar = node('div', undefined, 'bar');
    bar.style.left = ((Math.min(0, value ?? 0) - low) * scale) + '%';
    bar.style.width = (Math.abs(value ?? 0) * scale) + '%';
    track.append(bar);
    const amount = node('span', formatValue(value, data.metric.unit), 'value ' + name);
    amount.title = period.label;
    grid.append(track, amount);
  }

  for (const row of data.rows) {
    const label = node('div', row.label || data.metric.label, 'bar-label');
    if (data.comparison) label.classList.add('double');
    grid.append(label);
    series(row.value, 'current', data.period);
    if (data.comparison) series(row.previous, 'previous', data.comparison);
  }
  if (data.comparison) grid.classList.add('paired');
  chart.append(grid);
}

function tabular(data) {
  const rows = [[data.group_by?.label || 'Metric', data.period.label]];
  if (data.comparison) rows[0].push(data.comparison.label, 'Change');
  for (const row of data.rows) {
    const cells = [row.label || data.metric.label, row.value];
    if (data.comparison) cells.push(row.previous, change(row.value, row.previous));
    rows.push(cells);
  }
  return rows;
}

function renderTable(data) {
  const table = node('table');
  const [header, ...body] = tabular(data);
  const tr = table.createTHead().insertRow();
  for (const heading of header) tr.append(node('th', heading));
  const tbody = table.createTBody();
  for (const cells of body) {
    const row = tbody.insertRow();
    cells.forEach((value, i) => {
      row.insertCell().textContent = i === 0 || i === 3 ? value : formatValue(value, data.metric.unit);
    });
  }
  $('table').replaceChildren(table);
  if (!body.length) $('table').append(node('p', 'No matching records.', 'empty'));
}

function view(mode) {
  for (const button of $('modes').children) {
    const selected = button.dataset.view === mode;
    button.setAttribute('aria-pressed', String(selected));
    $(button.dataset.view).hidden = !selected;
  }
}

function suggest(questions, parent) {
  $('suggestions').replaceChildren(...questions.map(q => action(q, () => query(q, parent))));
}

function compose(editing) {
  ui.editing = editing;
  const active = ui.active;
  $('cancel').hidden = !editing;
  $('prompt').placeholder = active ? 'Ask a follow-up question…' : 'Ask about ' + workspace().name + '…';
  $('prompt').value = editing ? active.data.question : '';
  $('parent').textContent = editing
    ? 'Editing creates a separate result.'
    : active ? 'Follow-ups use the current result.' : 'Starting a new analysis.';
  suggest(editing ? [] : active?.data.suggestions || []);
  $('status').replaceChildren();
}

function show(item) {
  busy();
  drawer(false);
  setExportMenu(false);
  ui.active = item;
  compose(false);
  $('welcome').hidden = Boolean(item);
  $('result').hidden = !item;
  renderHistory();
  if (item) {
    const data = item.data;
    $('question').textContent = data.question;
    $('spoken-answer').textContent = data.answer;
    renderContext(data);
    renderMetric(data);
    renderChart(data);
    renderTable(data);
    $('statement').textContent = data.sql;
    $('params').textContent = JSON.stringify(data.params, null, 2);
    $('trace').textContent = ({model: 'Model planner', rules: 'Rule planner', template: 'Saved template'}[data.planner]) +
      ' · Trace ' + data.trace_id;
    $('copy').querySelector('span').textContent = 'Copy SQL';
    view('chart');
  }
  window.scrollTo(0, 0);
}

async function query(question, parent = ui.editing ? ui.active.parent : ui.active?.data.session, template = null) {
  if (!question.trim()) return;
  const space = workspace();
  const controller = new AbortController();
  busy(controller);
  drawer(false);
  $('prompt').value = question;
  $('status').textContent = 'Running query…';
  $('status').className = '';
  suggest([]);
  try {
    const payload = template ? {workspace: space.id, template} : {workspace: space.id, question: question.trim()};
    if (parent) payload.session = parent;
    const data = await request(template ? 'run' : 'query', payload, controller.signal);
    if (controller.signal.aborted) return;
    if (data.status === 'clarify') {
      $('status').textContent = data.message;
      $('status').className = 'notice';
      suggest(data.suggestions || [], parent);
      $('status').scrollIntoView({block: 'nearest'});
      return;
    }
    if (data.status !== 'ok') throw new Error('Unexpected result. Try another question.');
    const item = {data, parent};
    const items = ui.history.get(space.id);
    items.unshift(item);
    if (items.length > 30) items.pop();
    show(item);
  } catch (error) {
    if (controller.signal.aborted) return;
    $('status').textContent = error.message;
    $('status').className = 'notice';
    $('status').scrollIntoView({block: 'nearest'});
  } finally {
    if (ui.pending === controller) busy();
  }
}

function save(content, type, extension) {
  const url = URL.createObjectURL(new Blob([content], {type}));
  const link = node('a');
  link.href = url;
  link.download = 'chess-' + workspace().id + '-' + ui.active.data.trace_id + extension;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  setExportMenu(false);
}

function csvCell(value) {
  if (typeof value === 'number') return String(value);
  let text = String(value ?? '');
  // Keep labels that begin with a spreadsheet formula trigger as plain text.
  if (/^\s*[=+@-]/.test(text)) text = "'" + text;
  return '"' + text.replaceAll('"', '""') + '"';
}

$('csv').onclick = () => {
  const csv = tabular(ui.active.data).map(row => row.map(csvCell).join(',')).join('\r\n');
  save(csv + '\r\n', 'text/csv;charset=utf-8', '.csv');
};
$('template').onclick = () => {
  save(JSON.stringify(ui.active.data.template, null, 2), 'application/json', '.template.json');
};
$('load').onclick = () => $('template-file').click();
$('template-file').onchange = async event => {
  const file = event.target.files[0];
  if (!file) return;
  const target = workspace();
  event.target.value = '';
  drawer(false);
  try {
    if (file.size > 1000000) throw new Error();
    const template = JSON.parse(await file.text());
    if (template.format !== 'chessplus-template-1') throw new Error();
    if (target === workspace()) await query('Load template', null, template);
  } catch {
    $('status').textContent = 'Select a CHESS+ template JSON file under 1 MB.';
    $('status').className = 'notice';
    $('status').scrollIntoView({block: 'nearest'});
  }
};
$('receipt').onclick = () => {
  const {session, template, ...receipt} = ui.active.data;
  save(JSON.stringify(receipt, null, 2), 'application/json', '.json');
};
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText(ui.active.data.sql);
    $('copy').querySelector('span').textContent = 'Copied';
  } catch {
    const selection = window.getSelection();
    selection.selectAllChildren($('statement'));
    $('copy').querySelector('span').textContent = 'Selected · Ctrl/Cmd+C';
  }
};
$('export').onclick = () => setExportMenu($('downloads').hidden);
document.addEventListener('click', event => {
  if (!event.target.closest('.download')) setExportMenu(false);
});
$('workspace').onchange = switchSpace;
$('catalog-button').onclick = () => $('catalog').showModal();
$('close-catalog').onclick = () => $('catalog').close();
$('catalog').onclick = event => { if (event.target === $('catalog')) $('catalog').close(); };
$('open-sidebar').onclick = () => drawer(true);
$('shade').onclick = $('close-sidebar').onclick = () => drawer(false);
mobile.addEventListener('change', () => drawer(false));
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    drawer(false);
    setExportMenu(false);
  }
});
$('new').onclick = () => {
  if (!workspace()) return;
  show(null);
  $('prompt').focus();
};
$('edit').onclick = () => { compose(true); $('prompt').focus(); $('prompt').select(); };
$('cancel').onclick = () => compose(false);
$('ask').onsubmit = event => {
  event.preventDefault();
  query($('prompt').value);
};
for (const button of $('modes').children) button.onclick = () => view(button.dataset.view);

async function start() {
  drawer(false);
  $('status').textContent = 'Loading workspaces…';
  try {
    const result = await request('workspaces');
    ui.spaces = result.workspaces;
    ui.demo = result.demo;
    ui.model = result.planner === 'model';
    $('model-note').hidden = !ui.model;
    if (!ui.spaces.length) throw new Error('No workspaces configured.');
    for (const space of ui.spaces) {
      $('workspace').add(new Option(space.name, space.id));
      ui.history.set(space.id, []);
    }
    $('source-label').textContent = ui.demo ? 'Sample data' : 'Connected data';
    $('load').disabled = $('workspace').disabled = $('catalog-button').disabled = false;
    switchSpace();
  } catch (error) {
    $('status').replaceChildren(node('span', error.message), action('Retry', start));
    $('status').className = 'notice';
  }
}

start();
