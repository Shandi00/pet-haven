// T18 越權驗收：未登入回 401、別的收容所與認養者本人不能審核或完成申請（403），越權請求不會改到資料。
// 需要前後端都在執行，且已跑過 `npm run seed`（T08 固定測資：shelter@example.com、shelter2@example.com）。
// 每次執行建立一個新的認養者帳號與一筆申請（動物會變成「審核中」）；結束時由認養者取消申請，動物改回「待認養」。
const { test, expect, request: pwRequest } = require('@playwright/test');

const API = 'http://localhost:5000/api/';
// seed 測試帳號，只用在本機與 CI（見 AGENTS.md / backend/seed.py）；T08 的帳號與收容所同一組密碼
const SEED_PASSWORD = process.env.SEED_SHELTER_PASSWORD || 'shelter123';
const SHELTER = { email: 'shelter@example.com', password: SEED_PASSWORD };
const SHELTER2 = { email: 'shelter2@example.com', password: SEED_PASSWORD };

const stamp = Date.now();
const ADOPTER = {
  username: `e2eperm${stamp}`,
  email: `e2e-perm-${stamp}@example.test`,
  password: 'E2ePerm1x',
  firstName: 'E2E',
  lastName: 'Perm',
};

// 與畫面送出的欄位相同（見 AdoptionApplicationPage）；個資一律是假資料
const FORM = {
  applicantName: 'E2E 越權測試', email: `e2e-perm-${stamp}@example.com`, phone: '0900000000', age: 30,
  occupation: '測試員', housingType: 'apartment', housingOwnership: 'rented', address: '測試路1號',
  householdMembers: 1, noPetExperience: true, dailyCareTime: '3-5', veterinaryCare: '定期健康檢查（E2E 測試）',
  adoptionReason: 'E2E 越權測試', emergencyContact: { name: '測試聯絡人', phone: '0900000001' },
};

let api;
const tokens = {};
let pet; // { _id, name }
let adoptionId;

const auth = (who) => ({ headers: { Authorization: `Bearer ${tokens[who]}` } });

async function login(cred) {
  const res = await api.post('auth/login', { data: cred });
  expect(res.ok(), `${cred.email} 登入失敗，請先執行 npm run seed（T08 固定測資）`).toBeTruthy();
  return res.json();
}

async function uiLogin(page, { email, password }) {
  await page.goto('/login');
  await page.fill('input#email', email);
  await page.fill('input#password', password);
  await page.locator('button[type="submit"]').filter({ hasText: '登入' }).click();
  await page.waitForURL((url) => !url.pathname.startsWith('/login'));
}

async function adoptionStatus() {
  const res = await api.get('adoptions/my-pets-applications', { ...auth('shelter'), params: { limit: 100 } });
  const body = await res.json();
  const list = body.applications || body.data?.applications || [];
  return list.find((a) => a._id === adoptionId)?.status;
}

test.describe.serial('越權驗收（T18）', () => {
  test.beforeAll(async () => {
    api = await pwRequest.newContext({ baseURL: API });

    const reg = await api.post('auth/register', { data: ADOPTER });
    expect(reg.status(), await reg.text()).toBe(201);
    tokens.adopter = (await reg.json()).token;

    const shelter = await login(SHELTER);
    tokens.shelter = shelter.token;
    tokens.shelter2 = (await login(SHELTER2)).token;

    // 收容所自己、目前「待認養」的動物；取最後一隻，避開 adoption-flow 使用的第一隻
    const list = await api.get('pets', { params: { createdBy: shelter.user._id, limit: 50 } });
    const { pets } = await list.json();
    expect(pets.length, '收容所沒有待認養的動物，請執行 npm run seed').toBeGreaterThan(0);
    pet = { _id: pets.at(-1)._id, name: pets.at(-1).name };

    const apply = await api.post(`adoptions/apply/${pet._id}`, { ...auth('adopter'), data: FORM });
    expect(apply.status(), await apply.text()).toBe(201);
    adoptionId = (await apply.json()).data.adoption._id;
  });

  test.afterAll(async () => {
    // 申請人取消申請，後端會把動物改回「待認養」
    if (adoptionId && tokens.adopter) {
      await api.put(`adoptions/${adoptionId}/cancel`, { ...auth('adopter'), data: { reason: 'E2E 測試結束' } });
    }
    await api?.dispose();
  });

  test('未登入呼叫會改資料的 API 一律回 401', async () => {
    const calls = [
      ['POST 送出申請', api.post(`adoptions/apply/${pet._id}`, { data: FORM })],
      ['PUT 改申請狀態', api.put(`adoptions/${adoptionId}/status`, { data: { status: 'approved' } })],
      ['POST 審核申請', api.post(`adoptions/${adoptionId}/review`, { data: { decision: 'approved' } })],
      ['POST 完成認養', api.post(`adoptions/${adoptionId}/complete`, { data: {} })],
      ['POST 審核備註', api.post(`adoptions/${adoptionId}/notes`, { data: { note: 'x' } })],
      ['POST 新增動物', api.post('pets', { data: { name: 'x' } })],
      ['PUT 修改動物', api.put(`pets/${pet._id}`, { data: { adoptionStatus: 'adopted' } })],
      ['DELETE 刪除動物', api.delete(`pets/${pet._id}`)],
      ['POST 發私訊', api.post('messages', { data: { receiver: pet._id, content: 'x' } })],
    ];
    for (const [name, call] of calls) {
      expect((await call).status(), name).toBe(401);
    }
    expect(await adoptionStatus()).toBe('pending');
  });

  test('別的收容所不能審核、改狀態、加備註、完成申請，也不能改或刪別人的動物（403）', async () => {
    // 送出申請後動物會變成「審核中」，記下越權前的狀態做比對
    const petStatus = async () => {
      const body = await (await api.get(`pets/${pet._id}`)).json();
      return (body.pet || body).adoptionStatus;
    };
    const before = await petStatus();
    const calls = [
      ['審核申請', api.post(`adoptions/${adoptionId}/review`, { ...auth('shelter2'), data: { decision: 'approved' } })],
      ['改申請狀態', api.put(`adoptions/${adoptionId}/status`, { ...auth('shelter2'), data: { status: 'approved' } })],
      ['審核備註', api.post(`adoptions/${adoptionId}/notes`, { ...auth('shelter2'), data: { note: 'x' } })],
      ['完成認養', api.post(`adoptions/${adoptionId}/complete`, { ...auth('shelter2'), data: {} })],
      ['修改動物', api.put(`pets/${pet._id}`, { ...auth('shelter2'), data: { adoptionStatus: 'adopted' } })],
      ['刪除動物', api.delete(`pets/${pet._id}`, auth('shelter2'))],
    ];
    for (const [name, call] of calls) {
      expect((await call).status(), name).toBe(403);
    }
    // 越權請求沒有改到資料
    expect(await adoptionStatus()).toBe('pending');
    expect(await petStatus()).toBe(before);
  });

  test('認養者不能審核自己的申請，也不能看管理員的申請列表', async () => {
    const review = await api.post(`adoptions/${adoptionId}/review`, { ...auth('adopter'), data: { decision: 'approved' } });
    expect(review.status()).toBe(403);
    const adminList = await api.get('adoptions/admin/all', auth('adopter'));
    expect(adminList.status()).toBe(403);
    expect(await adoptionStatus()).toBe('pending');
  });

  test('管理員例外：可以看全部申請與統計，也可以處理別人動物的申請', async () => {
    // 管理員帳密只從環境變數讀取（用 backend/scripts/create_admin 建立），沒設定就略過
    const { E2E_ADMIN_EMAIL, E2E_ADMIN_PASSWORD } = process.env;
    test.skip(!E2E_ADMIN_EMAIL || !E2E_ADMIN_PASSWORD, '未設定 E2E_ADMIN_EMAIL／E2E_ADMIN_PASSWORD');
    const admin = await login({ email: E2E_ADMIN_EMAIL, password: E2E_ADMIN_PASSWORD });
    expect(admin.user.role).toBe('admin');
    tokens.admin = admin.token;

    const all = await api.get('adoptions/admin/all', auth('admin'));
    expect(all.status()).toBe(200);
    expect((await api.get('adoptions/admin/stats', auth('admin'))).status()).toBe(200);
    // 不是動物擁有者，但管理員可以處理；用不改狀態的審核備註驗證
    const note = await api.post(`adoptions/${adoptionId}/notes`, { ...auth('admin'), data: { note: 'E2E 管理員備註' } });
    expect(note.status(), await note.text()).toBe(200);
    expect(await adoptionStatus()).toBe('pending');
  });

  test('「收到的認養申請」只列出自己動物的申請', async ({ browser }) => {
    const ownerCtx = await browser.newContext();
    const owner = await ownerCtx.newPage();
    await uiLogin(owner, SHELTER);
    await owner.goto('/my-pets-applications');
    await expect(owner.getByRole('heading', { name: '收到的認養申請' })).toBeVisible();
    await expect(owner.getByText(`申請者: ${ADOPTER.username}`)).toBeVisible();

    const otherCtx = await browser.newContext();
    const other = await otherCtx.newPage();
    await uiLogin(other, SHELTER2);
    await other.goto('/my-pets-applications');
    await expect(other.getByRole('heading', { name: '收到的認養申請' })).toBeVisible();
    await expect(other.getByText(`申請者: ${ADOPTER.username}`)).toHaveCount(0);

    await ownerCtx.close();
    await otherCtx.close();
  });
});
