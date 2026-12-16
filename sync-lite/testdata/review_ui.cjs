// Connects only to the loopback HTTPS fixture created by TestReviewHelpInBrowser.
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const assert = require('node:assert/strict');
const { chromium } = require(path.join(os.homedir(), 'dev/playwright-tools/node_modules/playwright'));

async function checkApproval(page) {
  const button = name => page.getByRole('button', { name, exact: true });
  const enabled = page.getByRole('heading', { name: 'Chain approval is on' });
  assert(await enabled.isVisible());
  await button('Disable approval').click();
  assert(await page.getByRole('heading', { name: 'Disable chain approval?' }).isVisible());
  assert(await page.getByText(/including revoked and pending chains/).isVisible());
  await page.getByRole('link', { name: 'Cancel' }).click();
  assert(await enabled.isVisible());

  await button('Disable approval').click();
  await button('Confirm and disable approval').click();
  const disabled = page.getByRole('heading', { name: 'Chain approval is off' });
  // Wait for the redirected document before testing persistence across reloads.
  await disabled.waitFor({ timeout: 5000 });
  await page.reload();
  assert(await disabled.isVisible());
  assert(!await page.getByRole('button', { name: 'Approve chain' }).isVisible());
  await button('Enable approval').click();
  assert(await enabled.isVisible());
  assert(await page.getByText('00010203...1C1D1E1F', { exact: true }).isVisible());
  assert(await page.getByText('00000001...00000002', { exact: true }).isVisible());
  await page.getByLabel('Show revocations from').selectOption('all');
  await button('Apply').click();
  assert(await page.getByText('00000003...00000004', { exact: true }).isVisible());
}

async function checkUpdates(page, url, mobile) {
  const button = name => page.getByRole('button', { name, exact: true });
  const about = page.getByRole('heading', { name: 'About sync-lite' });
  const review = button('Review update');
  const install = button('Confirm update and restart');
  const actions = [];
  page.on('request', request => {
    const { pathname } = new URL(request.url());
    if (pathname.startsWith('/updates/') && request.method() === 'POST') actions.push(pathname);
  });

  await page.getByRole('link', { name: 'About & Updates' }).click();
  assert(await about.isVisible());
  assert(await page.getByText('Running version', { exact: true }).isVisible());
  assert(await page.getByText('stable', { exact: true }).isVisible());
  assert(!await review.isVisible());
  assert.deepEqual(actions, []);
  await button('Check for updates').click();
  assert(await page.getByRole('heading', { name: 'Available: 1.2' }).isVisible());
  assert(await page.getByText('Synthetic release', { exact: true }).isVisible());
  assert(!await install.isVisible());
  await review.click();
  assert(await page.getByText('f'.repeat(64), { exact: true }).isVisible());
  assert(await page.getByText('Plan expires', { exact: true }).isVisible());
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.getByRole('link', { name: 'Cancel' }).click();
  assert(await review.isVisible());
  assert.deepEqual(actions, ['/updates/check', '/updates/review']);
  await review.click();

  // Lose one local poll during the synthetic restart, not the install request.
  const statusURL = url + '/updates/status';
  if (!mobile) await page.route(statusURL, route => route.abort(), { times: 1 });
  const statuses = [];
  page.on('response', response => {
    if (response.url() === statusURL && response.request().method() === 'GET') statuses.push(response.status());
  });
  if (mobile) await install.tap();
  else await install.press('Enter');
  if (!mobile) {
    await page.getByText(/Reconnecting to sync-lite/).waitFor({ timeout: 5000 });
    assert(await install.isDisabled());
  }
  await page.getByRole('heading', { name: 'Sign in to sync-lite' }).waitFor({ timeout: 10000 });
  assert.deepEqual(statuses, [401]);
  assert(!await about.isVisible());
  assert(!await page.getByText(/Synthetic update complete/).isVisible());
  await page.getByLabel('Password').fill('synthetic password for chain review');
  await button('Sign in').click();
  assert.equal(page.url(), url + '/about');
  assert(await about.isVisible());
  assert(await page.getByText('succeeded: Synthetic update complete', { exact: true }).isVisible());
  assert(!await review.isVisible());
  assert.deepEqual(actions, ['/updates/check', '/updates/review', '/updates/review', '/updates/install']);
  await page.getByRole('link', { name: 'Chain review', exact: true }).click();
  assert(await page.getByRole('heading', { name: 'Chain approval is on' }).isVisible());
}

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
      await checkApproval(page);
      await checkUpdates(page, url, mobile);
      await page.getByRole('button', { name: 'Log out' }).click();
      assert(await page.getByRole('heading', { name: 'Sign in to chain review' }).isVisible());
      assert(!(await page.context().cookies()).some(c => c.name === '__Host-sync-lite-admin'));
      await page.close();
    }
  } finally { await browser.close(); }
}
check().catch(err => { console.error(err); process.exitCode = 1; });
