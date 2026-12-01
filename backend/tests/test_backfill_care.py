from scripts.backfill_care import estimate_care, fill_for


def pet(activity="moderate", traits=("friendly",), age="adult", needs=(), conditions=(), **extra):
    return {"name": "測試", "ageCategory": age,
            "personality": {"activityLevel": activity, "traits": list(traits), "specialNeeds": list(needs)},
            "healthStatus": {"healthConditions": [{"condition": c, "severity": "moderate"} for c in conditions]},
            **extra}


def test_time_commitment_rules():
    assert estimate_care(pet(activity="high"))["timeCommitment"] == "high"
    assert estimate_care(pet(age="young"))["timeCommitment"] == "high"  # 幼年要多陪
    assert estimate_care(pet(activity="low", traits=("independent",)))["timeCommitment"] == "low"
    assert estimate_care(pet(activity="low", traits=("playful",)))["timeCommitment"] == "medium"
    assert estimate_care(pet())["timeCommitment"] == "medium"


def test_care_level_rules():
    assert estimate_care(pet(needs=("需要低脂飲食",)))["careLevel"] == "high"
    assert estimate_care(pet(conditions=("關節炎",)))["careLevel"] == "high"
    assert estimate_care(pet(traits=("shy",)))["careLevel"] == "high"
    assert estimate_care(pet(traits=("calm", "gentle")))["careLevel"] == "easy"
    assert estimate_care(pet(traits=("calm",), age="young"))["careLevel"] == "medium"  # 幼年要教
    assert estimate_care(pet(activity="high", traits=("friendly",)))["careLevel"] == "medium"
    assert estimate_care(pet(traits=("curious",)))["careLevel"] == "medium"


def test_fill_only_empty_fields_and_skip_pets_without_personality_data():
    assert fill_for(pet(activity="high", careRequirements={"timeCommitment": None, "careLevel": "high"})) == {
        "careRequirements.timeCommitment": "high"}
    assert fill_for(pet(careRequirements={"timeCommitment": "low", "careLevel": "easy"})) == {}
    assert fill_for(pet(traits=())) == {}  # 沒有個性標籤：資料不足，不推估（政府匯入的動物）
    assert fill_for(pet(govData={"animal_id": 1})) == {}
