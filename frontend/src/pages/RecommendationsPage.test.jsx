import React from 'react';
import { MemoryRouter, Routes, Route, useLocation } from 'react-router-dom';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import RecommendationsPage from './RecommendationsPage';
import { aiService } from '../services/aiService';

vi.mock('react-hot-toast', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock('../services/api', () => ({ matchingAPI: {}, aiAPI: {} }));
vi.mock('../services/aiService', async () => ({
  ...(await vi.importActual('../services/aiService')),
  aiService: { getProfile: vi.fn(), getTop3: vi.fn(), sendFeedback: vi.fn(), resetFeedback: vi.fn() },
}));

const pet = (id, name) => ({ _id: id, name, species: 'dog', breed: '米克斯', age: { value: 2, unit: 'years' }, size: 'medium', activityLevel: 'high', photo: '' });
const item = (id, name) => ({ pet: pet(id, name), score: 80, matchLevel: 'excellent', reason: { summary: `${name}的理由`, highlights: [], cautions: [], source: 'ai' } });
const top3 = (items, avoided = []) => ({ data: { success: true, data: { items, avoided, generatedAt: '2026-12-01T08:00:00.000Z' } } });

const profile = (gameProfile) => ({ data: { success: true, data: { lifestyleProfile: {}, gameProfile } } });
const PLAYED = { answers: [], petType: { code: 'outdoor-buddy', label: '戶外冒險型' }, completedAt: '2026-12-01T08:00:00.000Z' };

// 顯示有沒有帶「直接開始」，確認從推薦頁進遊戲時跳過開場
const GameProbe = () => <div>配對小遊戲頁{useLocation().state?.start ? '（直接開始）' : ''}</div>;

const renderPage = () =>
  render(
    <MemoryRouter initialEntries={['/recommendations']} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/recommendations" element={<RecommendationsPage />} />
        <Route path="/pets/:id" element={<div>動物詳情頁</div>} />
        <Route path="/match-game" element={<GameProbe />} />
      </Routes>
    </MemoryRouter>
  );

beforeEach(() => {
  vi.clearAllMocks();
  aiService.getProfile.mockResolvedValue(profile(PLAYED));
});

test('沒玩過配對遊戲時直接顯示推薦，不顯示分數與名次，最上面提示去玩遊戲', async () => {
  aiService.getProfile.mockResolvedValue(profile(null));
  // 後端對沒玩過的人不產生理由（reason: null）
  aiService.getTop3.mockResolvedValue(top3([{ ...item('a', '小黑'), reason: null }]));
  renderPage();

  expect(await screen.findByRole('heading', { name: '小黑' })).toBeInTheDocument();
  expect(aiService.getTop3).toHaveBeenCalledTimes(1);
  expect(screen.queryByText(/AI 依你的配對檔案/)).not.toBeInTheDocument();
  // 沒玩遊戲：只依填過的資料排除不適合的，不顯示分數、等級與名次
  expect(screen.queryByText('很適合')).not.toBeInTheDocument();
  expect(screen.queryByText(/^80/)).not.toBeInTheDocument();
  expect(screen.queryByText('1')).not.toBeInTheDocument();
  expect(screen.getByText('還沒有玩配對小遊戲？')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: '玩配對遊戲讓推薦更準' })).not.toBeInTheDocument();
});

test('沒玩過時按提示的「去玩配對遊戲」前往遊戲並直接開始', async () => {
  aiService.getProfile.mockResolvedValue(profile(null));
  aiService.getTop3.mockResolvedValue(top3([item('a', '小黑')]));
  renderPage();

  fireEvent.click(await screen.findByRole('button', { name: '去玩配對遊戲' }));
  expect(await screen.findByText('配對小遊戲頁（直接開始）')).toBeInTheDocument();
});

test('玩過遊戲時直接顯示推薦，標題下方顯示毛孩類型', async () => {
  aiService.getTop3.mockResolvedValue(top3([item('a', '小黑')]));
  renderPage();

  expect(await screen.findByRole('heading', { name: '小黑' })).toBeInTheDocument();
  expect(screen.getByText('你的毛孩類型：戶外冒險型')).toBeInTheDocument();
  expect(screen.getByText('很適合')).toBeInTheDocument(); // 玩過才顯示分數與等級
  expect(screen.getByText('1')).toBeInTheDocument();
  expect(screen.queryByText('還沒有玩配對小遊戲？')).not.toBeInTheDocument();
});

test('讀不到配對檔案時不擋，照常顯示推薦', async () => {
  aiService.getProfile.mockRejectedValue(new Error('Network Error'));
  aiService.getTop3.mockResolvedValue(top3([item('a', '小黑')]));
  renderPage();

  expect(await screen.findByRole('heading', { name: '小黑' })).toBeInTheDocument();
});

test('按「不適合」用回應直接換掉卡片並顯示「已避開」，送出期間按鈕停用、不會送兩次', async () => {
  aiService.getTop3.mockResolvedValue(top3([item('a', '小黑'), item('b', '豆豆'), item('c', '奶茶')]));
  let resolve;
  aiService.sendFeedback.mockReturnValue(new Promise((r) => { resolve = r; }));
  renderPage();

  const dislike = await screen.findByRole('button', { name: '小黑 不適合' });
  fireEvent.click(dislike);
  fireEvent.click(dislike); // 連點第二下
  expect(screen.getByRole('button', { name: '豆豆 適合' })).toBeDisabled();
  expect(aiService.sendFeedback).toHaveBeenCalledTimes(1);
  expect(aiService.sendFeedback).toHaveBeenCalledWith('a', 'dislike');

  resolve(top3([item('b', '豆豆'), item('c', '奶茶'), item('d', '雪球')],
    [{ petId: 'a', name: '小黑', note: '已避開：小黑（狗，活動量高），並降低相似動物的排序' }]));
  expect(await screen.findByRole('heading', { name: '雪球' })).toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: '小黑' })).not.toBeInTheDocument();
  expect(screen.getByText('已避開：小黑（狗，活動量高），並降低相似動物的排序')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: '豆豆 適合' })).toBeEnabled();
  expect(aiService.getTop3).toHaveBeenCalledTimes(1); // 沒有重新讀取整頁
});

test('沒有任何推薦時顯示空狀態，「重新開始」會清除回饋並重新讀取', async () => {
  aiService.getTop3.mockResolvedValueOnce(top3([], [{ petId: 'a', name: '小黑', note: '已避開：小黑' }]))
    .mockResolvedValueOnce(top3([item('a', '小黑')]));
  aiService.resetFeedback.mockResolvedValue({ data: { success: true, data: { cleared: 1 } } });
  renderPage();

  expect(await screen.findByText('目前沒有符合條件的毛孩')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: '重新開始' }));
  expect(await screen.findByRole('heading', { name: '小黑' })).toBeInTheDocument();
  expect(aiService.resetFeedback).toHaveBeenCalledTimes(1);
});

test('按「適合」記錄後前往動物詳情頁', async () => {
  aiService.getTop3.mockResolvedValue(top3([item('a', '小黑')]));
  aiService.sendFeedback.mockResolvedValue({ data: { success: true, data: { recorded: true } } });
  renderPage();

  fireEvent.click(await screen.findByRole('button', { name: '小黑 適合' }));
  expect(await screen.findByText('動物詳情頁')).toBeInTheDocument();
  expect(aiService.sendFeedback).toHaveBeenCalledWith('a', 'like');
});

test('讀取失敗時顯示後端訊息，沒有訊息時顯示連線失敗，可以重試', async () => {
  aiService.getTop3.mockRejectedValueOnce({ response: { data: { success: false, message: '呼叫太頻繁，請稍後再試' } } })
    .mockRejectedValueOnce(new Error('Network Error'))
    .mockResolvedValueOnce(top3([item('a', '小黑')]));
  renderPage();

  expect(await screen.findByRole('alert')).toHaveTextContent('呼叫太頻繁，請稍後再試');
  fireEvent.click(screen.getByRole('button', { name: '重試' }));
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('連線失敗，請稍後再試'));
  fireEvent.click(screen.getByRole('button', { name: '重試' }));
  expect(await screen.findByRole('heading', { name: '小黑' })).toBeInTheDocument();
});

test('玩過遊戲時，上方按鈕是「再玩一次配對遊戲」，按下直接開始', async () => {
  aiService.getTop3.mockResolvedValue(top3([item('a', '小黑')]));
  renderPage();

  fireEvent.click(await screen.findByRole('button', { name: '再玩一次配對遊戲' }));
  expect(await screen.findByText('配對小遊戲頁（直接開始）')).toBeInTheDocument();
});
