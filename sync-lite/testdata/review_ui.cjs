// Receives only the synthetic HTML rendered by TestReviewHelpInBrowser.
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const assert = require('node:assert/strict');
const { chromium } = require(path.join(os.homedir(), 'dev/playwright-tools/node_modules/playwright'));

async function check() {
  const html = fs.readFileSync(0, 'utf8');
  const browser = await chromium.launch();
  try {
    for (const mobile of [false, true]) {
      const page = await browser.newPage({ viewport: { width: mobile ? 360 : 1000, height: 800 }, hasTouch: mobile });
      await page.route('**/*', route => route.abort());
      await page.setContent(html);
      assert(await page.getByText('00010203...1C1D1E1F', { exact: true }).isVisible());
      const summary = page.locator('summary');
      const help = page.getByText('brave://sync-internals/', { exact: true });
      assert(!await help.isVisible());
      if (mobile) await summary.tap();
      else { await page.keyboard.press('Tab'); await page.keyboard.press('Enter'); }
      assert(await help.isVisible());
      assert(await page.getByText('Identity → Username', { exact: true }).isVisible());
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (mobile) await summary.tap();
      else await page.keyboard.press('Space');
      assert(!await help.isVisible());
      await page.close();
    }
  } finally { await browser.close(); }
}
check().catch(err => { console.error(err); process.exitCode = 1; });
