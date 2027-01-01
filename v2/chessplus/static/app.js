import {messages} from './i18n.js';

// The server owns query plans. The client keeps a short history per language and workspace
// of immutable snapshots so a question can branch from an earlier answer.
const $ = id => document.getElementById(id);
const ui = {spaces: [], history: new Map(), active: null, editing: false, pending: null};
const mobile = matchMedia('(max-width: 840px)');
const url = new URL(location.href);
const languageKey = 'chessplus.language';
let t, number, money, percent, date;

// No questions, results or session handles are written to persistent storage.
function initialLanguage() {
  const lang = url.searchParams.get('lang');
  if (Object.hasOwn(messages, lang)) return lang;
  try {
    const saved = localStorage.getItem(languageKey);
    if (Object.hasOwn(messages, saved)) return saved;
  } catch { /* Storage is optional. */ }
  return 'en';
}

function localize(lang) {
  ui.lang = lang;
  t = messages[lang];
  number = new Intl.NumberFormat(t.locale, {maximumFractionDigits: 2});
  money = new Intl.NumberFormat(t.locale, {style: 'currency', currency: 'USD'});
  percent = new Intl.NumberFormat(t.locale, {
    style: 'percent', maximumFractionDigits: 2, signDisplay: 'exceptZero'
  });
  date = new Intl.DateTimeFormat(t.locale, {
    month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC'
  });
  document.documentElement.lang = lang;
  document.title = t.title;
  $('language').value = lang;
  $('language-name').textContent = $('language').selectedOptions[0].text;
  $('language-short').textContent = t.short;
  for (const el of document.querySelectorAll('[data-text]')) el.textContent = t[el.dataset.text];
  for (const el of document.querySelectorAll('[data-aria]')) {
    el.setAttribute('aria-label', t[el.dataset.aria]);
    if (el.hasAttribute('title')) el.title = t[el.dataset.aria];
  }
}

function historyFor(id) {
  const key = ui.lang + '/' + id;
  if (!ui.history.has(key)) ui.history.set(key, []);
  return ui.history.get(key);
}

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
  if (previous === 0) return current === 0 ? percent.format(0) : '—';
  return percent.format((current - previous) / Math.abs(previous));
}

async function request(path, body, signal) {
  const response = await fetch('/api/' + path + '?lang=' + ui.lang, {
    signal, cache: 'no-store',
    ...(body ? {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    } : {})
  });
  const data = await response.json().catch(() => { throw new Error(t.failed); });
  if (!response.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail : t.failed);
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
  $('tour-next').disabled = $('tour-start').disabled = Boolean(controller);
  $('submit').disabled = Boolean(controller);
  $('prompt').disabled = Boolean(controller);
  $('ask').classList.toggle('busy', Boolean(controller));
  $('result').setAttribute('aria-busy', String(Boolean(controller)));
  $('edit').disabled = Boolean(controller);
  $('cancel').disabled = Boolean(controller);
}

function renderHistory() {
  const items = historyFor(workspace().id);
  const list = $('history');
  list.replaceChildren();
  if (!items.length) list.append(node('p', t.emptyHistory));
  for (const item of items) {
    const button = action(item.display.question, () => { endTour(); show(item); }, 'chat');
    if (item === ui.active) button.setAttribute('aria-current', 'true');
    button.title = item.display.question;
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
    node('p', t.scope + ' · ' + space.scope), node('h3', t.metrics));
  for (const metric of space.metrics) {
    panel.append(node('strong', metric.label), node('p', metric.definition));
  }
  panel.append(node('h3', t.dimensions));
  for (const dimension of space.dimensions) {
    panel.append(node('strong', dimension.label), node('p', dimension.values.join(' · ')));
  }
}

function switchSpace(autoStart = true) {
  const space = workspace();
  $('workspace-name').textContent = space.name;
  $('as-of').textContent = t.asOf(date.format(new Date(space.as_of)));
  $('description').textContent = space.description;
  $('welcome-title').textContent = t.explore(space.name);
  examples(space);
  renderCatalog(space);
  const recent = historyFor(space.id);
  show(recent[0] || null);
  if (autoStart && ui.demo && !ui.model && !recent.length) query(space.starter, null);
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
  $('metric-label').textContent = data.group_by
    ? t.grouped(data.metric.label, data.group_by.label) : data.metric.label;
  $('amount').textContent = formatValue(data.total, unit);
  if (unit && unit !== 'USD') $('amount').append(node('small', ' ' + unit));
  const delta = change(data.total, data.previous_total);
  $('diff').textContent = data.comparison && delta !== '—' ? delta : '';
  $('diff').classList.toggle('negative', data.previous_total > data.total);
  $('comparison').textContent = data.comparison
    ? t.compared(data.comparison.label) + ' · ' + formatValue(data.previous_total, unit, true)
    : '';
  $('movement').textContent = data.movement || '';
  $('limit').textContent = data.limited
    ? t.limited(number.format(data.rows.length))
    : '';
  $('definition').textContent = data.metric.definition;
  const reference = data.reference;
  const details = $('reference');
  details.hidden = !reference;
  if (reference) {
    details.open = !reference.matched;
    details.classList.toggle('mismatch', !reference.matched);
    const status = reference.matched ? t.referenceMatch : t.referenceMismatch;
    details.querySelector('summary').replaceChildren(
      icon(reference.matched ? 'check' : 'warning'),
      node('span', status), icon('down')
    );
    details.querySelector('p').textContent = reference.name + ' · ' + reference.description;
  }
}

// Every bar shares the same zero and scale, including comparison and negative values.
function renderChart(data) {
  const chart = $('chart');
  chart.replaceChildren();
  if (!data.rows.length) {
    chart.append(node('p', t.empty, 'empty'));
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
  const rows = [[data.group_by?.label || t.metric, data.period.label]];
  if (data.comparison) rows[0].push(data.comparison.label, t.change);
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
  if (!body.length) $('table').append(node('p', t.empty, 'empty'));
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
  $('prompt').placeholder = active ? t.follow : t.ask(workspace().name);
  $('prompt').value = editing ? active.data.question : '';
  $('parent').textContent = editing
    ? t.editing
    : active ? t.following : t.starting;
  suggest(editing ? [] : active?.display.suggestions || []);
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
    const data = item.display;
    $('question').textContent = data.question;
    $('spoken-answer').textContent = data.answer;
    renderContext(data);
    renderMetric(data);
    renderChart(data);
    renderTable(data);
    $('statement').textContent = item.data.sql;
    $('params').textContent = JSON.stringify(item.data.params, null, 2);
    $('trace').textContent = t.planners[item.data.planner] + ' · ' + t.trace + ' ' + item.data.trace_id;
    $('copy').querySelector('span').textContent = t.copy;
    view('chart');
  }
  window.scrollTo(0, 0);
}

async function query(question, parent = ui.editing ? ui.active.parent : ui.active?.data.session, template = null, guided = false) {
  if (!question.trim()) return;
  if (!guided) endTour();
  const space = workspace();
  const controller = new AbortController();
  busy(controller);
  drawer(false);
  $('prompt').value = question;
  $('status').textContent = t.running;
  $('status').className = '';
  suggest([]);
  try {
    const payload = template ? {workspace: space.id, template} : {workspace: space.id, question: question.trim()};
    if (parent) payload.session = parent;
    const data = await request(template ? 'run' : 'query', payload, controller.signal);
    if (controller.signal.aborted) return;
    const display = data.display || data;
    if (data.status === 'clarify') {
      $('status').textContent = display.message;
      $('status').className = 'notice';
      suggest(display.suggestions || [], parent);
      $('status').scrollIntoView({block: 'nearest'});
      return;
    }
    if (data.status !== 'ok') throw new Error(t.unexpected);
    const item = {data, display, parent};
    const items = historyFor(space.id);
    items.unshift(item);
    if (items.length > 30) items.pop();
    show(item);
    return item;
  } catch (error) {
    if (controller.signal.aborted) return;
    $('status').textContent = error instanceof TypeError ? t.failed : error.message;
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
  // A UTF-8 signature helps desktop spreadsheets recognize non-Latin text.
  const signature = ui.lang === 'en' ? '' : '\uFEFF';
  const csv = signature + tabular(ui.active.display).map(row => row.map(csvCell).join(',')).join('\r\n');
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
    if (target === workspace()) await query(t.load, null, template);
  } catch {
    $('status').textContent = t.badFile;
    $('status').className = 'notice';
    $('status').scrollIntoView({block: 'nearest'});
  }
};
$('receipt').onclick = () => {
  const {session, template, display, ...receipt} = ui.active.data;
  save(JSON.stringify(receipt, null, 2), 'application/json', '.json');
};
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText(ui.active.data.sql);
    $('copy').querySelector('span').textContent = t.copied;
  } catch {
    const selection = window.getSelection();
    selection.selectAllChildren($('statement'));
    $('copy').querySelector('span').textContent = t.selected;
  }
};
$('export').onclick = () => setExportMenu($('downloads').hidden);
document.addEventListener('click', event => {
  if (!event.target.closest('.download')) setExportMenu(false);
});
$('workspace').onchange = () => { endTour(); switchSpace(); };
$('catalog-button').onclick = () => $('catalog').showModal();
$('close-catalog').onclick = () => $('catalog').close();
$('catalog').onclick = event => { if (event.target === $('catalog')) $('catalog').close(); };
$('open-sidebar').onclick = () => drawer(true);
$('shade').onclick = $('close-sidebar').onclick = () => drawer(false);
mobile.addEventListener('change', () => drawer(false));
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    if (!$('catalog').open && $('downloads').hidden && $('shade').hidden) endTour();
    drawer(false);
    setExportMenu(false);
  }
});
$('new').onclick = () => {
  if (!workspace()) return;
  endTour();
  show(null);
  $('prompt').focus();
};
$('edit').onclick = () => { endTour(); compose(true); $('prompt').focus(); $('prompt').select(); };
$('cancel').onclick = () => compose(false);
$('ask').onsubmit = event => {
  event.preventDefault();
  query($('prompt').value);
};
for (const button of $('modes').children) button.onclick = () => view(button.dataset.view);

// Each step either runs a real query or changes the view of its result.
// Leaving the guide keeps the results available in normal history.
function endTour() {
  ui.step = null;
  $('tour').hidden = true;
  $('tour-start').hidden = !ui.canTour;
}

async function tourStep(step) {
  if (!ui.canTour || ui.pending) return;
  if (step === t.steps.length) {
    endTour();
    $('tour-start').focus({preventScroll: true});
    return;
  }
  ui.step = step;
  let item = ui.active;
  if (step === 0) {
    $('workspace').value = 'studio';
    switchSpace(false);
    item = ui.active;
    const starter = workspace().starter;
    if (!item || item.parent || item.data.question !== starter) {
      item = await query(starter, null, null, true);
    }
  } else if (step === 1 || step === 2) {
    item = await query(step === 1 ? t.regroup : t.compare, item.data.session, null, true);
  } else if (step === 3) {
    const template = item.data.template;
    $('workspace').value = 'relay';
    switchSpace(false);
    item = await query(t.load, null, template, true);
  } else {
    view('sql');
  }
  if (ui.step !== step) return;
  if (!item) return endTour();

  const [title, description, next] = t.steps[step];
  $('tour-progress').textContent = t.step + ' ' + (step + 1) + ' / ' + t.steps.length;
  $('tour-title').textContent = title;
  $('tour-description').textContent = description;
  $('tour-next').querySelector('span').textContent = next;
  $('tour-start').hidden = true;
  $('tour').hidden = false;
  $('tour-next').focus({preventScroll: true});
  window.scrollTo(0, 0);
}

$('tour-start').onclick = () => tourStep(0);
$('tour-next').onclick = () => tourStep(ui.step + 1);
$('tour-close').onclick = () => {
  endTour();
  $('tour-start').focus({preventScroll: true});
};

$('language').onchange = event => {
  const lang = event.target.value;
  try { localStorage.setItem(languageKey, lang); } catch { /* Session-only selection. */ }
  url.searchParams.set('lang', lang);
  url.searchParams.delete('demo');
  history.replaceState(null, '', url);
  start(lang);
};

async function start(lang, guided = false) {
  const previous = workspace()?.id;
  busy();
  endTour();
  drawer(false);
  setExportMenu(false);
  localize(lang);
  for (const id of ['new', 'load', 'workspace', 'catalog-button', 'submit', 'prompt', 'language']) {
    $(id).disabled = true;
  }
  for (const id of ['tour-start', 'welcome', 'result', 'examples-panel', 'model-note']) $(id).hidden = true;
  for (const id of ['history', 'suggestions', 'parent']) $(id).replaceChildren();
  $('workspace-name').textContent = t.workspace;
  $('as-of').textContent = '';
  $('cancel').hidden = true;
  $('prompt').placeholder = t.question;
  $('prompt').value = '';
  $('status').className = '';
  $('status').textContent = t.loading;
  try {
    const result = await request('workspaces');
    ui.spaces = result.workspaces;
    ui.demo = result.demo;
    ui.model = result.planner === 'model';
    ui.canTour = ui.demo && !ui.model && ['studio', 'relay'].every(id => ui.spaces.some(s => s.id === id));
    $('tour-start').hidden = !ui.canTour;
    $('model-note').hidden = !ui.model;
    if (!ui.spaces.length) throw new Error(t.noSpaces);
    $('workspace').replaceChildren(...ui.spaces.map(space => new Option(space.name, space.id)));
    if (ui.spaces.some(space => space.id === previous)) $('workspace').value = previous;
    $('source-label').textContent = ui.demo ? t.sample : t.connected;
    $('new').disabled = $('load').disabled = $('workspace').disabled = $('catalog-button').disabled = false;
    if (guided && ui.canTour) tourStep(0);
    else switchSpace();
  } catch (error) {
    const message = error instanceof TypeError ? t.failed : error.message;
    $('status').replaceChildren(node('span', message), action(t.retry, () => start(lang, guided)));
    $('status').className = 'notice';
  } finally {
    $('language').disabled = false;
  }
}

start(initialLanguage(), url.searchParams.get('demo') === '1');
