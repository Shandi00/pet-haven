import json
from collections import Counter
from pathlib import Path

from pydantic import SecretStr

import seed
from app.config import get_settings


def _login(api, password):
    return api.post("/api/auth/login", json={"email": "shelter@example.com", "password": password})


SEED_PETS = json.loads((Path(seed.__file__).parent / "app" / "seed_pets.json").read_text(encoding="utf-8"))
FIXTURE_EMAILS = {"shelter@example.com", "shelter2@example.com", "adopter.full@example.com",
                  "adopter.empty@example.com"}


def test_seed_is_idempotent_and_valid(api, sync_db, monkeypatch):
    # 測的是沒設定 SEED_SHELTER_PASSWORD 的情況；不能受本機 backend/.env 的設定影響
    monkeypatch.setattr(get_settings(), "seed_shelter_password", SecretStr(""))
    first = api.portal.call(seed.seed)
    n = len(SEED_PETS)
    assert first["added"] == n and first["skipped"] == 0
    second = api.portal.call(seed.seed)
    assert second["added"] == 0 and second["skipped"] == n
    # 重跑不會重複建立帳號（T08）
    emails = [u["email"] for u in sync_db.users.find({"email": {"$regex": "@example[.]com$"}})]
    assert sorted(emails) == sorted(FIXTURE_EMAILS)
    pets = api.get("/api/pets", params={"limit": 100}).json()["pets"]
    assert len(pets) == n and all(p["createdBy"]["username"] == "lovepets_shelter" for p in pets)
    r = _login(api, seed.DEFAULT_SHELTER_PASSWORD)
    assert r.status_code == 200 and r.json()["user"]["role"] == "shelter"


def test_seed_pets_cover_matching_fields():
    # 擴充測資（T08）：除了刻意缺漏的固定測資，每隻都要有個性、相處對象與活動量，Top 3 才有東西可以比
    incomplete = {seed.FIXTURE_PET_NO_GOOD_WITH}
    assert len({p["name"] for p in SEED_PETS}) == len(SEED_PETS)
    for p in SEED_PETS:
        if p["name"] in incomplete:
            continue
        personality = p["personality"]
        assert personality["traits"] and personality["activityLevel"], p["name"]
        assert all(isinstance(personality["goodWith"].get(k), bool) for k in ("children", "otherPets")), p["name"]
    # 物種、體型、年齡、活動量都要有不同的值，配對才分得出高低
    assert len(Counter(p["species"] for p in SEED_PETS)) >= 5
    for field in ("size", "ageCategory"):
        assert len({p[field] for p in SEED_PETS}) >= 3, field
    assert {p["personality"]["activityLevel"] for p in SEED_PETS} == {"low", "moderate", "high"}


def _login_as(api, email, password=seed.DEFAULT_SHELTER_PASSWORD):
    return api.post("/api/auth/login", json={"email": email, "password": password})


def test_seed_fixture_accounts(api, sync_db, monkeypatch):
    # T08：越權測試用的第二個收容所，以及配對檔案填滿／全空的兩個認養者
    monkeypatch.setattr(get_settings(), "seed_shelter_password", SecretStr(""))
    api.portal.call(seed.seed)
    for email, role in (("shelter2@example.com", "shelter"), ("adopter.full@example.com", "user"),
                        ("adopter.empty@example.com", "user")):
        r = _login_as(api, email)
        assert r.status_code == 200 and r.json()["user"]["role"] == role, email

    shelter2 = sync_db.users.find_one({"email": "shelter2@example.com"})
    assert sync_db.pets.count_documents({"createdBy": shelter2["_id"]}) == 0  # 不擁有任何種子動物

    full = sync_db.users.find_one({"email": "adopter.full@example.com"})
    assert full["lifestyleProfile"]["activityLevel"] == "high"
    assert full["lifestyleProfile"]["availableTime"] == "extensive"
    assert full["lifestyleProfile"]["housingType"] == "house-with-yard"
    assert full["experienceProfile"]["petOwnershipExperience"] == "experienced"
    env = full["environmentProfile"]
    assert env["hasChildren"] is True and env["hasOtherPets"] is False and env["hasAllergies"] is False

    empty = sync_db.users.find_one({"email": "adopter.empty@example.com"})
    assert "activityLevel" not in empty["lifestyleProfile"]
    assert "hasChildren" not in empty["environmentProfile"]
    assert empty["gameProfile"] is None


def test_seed_fixture_pets_cover_missing_fields_and_hard_rules(api, sync_db):
    api.portal.call(seed.seed)
    pets = {p["name"]: p for p in sync_db.pets.find()}
    # 欄位缺漏：一隻沒有相處對象、個性標籤為空；一隻描述只有一句
    no_good_with = pets[seed.FIXTURE_PET_NO_GOOD_WITH]["personality"]
    assert no_good_with["traits"] == [] and not any((no_good_with.get("goodWith") or {}).values())
    assert pets[seed.FIXTURE_PET_SHORT_DESC]["description"].count("。") <= 1

    # 硬條件：adopter.full 有小孩，Top 3 要篩掉不適合小孩的狗；不適合其他寵物的狗不受影響（沒有其他寵物）
    from app.services.top3 import passes_hard_rules
    full = sync_db.users.find_one({"email": "adopter.full@example.com"})
    no_kids = pets[seed.FIXTURE_PET_NO_CHILDREN]
    no_pets = pets[seed.FIXTURE_PET_NO_OTHER_PETS]
    assert no_kids["species"] == "dog" and no_kids["personality"]["goodWith"]["children"] is False
    assert no_pets["species"] == "dog" and no_pets["personality"]["goodWith"]["otherPets"] is False
    assert not passes_hard_rules(no_kids, full, set())
    assert passes_hard_rules(no_pets, full, set())


def test_seed_adds_demo_adoption_stories_once_and_can_remove_them(api, sync_db):
    # 首頁「成功故事」原本寫死在前端，改由 seed 寫進資料庫；作者是無法登入的示範帳號
    first = api.portal.call(seed.seed)
    assert first["stories"] == 3
    assert api.portal.call(seed.seed)["stories"] == 0  # 重跑不會重複新增
    posts = api.get("/api/posts", params={"type": "adoption-story", "limit": 10}).json()["data"]["posts"]
    assert sorted(p["title"] for p in posts) == sorted(s["title"] for s in seed.DEMO_STORIES)
    assert all("示範" in p["tags"] and p["images"][0]["url"].startswith("https://") for p in posts)
    demo_users = list(sync_db.users.find({"email": {"$regex": f"@{seed.DEMO_DOMAIN}$"}}))
    assert len(demo_users) == 3 and {u["role"] for u in demo_users} == {"user"}
    assert {p["author"]["firstName"] for p in posts} == {s["nickname"] for s in seed.DEMO_STORIES}

    removed = api.portal.call(seed.remove_demo)
    assert removed == {"users": 3, "posts": 3}
    assert api.get("/api/posts", params={"type": "adoption-story"}).json()["data"]["posts"] == []
    assert sync_db.users.count_documents({"email": "shelter@example.com"}) == 1  # 收容所帳號不受影響


def test_seed_uses_env_password(api, monkeypatch):
    # 展示機設定 SEED_SHELTER_PASSWORD，公開 repo 裡的預設密碼就登不進去
    monkeypatch.setattr(get_settings(), "seed_shelter_password", SecretStr("DemoOnly9x"))
    api.portal.call(seed.seed)
    assert _login(api, "DemoOnly9x").status_code == 200
    assert _login(api, seed.DEFAULT_SHELTER_PASSWORD).status_code == 401


def test_seed_resets_existing_password_when_env_set(api, monkeypatch):
    # 資料庫先前已用預設密碼 seed 過（例如共用的 Atlas），設定環境變數後重跑要換掉密碼
    api.portal.call(seed.seed)
    monkeypatch.setattr(get_settings(), "seed_shelter_password", SecretStr("DemoOnly9x"))
    api.portal.call(seed.seed)
    assert _login(api, "DemoOnly9x").status_code == 200
    assert _login(api, seed.DEFAULT_SHELTER_PASSWORD).status_code == 401
    # T08 的測試帳號也一起換掉，共用資料庫上不留公開的預設密碼
    for email in FIXTURE_EMAILS - {"shelter@example.com"}:
        assert _login_as(api, email, "DemoOnly9x").status_code == 200, email
        assert _login_as(api, email).status_code == 401, email


def test_reseed_resets_fixture_profiles(api, sync_db):
    # 固定測資要固定：測試或手動操作改過 adopter.full／adopter.empty 的配對檔案、遊戲結果、回饋，
    # 重跑 seed 要還原，否則 Top 3 的硬條件測試會跟著變（Ponytail 自我檢查發現）
    api.portal.call(seed.seed)
    sync_db.users.update_one({"email": "adopter.full@example.com"}, {"$set": {
        "environmentProfile.hasChildren": False, "lifestyleProfile.activityLevel": "low",
        "gameProfile": {"petType": {"code": "x"}}, "matchFeedback": [{"verdict": "dislike"}]}})
    sync_db.users.update_one({"email": "adopter.empty@example.com"}, {"$set": {
        "environmentProfile.hasChildren": True, "gameProfile": {"petType": {"code": "x"}}}})
    shelter_before = sync_db.users.find_one({"email": "shelter@example.com"})

    api.portal.call(seed.seed)
    full = sync_db.users.find_one({"email": "adopter.full@example.com"})
    assert full["environmentProfile"]["hasChildren"] is True
    assert full["lifestyleProfile"]["activityLevel"] == "high"
    assert full["gameProfile"] is None and full["matchFeedback"] == []
    empty = sync_db.users.find_one({"email": "adopter.empty@example.com"})
    assert "hasChildren" not in empty["environmentProfile"] and empty["gameProfile"] is None
    # 收容所帳號（展示用）不重設，只有測試帳號會
    assert sync_db.users.find_one({"email": "shelter@example.com"})["_id"] == shelter_before["_id"]


def test_seed_fills_care_requirements_without_overwriting(api, sync_db):
    # 2026-12-01 新增陪伴時間、照顧難度、特殊需求：重跑 seed 會替舊的同名寵物補上，但不覆蓋已經填過的值
    api.portal.call(seed.seed)
    pets = {p["name"]: p for p in sync_db.pets.find({}, {"name": 1, "careRequirements": 1, "personality": 1})}
    assert pets["小白"]["careRequirements"] == {"timeCommitment": "high", "careLevel": "medium"}
    assert pets["金金"]["personality"]["specialNeeds"] == ["輕微關節炎，需要定期補充關節保健品"]
    assert pets["豆豆"]["careRequirements"] == {"timeCommitment": None, "careLevel": None}  # 缺漏測資維持未填

    sync_db.pets.update_one({"name": "小白"}, {"$unset": {"careRequirements": 1}})
    sync_db.pets.update_one({"name": "金金"}, {"$set": {"personality.specialNeeds": []}})
    sync_db.pets.update_one({"name": "橘子"}, {"$set": {"careRequirements.careLevel": "high"}})
    api.portal.call(seed.seed)
    pets = {p["name"]: p for p in sync_db.pets.find({}, {"name": 1, "careRequirements": 1, "personality": 1})}
    assert pets["小白"]["careRequirements"] == {"timeCommitment": "high", "careLevel": "medium"}
    assert pets["金金"]["personality"]["specialNeeds"] == ["輕微關節炎，需要定期補充關節保健品"]
    assert pets["橘子"]["careRequirements"]["careLevel"] == "high"  # 收容所改過的不覆蓋


def test_every_seed_pet_with_traits_has_care_requirements():
    # 展示機只靠 npm run seed 載入動物；有個性標籤的固定測資都要有陪伴時間與照顧難度，Top 3 才分得出差異
    import json
    from pathlib import Path
    pets = json.loads((Path(seed.__file__).parent / "app" / "seed_pets.json").read_text(encoding="utf-8"))
    missing = [p["name"] for p in pets if (p.get("personality") or {}).get("traits")
               and not all((p.get("careRequirements") or {}).get(k) for k in ("timeCommitment", "careLevel"))]
    assert missing == []
