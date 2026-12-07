// Connects only to the loopback HTTPS fixture created by TestReviewHelpInBrowser.
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const assert = require('node:assert/strict');
const { chromium } = require(path.join(os.homedir(), 'dev/playwright-tools/node_modules/playwright'));

async function check() {
  const url = fs.readFileSync(0, 'utf8');
  assert(/^https:\/\/127\.0\.0\.1:[0-9]+$/.test(url));
  const browser = await chromium.launch();
  try {
    for (const mobile of [false, true]) {
      const page = await browser.newPage({
        viewport: { width: mobile ? 360 : 1000, height: 800 },
        hasTouch: mobile, ignoreHTTPSErrors: true,
      });
      await page.route('**/*', route => new URL(route.request().url()).origin === url ? route.continue() : route.abort());
      await page.goto(url);
      assert(await page.getByRole('heading', { name: 'Sign in to chain review' }).isVisible());
      await page.getByLabel('Password').fill('wrong');
      await page.getByRole('button', { name: 'Sign in' }).click();
      assert(await page.getByRole('alert').isVisible());
      await page.getByLabel('Password').fill('synthetic password for chain review');
      await page.getByRole('button', { name: 'Sign in' }).click();
      assert(await page.getByRole('heading', { name: 'Chain review', exact: true }).isVisible());
      assert(await page.locator('.panel').first().evaluate(el => getComputedStyle(el).backgroundColor !== 'rgba(0, 0, 0, 0)'));
      assert(await page.getByText('00010203...1C1D1E1F', { exact: true }).isVisible());
      assert(await page.getByText('Last seen', { exact: true }).isVisible());
      const summary = page.locator('summary');
      const help = page.getByText('brave://sync-internals/', { exact: true });
      assert(!await help.isVisible());
      if (mobile) await summary.tap();
      else { await summary.focus(); await page.keyboard.press('Enter'); }
      assert(await help.isVisible());
      assert(await page.getByText('Identity → Username', { exact: true }).isVisible());
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (mobile) await summary.tap();
      else await page.keyboard.press('Space');
      assert(!await help.isVisible());
      const revoked = page.getByText('00000003...00000004', { exact: true });
      assert(!await revoked.isVisible());
      await page.getByLabel('Show revocations from').selectOption('month');
      await page.getByRole('button', { name: 'Apply' }).click();
      assert(await revoked.isVisible());
      await page.getByRole('button', { name: 'Log out' }).click();
      assert(await page.getByRole('heading', { name: 'Sign in to chain review' }).isVisible());
      assert(!(await page.context().cookies()).some(c => c.name === '__Host-sync-lite-admin'));
      await page.close();
    }
  } finally { await browser.close(); }
}
check().catch(err => { console.error(err); process.exitCode = 1; });
