import pickle,numpy as np
from sim import World
import asyncio

def test_world():
    assert np.array_equal(World(3).terrain,World(3).terrain)
def test_learning_and_long_run():
    w=World(2); h=w.humans[1]; before=h["net"].w[2].copy()
    for _ in range(2000): w.step()
    assert not np.array_equal(before,h["net"].w[2])
    assert all(np.isfinite(a).all() for p in w.humans.values() for a in p["net"].w)
    print("births",w.births,"deaths",w.deaths,"alive",len(w.humans))
    restored=pickle.loads(pickle.dumps(w))
    assert restored.tick==w.tick
    assert np.array_equal(restored.fire,w.fire)
    assert np.array_equal(restored.water,w.water)

def test_fire_spreads_and_consumes_fuel():
    w=World(19); w.humans.clear()
    w.terrain[15:18,23:26]=0
    w.fuel[15:18,23:26]=1
    w.water[15:18,23:26]=0
    w.fire[16,24]=1
    w.tick=3
    w.step()
    assert w.fuel[16,24]<1
    assert np.any(w.fire[15:18,23:26]>0)
    assert w.smoke[16,24]>0

def test_fire_without_fuel_extinguishes():
    w=World(5); w.humans.clear()
    w.fire[10,10]=1
    w.fuel[10,10]=0
    for _ in range(24):
        w.tick+=1
        w.environment_step()
    assert w.fire[10,10]==0

def test_flood_water_flows_into_neighboring_tile():
    w=World(8); w.humans.clear()
    w.terrain[:]=0; w.elevation[:]=.5; w.water[:]=0
    w.water[16,24]=.85
    w.tick=3
    w.step()
    assert w.water[16,25]>0

def test_humans_flee_nearby_fire():
    w=World(11)
    h=w.humans[1]
    w.terrain[:]=0; w.water[:]=0
    h["pos"]=[10,10]
    w.fire[10,10]=1
    assert w.flee(h)
    assert h["pos"]!=[10,10]
    assert sum(abs(a-b) for a,b in zip(h["pos"],[10,10]))==1

def test_fire_exposure_can_kill_and_is_recorded():
    w=World(12)
    h=w.humans[1]
    w.humans={h["id"]:h}
    w.terrain[:]=0; w.water[:]=0
    h["pos"]=[10,10]; h["health"]=1
    w.fire[10,10]=1
    w.step()
    assert h["id"] not in w.humans
    assert w.events[-1]["kind"]=="death"
    assert sum(abs(a-b) for a,b in zip(w.graves[-1]["pos"],[10,10]))<=1

def test_siblings_are_recognized_as_kin_and_death_cleans_relationships():
    w=World(13)
    parents=(w.humans[1],w.humans[2])
    first=w.spawn(parents=parents); second=w.spawn(parents=parents)
    assert w.kin(first,second)
    w.rel(parents[1],parents[0])
    w.die(parents[0],"test")
    assert parents[0]["id"] not in parents[1]["rel"]
    assert w.graves[-1]["name"]==parents[0]["name"]

def test_repeated_building_actions_create_a_real_shelter():
    w=World(21); h=w.humans[1]
    x,y=h["pos"]
    w.terrain[y,x]=2
    for _ in range(24): w.act(h,"build")
    assert w.buildings[y,x]==1
    assert any(event["kind"]=="settlement" for event in w.events)

def test_reproduction_requires_mutual_attraction():
    w=World(23)
    a,b=w.humans[1],w.humans[2]
    a["sex"],b["sex"]="F","M"
    a["age"]=b["age"]=25
    a["pos"]=b["pos"]=[10,10]
    a["hunger"]=b["hunger"]=20
    a["health"]=b["health"]=100
    a["cool"]=b["cool"]=0
    w.rel(a,b)["attraction"]=80
    w.rel(b,a)["attraction"]=0
    for _ in range(10): w.act(a,"reproduce")
    assert a["pregnant"] is None
    assert b["pregnant"] is None

def test_greedy_human_can_steal_food_and_damage_trust():
    w=World(24)
    actor,victim=w.humans[1],w.humans[2]
    w.humans={actor["id"]:actor,victim["id"]:victim}
    actor["pos"]=victim["pos"]=[10,10]
    actor["greed"]=.9; actor["hunger"]=80
    victim["food_store"]=2
    w.rel(victim,actor)
    w.act(actor,"steal")
    assert actor["food_store"]==1
    assert victim["food_store"]==1
    assert w.rel(victim,actor)["trust"]<20
    assert w.events[-1]["kind"]=="theft"

def test_betrayal_can_cause_local_jealousy():
    w=World(25)
    a,b,c=w.humans[1],w.humans[2],w.humans[3]
    w.humans={a["id"]:a,b["id"]:b,c["id"]:c}
    a["sex"],b["sex"],c["sex"]="F","M","M"
    a["pos"]=[10,10]; c["pos"]=[10,11]; b["pos"]=[10,12]
    a["partner_id"]=b["id"]; b["partner_id"]=a["id"]
    w.rel(a,c)["attraction"]=49
    w.rel(c,a)["attraction"]=40
    w.act(a,"socialize")
    assert any(event["kind"]=="betrayal" for event in w.events)
    assert any(event["kind"]=="jealousy" for event in w.events)
    assert b["anger"]>5

def test_legacy_world_save_gets_new_spatial_state():
    from main import upgrade_world
    w=World(22)
    for name in ("elevation","air_temp","humidity","clouds","rainfall","evaporation","fuel","fire","smoke","water","burned","buildings","build_progress","wind","graves","lineage"):
        delattr(w,name)
    for name in ("base_temp","season","season_day"):
        delattr(w,name)
    delattr(w,"event_sequence")
    w.events=[{"tick":1,"text":"God action: food","kind":"food"}]
    w.terrain[0,0]=1
    w.tick=42*24
    w.temp=23.0
    for human in w.humans.values():
        human["genes"].pop("greed",None)
        human["personality"]={"curiosity":.5,"sociability":.5,"aggression":.5,"risk":.5,"empathy":.5}
        for name in ("direction","visual","greed","food_store","partner_id","decision"):
            human.pop(name,None)
    upgrade_world(w)
    assert w.fire.shape==w.terrain.shape
    assert w.water.shape==w.terrain.shape
    assert w.buildings.shape==w.terrain.shape
    assert w.humidity.shape==w.terrain.shape
    assert w.rainfall.shape==w.terrain.shape
    assert w.evaporation.shape==w.terrain.shape
    assert w.terrain[0,0]==0
    assert w.water[0,0]==1
    assert w.fuel[0,0]>=.45
    assert w.season=="spring"
    assert w.season_day==42
    assert np.isclose(w.temp,23.0)
    assert w.events[0]["text"]=="You changed the world: food"
    assert w.events[0]["id"]==1
    assert all("decision" in human and "direction" in human and "food_store" in human and "partner_id" in human for human in w.humans.values())
    assert all("greed" in human["genes"] for human in w.humans.values())
    assert w.state(next(iter(w.humans.values()))).shape==(24,)
    w.step()

def test_climate_seasons_change_temperature_and_rain_is_local():
    w=World(31)
    w.tick=30*24
    w.climate_step()
    assert w.season=="spring"
    spring_temp=w.temp
    w.tick=60*24
    w.climate_step()
    assert w.season=="summer"
    assert w.temp>spring_temp
    w.humidity[:]=.8
    w.clouds[:]=.9
    w.tick+=12
    w.climate_step()
    assert np.any(w.rainfall>0)
    assert np.any(w.rainfall==0)

def test_lightning_and_extinguishing_only_affect_selected_tile():
    import main
    previous=main.world
    w=World(32)
    w.terrain[:]=0
    w.fuel[:]=1
    w.fire[:]=0
    main.world=w
    try:
        asyncio.run(main.world_action(main.WorldAction(kind="lightning",x=12,y=11)))
        assert np.count_nonzero(w.fire)>0
        assert np.count_nonzero(w.fire)==1
        assert w.fire[11,12]>0
        w.fire[5,5]=.8
        asyncio.run(main.world_action(main.WorldAction(kind="extinguish",x=5,y=5)))
        assert w.fire[5,5]==0
        assert w.fire[11,12]>0
    finally:
        main.world=previous

def test_event_history_is_stable_and_paginated():
    import main
    previous=main.world
    w=World(33)
    for i in range(350):
        w.log(f"Recorded event {i}")
    main.world=w
    try:
        latest=asyncio.run(main.list_events(limit=2))
        assert [event["id"] for event in latest["events"]]==[350,349]
        assert latest["total"]==350
        older=asyncio.run(main.list_events(before=latest["olderBefore"],limit=2))
        assert [event["id"] for event in older["events"]]==[348,347]
        beginning=asyncio.run(main.list_events(after=0,limit=2))
        assert [event["id"] for event in beginning["events"]]==[1,2]
        assert beginning["nextAfter"]==2
        assert len(w.snapshot()["events"])==60
    finally:
        main.world=previous

def test_water_extinguishes_fire_evaporates_and_reveals_walkable_land():
    import main
    previous=main.world
    w=World(35)
    w.humans.clear()
    x,y=12,11
    w.terrain[y,x]=2
    w.water[y,x]=0
    w.fire[y,x]=.8
    w.smoke[y,x]=.5
    main.world=w
    try:
        asyncio.run(main.world_action(main.WorldAction(kind="water",x=x,y=y)))
        assert w.fire[y,x]==0
        assert w.smoke[y,x]==0
        assert w.terrain[y,x]==2
        assert w.water[y,x]>=1
        assert w.events[-2]["kind"]=="extinguish"
        w.water[y,x]=.03
        w.evaporation[y,x]=.1
        w.tick=4
        w.environment_step()
        assert w.water[y,x]==0
        assert w.passable(x,y)
        assert w.terrain[y,x]==2
    finally:
        main.world=previous

def test_people_cannot_walk_through_water_tiles():
    w=World(36)
    h=w.humans[1]
    w.terrain[:]=0
    w.water[:]=0
    h["pos"]=[10,10]
    w.water[10,11]=.2
    assert not w.passable(11,10)
    w.move(h,lambda position:position==(11,10))
    assert h["pos"]==[10,10]

def test_action_registry_validates_capabilities_and_rejects_unknown_actions():
    from actions import ActionSpec, ActionRegistry, ActionValidation

    w=World(37)
    h=w.humans[1]
    registry=ActionRegistry()
    registry.register(ActionSpec("new_action",("test",),description="Test capability"))
    assert registry.validate(w,h,"new_action").allowed
    assert not registry.validate(w,h,"unknown").allowed
    assert registry.names()==("new_action",)

def test_action_registry_rejects_invalid_build_and_reproduction_contexts():
    w=World(38)
    h=w.humans[1]
    h["pos"]=[10,10]
    w.terrain[10,10]=3
    build_result=w.action_registry.validate(w,h,"build")
    assert not build_result.allowed
    assert "rock" in build_result.reason

    w.terrain[:]=0
    w.water[:]=0
    h["sex"],w.humans[2]["sex"]="F","F"
    h["age"]=w.humans[2]["age"]=25
    h["pos"]=w.humans[2]["pos"]=[10,10]
    reproduction_result=w.action_registry.validate(w,h,"reproduce")
    assert not reproduction_result.allowed

def test_versioned_world_save_round_trip(tmp_path):
    from persistence import WorldPersistence

    w=World(39)
    persistence=WorldPersistence(tmp_path/"civilization.db")
    persistence.save_world(w)
    restored,metadata=persistence.load_world()
    assert restored.seed==w.seed
    assert restored.tick==w.tick
    assert np.array_equal(restored.terrain,w.terrain)
    assert metadata is not None
    assert metadata[0]==2

def test_provider_credentials_are_encrypted_and_never_exposed(tmp_path):
    from ai import ProviderManager

    database=tmp_path/"providers.db"
    key_file=tmp_path/"provider.key"
    manager=ProviderManager(database,key_file)
    manager.configure("openai","secret-api-key","gpt-test")
    status=manager.list_status()
    openai_status=next(item for item in status if item["provider"]=="openai")
    assert openai_status["configured"]
    assert openai_status["model"]=="gpt-test"
    assert "apiKey" not in openai_status
    assert "secret-api-key" not in key_file.read_text()
    assert "secret-api-key" not in database.read_bytes().decode("latin1")
    manager.disconnect("openai")
    assert not next(item for item in manager.list_status() if item["provider"]=="openai")["configured"]

def test_provider_decision_contract_rejects_invalid_data():
    from ai import ProviderManager
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        manager=ProviderManager(f"{directory}/providers.db",f"{directory}/provider.key")
        valid=manager.validate_decision({
            "interpretation":"Drought is reducing local water",
            "objective":"Find water",
            "action":"drink",
            "reasoning":"Thirst is high",
            "resources":[],
            "consequences":["Thirst decreases"],
            "confidence":0.8,
            "memory_ids":[1],
        })
        assert valid.action=="drink"
        try:
            manager.validate_decision({"action":"drink","confidence":2})
            assert False
        except ValueError:
            pass

def test_physiology_tracks_sleep_temperature_infection_and_injury():
    from physiology import apply_injury

    w=World(40)
    h=w.humans[1]
    h["sleep_debt"]=70
    h["injuries"]={}
    h["infection"]=20
    h["action"]="rest"
    w.step()
    assert h["sleep_debt"]<70
    assert 30<=h["body_temp"]<=42
    apply_injury(h,"burn",25)
    assert h["injuries"]["burn"]["severity"]==25
