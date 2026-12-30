import asyncio
from contextlib import asynccontextmanager
from typing import Literal
from fastapi import FastAPI,WebSocket,WebSocketDisconnect,HTTPException,Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel,Field
import numpy as np
from dataclasses import asdict
from sim import World,MAX_WADING_DEPTH
from actions import build_default_registry
from persistence import WorldPersistence
from ai import ProviderManager,PROVIDERS
from physiology import initialize_physiology

world=World(); running=False; speed=1
world_persistence=WorldPersistence("civilization.db")
provider_manager=ProviderManager("civilization.db","civilization.key")

async def loop():
    global running
    n=0
    while True:
        if running:
            for _ in range(speed):
                world.step(); await asyncio.sleep(0)
                if not running: break
            n+=1
            if n%150==0: save()
        await asyncio.sleep(.2)

@asynccontextmanager
async def life(app):
    t=asyncio.create_task(loop()); yield; t.cancel()
app=FastAPI(lifespan=life)
app.add_middleware(CORSMiddleware,allow_origins=["http://localhost:5173"],allow_methods=["*"],allow_headers=["*"])

class Control(BaseModel):
    running:bool; speed:Literal[1,2,5,10,50,100]=1
class WorldAction(BaseModel):
    kind:Literal["clear","drought","storm","flood","wildfire","fire","lightning","extinguish","disease","food","water","forest","human","remove","temperature"]
    x:int=Field(0,ge=0,lt=48); y:int=Field(0,ge=0,lt=32); value:float=Field(24,ge=-10,le=50); id:int=0
class ProviderConfig(BaseModel):
    apiKey:str=Field(min_length=1)
    model:str|None=None
class AIDecisionRequest(BaseModel):
    prompt:str=Field(min_length=1,max_length=12000)
    humanId:int|None=None

@app.post("/api/control")
async def control(c:Control):
    global running,speed
    running,speed=c.running,c.speed
    return c
@app.get("/api/providers")
async def providers():
    return {"providers":provider_manager.list_status()}
@app.post("/api/providers/{provider}")
async def configure_provider(provider:str,config:ProviderConfig):
    if provider not in PROVIDERS:
        raise HTTPException(404,"Unknown provider")
    try:
        provider_manager.configure(provider,config.apiKey,config.model)
    except ValueError as error:
        raise HTTPException(422,str(error))
    return {"ok":True}
@app.delete("/api/providers/{provider}")
async def disconnect_provider(provider:str):
    if provider not in PROVIDERS:
        raise HTTPException(404,"Unknown provider")
    provider_manager.disconnect(provider)
    return {"ok":True}
@app.post("/api/ai/decision/{provider}")
async def ai_decision(provider:str,request:AIDecisionRequest):
    if provider not in PROVIDERS:
        raise HTTPException(404,"Unknown provider")
    try:
        decision=await provider_manager.decide(provider,request.prompt)
    except RuntimeError as error:
        raise HTTPException(502,str(error))
    human=world.humans.get(request.humanId) if request.humanId is not None else None
    if human is not None:
        validation=world.action_registry.validate(world,human,decision.action)
    else:
        spec=world.action_registry.get(decision.action)
        validation=None if spec is not None else type("Validation",(),{"allowed":False,"reason":"Unknown action"})()
    accepted=validation is None or validation.allowed
    return {
        "decision":asdict(decision),
        "accepted":accepted,
        "reason":"" if accepted else validation.reason,
        "fallback":"explore" if not accepted else None,
    }
@app.post("/api/world/create")
async def create(seed:int=1):
    global world,running
    if seed<0: raise HTTPException(422,"Seed must be 0 or more")
    world=World(seed); running=False; return {"ok":True}
def save():
    world_persistence.save_world(world)
    return {"ok":True}
@app.post("/api/world/save")
async def save_route(): return save()
@app.post("/api/world/load")
async def load():
    global world,running
    try:
        loaded,metadata=world_persistence.load_world()
    except ValueError as error:
        raise HTTPException(422,str(error))
    if loaded is None: raise HTTPException(404,"No saved world yet")
    world=loaded
    upgrade_world(world)
    running=False
    return {"ok":True,"metadata":metadata}
def upgrade_world(w):
    shape=w.terrain.shape
    if not hasattr(w,"action_registry"):
        w.action_registry=build_default_registry()
    if not hasattr(w,"elevation"): w.elevation=np.zeros(shape,dtype=np.float32)
    legacy_water=w.terrain==1
    day=getattr(w,"tick",0)//24
    season_day=day%120
    seasons=("winter","spring","summer","autumn")
    seasonal_temp=10*np.sin(2*np.pi*season_day/120-np.pi/2)
    weather_temp={"storm":-2,"drought":4,"flood":-1}.get(getattr(w,"weather","clear"),0)
    if not hasattr(w,"base_temp"):
        w.base_temp=float(np.clip(getattr(w,"temp",24.0)-seasonal_temp-weather_temp,-10,50))
    w.season=seasons[season_day//30]
    w.season_day=season_day
    w.temp=float(np.clip(w.base_temp+seasonal_temp+weather_temp,-10,50))
    if not hasattr(w,"air_temp"): w.air_temp=np.empty(shape,dtype=np.float32)
    w.air_temp=np.clip(w.temp-8*(w.elevation-.5),-20,60).astype(np.float32)
    if not hasattr(w,"humidity"): w.humidity=np.full(shape,.45,dtype=np.float32)
    if not hasattr(w,"clouds"): w.clouds=np.zeros(shape,dtype=np.float32)
    if not hasattr(w,"rainfall"): w.rainfall=np.zeros(shape,dtype=np.float32)
    if not hasattr(w,"evaporation"): w.evaporation=np.zeros(shape,dtype=np.float32)
    if not hasattr(w,"last_climate_log_tick"): w.last_climate_log_tick=-1000
    if not hasattr(w,"fuel"): w.fuel=np.where(w.terrain==2,1.0,np.where(w.terrain==0,.45,0)).astype(np.float32)
    if not hasattr(w,"fire"): w.fire=np.zeros(shape,dtype=np.float32)
    if not hasattr(w,"smoke"): w.smoke=np.zeros(shape,dtype=np.float32)
    if not hasattr(w,"water"): w.water=np.where(w.terrain==1,1.0,0).astype(np.float32)
    w.terrain[legacy_water]=0
    w.fuel[legacy_water]=np.maximum(w.fuel[legacy_water],.45)
    if not hasattr(w,"burned"): w.burned=np.zeros(shape,dtype=bool)
    if not hasattr(w,"buildings"): w.buildings=np.zeros(shape,dtype=np.uint8)
    if not hasattr(w,"build_progress"): w.build_progress=np.zeros(shape,dtype=np.float32)
    if not hasattr(w,"wind"): w.wind=(1,0)
    if not hasattr(w,"graves"): w.graves=[]
    if not hasattr(w,"events"): w.events=[]
    if not hasattr(w,"event_sequence"): w.event_sequence=0
    for event in w.events:
        if "id" not in event:
            w.event_sequence+=1
            event["id"]=w.event_sequence
        else:
            w.event_sequence=max(w.event_sequence,event["id"])
        event.setdefault("day",event.get("tick",0)//24)
        event.setdefault("season",w.season)
        if event.get("text","").startswith("God action: "):
            event["text"]=event["text"].replace("God action: ","You changed the world: ",1)
        event["text"]=event.get("text","").replace("divine removal","removed by you")
    if not hasattr(w,"lineage"):
        w.lineage={h["id"]:tuple(h.get("parents",())) for h in w.humans.values()}
    for h in w.humans.values():
        h["genes"].setdefault("greed",.5)
        old=h.get("personality",{})
        h["personality"]={name:old.get(name,h["genes"].get(name,.5)) for name in ("curiosity","sociability","aggression","empathy","greed")}
        h.setdefault("direction",(1,0)); h.setdefault("visual","idle"); h.setdefault("food_store",0.0)
        h.setdefault("greed",h["personality"]["greed"])
        h.setdefault("decision","Observing the world."); h.setdefault("partner_id",None)
        initialize_physiology(h)
        for person_id in list(h["rel"]):
            if int(person_id) not in w.humans: h["rel"].pop(person_id,None)
@app.post("/api/actions")
async def world_action(action:WorldAction):
    w=world
    x,y=action.x,action.y
    if action.kind in("clear","drought","storm","disease"):
        w.weather=action.kind; w.wt=200
    elif action.kind=="flood":
        w.weather="flood"; w.wt=160; w.water[y,x]=max(.85,float(w.water[y,x]))
        w.log("You sent floodwater across this tile",pos=[x,y],kind="flood")
    elif action.kind in("fire","lightning"):
        if not w.fuel[y,x] or w.water[y,x]>MAX_WADING_DEPTH:
            raise HTTPException(409,"This tile has no combustible material")
        if action.kind=="lightning": w.log("You struck this tile with lightning",pos=[x,y],kind="lightning")
        w.ignite(x,y,.9 if action.kind=="lightning" else 1,by_player=True)
    elif action.kind=="extinguish":
        if not w.extinguish(x,y):
            raise HTTPException(409,"There is no fire on this tile")
    elif action.kind=="wildfire":
        if not w.ignite(x,y,1,by_player=True):
            ys,xs=np.where((w.fuel>.1)&(w.water<=MAX_WADING_DEPTH))
            if not len(xs): raise HTTPException(409,"There is no combustible terrain")
            i=int(w.r.integers(len(xs))); w.ignite(int(xs[i]),int(ys[i]),by_player=True)
    elif action.kind=="food": w.food[max(0,y-1):y+2,max(0,x-1):x+2]=3
    elif action.kind=="water":
        if w.fire[y,x]>0:
            w.fire[y,x]=0; w.smoke[y,x]=0
            w.log("Water put out the fire at this tile",pos=[x,y],kind="extinguish")
        w.food[y,x]=0; w.water[y,x]=max(1,float(w.water[y,x]))
        w.log("You added water to this tile; it will evaporate or flow downhill",pos=[x,y],kind="water")
    elif action.kind=="forest":
        w.terrain[y,x]=2
        if w.water[y,x]<=.04:
            w.fuel[y,x]=1; w.burned[y,x]=False
    elif action.kind=="human": w.spawn(age=20.0)
    elif action.kind=="temperature": w.base_temp=action.value
    elif action.kind=="remove" and action.id in w.humans:
        w.die(w.humans[action.id],"removed by you")
    else:
        raise HTTPException(404,"Person not found" if action.kind=="remove" else "Unknown action")
    action_messages={
        "clear":"You cleared the weather",
        "drought":"You brought on a drought",
        "storm":"You called a storm",
        "disease":"You introduced disease",
        "human":"You created a new person",
        "temperature":"You adjusted the base temperature",
        "forest":"You planted forest on this tile",
        "food":"You placed food here",
    }
    if action.kind in action_messages:
        w.log(action_messages[action.kind],pos=[x,y],kind=action.kind)
    return {"ok":True}
@app.get("/api/events")
async def list_events(before:int|None=None,limit:int=Query(50,ge=1,le=200),after:int|None=None):
    if before is not None and after is not None:
        raise HTTPException(422,"Choose either before or after, not both")
    events=world.events
    if after is not None:
        if after<0: raise HTTPException(422,"Event cursor must be 0 or greater")
        start=next((i for i,event in enumerate(events) if event["id"]>after),len(events))
        end=min(len(events),start+limit)
        page=events[start:end]
        return {"events":page,"total":len(events),
          "nextAfter":page[-1]["id"] if page and end<len(events) else None}
    end=len(events) if before is None else next((i for i,event in enumerate(events) if event["id"]>=before),len(events))
    start=max(0,end-limit)
    page=events[start:end]
    return {"events":list(reversed(page)),"total":len(events),
      "olderBefore":page[0]["id"] if start and page else None}
@app.websocket("/ws")
async def ws(s:WebSocket):
    if s.headers.get("origin") not in(None,"http://localhost:5173"): return await s.close()
    await s.accept()
    try:
        while True:
            await s.send_json({**world.snapshot(),"running":running,"speed":speed}); await asyncio.sleep(.5)
    except (WebSocketDisconnect,RuntimeError): pass
