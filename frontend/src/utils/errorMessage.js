// 畫面上只能出現給使用者看的錯誤說明；技術細節（堆疊、JSON、瀏覽器或 axios 的英文錯誤）只留在 console。
const HAS_CJK = /[一-鿿]/;

// 後端的訊息（{ message } 或 { error } 字串）優先；我們自己 throw new Error(中文說明) 的也可以顯示。
// 其他（TypeError: Failed to fetch、JSON 解析錯誤、axios 的 Request failed…、沒有中文的訊息）一律用 fallback
export const userErrorMessage = (error, fallback = '發生錯誤，請稍後再試') => {
  const data = error?.response?.data;
  const fromServer = [data?.message, data?.error].find((m) => typeof m === 'string' && m.trim());
  if (fromServer) return fromServer;
  const own = error instanceof Error && error.constructor === Error && !error.isAxiosError ? error.message : '';
  return own && HAS_CJK.test(own) && !/^\s*[{[]/.test(own) ? own : fallback;
};

// 後端驗證錯誤的 details 形如「Pet validation failed: description: 描述至少需要 50 個字元, size: …」，
// 只取有中文的說明，用「、」串起來；沒有可顯示的就回空字串
export const validationDetails = (details) => {
  if (typeof details !== 'string') return '';
  return details
    .replace(/^[\w ]*validation failed:\s*/i, '')
    .split(/,\s*(?=[\w.[\]]+: )/)
    .map((part) => part.replace(/^[\w.[\]]+:\s*/, '').trim())
    .filter((m) => HAS_CJK.test(m))
    .join('、');
};
