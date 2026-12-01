import io

from bson import ObjectId

from tests.conftest import PET_DESC

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100


def form_fields(**extra):
    base = {
        "name": "阿福", "species": "dog", "breed": "柴犬", "gender": "male", "size": "medium", "color": "棕色",
        "description": PET_DESC, "ageCategory": "adult", "age[value]": "3", "age[unit]": "years",
        "location[city]": "台北", "healthStatus[vaccinated]": "true", "healthStatus[spayed]": "false",
        "healthStatus[microchipped]": "false", "shelterInfo[source]": "owner-surrender",
        "shelterInfo[location]": "台灣", "personality[activityLevel]": "moderate",
        "personalityTraits": '["friendly","calm"]',
    }
    base.update(extra)
    return base


def test_create_pet_multipart_like_frontend(api, make_user, sync_db):
    _, h = make_user("shelter")
    r = api.post("/api/pets", data=form_fields(),
                 files=[("photos", ("a.png", io.BytesIO(PNG), "image/png"))], headers=h)
    assert r.status_code == 201, r.text
    pet = r.json()["pet"]
    assert pet["age"] == {"value": 3, "unit": "years"} and pet["ageCategory"] == "adult"
    assert pet["healthStatus"]["vaccinated"] is True
    assert pet["personality"]["traits"] == ["friendly", "calm"]
    assert pet["photos"][0]["isPrimary"] is True and pet["photos"][0]["url"].startswith("/uploads/pets/pet-")
    assert pet["tags"] == ["待認養"] and pet["createdBy"]["username"]
    assert pet["primaryPhoto"]["url"] == pet["photos"][0]["url"] and pet["ageDescription"] == "3 歲"
    assert "location" not in pet  # strict：不在 schema 的欄位丟掉
    # 上傳的檔案可以透過 /uploads 讀到
    assert api.get(pet["photos"][0]["url"]).status_code == 200


def test_create_pet_validation_error_details(api, make_user):
    _, h = make_user()
    r = api.post("/api/pets", data=form_fields(description="太短"), headers=h)
    assert r.status_code == 400
    assert r.json()["error"] == "新增寵物失敗" and "描述至少需要 50 個字元" in r.json()["details"]


def test_create_pet_rejects_non_image(api, make_user):
    _, h = make_user()
    r = api.post("/api/pets", data=form_fields(), files=[("photos", ("a.txt", io.BytesIO(b"x"), "text/plain"))],
                 headers=h)
    assert r.status_code == 400


def test_list_filters_and_pagination(api, make_user, make_pet):
    owner, _ = make_user("shelter")
    make_pet(owner, name="狗一", species="dog")
    make_pet(owner, name="貓一", species="cat", featured=True)
    make_pet(owner, name="狗二", species="dog", adoptionStatus="adopted")
    r = api.get("/api/pets", params={"species": "dog"})
    body = r.json()
    assert r.status_code == 200 and [p["name"] for p in body["pets"]] == ["狗一"]
    assert body["pagination"]["totalItems"] == 1 and body["pagination"]["itemsPerPage"] == 12
    assert len(api.get("/api/pets", params={"showAll": "true"}).json()["pets"]) == 3
    assert [p["name"] for p in api.get("/api/pets/featured").json()] == ["貓一"]
    assert api.get("/api/pets", params={"search": "貓"}).json()["pets"][0]["name"] == "貓一"
    assert api.get("/api/pets", params={"search": "(("}).status_code == 200  # 不再因正規表示式回 500
    assert api.get("/api/pets", params={"species": "dragon"}).status_code == 400
    by_age = api.get("/api/pets", params={"sortBy": "age", "showAll": "true"}).json()["pets"]
    assert len(by_age) == 3 and "password" not in by_age[0]["createdBy"]


def test_get_pet_increments_views_and_404(api, make_user, make_pet, sync_db):
    owner, _ = make_user()
    pet = make_pet(owner)
    r = api.get(f"/api/pets/{pet['_id']}")
    assert r.status_code == 200 and r.json()["pet"]["name"] == "小白"
    assert sync_db.pets.find_one({"_id": pet["_id"]})["views"] == 1
    assert api.get(f"/api/pets/{ObjectId()}").json() == {"error": "找不到此寵物"}
    assert api.get("/api/pets/abc").status_code == 404


def test_update_permissions_and_partial_update(api, make_user, make_pet):
    owner, oh = make_user("shelter")
    other, xh = make_user("shelter")
    _, ah = make_user("admin")
    pet = make_pet(owner)
    r = api.put(f"/api/pets/{pet['_id']}", json={"name": "改名"}, headers=xh)
    assert r.status_code == 403  # 別的收容機構不能改
    r = api.put(f"/api/pets/{pet['_id']}", json={"personality": {"activityLevel": "high"}, "createdBy": str(other["_id"])},
                headers=oh)
    assert r.status_code == 200, r.text
    p = r.json()["pet"]
    assert p["personality"]["activityLevel"] == "high" and p["personality"]["traits"] == ["friendly"]
    assert p["createdBy"]["_id"] == str(owner["_id"])  # 不能透過 body 改擁有者
    assert api.put(f"/api/pets/{pet['_id']}", json={"species": "dragon"}, headers=ah).status_code == 400
    assert api.put(f"/api/pets/{pet['_id']}", data={"name": "管理員改"}, headers=ah).json()["pet"]["name"] == "管理員改"


def test_photos_to_delete_only_removes_own_photos(api, make_user, make_pet):
    owner, oh = make_user()
    pet = make_pet(owner, photos=[{"url": "/uploads/pets/a.png", "filename": "a.png"},
                                  {"url": "/uploads/pets/b.png", "filename": "b.png"}])
    r = api.put(f"/api/pets/{pet['_id']}", data={"photosToDelete": '["a.png", "../../app/main.py"]'}, headers=oh)
    assert r.status_code == 200
    assert [x["filename"] for x in r.json()["pet"]["photos"]] == ["b.png"]


def test_body_cannot_set_photos_gov_data_or_click_count(api, make_user, make_pet, sync_db, tmp_path, monkeypatch):
    # 照片只能由上傳產生：不能在資料裡寫入別人的檔名，再用 photosToDelete 刪掉別人的照片檔
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "upload_path", str(tmp_path))
    (tmp_path / "pets").mkdir()
    victim_file = tmp_path / "pets" / "victim.png"
    victim_file.write_bytes(PNG)
    _, h = make_user()
    fake = {"photos[0][url]": "/uploads/pets/victim.png", "photos[0][filename]": "victim.png",
            "govData[animalId]": "999", "featured": "true", "sponsorship[clickCount]": "999"}
    r = api.post("/api/pets", data=form_fields(**fake), files=[("photos", ("a.png", io.BytesIO(PNG), "image/png"))],
                 headers=h)
    assert r.status_code == 201, r.text
    pet = r.json()["pet"]
    assert [p["filename"] for p in pet["photos"]] != ["victim.png"] and len(pet["photos"]) == 1
    doc = sync_db.pets.find_one({"_id": ObjectId(pet["_id"])})
    assert not (doc.get("govData") or {}).get("animalId")  # 不能假冒政府匯入的資料
    assert doc.get("featured") is not True  # 一般使用者不能設首頁精選
    assert (doc.get("sponsorship") or {}).get("clickCount", 0) == 0
    r = api.put(f"/api/pets/{pet['_id']}", data={**fake, "photosToDelete": '["victim.png"]'}, headers=h)
    assert r.status_code == 200, r.text
    assert victim_file.exists()


def test_shelter_can_feature_own_pet(api, make_user, make_pet):
    owner, oh = make_user("shelter")
    pet = make_pet(owner)
    r = api.put(f"/api/pets/{pet['_id']}", data={"featured": "true"}, headers=oh)
    assert r.status_code == 200 and r.json()["pet"]["featured"] is True


def test_sponsorship_link_must_be_https_even_in_partial_update(api, make_user, make_pet):
    owner, oh = make_user("shelter")
    pet = make_pet(owner)
    url = f"/api/pets/{pet['_id']}"
    ok = api.put(url, data={"sponsorship[enabled]": "true", "sponsorship[externalLink]": "https://example.org/give"},
                 headers=oh)
    assert ok.status_code == 200, ok.text
    # 之後只改連結、不帶 enabled，原本會略過 https 檢查
    bad = api.put(url, data={"sponsorship[externalLink]": "javascript:alert(1)"}, headers=oh)
    assert bad.status_code == 400 and "HTTPS" in bad.json()["details"]


def test_update_good_with_can_be_reset_to_unknown(api, make_user, make_pet):
    # 編輯表單（multipart）選「不確定」時送空字串，要存回 null，Top 3 才不會再排除這隻動物（T09）
    owner, oh = make_user()
    pet = make_pet(owner)
    url = f"/api/pets/{pet['_id']}"
    r = api.put(url, data={"personality[goodWith][children]": "false", "personality[goodWith][otherPets]": "true"},
                headers=oh)
    assert r.status_code == 200, r.text
    assert r.json()["pet"]["personality"]["goodWith"]["children"] is False
    r = api.put(url, data={"personality[goodWith][children]": "", "personality[goodWith][otherPets]": ""}, headers=oh)
    assert r.status_code == 200, r.text
    good_with = r.json()["pet"]["personality"]["goodWith"]
    assert good_with["children"] is None and good_with["otherPets"] is None
    assert r.json()["pet"]["personality"]["traits"] == ["friendly"]  # 其他個性欄位不受影響
    bad = api.put(url, data={"personality[goodWith][children]": "maybe"}, headers=oh)
    assert bad.status_code == 400


def test_create_and_update_care_requirements_and_special_needs(api, make_user, sync_db):
    # 陪伴時間、照顧難度、特殊需求（2026-12-01）：表單送 multipart，「未填」送空字串存成 null，特殊需求用 JSON 陣列
    _, h = make_user("shelter")
    r = api.post("/api/pets", data=form_fields(**{
        "careRequirements[timeCommitment]": "high", "careRequirements[careLevel]": "easy",
        "personalitySpecialNeeds": '["需要低脂飲食", "  ", " 每天梳毛 "]'}), headers=h)
    assert r.status_code == 201, r.text
    pet = r.json()["pet"]
    assert pet["careRequirements"] == {"timeCommitment": "high", "careLevel": "easy"}
    assert pet["personality"]["specialNeeds"] == ["需要低脂飲食", "每天梳毛"]
    assert pet["personality"]["traits"] == ["friendly", "calm"]

    url = f"/api/pets/{pet['_id']}"
    r = api.put(url, data={"careRequirements[timeCommitment]": "", "careRequirements[careLevel]": "high",
                           "personalitySpecialNeeds": "[]"}, headers=h)
    assert r.status_code == 200, r.text
    pet = r.json()["pet"]
    assert pet["careRequirements"] == {"timeCommitment": None, "careLevel": "high"}
    assert pet["personality"]["specialNeeds"] == []
    assert pet["personality"]["traits"] == ["friendly", "calm"] and pet["personality"]["activityLevel"] == "moderate"

    assert api.put(url, data={"careRequirements[careLevel]": "hard"}, headers=h).status_code == 400
    # 沒填照顧需求的寵物存成 null（未填），計分照舊給預設分
    r = api.post("/api/pets", data=form_fields(), headers=h)
    assert r.json()["pet"]["careRequirements"] == {"timeCommitment": None, "careLevel": None}


def test_like_delete_and_sponsorship(api, make_user, make_pet):
    owner, oh = make_user()
    _, uh = make_user()
    pet = make_pet(owner, sponsorship={"enabled": True, "externalLink": "https://donate.example.com"})
    r = api.post(f"/api/pets/{pet['_id']}/like", headers=uh)
    assert r.json() == {"message": "喜愛狀態已更新", "likesCount": 1, "isLiked": True}
    assert api.post(f"/api/pets/{pet['_id']}/like", headers=uh).json()["isLiked"] is False
    r = api.post(f"/api/pets/{pet['_id']}/sponsorship/click")
    assert r.json()["clickCount"] == 1 and r.json()["success"] is True
    assert api.post("/api/pets/xyz/sponsorship/click").status_code == 400
    assert api.delete(f"/api/pets/{pet['_id']}", headers=uh).status_code == 403
    assert api.delete(f"/api/pets/{pet['_id']}", headers=oh).json() == {"message": "寵物資料已刪除"}
    assert api.post(f"/api/pets/{pet['_id']}/like", headers=uh).status_code == 404


def test_my_pets_and_stats(api, make_user, make_pet):
    owner, oh = make_user()
    make_pet(owner)
    make_pet(owner, adoptionStatus="adopted")
    r = api.get("/api/pets/my-pets", headers=oh)
    assert r.json()["pagination"]["totalPets"] == 2 and "email" in r.json()["pets"][0]["createdBy"]
    assert api.get("/api/pets/my-pets").json() == {"error": "需要提供存取權杖"}
    stats = api.get("/api/pets/stats/overview").json()
    assert stats["available"] == 1 and stats["adopted"] == 1 and stats["bySpecies"][0]["count"] == 2


def test_non_finite_numbers_are_rejected_not_500(api):
    for value in ("nan", "inf", "-inf"):
        r = api.get("/api/pets", params={"page": value})
        assert r.status_code == 400, value


def test_t08_pet_matching_fields_round_trip(api, make_user):
    # T08：動物的體型、個性標籤、活動量、相處對象，照建檔表單（multipart）的送法建立後讀得回來，編輯後也會更新
    _, h = make_user("shelter")
    r = api.post("/api/pets", data=form_fields(**{
        "size": "large", "personality[activityLevel]": "high", "personalityTraits": '["energetic","loyal"]',
        "personality[goodWith][children]": "false", "personality[goodWith][otherPets]": "true",
        "personality[goodWith][strangers]": "true",
    }), files=[("photos", ("a.png", io.BytesIO(PNG), "image/png"))], headers=h)
    assert r.status_code == 201, r.text
    pet_id = r.json()["pet"]["_id"]
    pet = api.get(f"/api/pets/{pet_id}").json()["pet"]
    assert pet["size"] == "large"
    assert pet["personality"]["activityLevel"] == "high"
    assert pet["personality"]["traits"] == ["energetic", "loyal"]
    assert pet["personality"]["goodWith"] == {"children": False, "otherPets": True, "strangers": True}

    r = api.put(f"/api/pets/{pet_id}", data={
        "size": "small", "personality[activityLevel]": "low", "personalityTraits": '["calm"]',
        "personality[goodWith][children]": "true"}, headers=h)
    assert r.status_code == 200, r.text
    pet = api.get(f"/api/pets/{pet_id}").json()["pet"]
    assert pet["size"] == "small" and pet["personality"]["activityLevel"] == "low"
    assert pet["personality"]["traits"] == ["calm"]
    assert pet["personality"]["goodWith"]["children"] is True
    assert pet["personality"]["goodWith"]["otherPets"] is True  # 沒送的欄位不變
