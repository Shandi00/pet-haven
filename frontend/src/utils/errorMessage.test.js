import { userErrorMessage, validationDetails } from './errorMessage';

test('後端回傳的訊息直接顯示', () => {
  expect(userErrorMessage({ response: { data: { message: '找不到此寵物' } } }, '失敗')).toBe('找不到此寵物');
  expect(userErrorMessage({ response: { data: { error: '您沒有權限' } } }, '失敗')).toBe('您沒有權限');
  expect(userErrorMessage(new Error('取消失敗：已完成的申請不能取消'), '失敗')).toBe('取消失敗：已完成的申請不能取消');
});

test('瀏覽器、axios、JSON 解析產生的技術訊息不顯示，改用預設文字', () => {
  expect(userErrorMessage(new TypeError('Failed to fetch'), '操作失敗')).toBe('操作失敗');
  expect(userErrorMessage(new SyntaxError('Unexpected token < in JSON at position 0'), '操作失敗')).toBe('操作失敗');
  const axiosError = Object.assign(new Error('Request failed with status code 500'), { isAxiosError: true });
  expect(userErrorMessage(axiosError, '操作失敗')).toBe('操作失敗');
  expect(userErrorMessage(new Error('{"success":false,"error":"x"}'), '操作失敗')).toBe('操作失敗'); // 不顯示 JSON
  expect(userErrorMessage(new Error('Network Error'), '操作失敗')).toBe('操作失敗'); // 沒有中文就不是給使用者看的
  expect(userErrorMessage(undefined, '操作失敗')).toBe('操作失敗');
  expect(userErrorMessage({ response: { data: { error: { code: 500 } } } }, '操作失敗')).toBe('操作失敗');
});

test('後端驗證細節只取中文說明，去掉欄位路徑與英文', () => {
  expect(validationDetails('Pet validation failed: description: 描述至少需要 50 個字元, size: 體型為必填項目'))
    .toBe('描述至少需要 50 個字元、體型為必填項目');
  expect(validationDetails('Validation failed: careRequirements.careLevel: `hard` is not a valid enum value')).toBe('');
  expect(validationDetails(undefined)).toBe('');
});
