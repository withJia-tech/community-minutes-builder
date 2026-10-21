'use strict';

// Runs the real engine (copied from the skill by tools/build_demo.py) under
// Pyodide. Every finding shown on this page comes from reconcile.py.
const PYODIDE_INDEX = 'https://cdn.jsdelivr.net/pyodide/v0.26.4/full/';
const ENGINE_DIR = '/home/pyodide/cmb';
const SEVERITY = { blocking: 3, review_required: 2, informational: 1 };
const LABELS = { blocking: 'Blocking', review_required: 'Review required', informational: 'Informational' };

const state = { py: null, api: null, scenarios: [], current: null, view: 'reconciled', draftShown: false };

function $(selector) { return document.querySelector(selector); }

// Build DOM nodes from text only; document content never becomes markup.
function h(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key === 'class') node.className = value;
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? '' : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function setStatus(text, kind) {
  const status = $('#status');
  status.textContent = text;
  status.className = 'status' + (kind ? ' ' + kind : '');
}

function words(kind) {
  const text = kind.replace(/_/g, ' ');
  return text.charAt(0).toUpperCase() + text.slice(1);
}

// "[TBC]" and "[TBC: …]" become highlighted marks.
function withMarks(text) {
  const out = [];
  let last = 0;
  for (const match of text.matchAll(/\[TBC[^\]]*\]/g)) {
    out.push(text.slice(last, match.index), h('mark', { class: 'tbc' }, match[0]));
    last = match.index + match[0].length;
  }
  out.push(text.slice(last));
  return out;
}

function rowView(row, flag) {
  if (row.kind === 'heading') {
    return h('div', { class: 'row heading' + (flag ? ' flag-' + flag : '') }, row.paragraphs.join(' '));
  }
  const body = h('div', {},
    row.paragraphs.map((p) => h('p', {}, withMarks(p))),
    row.images ? h('div', { class: 'image' }, '[picture: ' + row.images + ' embedded image]') : null,
    row.comments.map((c) => h('div', { class: 'comment' },
      h('span', { class: 'who' }, 'Word comment · ' + c.author + (c.done ? ' · marked Done' : '') + ': '),
      c.text,
      c.replies.map((r) => h('div', {}, '↳ reply: ' + r)))),
    row.anchor ? h('div', { class: 'anchor' }, 'hidden anchor ' + row.anchor) : null);
  return h('div', { class: 'row' + (flag ? ' flag-' + flag : ''), 'data-number': row.number },
    h('div', { class: 'num' }, row.number), body, h('div', { class: 'action' }, row.action));
}

function rowsView(rows, flags) {
  return h('div', { class: 'rows' }, rows.map((row) => rowView(row, flags && flags[row.position])));
}

// ---- scene 2: guided drafting ---------------------------------------------------

function renderDraft() {
  if (!state.api || state.draftShown) return;
  const data = JSON.parse(state.api.guided_draft());
  $('#draft-view').replaceChildren(rowsView(data.rows));
  const table = h('table', { class: 'ledger' },
    h('thead', {}, h('tr', {}, h('th', {}, 'Item'), h('th', {}, 'Row'), h('th', {}, 'Status'), h('th', {}, 'Evidence'))),
    h('tbody', {}, data.ledger.map((item) => h('tr', {},
      h('td', {}, item.id), h('td', {}, item.number), h('td', {}, item.status),
      h('td', {}, item.evidence.length ? item.evidence.map((e) => e.source).join(', ') : 'none confirmed')))));
  $('#ledger-view').replaceChildren(h('div', { class: 'ledger-wrap' }, table));
  state.draftShown = true;
}

// ---- scene 3: edit reconciliation ----------------------------------------------

function fillScenarios() {
  const select = $('#scenario');
  const featured = h('optgroup', { label: 'Featured' });
  const more = h('optgroup', { label: 'More cases' });
  for (const s of state.scenarios) {
    (s.featured ? featured : more).append(h('option', { value: s.name }, s.title));
  }
  select.replaceChildren(featured, more);
  select.value = 'safety_concern_deleted';
}

function runScenario() {
  const name = $('#scenario').value;
  const anchors = $('#anchors').checked;
  state.current = JSON.parse(state.api.run_scenario(name, anchors));
  const s = state.current.scenario;
  const expected = s.harmless
    ? 'Labelled harmless: no Blocking or Review-required finding should appear.'
    : 'Labelled: ' + s.expect.map(([category, kind]) => LABELS[category] + ' · ' + words(kind).toLowerCase()).join('; ') + '.';
  $('#scenario-note').textContent = expected + (s.note ? ' ' + s.note : '');
  render();
}

function flagsFor(report) {
  const flags = {};
  for (const f of report.findings) {
    if (f.resolution_status === 'resolved' || f.row_position === null) continue;
    const current = flags[f.row_position];
    if (!current || SEVERITY[f.category] > SEVERITY[current]) flags[f.row_position] = f.category;
  }
  return flags;
}

function findingView(f) {
  const rows = [
    ['What changed', f.what_changed],
    ['Original', f.original],
    ['Revised', f.revised],
    ['Why it matters', f.why_it_matters],
    ['Evidence', f.evidence],
    ['Question', f.question],
  ].filter(([, value]) => value);
  return h('div', { class: 'finding ' + f.category, 'data-kind': f.kind },
    h('div', { class: 'head' }, words(f.kind), ' ', h('span', { class: 'where' }, '· ' + f.location)),
    h('dl', {}, rows.map(([label, value]) => [h('dt', {}, label), h('dd', {}, String(value).replace(/\n/g, ' / '))])));
}

function verdictView(report) {
  const s = report.summary;
  const kind = report.verdict === 'FAIL' ? 'FAIL' : report.verdict === 'PASS' ? 'PASS' : 'WARN';
  const counts = s.unresolved.blocking + ' blocking, ' + s.unresolved.review_required + ' review required, ' +
    s.findings.informational + ' informational';
  const unverified = s.still_unverified + s.unverified_without_ledger;
  return h('div', { class: 'verdict ' + kind, id: 'verdict', 'aria-live': 'polite' },
    'Reconciliation: ' + report.verdict + ' (' + counts + ')',
    h('small', {}, unverified + ' row(s) still unverified: unchanged is not the same as checked. ' +
      s.needs_attention + ' finding(s) need a person to look, across ' + s.items_edited + ' rows.'));
}

function render() {
  const data = state.current;
  if (!data) return;
  for (const tab of document.querySelectorAll('.views [role="tab"]')) {
    tab.setAttribute('aria-selected', String(tab.dataset.view === state.view));
  }
  const report = data.report;
  const flags = flagsFor(report);
  $('#verdict').replaceWith(verdictView(report));
  const view = $('#view');
  if (state.view === 'original') {
    view.replaceChildren(h('h3', {}, 'The draft as produced'), rowsView(data.original));
  } else if (state.view === 'edited') {
    view.replaceChildren(h('h3', {}, 'The copy edited in Word (rows with findings are marked)'), rowsView(data.edited, flags));
  } else {
    const group = (category) => report.findings.filter((f) => f.category === category);
    const blocking = group('blocking');
    const review = group('review_required');
    const info = group('informational');
    view.replaceChildren(...[
      h('h3', {}, 'Blocking (' + blocking.length + ')'),
      blocking.length ? blocking.map(findingView) : h('p', {}, 'None.'),
      h('h3', {}, 'Review required (' + review.length + ')'),
      review.length ? review.map(findingView) : h('p', {}, 'None.'),
      h('details', {}, h('summary', {}, 'Still unverified (' + report.unchanged_unverified.length + ')'),
        report.unchanged_unverified.length
          ? h('ul', {}, report.unchanged_unverified.map((u) => h('li', {}, 'Row ' + u.item + ' (' + u.item_id + '): ' + u.status)))
          : h('p', {}, 'None.')),
      h('details', {}, h('summary', {}, 'Open questions (' + report.open_questions.length + ')'),
        report.open_questions.length
          ? h('ul', {}, report.open_questions.map((q) => h('li', {}, 'Row ' + (q.item || '?') + ': ' + q.text)))
          : h('p', {}, 'None.')),
      h('details', {}, h('summary', {}, 'Informational (' + info.length + ')'),
        info.length ? info.map(findingView) : h('p', {}, 'None.')),
      h('h3', {}, 'Edited file, rows marked'),
      rowsView(data.edited, flags)].flat());
  }
  renderDownloads(data.files);
}

function renderDownloads(files) {
  const order = ['reviewed.docx', 'reconciliation.json', 'reconciliation.md'];
  const types = { docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                  json: 'application/json', md: 'text/markdown' };
  $('#downloads').replaceChildren(...order.filter((name) => files[name]).map((name) =>
    h('button', { type: 'button', onclick: () => {
      const bytes = state.py.FS.readFile(files[name]);
      const blob = new Blob([bytes], { type: types[name.split('.').pop()] });
      const link = h('a', { href: URL.createObjectURL(blob), download: name });
      document.body.append(link);
      link.click();
      // Some browsers read the blob after click() returns; revoking at once can cancel it.
      setTimeout(() => { URL.revokeObjectURL(link.href); link.remove(); }, 60000);
    } }, 'Download ' + name)));
}

// ---- tabs and start-up -----------------------------------------------------------

function selectScene(tabId) {
  for (const tab of document.querySelectorAll('nav.tabs [role="tab"]')) {
    const selected = tab.id === tabId;
    tab.setAttribute('aria-selected', String(selected));
    document.getElementById(tab.getAttribute('aria-controls')).hidden = !selected;
  }
  if (tabId === 'tab-draft') renderDraft();
  if (tabId === 'tab-reconcile' && state.api && !state.current) runScenario();
}

async function boot() {
  for (const tab of document.querySelectorAll('nav.tabs [role="tab"]')) {
    tab.addEventListener('click', () => selectScene(tab.id));
  }
  for (const tab of document.querySelectorAll('.views [role="tab"]')) {
    tab.addEventListener('click', () => { state.view = tab.dataset.view; render(); });
  }
  $('#scenario').addEventListener('change', runScenario);
  $('#anchors').addEventListener('change', runScenario);
  try {
    setStatus('Loading Python in your browser (about 15 MB, once)…');
    state.py = await loadPyodide({ indexURL: PYODIDE_INDEX });
    setStatus('Loading lxml…');
    await state.py.loadPackage('lxml');
    setStatus('Loading the checker…');
    const manifest = await (await fetch('py/manifest.json')).json();
    state.py.FS.mkdirTree(ENGINE_DIR);
    for (const name of manifest.files) {
      const response = await fetch('py/' + name);
      if (!response.ok) throw new Error('could not fetch ' + name);
      state.py.FS.writeFile(ENGINE_DIR + '/' + name, await response.text());
    }
    state.py.runPython('import sys; sys.path.insert(0, "' + ENGINE_DIR + '")');
    state.api = state.py.pyimport('demo_api');
    state.scenarios = JSON.parse(state.api.list_scenarios());
    fillScenarios();
    setStatus('Ready: the real checker is running in your browser.', 'ok');
    document.body.dataset.ready = 'true';
    const selected = document.querySelector('nav.tabs [aria-selected="true"]');
    if (selected) selectScene(selected.id);
  } catch (error) {
    setStatus('Could not load the checker: ' + error.message + '. Scene 1 still works; try reloading.', 'error');
    document.body.dataset.ready = 'error';
  }
}

boot();
