import asyncio
import json

import pytest

from app.services import ai_chat, knowledge_base, llm

FAQ = [{"id": "faq-cat-001", "title": "新手養貓準備清單", "content": "準備貓砂盆與貓砂、飼料與水碗。", "source": "範例"},
       {"id": "faq-cat-002", "title": "貓咪結紮", "content": "結紮可以減少流浪貓。", "source": "範例"}]


def answer(message, history=None):
    return asyncio.run(ai_chat.answer(message, history or []))


def _llm(monkeypatch, reply):
    """把 generate_json 換成固定回覆，並記下送出的提示。"""
    calls = []

    async def fake(system, prompt):
        calls.append((system, prompt))
        return reply

    monkeypatch.setattr(llm, "generate_json", fake)
    return calls


@pytest.mark.parametrize("message", ["我的貓一直嘔吐怎麼辦", "狗狗拉肚子要吃什麼藥", "可以推薦獸醫嗎"])
def test_medical_question_refused_without_llm(monkeypatch, message):
    monkeypatch.setattr(knowledge_base, "search", lambda q, k=3: FAQ)
    calls = _llm(monkeypatch, {"reply": "x", "usedIds": ["faq-cat-001"]})
    res = answer(message)
    assert res["refused"] is True and res["source"] == "rule" and res["sources"] == []
    assert "獸醫" in res["reply"] and not calls


def test_empty_knowledge_base_says_unknown_without_llm(monkeypatch):
    monkeypatch.setattr(knowledge_base, "search", lambda q, k=3: [])
    monkeypatch.setattr(knowledge_base, "all_entries", lambda: [])
    calls = _llm(monkeypatch, {"reply": "亂編的答案", "usedIds": []})
    res = answer("兔子可以吃巧克力嗎")
    assert res["source"] == "rule" and res["sources"] == [] and res["refused"] is False
    assert "不知道" in res["reply"] and not calls


def test_keyword_miss_lets_llm_pick_from_whole_knowledge_base(monkeypatch):
    # 「甜食」字面上對不到條目，改把整份知識庫交給 Gemini 依語意挑選，回答附上它引用的條目
    whole = FAQ + [{"id": "faq-dog-002", "title": "狗不能吃的食物", "content": "巧克力、含木醣醇的口香糖對狗有害。",
                    "source": "範例"}]
    monkeypatch.setattr(knowledge_base, "search", lambda q, k=3: [])
    monkeypatch.setattr(knowledge_base, "all_entries", lambda: whole)
    calls = _llm(monkeypatch, {"reply": "巧克力和含木醣醇的口香糖對狗有害，甜食最好不要餵。", "usedIds": ["faq-dog-002"]})
    res = answer("狗可以吃甜食嗎")
    assert res["source"] == "ai" and res["sources"] == [{"title": "狗不能吃的食物", "ref": "faq-dog-002"}]
    assert {e["id"] for e in json.loads(calls[0][1])["knowledge"]} == {"faq-cat-001", "faq-cat-002", "faq-dog-002"}


def test_keyword_miss_and_llm_cites_nothing_says_unknown(monkeypatch):
    monkeypatch.setattr(knowledge_base, "search", lambda q, k=3: [])
    monkeypatch.setattr(knowledge_base, "all_entries", lambda: FAQ)
    _llm(monkeypatch, {"reply": "今天台北晴天。", "usedIds": []})
    res = answer("台北今天天氣如何")
    assert res["source"] == "rule" and res["sources"] == [] and "不知道" in res["reply"]


BAD_LLM_OUTPUTS = [None, {}, {"reply": "", "usedIds": ["faq-cat-001"]},
                   {"reply": "答案", "usedIds": "faq-cat-001"}, {"reply": "字" * 501, "usedIds": []}]


@pytest.mark.parametrize("reply", BAD_LLM_OUTPUTS)
def test_llm_failure_with_keyword_match_returns_top_entry(monkeypatch, reply):
    # Gemini 503／逾時時，關鍵字有比對到就直接回最相關條目的原文並附來源，不只說「暫時無法回答」
    monkeypatch.setattr(knowledge_base, "search", lambda q, k=3: FAQ)
    monkeypatch.setattr(knowledge_base, "best_match", lambda q, min_score, accept=None: FAQ[0])
    _llm(monkeypatch, reply)
    res = answer("第一次養貓要準備什麼")
    assert res["source"] == "rule" and res["refused"] is False and res["actions"]
    assert res["sources"] == [{"title": "新手養貓準備清單", "ref": "faq-cat-001"}]
    assert "準備貓砂盆與貓砂、飼料與水碗。" in res["reply"] and len(res["reply"]) <= ai_chat.REPLY_MAX


@pytest.mark.parametrize("reply", BAD_LLM_OUTPUTS)
def test_llm_failure_without_keyword_match_falls_back(monkeypatch, reply):
    monkeypatch.setattr(knowledge_base, "search", lambda q, k=3: FAQ)
    monkeypatch.setattr(knowledge_base, "best_match", lambda q, min_score, accept=None: None)  # 只有弱比對
    _llm(monkeypatch, reply)
    res = answer("貓咪可以吃甜食嗎")
    assert res["source"] == "fallback" and res["sources"] == [] and res["refused"] is False
    assert res["reply"] == "小幫手暫時無法回答，請稍後再試" and res["actions"]


def test_llm_failure_on_recommendation_question_guides_to_recommendations(monkeypatch):
    monkeypatch.setattr(knowledge_base, "search", lambda q, k=3: [])
    monkeypatch.setattr(knowledge_base, "all_entries", lambda: FAQ)
    monkeypatch.setattr(knowledge_base, "best_match", lambda q, min_score, accept=None: None)
    _llm(monkeypatch, None)
    res = answer("哪隻貓適合我")
    assert res["source"] == "rule" and "看推薦動物" in res["reply"]
    assert res["actions"][0]["to"] == "/recommendations"


def test_answer_cites_only_used_and_retrieved_sources(monkeypatch):
    monkeypatch.setattr(knowledge_base, "search", lambda q, k=3: FAQ)
    # faq-dog-999 不在檢索結果裡，不能列為來源
    _llm(monkeypatch, {"reply": " 建議先準備貓砂盆。 ", "usedIds": ["faq-cat-001", "faq-dog-999"]})
    res = answer("第一次養貓要準備什麼")
    assert res == {
        "reply": "建議先準備貓砂盆。",
        "sources": [{"title": "新手養貓準備清單", "ref": "faq-cat-001"}],
        "actions": [{"label": "去玩配對遊戲", "to": "/match-game"}, {"label": "看推薦動物", "to": "/recommendations"}],
        "refused": False,
        "source": "ai",
    }


def test_ai_answer_without_citation_is_treated_as_unknown(monkeypatch):
    # 沒有引用任何檢索到的條目，代表知識庫裡沒有答案，不能當成 AI 有根據的回答
    monkeypatch.setattr(knowledge_base, "search", lambda q, k=3: FAQ)
    _llm(monkeypatch, {"reply": "資料裡沒有提到。", "usedIds": []})
    res = answer("第一次養貓要準備什麼")
    assert res["source"] == "rule" and res["sources"] == [] and "不知道" in res["reply"]


def test_recommendation_question_guides_to_recommendations(monkeypatch):
    # 知識庫沒有答案的推薦問題，引導到推薦頁；一般問題回不知道
    monkeypatch.setattr(knowledge_base, "search", lambda q, k=3: [])
    monkeypatch.setattr(knowledge_base, "all_entries", lambda: FAQ)
    _llm(monkeypatch, {"reply": "x", "usedIds": []})
    res = answer("哪隻狗比較適合我")
    assert res["actions"][0] == {"label": "看推薦動物", "to": "/recommendations"}
    assert res["source"] == "rule" and res["sources"] == [] and "推薦" in res["reply"]
    other = answer("怎麼申請認養")
    assert other["actions"][0] == {"label": "去玩配對遊戲", "to": "/match-game"} and "不知道" in other["reply"]


def test_prompt_masks_personal_data_and_keeps_last_history(monkeypatch):
    monkeypatch.setattr(knowledge_base, "search", lambda q, k=3: FAQ)
    calls = _llm(monkeypatch, {"reply": "好的。", "usedIds": ["faq-cat-001"]})
    history = [{"role": "user", "content": f"第{i}句"} for i in range(12)]
    answer("第一次養貓要準備什麼？我的電話 0912-345-678，信箱 a.b@example.com", history)
    system, prompt = calls[0]
    data = json.loads(prompt)
    assert "0912" not in prompt and "example.com" not in prompt
    assert [h["content"] for h in data["history"]] == [f"第{i}句" for i in range(2, 12)]
    assert {e["id"] for e in data["knowledge"]} == {"faq-cat-001", "faq-cat-002"}
    assert "只能來自你引用的條目" in system and "不能加入條目沒有的事實" in system


# --- API ---

def test_chat_validation(api, make_user):
    _, h = make_user()
    assert api.post("/api/ai/chat", json={"message": "  "}, headers=h).status_code == 400
    assert api.post("/api/ai/chat", json={}, headers=h).status_code == 400
    assert api.post("/api/ai/chat", json={"message": "字" * 501}, headers=h).status_code == 400
    bad_role = {"message": "嗨", "history": [{"role": "system", "content": "x"}]}
    assert api.post("/api/ai/chat", json=bad_role, headers=h).status_code == 400
    long_history = {"message": "嗨", "history": [{"role": "user", "content": "字" * 501}]}
    res = api.post("/api/ai/chat", json=long_history, headers=h)
    assert res.status_code == 400 and res.json() == {"success": False, "message": "參數錯誤"}


def test_chat_returns_contract_shape(api, make_user, monkeypatch):
    _, h = make_user()
    monkeypatch.setattr(knowledge_base, "search", lambda q, k=3: [])
    monkeypatch.setattr(knowledge_base, "all_entries", lambda: [])
    many =[{"role": "assistant" if i % 2 else "user", "content": "嗨"} for i in range(15)]  # 超過 10 則只取最後 10 則
    res = api.post("/api/ai/chat", json={"message": " 第一次養貓要準備什麼 ", "history": many}, headers=h)
    assert res.status_code == 200
    data = res.json()["data"]
    assert set(data) == {"reply", "sources", "actions", "refused", "source"} and data["source"] == "rule"


def test_chat_requires_login(client):
    assert client.post("/api/ai/chat", json={"message": "嗨"}).status_code == 401


@pytest.mark.parametrize("message, title", [
    ("第一次養貓要準備什麼？", "新手養貓準備清單"),
    ("怎麼在平台上送出認養申請？", "怎麼在平台上送出認養申請"),
    ("貓咪可以吃甜食嗎", None),  # 0.33，會配到「認養前要先想清楚的事」
    ("第一次養狗要準備什麼", None),  # 0.50，會配到養貓清單
    # 新增兔子條目後，養貓的問題仍要配到養貓清單，養兔子的問題配到兔子（2026-12-02）
    ("第一次養兔子要準備什麼", "養兔子的空間與用品"),
    ("鸚鵡咬人怎麼辦", "鸚鵡咬人怎麼辦、可以幫鳥剪羽嗎"),
    ("鸚鵡怎樣是健康", "怎麼知道鸚鵡健不健康"),
    # 問的物種和條目標題的物種不同就不能直接回原文（Gemini 失敗時沒有它把關）
    ("倉鼠多久要健康檢查", "小動物多久做一次健康檢查"),  # 和養貓的健檢同分，要跳過貓
    ("鳥多久要健康檢查", None),  # 最高分是貓的健檢
    ("貓多久要做一次健康檢查", "貓多久要做一次健康檢查"),
])
def test_fallback_threshold_on_real_knowledge_base(message, title):
    top = ai_chat._fallback_entry(message)
    assert (top and top["title"]) == title
