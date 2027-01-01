// Optional acceptance test. Run the synthetic demo in rules mode on port 8765.
// With playwright-core installed and Chrome available: node tests/browser.cjs receipt.json
const assert = require('node:assert/strict');
const { readFile, writeFile } = require('node:fs/promises');
const { chromium } = require('playwright-core');

const base = 'http://127.0.0.1:8765';
const output = process.argv[2];

async function check() {
  const browser = await chromium.launch({
    channel: 'chrome', headless: true, args: ['--disable-background-networking', '--disable-gpu'],
  });
  try {
    const page = await browser.newPage({viewport: {width: 1376, height: 900}, serviceWorkers: 'block'});
    page.setDefaultTimeout(8000);
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => {
      if (message.type() === 'error') errors.push(message.text());
    });
    await page.route('**/*', route => {
      if (new URL(route.request().url()).origin === base) return route.continue();
      errors.push('Unexpected third-party request');
      return route.abort();
    });
    const $ = selector => page.locator(selector);
    const suggestion = text => $('#suggestions button').filter({hasText: text});
    async function submit(text) {
      await $('#prompt').fill(text);
      await $('#prompt').press('Enter');
    }
    async function download(id) {
      await $('#export').click();
      const [file] = await Promise.all([page.waitForEvent('download'), $(id).click()]);
      return readFile(await file.path(), 'utf8');
    }

    await page.goto(base);
    await $('#chart .bars').waitFor();
    assert.equal(await $('#workspace').inputValue(), 'studio');
    assert.equal(await $('#chart .bar').count(), 6);
    const original = await $('#amount').innerText();
    await $('#new').click();
    await submit('Hours by project last month');
    await $('#status.notice').waitFor();
    assert.equal(await $('#suggestions button').count(), 3);
    assert.equal(await $('#history button').count(), 1);
    await suggestion(/approved hours/i).click();
    await $('#chart .bars').waitFor();
    assert.equal(await $('#amount').innerText(), original);
    await submit('Only for Design');
    await $('#context').getByText(/Design/).waitFor();
    assert.notEqual(await $('#amount').innerText(), original);
    await suggestion(/compare/i).click();
    await $('#chart .paired').waitFor();
    assert.match(await $('#comparison').innerText(), /April 2026/);
    assert.match(await $('#context').innerText(), /Design/);

    await $('[data-view=table]').click();
    assert.equal(await $('#table th').count(), 4);
    const count = await $('#table tbody tr').count();
    assert.ok(count > 0);
    const csv = await download('#csv');
    assert.match(csv, /^"Project","May 2026","April 2026","Change"/);
    assert.equal(csv.trim().split(/\r?\n/).length, count + 1);
    await $('[data-view=sql]').click();
    const template = await download('#template');
    assert.ok(!Object.hasOwn(JSON.parse(template), 'rows'));
    const raw = await download('#receipt');
    const receipt = JSON.parse(raw);
    assert.equal(receipt.workspace, 'studio');
    assert.equal(receipt.planner, 'rules');
    assert.ok(!Object.hasOwn(receipt, 'session'));
    assert.equal(receipt.rows.length, count);
    assert.equal(await $('#statement').textContent(), receipt.sql);
    assert.deepEqual(JSON.parse(await $('#params').textContent()), receipt.params);
    assert.ok(receipt.params.includes('Design'));
    assert.ok(!receipt.sql.includes('Design'));

    await $('#workspace').selectOption('relay');
    await $('#chart .bars:not(.paired)').waitFor();
    await $('#template-file').setInputFiles({name: 'report.json', mimeType: 'application/json', buffer: Buffer.from(template)});
    await $('#chart .paired').waitFor();
    assert.match(await $('#amount').innerText(), /315.25/);
    assert.match(await $('#statement').textContent(), /seconds_spent/);
    await $('#workspace').selectOption('retail');
    await $('#metric-label').getByText(/Net sales/i).waitFor();
    assert.match(await $('#amount').innerText(), /^\$/);
    assert.equal(await $('#history button').count(), 1);
    await $('#workspace').selectOption('studio');
    await $('#chart .paired').waitFor();
    assert.match(await $('#context').innerText(), /Design/);

    await page.setViewportSize({width: 393, height: 852});
    await $('#open-sidebar').click();
    await $('#history button').last().click();
    assert.equal(await $('#open-sidebar').getAttribute('aria-expanded'), 'false');
    assert.equal(await $('#amount').innerText(), original);
    await suggestion(/break that down by team/i).click();
    await $('#metric-label').getByText(/by team/i).waitFor();
    assert.equal(await $('#chart .bar').count(), 4);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(errors, []);
    if (output) await writeFile(output, raw, {flag: 'wx'});
    console.log('Passed: clarification, follow-ups, comparison, table, SQL, CSV, receipt, cross-schema template, workspace isolation, mobile history and grouping.');
  } finally {
    await browser.close();
  }
}

check().catch(error => { console.error(error); process.exitCode = 1; });
