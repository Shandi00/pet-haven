import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { toast } from 'react-hot-toast';
import { EyeOff, Gamepad2, PawPrint, RotateCcw, SearchX } from 'lucide-react';
import { Button, Skeleton } from '../components/ui';
import EmptyState from '../components/EmptyState';
import { TYPE_ICONS } from '../components/PetTypeCard';
import Top3Card from '../components/Top3Card';
import { petTypes } from '../data/matchGameQuestions';
import { aiService, errorMessage } from '../services/aiService';

// Top 3 推薦與回饋（T15）：按「不適合」時用回應的 items 直接換掉卡片，不重新整理頁面。
// 沒玩過配對遊戲（T10）時照樣顯示推薦，但只依使用者填過的資料做硬條件篩選，不顯示分數與名次，
// 最上面提示去玩遊戲（2026-12-01，原本先擋一張「先陪我玩個小遊戲吧！」卡片）
const RecommendationsPage = () => {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [status, setStatus] = useState('loading'); // loading | ready | error
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false); // 送出回饋期間停用所有卡片的按鈕，避免連點送出兩次
  const [played, setPlayed] = useState(true); // 讀不到配對檔案時當成玩過，照舊顯示分數
  const [petType, setPetType] = useState(null);

  const load = useCallback(async () => {
    setStatus('loading');
    try {
      setData((await aiService.getTop3()).data.data);
      setStatus('ready');
    } catch (e) {
      setError(errorMessage(e));
      setStatus('error');
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = (await aiService.getProfile()).data?.data;
        if (cancelled) return;
        setPlayed(!profile || Boolean(profile.gameProfile));
        setPetType(profile?.gameProfile?.petType || null);
      } catch {
        // 讀不到配對檔案時不擋，照常顯示推薦，主線不中斷
      }
      if (cancelled) return;
      load();
    })();
    return () => {
      cancelled = true;
    };
  }, [load]);

  const dislike = async (pet) => {
    if (busy) return;
    setBusy(true);
    try {
      const next = (await aiService.sendFeedback(pet._id, 'dislike')).data.data;
      setData(next);
      if (next.avoided?.[0]?.note) toast.success(next.avoided[0].note);
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const like = async (pet) => {
    if (busy) return;
    setBusy(true);
    try {
      await aiService.sendFeedback(pet._id, 'like');
    } catch {
      // 「適合」只是記錄，失敗也照樣帶去動物頁面
    }
    navigate(`/pets/${pet._id}`);
  };

  const restart = async () => {
    setBusy(true);
    try {
      await aiService.resetFeedback();
      await load();
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const items = data?.items || [];
  const avoided = data?.avoided || [];
  const typeLabel = petType && (petTypes.find((t) => t.code === petType.code)?.label || petType.label);
  const TypeIcon = (petType && TYPE_ICONS[petType.code]) || PawPrint;

  return (
    <div className="min-h-screen bg-gray-50 py-8">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8">
        {!played && (
          <div className="mb-6 flex flex-col gap-3 rounded-lg border border-primary-200 bg-primary-50 p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3">
              <Gamepad2 className="mt-0.5 h-5 w-5 shrink-0 text-primary-600" aria-hidden="true" />
              <div>
                <p className="font-semibold text-gray-900">還沒有玩配對小遊戲？</p>
                <p className="text-sm text-gray-700">目前只依你填過的資料排除不適合的毛孩，還沒有配對分數。玩過之後，推薦會依合適程度排序並顯示分數。</p>
              </div>
            </div>
            <Button onClick={() => navigate('/match-game', { state: { start: true } })} className="shrink-0 self-start sm:self-center">
              去玩配對遊戲
            </Button>
          </div>
        )}

        <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4 mb-6">
          <div>
            <h1 className="text-2xl sm:text-3xl font-bold text-gray-900">為你推薦的 3 隻毛孩</h1>
            <p className="mt-1 text-gray-600">
              {played ? '依你的配對檔案排序；' : ''}按「不適合」會換一批，並降低相似動物的排序
            </p>
            {typeLabel && (
              <p className="mt-3 inline-flex items-center gap-1.5 rounded-full bg-primary-50 px-3 py-1 text-sm font-medium text-primary-700">
                <TypeIcon className="h-4 w-4" aria-hidden="true" />
                你的毛孩類型：{typeLabel}
              </p>
            )}
          </div>
          {played && (
            <Button variant="outline" onClick={() => navigate('/match-game', { state: { start: true } })} className="inline-flex items-center gap-2 self-start">
              <Gamepad2 className="w-4 h-4" aria-hidden="true" />
              再玩一次配對遊戲
            </Button>
          )}
        </div>

        {status === 'loading' && (
          <div className="grid gap-6 md:grid-cols-3" role="status" aria-label="載入中">
            {[0, 1, 2].map((i) => <Skeleton key={i} variant="rect" height="28rem" />)}
          </div>
        )}

        {status === 'error' && (
          <div role="alert" className="bg-white rounded-lg border border-red-200 p-8 text-center">
            <p className="text-red-600">{error}</p>
            <Button className="mt-4" onClick={load}>重試</Button>
          </div>
        )}

        {status === 'ready' && (
          <>
            {avoided.length > 0 && (
              <div className="mb-6 rounded-lg bg-white border border-gray-200 p-4" aria-live="polite">
                <p className="flex items-center gap-2 text-sm font-medium text-gray-700">
                  <EyeOff className="w-4 h-4" aria-hidden="true" />
                  已避開 {avoided.length} 隻
                </p>
                <ul className="mt-2 space-y-1 text-sm text-gray-600">
                  {avoided.slice(0, 3).map((a) => <li key={a.petId}>{a.note}</li>)}
                </ul>
              </div>
            )}

            {items.length > 0 ? (
              <div className="grid gap-6 md:grid-cols-3">
                {items.map((item, i) => (
                  <Top3Card key={item.pet._id} item={item} rank={played ? i + 1 : undefined} showScore={played}
                    onLike={like} onDislike={dislike} disabled={busy} />
                ))}
              </div>
            ) : (
              <div className="bg-white rounded-lg border border-gray-200">
                <EmptyState
                  icon={SearchX}
                  title="目前沒有符合條件的毛孩"
                  description="可能是條件太嚴格，或你已經避開了所有動物。可以清除「不適合」紀錄重新開始，或到「尋找毛小孩」看看全部動物。"
                  showAction={false}
                />
                <div className="flex flex-col sm:flex-row justify-center gap-3 pb-10">
                  <Button onClick={restart} disabled={busy} className="inline-flex items-center justify-center gap-2">
                    <RotateCcw className="w-4 h-4" aria-hidden="true" />
                    重新開始
                  </Button>
                  <Button variant="outline" onClick={() => navigate('/pets')}>尋找毛小孩</Button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};

export default RecommendationsPage;
