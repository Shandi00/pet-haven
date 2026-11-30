// T08「可正常寫入」：收容所在「發布送養」表單建立動物，體型、活動量、相處對象都存進資料庫。
// 需要前後端都在執行，且已跑過 `npm run seed`。測試建立的動物在結束時刪除。
const { test, expect, request: pwRequest } = require('@playwright/test');

const API = 'http://localhost:5000/api/';
// seed 測試帳號，只用在本機與 CI（見 AGENTS.md / backend/seed.py）
const SHELTER = { email: 'shelter@example.com', password: process.env.SEED_SHELTER_PASSWORD || 'shelter123' };
const NAME = `E2E建檔${Date.now() % 100000}`;
// 1×1 的 PNG
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==', 'base64');

// 表單的 label 沒有連到欄位，改用「label 後面的欄位」（同 adoption-flow.spec.js）
const field = (page, label) =>
  page.locator('label', { hasText: label }).locator('xpath=following-sibling::*[1]');

let api;
let token;

test.describe('發布送養表單寫入（T08）', () => {
  test.beforeAll(async () => {
    api = await pwRequest.newContext({ baseURL: API });
    const login = await api.post('auth/login', { data: SHELTER });
    expect(login.ok(), '收容所登入失敗，請先執行 npm run seed').toBeTruthy();
    token = (await login.json()).token;
  });

  test.afterAll(async () => {
    const { pets } = await (await api.get('pets', { params: { search: NAME } })).json();
    for (const p of pets || []) {
      await api.delete(`pets/${p._id}`, { headers: { Authorization: `Bearer ${token}` } });
    }
    await api?.dispose();
  });

  test('建立動物後，體型、活動量、相處對象都存進資料庫', async ({ page }) => {
    await page.goto('/login');
    await page.fill('input#email', SHELTER.email);
    await page.fill('input#password', SHELTER.password);
    await page.locator('button[type="submit"]').filter({ hasText: '登入' }).click();
    await page.waitForURL((url) => !url.pathname.startsWith('/login'));

    await page.goto('/pets/create');
    await page.locator('input[type="file"]').setInputFiles({ name: 'e2e.png', mimeType: 'image/png', buffer: PNG });
    await field(page, '名稱').fill(NAME);
    await field(page, '品種').fill('米克斯');
    await field(page, '毛色').fill('黑色');
    await field(page, '活動量').selectOption('high');
    await field(page, '體型').selectOption('large');
    await page.getByLabel('適合有小孩的家庭').selectOption('false');
    await page.getByLabel('適合與其他寵物相處').selectOption('true');
    await field(page, '詳細描述').fill(
      'E2E 測試建立的動物，用來確認發布送養表單的體型、活動量與相處對象欄位都會寫入資料庫，測試結束後會刪除。');
    await field(page, '城市').fill('台北市');

    const created = page.waitForResponse((r) => r.url().endsWith('/api/pets') && r.request().method() === 'POST');
    await page.getByRole('button', { name: '發布送養資訊' }).click();
    const resp = await created;
    expect(resp.status(), await resp.text()).toBe(201);

    const { pet } = await resp.json();
    const saved = (await (await api.get(`pets/${pet._id}`)).json()).pet;
    expect(saved.name).toBe(NAME);
    expect(saved.size).toBe('large');
    expect(saved.personality.activityLevel).toBe('high');
    expect(saved.personality.goodWith.children).toBe(false);
    expect(saved.personality.goodWith.otherPets).toBe(true);
    expect(saved.photos).toHaveLength(1);
  });
});
