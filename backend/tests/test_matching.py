import json
import math
from pathlib import Path

import pytest

from app.services.advanced_matching import calculate_compatibility, calculate_compatibility_normalized, calculate_match

GOLDEN = json.loads((Path(__file__).parent / "fixtures" / "matching_golden.json").read_text(encoding="utf-8"))


def same(a, b, path="") -> list:
    if isinstance(a, float) or isinstance(b, float):
        return [] if math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9) else [f"{path}: {a} != {b}"]
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            return [f"{path}: keys {sorted(a)} != {sorted(b)}"]
        return [e for k in a for e in same(a[k], b[k], f"{path}.{k}")]
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: len {len(a)} != {len(b)}"]
        return [e for i, (x, y) in enumerate(zip(a, b)) for e in same(x, y, f"{path}[{i}]")]
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


def test_matches_legacy_js_on_200_golden_cases():
    # golden 由舊版 advancedMatchingService.js 產生，確保搬遷後分數、分析、建議完全相同
    diffs = []
    for i, case in enumerate(GOLDEN):
        diffs += same(calculate_match(case["pet"], case["user"]), case["expected"], f"case{i}")
    assert not diffs, diffs[:10]


NORM_PET = {"species": "dog", "size": "medium", "ageCategory": "adult", "personality": {"traits": ["friendly"]}}


def test_normalized_compatibility_uses_only_filled_preferences():
    # 舊版在偏好沒填時把 max_score 重設，分數會超過 100；normalized 只用有填的偏好計算
    assert calculate_compatibility(NORM_PET, {}) > 100
    assert calculate_compatibility_normalized(NORM_PET, {}) == 75
    full = {"recommendationProfile": {"species": ["dog"], "sizes": ["medium"], "ageCategories": ["adult"],
                                      "personality": ["friendly"]}}
    assert calculate_compatibility_normalized(NORM_PET, full) == 100
    assert calculate_compatibility_normalized(NORM_PET, {"recommendationProfile": {"species": ["dog"]}}) == 100
    assert calculate_compatibility_normalized(
        NORM_PET, {"recommendationProfile": {"species": ["cat"]}}) == pytest.approx(100 / 3)
    adjacent = {"recommendationProfile": {"sizes": ["small"], "personality": ["calm", "friendly"]}}
    assert calculate_compatibility_normalized(NORM_PET, adjacent) == pytest.approx((10 + 17.5) / 55 * 100)
    assert calculate_compatibility_normalized({"species": "dog"}, {"recommendationProfile": {
        "personality": ["calm"]}}) == 75
    match = calculate_match(NORM_PET, {}, normalized=True)
    assert match["breakdown"]["compatibility"] == 75 and match["matchScore"] <= 100


def test_care_requirements_and_special_needs_change_top3_score():
    # 陪伴時間（timeCommitment）、照顧難度（careLevel）沿用舊版計分；特殊需求存在 personality.specialNeeds，
    # 舊版讀最外層 specialNeeds 永遠是空的，Top 3（normalized）改讀 personality 底下（2026-12-01）
    newbie = {"lifestyleProfile": {"availableTime": "minimal"}, "experienceProfile": {"petOwnershipExperience": "none"}}
    base = {"size": "medium", "personality": {"activityLevel": "low"}}
    easy = {**base, "careRequirements": {"timeCommitment": "low", "careLevel": "easy"}}
    hard = {**base, "careRequirements": {"timeCommitment": "high", "careLevel": "high"}}
    s = lambda p: calculate_match(p, newbie, normalized=True)["breakdown"]  # noqa: E731
    assert s(easy)["experience"] == 100 and s(hard)["experience"] == 30
    assert s(easy)["lifestyle"] > s(hard)["lifestyle"]
    needs = {**easy, "personality": {**base["personality"], "specialNeeds": ["需要低脂飲食"]}}
    assert s(needs)["experience"] == 80  # 新手遇到特殊需求扣 20
    expert = {"experienceProfile": {"petOwnershipExperience": "experienced"}}
    assert calculate_match(needs, expert, normalized=True)["breakdown"]["experience"] == 90  # 80 + 10
    # 舊版路徑不變（golden 依賴）：personality.specialNeeds 不影響
    assert calculate_match(needs, newbie)["breakdown"]["experience"] == 100


def test_allergy_deducts_long_haired_pets_by_chinese_breed_or_special_needs():
    # 舊版在品種找英文 long-hair，我們的品種是中文，永遠比對不到；Top 3 改看品種或特殊需求裡的「長毛」（2026-12-01）
    allergic = {"environmentProfile": {"hasAllergies": True}}
    env = lambda p, **kw: calculate_match(p, allergic, **kw)["breakdown"]["environment"]  # noqa: E731
    short = {"species": "dog", "breed": "柴犬", "personality": {"activityLevel": "low"}}
    by_breed = {**short, "breed": "長毛臘腸"}
    by_needs = {**short, "personality": {"activityLevel": "low", "specialNeeds": ["長毛，需要每天梳毛"]}}
    # q8 改問「對動物的毛過敏」（2026-12-01）：有毛的狗、兔、倉鼠、天竺鼠扣 25，長毛再扣 10；鳥與其他不扣
    assert env(short, normalized=True) == 75
    assert env(by_breed, normalized=True) == 65 and env(by_needs, normalized=True) == 65
    assert env({"species": "bird", "personality": {"activityLevel": "low"}}, normalized=True) == 100
    assert env({**short, "species": "rabbit"}, normalized=True) == 75
    assert env(by_breed) == 100 and env(short) == 100  # 舊版路徑不變（golden 依賴）
    assert calculate_match(by_breed, {}, normalized=True)["breakdown"]["environment"] == 100  # 不過敏不扣


def test_normalized_lifestyle_uses_pet_activity_level():
    # 動物沒有 careRequirements.exerciseNeeds（schema 從來沒有這欄），Top 3 改用 personality.activityLevel，
    # 否則每隻動物的生活方式分數都一樣（2026-12-01 實測 Top 3 全部 71 分）
    user = {"lifestyleProfile": {"activityLevel": "high"}}
    pets = {lv: {"size": "medium", "personality": {"activityLevel": lv}} for lv in ("low", "moderate", "high")}
    scores = {lv: calculate_match(p, user, normalized=True)["breakdown"]["lifestyle"] for lv, p in pets.items()}
    # high-low 10、high-medium 30、high-high 40；時間沒填 15、住所沒填 15
    assert scores == {"low": pytest.approx(40), "moderate": pytest.approx(60), "high": pytest.approx(70)}
    # 舊版路徑不變（golden 依賴），活動量不影響分數
    assert len({calculate_match(p, user)["breakdown"]["lifestyle"] for p in pets.values()}) == 1
    # 有 careRequirements 時仍以它為準；動物沒填活動量時照舊給 20
    cared = {"personality": {"activityLevel": "low"}, "careRequirements": {"exerciseNeeds": "high"}}
    assert calculate_match(cared, user, normalized=True)["breakdown"]["lifestyle"] == pytest.approx(70)
    assert calculate_match({"size": "medium"}, user, normalized=True)["breakdown"]["lifestyle"] == pytest.approx(50)


def test_profile_endpoints_and_analysis(api, make_user, make_pet):
    owner, _ = make_user("shelter")
    user, h = make_user()
    pet = make_pet(owner, personality={"activityLevel": "moderate", "traits": ["friendly", "calm"]})
    r = api.get("/api/matching/best-matches", headers=h).json()
    assert r["data"]["hasProfiles"] is False
    r = api.put("/api/matching/profile/lifestyle", json={"activityLevel": "high", "housingType": "apartment"}, headers=h)
    assert r.status_code == 200 and r.json()["data"]["lifestyleProfile"]["activityLevel"] == "high"
    assert api.put("/api/matching/profile/lifestyle", json={"activityLevel": "crazy"}, headers=h).status_code == 400
    assert api.put("/api/matching/profile/experience", json={}, headers=h).json()["data"]["experienceProfile"][
        "petOwnershipExperience"] == "none"
    api.put("/api/matching/profile/environment", json={"hasChildren": True}, headers=h)
    prof = api.get("/api/matching/profile", headers=h).json()["data"]
    assert prof["environmentProfile"]["hasChildren"] is True and prof["recommendationProfile"] == {}

    r = api.get(f"/api/matching/analyze/{pet['_id']}", headers=h).json()["data"]
    assert r["pet"]["name"] == "小白" and r["matchScore"] > 0 and "strengths" in r["analysis"]
    best = api.get("/api/matching/best-matches", params={"minScore": 0}, headers=h).json()["data"]
    assert best["hasProfiles"] and best["count"] == 1 and best["matches"][0]["pet"]["_id"] == str(pet["_id"])
    batch = api.post("/api/matching/batch-analyze", json={"petIds": [str(pet["_id"]), "bad"]}, headers=h).json()
    assert batch["data"]["count"] == 1
    assert api.post("/api/matching/batch-analyze", json={}, headers=h).status_code == 400
    assert api.get("/api/matching/analyze/abc", headers=h).status_code == 404


GAME = {
    "answers": [{"questionId": f"q{i}", "optionId": "A"} for i in range(1, 9)],
    "petType": {"code": "outdoor-buddy", "label": "戶外冒險型", "description": "適合活動量高的毛孩"},
}


def test_save_game_profile(api, make_user):
    _, h = make_user()
    assert api.get("/api/matching/profile", headers=h).json()["data"]["gameProfile"] is None  # 沒玩過
    res = api.put("/api/matching/profile/game", json=GAME, headers=h)
    assert res.status_code == 200
    saved = res.json()["data"]["gameProfile"]
    assert saved["petType"] == GAME["petType"] and saved["answers"] == GAME["answers"] and saved["completedAt"]
    prof = api.get("/api/matching/profile", headers=h).json()["data"]
    assert prof["gameProfile"]["answers"] == GAME["answers"]
    assert prof["gameProfile"]["petType"]["label"] == "戶外冒險型"
    # 再玩一次整筆覆蓋；不會改動配對欄位
    again = {**GAME, "petType": {"code": "couch-buddy", "label": "居家宅宅型"}}
    assert api.put("/api/matching/profile/game", json=again, headers=h).status_code == 200
    prof = api.get("/api/matching/profile", headers=h).json()["data"]
    assert prof["gameProfile"]["petType"] == {"code": "couch-buddy", "label": "居家宅宅型"}
    assert prof["lifestyleProfile"] == {}


@pytest.mark.parametrize("bad", [
    {**GAME, "answers": GAME["answers"][:7]},                                                   # 只有 7 題
    {**GAME, "answers": GAME["answers"][:7] + [{"questionId": "q1", "optionId": "B"}]},         # 題號重複
    {**GAME, "answers": GAME["answers"][:7] + [{"questionId": "q9", "optionId": "A"}]},         # 題號超出範圍
    {**GAME, "answers": GAME["answers"][:7] + [{"questionId": "q8", "optionId": "E"}]},         # 選項不是 A-D
    {**GAME, "petType": {**GAME["petType"], "code": "outdoor buddy!"}},                         # code 有空白與符號
    {**GAME, "petType": {**GAME["petType"], "label": "字" * 21}},                               # label 超過 20 字
    {**GAME, "petType": {**GAME["petType"], "description": "字" * 101}},                        # 說明超過 100 字
    {"answers": GAME["answers"]},                                                               # 沒有 petType
    {"answers": "q1", "petType": GAME["petType"]},
])
def test_game_profile_validation(api, make_user, bad):
    _, h = make_user()
    res = api.put("/api/matching/profile/game", json=bad, headers=h)
    assert res.status_code == 400 and res.json() == {"success": False, "message": "參數錯誤"}
    assert api.get("/api/matching/profile", headers=h).json()["data"]["gameProfile"] is None  # 不寫入任何資料


def test_game_profile_requires_login(client):
    assert client.put("/api/matching/profile/game", json=GAME).status_code == 401


def test_t08_three_profiles_round_trip_and_affect_top3(api, make_user, make_pet):
    # T08：認養者三份配對檔案的每個欄位都能寫入、讀回，並且真的影響 Top 3 的硬條件
    owner, _ = make_user("shelter")
    no_kids = make_pet(owner, name="不適合小孩", personality={"activityLevel": "high", "traits": ["energetic"],
                                                          "goodWith": {"children": False}})
    make_pet(owner, name="親人", personality={"activityLevel": "high", "traits": ["friendly"],
                                            "goodWith": {"children": True}})
    _, h = make_user()

    def top3_names():
        return [i["pet"]["name"] for i in api.get("/api/matching/top3", headers=h).json()["data"]["items"]]

    assert "不適合小孩" in top3_names()  # 還沒填環境檔案，不篩

    lifestyle = {"activityLevel": "high", "availableTime": "extensive", "housingType": "house-with-yard"}
    experience = {"petOwnershipExperience": "experienced", "previousPets": [{"species": "dog", "yearsOwned": 5}],
                  "trainingExperience": True}
    environment = {"hasChildren": True, "childrenAges": ["4-6"], "hasOtherPets": False, "otherPets": [],
                   "noiseSensitive": True, "hasAllergies": False}
    for path, body in (("lifestyle", lifestyle), ("experience", experience), ("environment", environment)):
        r = api.put(f"/api/matching/profile/{path}", json=body, headers=h)
        assert r.status_code == 200, (path, r.text)

    def without_ids(value):
        # 陣列裡的子文件會自動加上 _id／id（同 Mongoose），比對時忽略
        if isinstance(value, list):
            return [{k: v for k, v in i.items() if k not in ("_id", "id")} if isinstance(i, dict) else i
                    for i in value]
        return value

    prof = api.get("/api/matching/profile", headers=h).json()["data"]
    for field, body in (("lifestyleProfile", lifestyle), ("experienceProfile", experience),
                        ("environmentProfile", environment)):
        saved = {k: without_ids(prof[field].get(k)) for k in body}
        assert saved == body, field

    # 有小孩 → 不適合小孩的動物被篩掉；改成沒有小孩 → 又會出現
    assert top3_names() == ["親人"]
    api.put("/api/matching/profile/environment", json={**environment, "hasChildren": False, "childrenAges": []},
            headers=h)
    assert "不適合小孩" in top3_names()
