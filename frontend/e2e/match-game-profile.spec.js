// T18 新增遊戲案例：配對小遊戲的答案會寫進三份配對檔案，並改變真實 Top 3 的結果（T10 完成定義
// 「答案經對照表寫入既有 PUT /matching/profile/*；不同答案會改變推薦排序」）。
// 需要前後端都在執行，且已跑過 `npm run seed`。每次新註冊一個認養者，不動到固定測資。
const { test, expect, request: pwRequest } = require('@playwright/test');

const API = 'http://localhost:5000/api/';
const stamp = Date.now();
const USER = {
  username: `e2egame${stamp}`,
  email: `e2e-game-${stamp}@example.test`,
  password: 'E2eGame1x',
  firstName: 'E2E',
  lastName: 'Game',
};

let api;
let token;
const auth = () => ({ headers: { Authorization: `Bearer ${token}` } });

// 按 startButton（開場的「開始遊戲」或結果頁的「再玩一次」）玩完 8 題，每題都選第 optionIndex 個選項（0 = A、1 = B）
// 用頁面上的按鈕開始，不用 page.goto：登入轉址後立刻重新載入，測試裡曾回到登入頁（手動重新整理正常，不是網站問題）
async function playGame(page, startButton, optionIndex) {
  await page.getByRole('button', { name: startButton }).click();
  for (let i = 1; i <= 8; i += 1) {
    await expect(page.getByText(`第 ${i} 題／共 8 題`)).toBeVisible();
    await page.getByRole('group').getByRole('button').nth(optionIndex).click();
  }
}

async function top3() {
  const res = await api.get('matching/top3', auth());
  expect(res.ok(), await res.text()).toBeTruthy();
  return (await res.json()).data.items.map((i) => i.pet);
}

test.describe('配對小遊戲寫入配對檔案（T18）', () => {
  test.beforeAll(async () => {
    api = await pwRequest.newContext({ baseURL: API });
    const reg = await api.post('auth/register', { data: USER });
    expect(reg.status(), await reg.text()).toBe(201);
    token = (await reg.json()).token;
  });

  test.afterAll(async () => {
    await api?.dispose();
  });

  test('每題都選 A：三份檔案照對照表寫入，Top 3 套用過敏、小孩、其他寵物的硬條件；改選 B 再玩，推薦跟著改變', async ({ page }) => {
    test.setTimeout(180000); // Top 3 產生理由要等 Gemini，這個測試會取兩次

    await page.goto('/login?redirect=/match-game', { waitUntil: 'networkidle' });
    await page.evaluate(() => window.localStorage.removeItem('useMockData'));
    await page.fill('input#email', USER.email);
    await page.fill('input#password', USER.password);
    await page.locator('button[type="submit"]').filter({ hasText: '登入' }).click();
    await page.waitForURL('**/match-game', { timeout: 20000 });

    await playGame(page, '開始遊戲', 0);
    await expect(page.getByRole('heading', { name: '戶外冒險型' })).toBeVisible({ timeout: 15000 });

    // 對照表（docs/features/配對遊戲題目對照表.md）：每題 A 的效果
    const profile = (await (await api.get('matching/profile', auth())).json()).data;
    expect(profile.lifestyleProfile).toMatchObject(
      { activityLevel: 'high', availableTime: 'extensive', housingType: 'house-with-yard' });
    expect(profile.experienceProfile.petOwnershipExperience).toBe('experienced');
    expect(profile.environmentProfile).toMatchObject(
      { hasChildren: true, hasOtherPets: true, noiseSensitive: true, hasAllergies: true });
    expect(profile.gameProfile.petType.code).toBe('outdoor-buddy');
    expect(profile.gameProfile.answers).toHaveLength(8);

    // 硬條件（契約 §0）：過敏 → 不推薦貓；有小孩／其他寵物 → 不推薦標示「不適合」的動物
    const after = await top3();
    expect(after.length).toBeGreaterThan(0);
    for (const pet of after) {
      expect(pet.species, `${pet.name} 是貓，過敏的人不該被推薦`).not.toBe('cat');
      const detail = (await (await api.get(`pets/${pet._id}`)).json()).pet;
      const goodWith = detail.personality?.goodWith || {};
      expect(goodWith.children, `${pet.name} 不適合小孩`).not.toBe(false);
      expect(goodWith.otherPets, `${pet.name} 不適合其他寵物`).not.toBe(false);
    }

    // 再玩一次、每題選 B：活動量低、沒院子的透天、養過一兩隻、沒有小孩與其他寵物、不過敏
    // → 隨和陪伴型 3 分、居家宅宅型 2 分（對照表的計分），推薦要跟著換
    await playGame(page, '再玩一次', 1);
    await expect(page.getByRole('heading', { name: '隨和陪伴型' })).toBeVisible({ timeout: 15000 });
    const replay = (await (await api.get('matching/profile', auth())).json()).data;
    expect(replay.lifestyleProfile).toMatchObject(
      { activityLevel: 'low', availableTime: 'moderate', housingType: 'house-no-yard' });
    expect(replay.environmentProfile).toMatchObject({ hasChildren: false, hasAllergies: false });
    expect(replay.experienceProfile.petOwnershipExperience).toBe('intermediate');
    expect(replay.gameProfile.petType.code).toBe('balanced-buddy');
    const second = await top3();
    expect(second.map((p) => p._id), '不同答案的 Top 3 應該不同').not.toEqual(after.map((p) => p._id));
  });
});
