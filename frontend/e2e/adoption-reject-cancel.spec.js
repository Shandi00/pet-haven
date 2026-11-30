// T18 新增申請案例：收容所在畫面上拒絕申請（附原因）、認養者在畫面上取消申請，兩種情況動物都回到「待認養」。
// adoption-flow.spec.js 測的是核准 → 完成，這裡補上另外兩條路。
// 需要前後端都在執行，且已跑過 `npm run seed`。每次新註冊一個認養者；申請以 API 送出（送出表單的畫面由 adoption-flow 測）。
const { test, expect, request: pwRequest } = require('@playwright/test');

const API = 'http://localhost:5000/api/';
// seed 測試帳號，只用在本機與 CI（見 AGENTS.md / backend/seed.py）
const SHELTER = { email: 'shelter@example.com', password: process.env.SEED_SHELTER_PASSWORD || 'shelter123' };

const stamp = Date.now();
const ADOPTER = {
  username: `e2erej${stamp}`,
  email: `e2e-reject-${stamp}@example.test`,
  password: 'E2eReject1',
  firstName: 'E2E',
  lastName: 'Reject',
};
const REASON = `E2E 拒絕原因 ${stamp}`;
// 與畫面送出的欄位相同（見 AdoptionApplicationPage）；個資一律是假資料
const FORM = {
  applicantName: 'E2E 拒絕測試', email: `e2e-reject-${stamp}@example.com`, phone: '0900000000', age: 30,
  occupation: '測試員', housingType: 'apartment', housingOwnership: 'rented', address: '測試路1號',
  householdMembers: 1, noPetExperience: true, dailyCareTime: '3-5', veterinaryCare: '定期健康檢查（E2E 測試）',
  adoptionReason: 'E2E 拒絕與取消測試', emergencyContact: { name: '測試聯絡人', phone: '0900000001' },
};

let api;
let adopterToken;
let pet; // { _id, name }

async function uiLogin(page, { email, password }) {
  await page.goto('/login');
  await page.fill('input#email', email);
  await page.fill('input#password', password);
  await page.locator('button[type="submit"]').filter({ hasText: '登入' }).click();
  await page.waitForURL((url) => !url.pathname.startsWith('/login'));
}

async function apply() {
  const res = await api.post(`adoptions/apply/${pet._id}`,
    { headers: { Authorization: `Bearer ${adopterToken}` }, data: FORM });
  expect(res.status(), await res.text()).toBe(201);
}

async function petStatus() {
  const body = await (await api.get(`pets/${pet._id}`)).json();
  return (body.pet || body).adoptionStatus;
}

// /my-applications 裡這隻動物的卡片；同一隻動物會有兩筆（先拒絕、後取消），用狀態文字區分
const adopterCard = (page, status) => page.locator('div')
  .filter({ has: page.getByRole('link', { name: pet.name, exact: true }) })
  .filter({ has: page.getByRole('link', { name: '查看寵物詳情' }) })
  .filter({ hasText: status })
  .last();

test.describe.serial('認養申請：拒絕與取消（T18）', () => {
  test.beforeAll(async () => {
    api = await pwRequest.newContext({ baseURL: API });
    const reg = await api.post('auth/register', { data: ADOPTER });
    expect(reg.status(), await reg.text()).toBe(201);
    adopterToken = (await reg.json()).token;

    const login = await api.post('auth/login', { data: SHELTER });
    expect(login.ok(), '收容所登入失敗，請先執行 npm run seed').toBeTruthy();
    const { user } = await login.json();
    const { pets } = await (await api.get('pets', { params: { createdBy: user._id, limit: 50 } })).json();
    expect(pets.length, '收容所待認養的動物不足，請執行 npm run seed').toBeGreaterThan(1);
    // 取第二隻，避開 adoption-flow（第一隻）與 permissions（最後一隻）
    pet = { _id: pets[1]._id, name: pets[1].name };
  });

  test.afterAll(async () => {
    await api?.dispose();
  });

  test('收容所在畫面上拒絕申請並填原因，認養者看到「已拒絕」與原因，動物回到待認養', async ({ browser }) => {
    test.setTimeout(90000);
    await apply();
    expect(await petStatus()).toBe('pending'); // 送出申請後變成審核中

    const shelterCtx = await browser.newContext();
    const shelter = await shelterCtx.newPage();
    await uiLogin(shelter, SHELTER);
    await shelter.goto('/my-pets-applications');
    await expect(shelter.getByRole('heading', { name: '收到的認養申請' })).toBeVisible();
    const card = shelter.locator('div')
      .filter({ hasText: `申請者: ${ADOPTER.username}` })
      .filter({ has: shelter.getByRole('button', { name: '查看申請詳情' }) })
      .last();
    await expect(card).toContainText('待審核');
    await card.getByRole('button', { name: '拒絕' }).click();

    const dialog = shelter.getByRole('dialog', { name: `拒絕 ${pet.name} 的申請` });
    await expect(dialog.getByRole('button', { name: '確定拒絕' })).toBeDisabled(); // 沒填原因不能送出
    await dialog.getByLabel('拒絕原因').fill(REASON);
    await dialog.getByRole('button', { name: '確定拒絕' }).click();
    await expect(card).toContainText('已拒絕');
    await shelterCtx.close();

    expect(await petStatus()).toBe('available');

    const adopterCtx = await browser.newContext();
    const adopter = await adopterCtx.newPage();
    await uiLogin(adopter, ADOPTER);
    await adopter.goto('/my-applications');
    const mine = adopterCard(adopter, '已拒絕');
    await expect(mine).toContainText(REASON);
    await expect(mine.getByRole('button', { name: '取消申請' })).toHaveCount(0); // 已拒絕的不能再取消
    await adopterCtx.close();
  });

  test('認養者在畫面上取消申請，狀態變成「已取消」，動物回到待認養', async ({ browser }) => {
    test.setTimeout(90000);
    await apply(); // 被拒絕後可以再申請同一隻
    expect(await petStatus()).toBe('pending');

    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    await uiLogin(page, ADOPTER);
    await page.goto('/my-applications');
    const card = adopterCard(page, '待審核');
    await card.getByRole('button', { name: '取消申請' }).click();
    const dialog = page.getByRole('dialog', { name: '確定要取消申請？' });
    await expect(dialog).toContainText(pet.name);
    await dialog.getByRole('button', { name: '確定取消' }).click();
    await expect(dialog).toHaveCount(0);
    await expect(adopterCard(page, '已取消')).toBeVisible();
    await ctx.close();

    expect(await petStatus()).toBe('available');
  });
});
