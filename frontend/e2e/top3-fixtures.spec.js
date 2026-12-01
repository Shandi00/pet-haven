// T08「供前端、配對與 AI 驗證共用」：用 seed 的固定測資帳號打開真實的推薦頁（不用假資料模式）。
// 需要前後端都在執行，且已跑過 `npm run seed`（T08 固定測資）。只讀取推薦，不按適合／不適合，不會改到固定測資。
// 後端有設定 GEMINI_API_KEY 時理由會呼叫 Gemini，失敗或逾時會退回規則理由，兩種都算通過。
const { test, expect } = require('@playwright/test');

// seed 測試帳號，只用在本機與 CI（見 AGENTS.md / backend/seed.py）；T08 的帳號與收容所同一組密碼
const PASSWORD = process.env.SEED_SHELTER_PASSWORD || 'shelter123';
const FULL = 'adopter.full@example.com'; // 配對檔案填滿、有小孩
const EMPTY = 'adopter.empty@example.com'; // 配對檔案全空
const NO_CHILDREN_PET = '阿虎'; // seed 的固定測資動物：不適合小孩（backend/seed.py FIXTURE_PET_NO_CHILDREN）

async function loginTo(page, email, path) {
  await page.goto(`/login?redirect=${encodeURIComponent(path)}`, { waitUntil: 'networkidle' });
  // 確定不是假資料模式
  await page.evaluate(() => window.localStorage.removeItem('useMockData'));
  await page.fill('input#email', email);
  await page.fill('input#password', PASSWORD);
  await page.locator('button[type="submit"]').filter({ hasText: '登入' }).click();
  await page.waitForURL(`**${path}`, { timeout: 20000 });
}

const dislikeButtons = (page) => page.getByRole('button', { name: / 不適合$/ });

test.describe('真實 Top 3 與 T08 固定測資', () => {
  test('沒玩過遊戲的帳號，推薦頁照樣顯示推薦但沒有分數，最上面提示去玩遊戲', async ({ page }) => {
    test.setTimeout(90000);
    await loginTo(page, EMPTY, '/recommendations');
    await expect(page.getByText('還沒有玩配對小遊戲？')).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole('button', { name: '去玩配對遊戲' })).toBeVisible();
    await expect(dislikeButtons(page).first()).toBeVisible({ timeout: 45000 });
    await expect(page.getByText(/^\d+ 分$/)).toHaveCount(0);
  });

  test('沒玩過遊戲但有小孩的帳號看到 3 隻推薦（沒有分數與理由），不適合小孩的阿虎被篩掉', async ({ page }) => {
    test.setTimeout(90000); // 第一次產生理由要等 Gemini，最多約 8 秒一隻
    await loginTo(page, FULL, '/recommendations');
    // 固定測資帳號沒玩過遊戲：直接顯示推薦（硬條件照樣套用），不顯示分數

    await expect(dislikeButtons(page)).toHaveCount(3, { timeout: 45000 });
    const names = await dislikeButtons(page).evaluateAll(
      (els) => els.map((el) => el.getAttribute('aria-label').replace(/ 不適合$/, '')));
    expect(names).not.toContain(NO_CHILDREN_PET);
    expect(new Set(names).size).toBe(3);

    // 沒玩過配對遊戲：不產生推薦理由（後端 reason 為 null），卡片只有基本資料
    await expect(page.getByRole('list', { name: '推薦原因' })).toHaveCount(0);
    await expect(page.getByText(/AI 依你的配對檔案|目前使用規則推薦/)).toHaveCount(0);
  });
});
