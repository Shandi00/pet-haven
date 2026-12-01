"""載入展示測資，對應舊版 seed.js。可以重複執行：帳號、同名寵物與示範故事已存在就略過。

用法（在專案根目錄）：npm run seed
加上 --clear 會先刪除所有寵物；在 backend 目錄執行 `.venv/Scripts/python seed.py --remove-demo`
會刪除示範帳號和他們的貼文（正式上線前使用）。測試帳號只能用在本機與 CI（見 AGENTS.md）。
"""
import asyncio
import json
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

from app.config import get_settings
from app.core.schema import MongooseError
from app.core.security import hash_password
from app.db import close, connect, get_db
from app.models.pet import prepare_new_pet
from app.models.post import prepare_new_post
from app.models.user import new_user_doc

SHELTER = {
    "username": "lovepets_shelter", "name": "愛心收容所", "email": "shelter@example.com",
    "firstName": "愛心", "lastName": "收容所", "role": "shelter",
    "address": {"city": "台北市", "district": "大安區", "street": "愛心路100號"},
}
# repo 是公開的，這組預設密碼人人都知道；展示機請設定 SEED_SHELTER_PASSWORD
DEFAULT_SHELTER_PASSWORD = "shelter123"


def shelter_password() -> str:
    return get_settings().seed_shelter_password.get_secret_value() or DEFAULT_SHELTER_PASSWORD


# T08 固定測資：越權測試與配對驗證共用。密碼和收容所帳號相同（SEED_SHELTER_PASSWORD 或預設密碼），
# 只能用在本機與 CI。profiles 依 PUT /api/matching/profile/* 寫入的欄位，分別放進三份配對檔案。
FIXTURE_USERS = [
    # 越權測試：不是任何種子動物的擁有者，審核或完成別人動物的申請要回 403
    {"username": "lovepets_shelter2", "name": "第二收容所", "email": "shelter2@example.com",
     "firstName": "第二", "lastName": "收容所", "role": "shelter"},
    # 三份配對檔案都已填好；有小孩，Top 3 要篩掉不適合小孩的動物
    {"username": "adopter_full", "email": "adopter.full@example.com", "firstName": "配對完整", "role": "user",
     "profiles": {
         "lifestyleProfile": {"activityLevel": "high", "availableTime": "extensive", "housingType": "house-with-yard"},
         "experienceProfile": {"petOwnershipExperience": "experienced"},
         "environmentProfile": {"hasChildren": True, "hasOtherPets": False, "hasAllergies": False},
     }},
    # 配對檔案全部空白（新註冊的預設值），測試缺漏欄位與小遊戲
    {"username": "adopter_empty", "email": "adopter.empty@example.com", "firstName": "配對空白", "role": "user"},
]

# seed_pets.json 裡的固定測資動物（T08），測試用名稱找
FIXTURE_PET_NO_GOOD_WITH = "豆豆"    # 沒有相處對象、個性標籤為空
FIXTURE_PET_SHORT_DESC = "球球"      # 描述只有一句
FIXTURE_PET_NO_CHILDREN = "阿虎"     # 不適合小孩
FIXTURE_PET_NO_OTHER_PETS = "毛毛"   # 不適合其他寵物


# 測試帳號每次 seed 都還原的欄位：測試或手動操作改過配對檔案、遊戲結果、回饋，固定測資就不固定了
RESET_FIELDS = ("lifestyleProfile", "experienceProfile", "environmentProfile", "gameProfile", "matchFeedback")


async def ensure_account(spec: dict, custom_password: str, reset: bool = False) -> dict:
    """帳號不存在就建立；已存在且有設定 SEED_SHELTER_PASSWORD 時換成指定密碼。
    reset=True（T08 測試帳號）時，已存在的帳號也把 RESET_FIELDS 還原成固定值。回傳使用者文件。"""
    db = get_db()
    spec = dict(spec)
    profiles = spec.pop("profiles", {})
    fresh = new_user_doc(**spec, password=hash_password(shelter_password()))
    for key, fields in profiles.items():
        fresh[key].update(fields)
    user = await db.users.find_one({"email": spec["email"]})
    if not user:
        fresh["_id"] = (await db.users.insert_one(fresh)).inserted_id
        print(f" 帳號已建立：{spec['email']}")
        return fresh
    updates = {k: fresh[k] for k in RESET_FIELDS} if reset else {}
    if custom_password:
        # 資料庫可能先前用預設密碼 seed 過，有設定時一律換成指定的密碼，同時讓舊 token 失效
        updates.update(password=hash_password(custom_password), passwordChangedAt=datetime.now(timezone.utc))
    if updates:
        await db.users.update_one({"_id": user["_id"]}, {"$set": updates})
    return user


# 首頁「成功故事」的示範資料：原本寫死在 HomePage.jsx，2026-11-27 改存資料庫（社群的領養故事貼文）。
# 作者是示範帳號：Email 用保留的 .test 網域、密碼隨機產生且不保存（沒有人能登入），貼文標籤加「示範」。
# 不連到 seed 的寵物，避免「小白已找到家」但小白仍在待認養列表上；照片也不和 seed 寵物共用。
# 原本寫死資料裡小白那張其實是潛水照，已換成實際看過內容的狗狗照片。
DEMO_DOMAIN = "demo.pethaven.test"
_UNSPLASH = "https://images.unsplash.com/photo-{}?ixlib=rb-4.0.3&auto=format&fit=crop&w=500&q=80"
DEMO_STORIES = [
    {"username": "demo_story_1", "nickname": "小白的家人", "title": "小白來到我們家",
     "content": "透過這個平台，我找到了我的最佳夥伴小白。整個認養流程非常順利，工作人員也很貼心。",
     "photo": "1587300003388-59208cc962cb"},
    {"username": "demo_story_2", "nickname": "咪咪的家人", "title": "咪咪成為我們家的一員",
     "content": "這個平台讓我們全家都找到了快樂。咪咪現在是我們家不可或缺的一員。",
     "photo": "1573865526739-10659fec78a5"},
    {"username": "demo_story_3", "nickname": "旺旺的家人", "title": "遇見旺旺之後",
     "content": "感謝平台讓我遇見旺旺，牠改變了我的生活，每天都充滿歡笑。",
     "photo": "1543466835-00a7907e9de1"},
]


async def seed_demo_stories() -> int:
    """建立示範帳號與領養故事，已存在就略過；回傳新增的貼文數。"""
    db = get_db()
    added = 0
    for s in DEMO_STORIES:
        email = f"{s['username']}@{DEMO_DOMAIN}"
        user = await db.users.find_one({"email": email})
        if not user:
            user = new_user_doc(username=s["username"], email=email, firstName=s["nickname"], role="user",
                                password=hash_password(secrets.token_urlsafe(32)))
            user["_id"] = (await db.users.insert_one(user)).inserted_id
        if await db.posts.find_one({"author": user["_id"], "type": "adoption-story", "title": s["title"]}, {"_id": 1}):
            continue
        post = await prepare_new_post({
            "title": s["title"], "content": s["content"], "author": user["_id"], "type": "adoption-story",
            "category": "adoption-story", "tags": ["領養故事", "示範"],
            "images": [{"url": _UNSPLASH.format(s["photo"]), "filename": f"unsplash-{s['photo']}.jpg",
                        "alt": s["title"]}],
        })
        await db.posts.insert_one(post)
        added += 1
        print(f" 已新增示範故事：{s['title']}")
    return added


async def remove_demo() -> dict:
    """刪除示範帳號和他們的貼文、留言（正式上線前使用）。"""
    db = get_db()
    ids = [u["_id"] async for u in db.users.find({"email": {"$regex": f"@{DEMO_DOMAIN.replace('.', '[.]')}$"}},
                                                 {"_id": 1})]
    posts = (await db.posts.delete_many({"author": {"$in": ids}})).deleted_count
    await db.comments.delete_many({"author": {"$in": ids}})
    users = (await db.users.delete_many({"_id": {"$in": ids}})).deleted_count
    return {"users": users, "posts": posts}


async def _fill_care_fields(existing: dict, data: dict) -> None:
    """2026-12-01 新增陪伴時間、照顧難度、特殊需求前 seed 的寵物沒有這些值：補上，但不覆蓋收容所已經填的。"""
    fill = {}
    care = data.get("careRequirements") or {}
    for key, value in care.items():
        if value and not (existing.get("careRequirements") or {}).get(key):
            fill[f"careRequirements.{key}"] = value
    needs = (data.get("personality") or {}).get("specialNeeds")
    if needs and not (existing.get("personality") or {}).get("specialNeeds"):
        fill["personality.specialNeeds"] = needs
    if fill:
        await get_db().pets.update_one({"_id": existing["_id"]}, {"$set": fill})
        print(f"    已補上 {data['name']} 的照顧需求")


async def seed(clear: bool = False) -> dict:
    db = get_db()
    custom = get_settings().seed_shelter_password.get_secret_value()
    shelter = await ensure_account(SHELTER, custom)
    for spec in FIXTURE_USERS:
        await ensure_account(spec, custom, reset=True)
    if custom:
        print(" 已依 SEED_SHELTER_PASSWORD 更新測試帳號密碼")
    if clear:
        await db.pets.delete_many({})
        print("  已清除現有寵物資料")
    added = skipped = 0
    pets = json.loads((Path(__file__).parent / "app" / "seed_pets.json").read_text(encoding="utf-8"))
    for data in pets:
        existing = await db.pets.find_one({"name": data["name"]}, {"careRequirements": 1, "personality": 1})
        if existing:
            print(f"  {data['name']} 已存在,跳過")
            skipped += 1
            await _fill_care_fields(existing, data)
            continue
        try:
            doc = prepare_new_pet({**data, "createdBy": shelter["_id"]})
        except MongooseError as e:
            print(f" 載入 {data['name']} 失敗: {e}")
            continue
        await db.pets.insert_one(doc)
        added += 1
        print(f" 已新增: {data['name']} ({data['breed']})")
    stories = await seed_demo_stories()
    return {"shelter": shelter["_id"], "added": added, "skipped": skipped, "stories": stories}


async def main() -> None:
    connect(get_settings())
    try:
        if "--remove-demo" in sys.argv:
            result = await remove_demo()
            print(f" 已刪除示範帳號 {result['users']} 個、示範貼文 {result['posts']} 篇")
            return
        result = await seed("--clear" in sys.argv)
        print(f"\n 完成：新增 {result['added']} 隻，略過 {result['skipped']} 隻；新增示範故事 {result['stories']} 篇")
    finally:
        await close()


if __name__ == "__main__":
    asyncio.run(main())
