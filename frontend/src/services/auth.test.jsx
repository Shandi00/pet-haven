import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { AuthProvider, useAuth } from './auth';
import { authAPI } from './api';

vi.mock('./api', () => ({ authAPI: { getCurrentUser: vi.fn(), logout: vi.fn() } }));
vi.mock('react-hot-toast', () => ({ __esModule: true, default: { success: vi.fn(), error: vi.fn() } }));

const Name = () => {
  const { user } = useAuth();
  return <p>{user?.firstName || '沒有登入'}</p>;
};

beforeEach(() => {
  localStorage.setItem('token', 't');
  localStorage.setItem('user', JSON.stringify({ _id: 'u1', firstName: '舊名字' }));
});
afterEach(() => localStorage.clear());

test('重新開啟網站時先顯示存下來的資料，再換成後端最新的資料', async () => {
  authAPI.getCurrentUser.mockResolvedValue({ data: { user: { _id: 'u1', firstName: '新名字' } } });
  render(<AuthProvider><Name /></AuthProvider>);
  expect(await screen.findByText('新名字')).toBeInTheDocument();
  expect(JSON.parse(localStorage.getItem('user')).firstName).toBe('新名字');
});

const LogoutButton = () => {
  const { user, logout } = useAuth();
  return <button onClick={logout}>{user ? '登出' : '已登出'}</button>;
};

test.each([
  ['後端成功', () => Promise.resolve({ data: { revoked: true } })],
  ['後端失敗', () => Promise.reject(new Error('offline'))],
])('登出時把目前的 token 交給後端撤銷，%s都會清掉登入狀態', async (_, result) => {
  authAPI.getCurrentUser.mockResolvedValue({ data: { user: { _id: 'u1', firstName: '舊名字' } } });
  authAPI.logout.mockImplementation(result);
  render(<AuthProvider><LogoutButton /></AuthProvider>);

  fireEvent.click(await screen.findByRole('button', { name: '登出' }));
  expect(authAPI.logout).toHaveBeenCalledWith('t');
  expect(screen.getByRole('button', { name: '已登出' })).toBeInTheDocument();
  expect(localStorage.getItem('token')).toBeNull();
  expect(localStorage.getItem('user')).toBeNull();
});

test('讀不到後端時保留原本的資料', async () => {
  authAPI.getCurrentUser.mockRejectedValue(new Error('offline'));
  render(<AuthProvider><Name /></AuthProvider>);
  expect(await screen.findByText('舊名字')).toBeInTheDocument();
  await waitFor(() => expect(authAPI.getCurrentUser).toHaveBeenCalled());
  expect(JSON.parse(localStorage.getItem('user')).firstName).toBe('舊名字');
});
