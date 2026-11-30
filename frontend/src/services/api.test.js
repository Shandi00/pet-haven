import { toast } from 'react-hot-toast';
import api from './api';

vi.mock('react-hot-toast', () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

// 直接呼叫回應攔截器的錯誤處理（不實際發出請求）
const onError = (url, status = 401) => api.interceptors.response.handlers[0]
  .rejected({ response: { status, data: {} }, config: { url } })
  .catch(() => {});

describe('401 攔截器（T07 問題 B）', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    localStorage.setItem('token', 'old-token');
  });
  afterEach(() => {
    vi.runOnlyPendingTimers();
    vi.useRealTimers();
    localStorage.clear();
  });

  test.each(['/auth/login', '/auth/register', '/auth/google/verify'])(
    '%s 失敗是帳密或資料錯誤，不顯示「登入已過期」也不清掉登入狀態', async (url) => {
      await onError(url);
      expect(toast.error).not.toHaveBeenCalledWith('登入已過期，請重新登入');
      expect(localStorage.getItem('token')).toBe('old-token');
    });

  test('其他 API 回 401 仍視為登入過期', async () => {
    await onError('/adoptions/my-applications');
    expect(toast.error).toHaveBeenCalledWith('登入已過期，請重新登入');
    expect(localStorage.getItem('token')).toBeNull();
  });
});
