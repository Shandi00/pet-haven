const { test, expect } = require('@playwright/test');
const { answerGame } = require('./helpers/game');

// 配對小遊戲（T10）
// 登入帳號從環境變數帶入，不寫在程式裡；需要一般使用者（user）帳號，變數名稱見 frontend/.env.example。
const email = process.env.E2E_USER_EMAIL;
const password = process.env.E2E_USER_PASSWORD;

test.describe('配對小遊戲', () => {
  test.skip(!email || !password, '請先設定環境變數 E2E_USER_EMAIL、E2E_USER_PASSWORD（一般使用者帳號）');

  test('答完題目後看到毛孩類型與「看推薦」按鈕', async ({ page }) => {
    await page.goto('/login?redirect=/match-game', { waitUntil: 'networkidle' });
    await page.fill('input#email', email);
    await page.fill('input#password', password);
    await page.locator('button[type="submit"]').filter({ hasText: '登入' }).click();
    await page.waitForURL('**/match-game', { timeout: 20000 });

    // 直接進遊戲頁會先看到開場；這個測試帳號玩過的話按鈕是「再玩一次」
    await page.getByRole('button', { name: /^(開始遊戲|再玩一次)$/ }).click();
    // 選完會先顯示打勾與小狗的回應，約 1 秒後才換題；偏好沒填時前面會多幾題補問（選「都可以」）
    await answerGame(page, 0);

    // 每題都選第一個選項，結果是戶外冒險型（見 docs/features/配對遊戲題目對照表.md 的計分範例）
    await expect(page.getByRole('heading', { name: '戶外冒險型' })).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: '看推薦' }).click();
    await expect(page).toHaveURL(/\/recommendations$/);

    // 遊戲結果存在後端：配對檔案分頁顯示毛孩類型與「再玩一次」
    await page.goto('/profile?tab=matching');
    await expect(page.getByRole('heading', { name: '戶外冒險型' })).toBeVisible();
    await expect(page.getByRole('button', { name: '再玩一次' })).toBeVisible();
  });
});
