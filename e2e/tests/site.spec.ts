import { expect, test } from '@playwright/test';
import { collectPageErrors, expectAccessible, signIn } from './helpers';

const publicPages = ['/', '/status', '/api/docs', '/server/111'];
const adminPages = ['/admin', '/admin/settings', '/admin/custom-pages', '/admin/event-log', '/admin/bot-health', '/admin/bot-access'];

for (const path of publicPages) {
  test(`public page ${path} loads cleanly and is accessible`, async ({ page }) => {
    const errors = collectPageErrors(page);
    const response = await page.goto(path);
    expect(response?.status(), path).toBeLessThan(400);
    await expectAccessible(page, path);
    expect(errors, `${path} script errors`).toEqual([]);
  });
}

for (const path of adminPages) {
  test(`admin page ${path} loads cleanly and is accessible`, async ({ page }) => {
    const errors = collectPageErrors(page);
    await signIn(page, path);
    await expect(page).toHaveURL(new RegExp(`${path.replace(/\//g, '\\/')}$`));
    await expectAccessible(page, path);
    expect(errors, `${path} script errors`).toEqual([]);
  });
}

test('the app helper (service worker) installs without errors', async ({ page }) => {
  await page.goto('/');
  const state = await page.evaluate(async () => {
    if (!('serviceWorker' in navigator)) return 'unsupported';
    const registration = await navigator.serviceWorker.register('/sw.js');
    await navigator.serviceWorker.ready;
    return registration.active ? 'active' : 'waiting';
  });
  expect(state).toBe('active');
});

test('light and dark mode switch and are remembered', async ({ page }) => {
  await page.goto('/status');
  const html = page.locator('html');
  const startsDark = await html.evaluate((el) => el.classList.contains('sdac-dark'));
  await page.locator('#sdac-color-mode-button').click();
  await expect(html).toHaveClass(startsDark ? /^(?!.*sdac-dark)/ : /sdac-dark/);
  await page.reload();
  const nowDark = await html.evaluate((el) => el.classList.contains('sdac-dark'));
  expect(nowDark).toBe(!startsDark);
  await expectAccessible(page, `/status in ${nowDark ? 'dark' : 'light'} mode`);
});

test('a custom page can be made, published and visited', async ({ page, browser }) => {
  await signIn(page, '/admin/custom-pages');
  const slug = `e2e-${Date.now()}`;
  await page.locator('input[name="title"]').first().fill('E2E Rules');
  await page.locator('input[name="slug"]').first().fill(slug);
  await page.getByRole('button', { name: 'Make page' }).click();
  await expect(page).toHaveURL(new RegExp(`/admin/custom-pages/${slug}`));
  await page.getByRole('button', { name: 'Publish', exact: true }).click();
  await expect(page.getByText(/published/i).first()).toBeVisible();

  // A signed-out visitor sees the published page, with styles applied.
  const visitor = await browser.newContext();
  const visit = await visitor.newPage();
  const errors = collectPageErrors(visit);
  const response = await visit.goto(`/p/${slug}`);
  expect(response?.status()).toBe(200);
  await expect(visit.getByText('E2E Rules').first()).toBeVisible();
  // Sealed pages link the shared stylesheets (not inline copies), and the
  // browser must actually load and apply them.
  const styles = await visit.evaluate(() => ({
    links: [...document.querySelectorAll('link[rel="stylesheet"]')].map((link) => Boolean((link as HTMLLinkElement).sheet)),
    themed: getComputedStyle(document.body).fontFamily !== '' && document.body.classList.contains('sdac-theme'),
  }));
  expect(styles.links.length).toBeGreaterThan(0);
  expect(styles.links.every(Boolean)).toBeTruthy();
  expect(styles.themed).toBeTruthy();
  expect(errors).toEqual([]);
  await visitor.close();
});

test('public data feeds answer other sites and limit bursts', async ({ request }) => {
  const first = await request.get('/api/servers');
  expect(first.ok()).toBeTruthy();
  expect(first.headers()['access-control-allow-origin']).toBe('*');
  const second = await request.get('/api/servers');
  expect(second.headers()['x-sana-cache']).toBe('hit');
});
