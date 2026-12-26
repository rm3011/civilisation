import asyncio,pickle,sqlite3
from contextlib import asynccontextmanager
from typing import Literal
from fastapi import FastAPI,WebSocket,WebSocketDisconnect,HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel,Field
from sim import World

world=World(); running=False; speed=1

def db():
    c=sqlite3.connect("civilization.db"); c.execute("create table if not exists save(id integer primary key,data blob)"); return c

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
class God(BaseModel):
    kind:Literal["clear","drought","storm","flood","wildfire","disease","food","water","forest","human","remove","temperature"]
    x:int=Field(0,ge=0,lt=48); y:int=Field(0,ge=0,lt=32); value:float=Field(24,ge=-10,le=50); id:int=0

@app.post("/api/control")
async def control(c:Control):
    global running,speed
    running,speed=c.running,c.speed
    return c
@app.post("/api/world/create")
async def create(seed:int=1):
    global world,running
    if seed<0: raise HTTPException(422,"Seed must be 0 or more")
    world=World(seed); running=False; return {"ok":True}
def save():
    with db() as c: c.execute("replace into save values(1,?)",(pickle.dumps(world),))
    return {"ok":True}
@app.post("/api/world/save")
async def save_route(): return save()
@app.post("/api/world/load")
async def load():
    global world,running
    row=db().execute("select data from save where id=1").fetchone()
    if not row: raise HTTPException(404,"No saved world yet")
    world=pickle.loads(row[0]); running=False; return {"ok":True}
@app.post("/api/god")
async def god(g:God):
    w=world
    if g.kind in("clear","drought","storm","flood","wildfire","disease"): w.weather=g.kind; w.wt=200
    elif g.kind=="food": w.food[max(0,g.y-1):g.y+2,max(0,g.x-1):g.x+2]=3
    elif g.kind in("water","forest"):
        w.terrain[g.y,g.x]=1 if g.kind=="water" else 2
        if g.kind=="water": w.food[g.y,g.x]=0
    elif g.kind=="human": w.spawn(age=20.0)
    elif g.kind=="temperature": w.temp=g.value
    elif g.id in w.humans: w.die(w.humans[g.id],"divine removal")
    else: raise HTTPException(404,"Person not found")
    w.log(f"God action: {g.kind}"); return {"ok":True}
@app.websocket("/ws")
async def ws(s:WebSocket):
    if s.headers.get("origin") not in(None,"http://localhost:5173"): return await s.close()
    await s.accept()
    try:
        while True:
            await s.send_json({**world.snapshot(),"running":running,"speed":speed}); await asyncio.sleep(.5)
    except (WebSocketDisconnect,RuntimeError): pass
