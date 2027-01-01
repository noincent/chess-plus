// Requires the synthetic workbench on 8765. Optionally save captures to a new folder.
const {chromium} = require('playwright-core');
const assert = require('node:assert/strict');
const {mkdir, readFile, writeFile} = require('node:fs/promises');
const path = require('node:path');
const base = 'http://127.0.0.1:8765';
const out = process.argv[2];

async function test() {
  if (out) await mkdir(out);
  const browser = await chromium.launch({channel:'chrome', headless:true,
    args:['--disable-gpu', '--disable-background-networking']});
  const errors = [];
  let original;
  try {
    for (const lang of ['en','ru','zh']) {
      const page = await browser.newPage({viewport:{width:1340,height:1020}, serviceWorkers:'block'});
      page.setDefaultTimeout(5500);
      page.on('pageerror', e => errors.push(e.message));
      page.on('console', m => {if (m.type() === 'error') errors.push(m.text());});
      await page.route('**/*', route => new URL(route.request().url()).origin === base
        ? route.continue() : route.abort());
      const $ = selector => page.locator(selector);
      const capture = async id => {
        if (out) await page.screenshot({path:path.join(out,lang+'-'+id+'.png'),animations:'disabled'});
      };
      await page.goto(base+'/?demo=1&lang='+lang);
      for (let step=1; step<=5; step++) {
        await $('#tour-progress').getByText(step+' / 5', {exact:false}).waitFor();
        assert.equal(await $('#language').inputValue(),lang);
        assert.equal(await $('#workspace').inputValue(),step<=3?'studio':'relay');
        assert.equal(await $('#chart .bar-label').count(), step===1?6:4);
        assert.equal(await $('#reference').isVisible(),true);
        assert.equal(await $('#reference').evaluate(el => el.open),false);
        if (step===3) assert.match(await $('#movement').innerText(),/101[.,]25/);
        if (step===5) {
          assert.equal(await $('#sql').isVisible(),true);
          assert.match(await $('#statement').innerText(), /seconds_spent/);
          assert.match(await $('#statement').innerText(), /3600\.0/);
        }
        await page.mouse.move(0,0);
        await capture(step);
        if (step===3) {
          await $('[data-view=table]').click();
          await capture('table');
          await $('[data-view=chart]').click();
        }
        await $('#tour-next').click();
      }
      assert.equal(await $('#tour').isVisible(),false);
      await $('#export').click();
      const [download] = await Promise.all([page.waitForEvent('download'),$('#receipt').click()]);
      const raw = await readFile(await download.path(),'utf8');
      const receipt = JSON.parse(raw);
      assert.equal(receipt.total, 1258.75);
      assert.equal(receipt.previous_total, 1311.5);
      for (const key of ['session','display','template']) assert.equal(Object.hasOwn(receipt,key),false);
      if (original) assert.equal(receipt.trace_id,original);
      original = receipt.trace_id;
      if (out) await writeFile(path.join(out,lang+'.json'),raw,{flag:'wx'});
      await page.setViewportSize({width:375,height:812});
      await $('[data-view=chart]').click();
      await capture('mobile');
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth<=innerWidth));
      await $('#language').selectOption(lang==='zh'?'ru':'zh');
      await $('#chart .bars:not(.paired)').waitFor();
      assert.equal(await $('#workspace').inputValue(),'relay');
      await $('#language').selectOption(lang);
      await $('#chart .paired').waitFor();
      await page.close();
      console.log(lang, 'passed the five-step demo, reference, export and mobile language switch', original);
    }
    assert.deepEqual(errors,[]);
  } finally {await browser.close();}
}

test().catch(e=>{console.error(e);process.exitCode=1;});
