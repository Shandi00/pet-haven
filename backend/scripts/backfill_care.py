"""替沒有陪伴時間、照顧難度的動物，依牠已有的資料推估並補上（2026-12-01）。

只用資料庫裡的真實欄位推估，規則固定、看得懂：
- 陪伴時間 timeCommitment：活動量高或幼年 → high；活動量低且個性有獨立／冷靜／安靜 → low；其他 medium
- 照顧難度 careLevel：有特殊需求、健康狀況紀錄，或個性有害羞／保護性 → high；
  活動量不高、不是幼年、個性有冷靜／溫和／友善／安靜 → easy；其他 medium
只補空的欄位，不覆蓋已經填過的值。沒有個性標籤（資料不足）或政府匯入的動物不推估，維持未填。
推估值存進資料庫後和手動填的一樣會被計分與 AI 理由引用，展示前請收容所在編輯頁確認。

用法（在 backend/ 目錄）：
    .venv/Scripts/python -m scripts.backfill_care           # 只預覽，不寫入
    .venv/Scripts/python -m scripts.backfill_care --apply   # 寫入
"""
import argparse
import asyncio

from app.config import get_settings
from app.db import close, connect, get_db

CALM = {"independent", "calm", "quiet"}
EASY = {"calm", "gentle", "friendly", "quiet"}
HARD = {"shy", "protective"}


def estimate_care(pet: dict) -> dict:
    p = pet.get("personality") or {}
    activity, young = p.get("activityLevel"), pet.get("ageCategory") == "young"
    traits = set(p.get("traits") or [])
    if activity == "high" or young:
        time = "high"
    elif activity == "low" and traits & CALM:
        time = "low"
    else:
        time = "medium"
    conditions = (pet.get("healthStatus") or {}).get("healthConditions") or []
    if p.get("specialNeeds") or conditions or traits & HARD:
        level = "high"
    elif activity != "high" and not young and traits & EASY:
        level = "easy"
    else:
        level = "medium"
    return {"timeCommitment": time, "careLevel": level}


def fill_for(pet: dict) -> dict:
    """要 $set 的欄位；資料不足或都填過時回空 dict。"""
    if pet.get("govData") or not (pet.get("personality") or {}).get("traits"):
        return {}
    current = pet.get("careRequirements") or {}
    return {f"careRequirements.{k}": v for k, v in estimate_care(pet).items() if not current.get(k)}


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="寫入資料庫（沒加只預覽）")
    args = parser.parse_args()
    connect(get_settings())
    try:
        pets = await get_db().pets.find({}, {"name": 1, "ageCategory": 1, "personality": 1, "healthStatus": 1,
                                              "careRequirements": 1, "govData": 1}).to_list(None)
        changes = [(p, fill_for(p)) for p in pets]
        changes = [(p, c) for p, c in changes if c]
        for p, c in changes:
            print(f"  {p['name']}：" + "、".join(f"{k.split('.')[1]}={v}" for k, v in c.items()))
            if args.apply:
                await get_db().pets.update_one({"_id": p["_id"]}, {"$set": c})
        print(f"\n{'已補上' if args.apply else '預覽：會補上'} {len(changes)} 隻；其餘 {len(pets) - len(changes)} 隻已填或資料不足")
    finally:
        await close()


if __name__ == "__main__":
    asyncio.run(main())
