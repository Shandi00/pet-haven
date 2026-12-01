// 配對小遊戲 e2e 共用：偏好沒填時會在 8 題前面補問（物種、體型、年齡、個性），題數不固定。
// 補問題目一律選「都可以」（寫入空陣列，不限制推薦），正式 8 題選第 optionIndex 個選項（0 = A、1 = B）。
const { expect } = require('@playwright/test');

// 已經在第 1 題時呼叫；回傳實際作答的題數
async function answerGame(page, optionIndex) {
  const first = page.getByText(/^第 1 題／共 \d+ 題$/);
  await expect(first).toBeVisible({ timeout: 15000 });
  const total = Number((await first.innerText()).match(/共 (\d+) 題/)[1]);
  for (let i = 1; i <= total; i += 1) {
    await expect(page.getByText(`第 ${i} 題／共 ${total} 題`)).toBeVisible();
    const options = page.getByRole('group').getByRole('button');
    const anything = options.filter({ hasText: '都可以' });
    await ((await anything.count()) ? anything : options.nth(optionIndex)).click();
  }
  return total;
}

module.exports = { answerGame };
