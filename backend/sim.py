import numpy as np
from collections import deque
from actions import ACTS as ACTION_NAMES, build_default_registry
from physiology import initialize_physiology, update_physiology, apply_injury
W,H=48,32
ACTS=list(ACTION_NAMES)
TRAITS="strength intelligence resilience fertility longevity metabolism curiosity sociability aggression risk empathy greed".split()
SIZES=[24,64,32,len(ACTS)]
MAX_WADING_DEPTH=.04

class Net:
    def __init__(s,r):
        s.w=[r.normal(0,np.sqrt(2/a),(a,b)) for a,b in zip(SIZES,SIZES[1:])]
        s.b=[np.zeros(b) for b in SIZES[1:]]
    def forward(s,x):
        a=[x]
        for i,(w,b) in enumerate(zip(s.w,s.b)):
            z=a[-1]@w+b
            a.append(z if i==2 else np.maximum(z,0))
        return a
    def train(s,x,act,target,lr=.003):
        a=s.forward(x); err=float(a[-1][act]-target)
        g=np.zeros(len(ACTS)); g[act]=np.clip(err,-1,1)
        for i in (2,1,0):
            gw=np.outer(a[i],g); gb=g
            if i: g=(s.w[i]@g)*(a[i]>0)
            s.w[i]-=lr*np.clip(gw,-1,1); s.b[i]-=lr*gb
        return err*err
    def child(s,o,r):
        c=Net(r)
        for name in ("w","b"):
            setattr(c,name,[np.where(r.random(p.shape)<.5,p,q)+(r.random(p.shape)<.03)*r.normal(0,.1,p.shape) for p,q in zip(getattr(s,name),getattr(o,name))])
        return c

class World:
    def __init__(s,seed=1):
        s.seed=seed; r=s.r=np.random.default_rng(seed)
        s.action_registry=build_default_registry()
        n=r.random((H,W))
        for _ in range(4): n=(n+np.roll(n,1,0)+np.roll(n,-1,0)+np.roll(n,1,1)+np.roll(n,-1,1))/5
        s.elevation=n.astype(np.float32)
        lo,mid,hi=np.quantile(n,[.14,.65,.93])
        s.terrain=np.select([n<lo,n>hi,n>mid],[1,3,2],0)
        s.food=((r.random((H,W))<.16)&np.isin(s.terrain,[0,2]))*3.0
        s.fuel=np.where(s.terrain==2,1.0,np.where(s.terrain==0,.45,0)).astype(np.float32)
        water_tiles=s.terrain==1
        s.terrain[water_tiles]=0
        s.fuel[water_tiles]=.45
        s.fire=np.zeros((H,W),dtype=np.float32)
        s.smoke=np.zeros((H,W),dtype=np.float32)
        s.water=water_tiles.astype(np.float32)
        s.burned=np.zeros((H,W),dtype=bool)
        s.buildings=np.zeros((H,W),dtype=np.uint8)
        s.build_progress=np.zeros((H,W),dtype=np.float32)
        s.tick=s.births=s.deaths=s.nid=0
        s.base_temp=24.0; s.temp=14.0; s.season="winter"; s.season_day=0
        s.air_temp=np.full((H,W),s.temp,dtype=np.float32)
        s.humidity=np.clip(.28+.22*water_tiles+.12*(s.terrain==2)+r.random((H,W))*.18,0,1).astype(np.float32)
        s.clouds=np.clip((s.humidity-.25)*1.4,0,1).astype(np.float32)
        s.rainfall=np.zeros((H,W),dtype=np.float32)
        s.evaporation=np.zeros((H,W),dtype=np.float32)
        s.last_climate_log_tick=-1000
        s.weather="clear"; s.wt=0; s.wind=(1,0)
        s.humans={}; s.events=[]; s.event_sequence=0; s.history=[]; s.lineage={}; s.graves=[]
        for i in range(20): s.spawn(age=float(r.uniform(18,30)),sex="FM"[i%2])
    def log(s,text,pos=None,kind="story",person=None):
        s.event_sequence+=1
        event={"id":s.event_sequence,"tick":s.tick,"day":s.tick//24,"season":s.season,
          "text":text,"kind":kind,"pos":list(pos) if pos else None}
        if person is not None: event["person"]=person["id"]
        s.events.append(event)
    def ignite(s,x,y,intensity=1.0,by_player=False):
        if not (0<=x<W and 0<=y<H) or s.fuel[y,x]<=0 or s.water[y,x]>MAX_WADING_DEPTH: return False
        if s.fire[y,x]<=0:
            s.fire[y,x]=float(np.clip(intensity,.1,1))
            s.log("You started a fire on this tile" if by_player else "A fire started on this tile",pos=[x,y],kind="fire")
        return True
    def extinguish(s,x,y):
        if not (0<=x<W and 0<=y<H): return False
        if s.fire[y,x]<=0: return False
        s.fire[y,x]=0; s.smoke[y,x]=0
        s.log("You put out the fire at this tile",pos=[x,y],kind="extinguish")
        return True
    def hazard(s,pos):
        x,y=pos
        return float(s.fire[y,x]),float(s.water[y,x])
    def perceived_fire(s,pos):
        x,y=pos
        x0,x1=max(0,x-3),min(W,x+4); y0,y1=max(0,y-3),min(H,y+4)
        return float(s.fire[y0:y1,x0:x1].max(initial=0))
    def passable(s,x,y):
        return 0<=x<W and 0<=y<H and s.terrain[y,x]!=3 and s.water[y,x]<=MAX_WADING_DEPTH
    def free(s):
        dry=np.isin(s.terrain,[0,2])&(s.water<=MAX_WADING_DEPTH)
        ys,xs=np.where(dry)
        if not len(xs):
            land=np.isin(s.terrain,[0,2])
            ys,xs=np.where(land)
            if not len(xs): ys,xs=np.where(s.terrain!=3)
            if not len(xs): raise RuntimeError("No habitable land remains")
            i=int(np.argmin(s.water[ys,xs]))
            return [int(xs[i]),int(ys[i])]
        i=s.r.integers(len(ys))
        return [int(xs[i]),int(ys[i])]
    def spawn(s,age=0.0,sex=None,parents=()):
        r=s.r; s.nid+=1
        if parents:
            a,b=parents
            genes={k:float(np.clip((a["genes"][k] if r.random()<.5 else b["genes"][k])+r.normal(0,.04),0,1)) for k in TRAITS}
            net=a["net"].child(b["net"],r); pos=list(a["pos"])
        else:
            genes={k:float(r.uniform(.2,.8)) for k in TRAITS}; net=Net(r); pos=s.free()
        personality={k:float(np.clip(genes[k]+r.normal(0,.2),0,1)) for k in ("curiosity","sociability","aggression","empathy","greed")}
        h=dict(id=s.nid,name=f"{['Ari','Bel','Cai','Dara','Eli','Fen','Gil','Hana','Ivo','Juno'][r.integers(10)]} {s.nid}",
          sex=sex or "FM"[r.integers(2)],age=age,pos=pos,health=100.0,hunger=20.0,thirst=20.0,energy=90.0,
          happiness=55.0,sadness=5.0,fear=5.0,anger=5.0,loneliness=20.0,stress=10.0,
          genes=genes,personality=personality,
          net=net,rel={},memories=[],parents=[p["id"] for p in parents],gen=1+max([p["gen"] for p in parents],default=0),
          action="observe",reward=0.0,total=0.0,loss=0.0,updates=0,pregnant=None,cool=0,counts={},
          direction=(1,0),visual="idle",greed=personality["greed"],food_store=0.0,
          partner_id=None,decision="Observing the world.")
        s.humans[h["id"]]=h
        initialize_physiology(h)
        s.lineage[h["id"]]=tuple(p["id"] for p in parents)
        return h
    def remember(s,h,text,impact):
        h["memories"].append(dict(tick=s.tick,text=text,impact=impact,strength=abs(impact),pos=list(h["pos"])))
        h["memories"]=sorted(h["memories"],key=lambda m:m["strength"],reverse=True)[:30]
    def rel(s,a,b):
        return a["rel"].setdefault(b["id"],dict(trust=20.0,attraction=0.0,friendship=0.0))
    def ancestors(s,hid):
        result=set(); stack=list(s.lineage.get(hid,()))
        while stack:
            parent=stack.pop()
            if parent not in result:
                result.add(parent); stack.extend(s.lineage.get(parent,()))
        return result
    def kin(s,a,b):
        aa=s.ancestors(a["id"]); bb=s.ancestors(b["id"])
        return a["id"] in bb or b["id"] in aa or bool(aa&bb)
    def near(s,h):
        o=[x for x in s.humans.values() if x is not h]
        return min(o,key=lambda x:abs(x["pos"][0]-h["pos"][0])+abs(x["pos"][1]-h["pos"][1]),default=None)
    def move(s,h,goal):
        start=tuple(h["pos"]); prev={start:None}; q=deque([start])
        while q:
            c=q.popleft()
            if goal(c):
                while prev[c] and prev[c]!=start: c=prev[c]
                if c!=start: h["direction"]=(c[0]-start[0],c[1]-start[1])
                h["pos"]=list(c); return
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
                x,y=c[0]+dx,c[1]+dy
                if s.passable(x,y) and (x,y) not in prev: prev[(x,y)]=c; q.append((x,y))
    def flee(s,h):
        fire=s.perceived_fire(h["pos"]); _,water=s.hazard(h["pos"])
        if fire<=0 and water<=MAX_WADING_DEPTH: return False
        origin=tuple(h["pos"]); q=deque([origin]); prev={origin:None}
        while q:
            c=q.popleft()
            if c!=origin:
                nearby=s.perceived_fire(c); _,depth=s.hazard(c)
                if nearby<.12 and depth<=MAX_WADING_DEPTH:
                    while prev[c] and prev[c]!=origin: c=prev[c]
                    h["direction"]=(c[0]-origin[0],c[1]-origin[1]); h["pos"]=list(c)
                    return True
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
                p=(c[0]+dx,c[1]+dy)
                if p not in prev and s.passable(*p): prev[p]=c; q.append(p)
        return False
    def wet(s,p):
        x,y=p
        return s.water[y,x]<=MAX_WADING_DEPTH and any(s.water[j,i]>.25 for i,j in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)) if 0<=i<W and 0<=j<H)
    def state(s,h):
        o=s.near(h); re=s.rel(h,o) if o else {}; x,y=h["pos"]
        v=[h[k]/100 for k in "health hunger thirst energy happiness sadness fear anger loneliness stress".split()]
        salient=max(h["memories"],key=lambda m:m["strength"],default=None)
        memory_signal=(salient["impact"]+1)/2 if salient else .5
        fire,depth=s.hazard(h["pos"])
        danger=max(s.perceived_fire(h["pos"]),depth,.65 if s.weather=="storm" else 0,.35 if s.weather=="drought" else 0)
        v+=[h["age"]/90,s.temp/50,memory_signal,float(s.food[y,x]>0 or h["food_store"]>=1),float(s.wet(h["pos"])),danger]
        v+=[re.get(k,0)/100 for k in ("trust","attraction","friendship")]+list(h["personality"].values())
        return np.array(v[:24])
    def explain(s,h,action):
        x,y=h["pos"]; fire,depth=s.hazard(h["pos"])
        if action=="escape":
            return f"Local danger detected: nearby fire {s.perceived_fire(h['pos']):.1f}, water depth {depth:.1f}; escape reflex prioritized."
        if action=="eat":
            return f"Hunger is {h['hunger']:.0f}; food is {'available here' if s.food[y,x]>=1 else 'not available here'}."
        if action=="drink":
            return f"Thirst is {h['thirst']:.0f}; nearby water is {'within reach' if s.wet(h['pos']) else 'not yet found'}."
        if action in("socialize","approach","bond","reproduce"):
            return f"Social drive: loneliness {h['loneliness']:.0f}, sociability {h['personality']['sociability']:.2f}."
        if action=="fight":
            return f"Conflict impulse: anger {h['anger']:.0f}, aggression {h['personality']['aggression']:.2f}."
        if action=="steal":
            return f"Food-seeking policy weighed hunger {h['hunger']:.0f} against greed {h['greed']:.2f}."
        if action in("sleep","rest"):
            return f"Recovery drive: energy {h['energy']:.0f}, stress {h['stress']:.0f}."
        return f"Learned policy selected {action}; curiosity {h['personality']['curiosity']:.2f}."
    def act(s,h,a):
        o=s.near(h); x,y=h["pos"]; R=0.0
        close=o is not None and abs(o["pos"][0]-x)+abs(o["pos"][1]-y)<=2
        if a=="eat":
            if s.food[y,x]>=1:
                R+=h["hunger"]/40; s.food[y,x]-=1
                if h["hunger"]>60: s.remember(h,"Found food while hungry",.5)
                h["hunger"]=max(0,h["hunger"]-45); h["happiness"]+=5
            elif h["food_store"]>=1:
                h["food_store"]-=1; R+=h["hunger"]/40
                h["hunger"]=max(0,h["hunger"]-45); h["happiness"]+=4
            else: s.move(h,lambda c:s.food[c[1],c[0]]>=1)
        elif a=="drink":
            if s.wet(h["pos"]): R+=h["thirst"]/40; h["thirst"]=max(0,h["thirst"]-60)
            else: s.move(h,s.wet)
        elif a in("sleep","rest"):
            R+=(100-h["energy"])/150; h["energy"]=min(100,h["energy"]+(18 if a=="sleep" else 8)); h["stress"]-=3
        elif a=="escape":
            moved=s.flee(h)
            if moved: h["visual"]="fleeing"; R+=.5
        elif a=="build":
            if s.terrain[y,x] in(0,2) and s.water[y,x]<=MAX_WADING_DEPTH and s.fire[y,x]<.1 and not s.buildings[y,x]:
                s.build_progress[y,x]+=1
                h["visual"]="building"; R+=.25; h["stress"]-=1
                if s.build_progress[y,x]>=24:
                    s.buildings[y,x]=1; s.fuel[y,x]+=0.75
                    s.log("A shelter was built; a settlement is taking root",pos=[x,y],kind="settlement",person=h)
            else:
                t=tuple(s.free()); s.move(h,lambda c:c==t)
        elif a in("explore","gather"):
            if a=="gather" and s.food[y,x]>=1 and h["food_store"]<1+4*h["greed"]:
                amount=min(1,float(s.food[y,x]))
                s.food[y,x]-=amount; h["food_store"]+=amount; R+=.2
            else:
                if a=="gather": s.move(h,lambda c:s.food[c[1],c[0]]>=1)
                else:
                    t=tuple(s.free()); s.move(h,lambda c:c==t)
            R+=.1*h["personality"]["curiosity"]
        elif a=="steal":
            if o and close and o["food_store"]>=1 and h["greed"]>.6 and h["hunger"]>30:
                o["food_store"]-=1; h["food_store"]+=1
                theirs=s.rel(o,h); theirs["trust"]=max(0,theirs["trust"]-25)
                s.remember(o,f"{h['name']} stole my stored food",-0.8)
                s.log(f"{h['name']} stole food from {o['name']}",pos=list(o["pos"]),kind="theft",person=h)
                h["decision"]=f"High hunger ({h['hunger']:.0f}) and greed ({h['greed']:.2f}) led to stealing {o['name']}'s stored food."
                R+=.15
        elif o and a in("approach","socialize","bond","protect","fight","reproduce"):
            if not close: s.move(h,lambda c:c==tuple(o["pos"])); return R
            mine,theirs=s.rel(h,o),s.rel(o,h)
            kin=s.kin(h,o)
            adults=h["age"]>=18 and o["age"]>=18
            if a=="fight":
                damage=4+8*h["genes"]["strength"]+max(0,h["anger"]-50)*.08
                o["health"]-=damage; o["fear"]+=25; o["anger"]+=12
                apply_injury(o,"blunt trauma",min(35,damage*1.5))
                theirs["trust"]-=30; h["anger"]+=10; R-=.6
                s.remember(o,f"Attacked by {h['name']}",-.9)
                h["visual"]=o["visual"]="fighting"
                s.log(f"{h['name']} attacked {o['name']}",pos=list(o["pos"]),kind="conflict",person=h)
                if o["health"]<=0:
                    s.die(o,f"violence by {h['name']}")
            elif a=="protect":
                if h["id"] in o["parents"]:
                    o["hunger"]=max(0,o["hunger"]-30); o["thirst"]=max(0,o["thirst"]-30)
                    h["visual"]=o["visual"]="protecting"; R+=.8
            elif a=="reproduce":
                if adults and not kin and h["sex"]!=o["sex"]:
                    ok=min(mine["attraction"],theirs["attraction"])>25 and all(p["health"]>60 and p["hunger"]<60 and p["age"]<48 and not p["pregnant"] and not p["cool"] for p in(h,o))
                    if ok and s.r.random()<.3+.35*(h["genes"]["fertility"]+o["genes"]["fertility"]):
                        m,f=(h,o) if h["sex"]=="F" else (o,h)
                        m["pregnant"]=[40,f["id"],f]; h["cool"]=o["cool"]=150; R+=1.5
                        s.log(f"{m['name']} and {f['name']} are expecting a child",pos=list(m["pos"]),kind="pregnancy",person=m)
                    elif theirs["attraction"]<=25: R-=.2; h["sadness"]+=8; s.remember(h,f"{o['name']} rejected my advance",-.4)
            else:
                if not mine["friendship"]: s.remember(h,f"Met {o['name']}",.3)
                mine["friendship"]=min(100,mine["friendship"]+4); mine["trust"]=min(100,mine["trust"]+3)
                theirs["trust"]=min(100,theirs["trust"]+2)
                if adults and not kin and h["sex"]!=o["sex"]:
                    old=mine["attraction"]
                    mine["attraction"]=min(100,old+12*(1-abs(h["personality"]["sociability"]-o["personality"]["sociability"])))
                    if old<50<=mine["attraction"] and theirs["attraction"]>=35:
                        partners=[s.humans[pid] for pid in (h.get("partner_id"),o.get("partner_id")) if pid in s.humans and pid not in(h["id"],o["id"])]
                        if partners:
                            partner=partners[0]
                            s.log(f"{h['name']} began a mutual romance with {o['name']} while committed to {partner['name']}",pos=list(h["pos"]),kind="betrayal",person=h)
                            if abs(partner["pos"][0]-x)+abs(partner["pos"][1]-y)<=3:
                                partner["anger"]+=20; partner["stress"]+=15
                                s.remember(partner,f"Saw {h['name']} grow close to {o['name']}",-.8)
                                s.log(f"{partner['name']} became jealous",pos=list(partner["pos"]),kind="jealousy",person=partner)
                        else:
                            h["partner_id"]=o["id"]; o["partner_id"]=h["id"]
                            s.log(f"{h['name']} and {o['name']} fell in love",pos=list(h["pos"]),kind="romance",person=h)
                arguing=max(h["anger"],o["anger"])>45 and min(mine["trust"],theirs["trust"])<10 and s.tick-mine.get("last_argument",-1000)>50
                if arguing:
                    mine["last_argument"]=s.tick; h["anger"]+=8; o["anger"]+=5
                    h["visual"]=o["visual"]="arguing"
                    s.log(f"{h['name']} and {o['name']} argued after trust broke down",pos=list(h["pos"]),kind="argument",person=h)
                h["loneliness"]-=20; h["happiness"]+=3; R+=.2+h["loneliness"]/150
                if not arguing: h["visual"]="talking"
        return R
    def die(s,h,why):
        if h["id"] not in s.humans: return
        s.humans.pop(h["id"],None); s.deaths+=1; h["visual"]="dead"
        s.graves.append({"tick":s.tick,"name":h["name"],"pos":list(h["pos"])})
        s.log(f"{h['name']} died of {why}",pos=list(h["pos"]),kind="death",person=h)
        for o in s.humans.values():
            bond=o["rel"].get(h["id"],{}).get("friendship",0)
            if bond>20 or h["id"] in o["parents"] or o.get("partner_id")==h["id"]:
                o["sadness"]+=40; s.remember(o,f"Lost {h['name']}",-1)
            if o.get("partner_id")==h["id"]: o["partner_id"]=None
            o["rel"].pop(h["id"],None)
    def climate_step(s):
        day=s.tick//24
        season_index=(day%120)//30
        seasons=("winter","spring","summer","autumn")
        previous=s.season
        s.season=seasons[season_index]
        s.season_day=day%120
        seasonal_temp=10*np.sin(2*np.pi*s.season_day/120-np.pi/2)
        weather_temp={"storm":-2,"drought":4,"flood":-1}.get(s.weather,0)
        s.temp=float(np.clip(s.base_temp+seasonal_temp+weather_temp,-10,50))
        s.air_temp=np.clip(s.temp-8*(s.elevation-.5),-20,60).astype(np.float32)
        if s.season!=previous and s.tick>0:
            s.log(f"The season changed to {s.season}",kind="season")

        vegetation=(s.terrain==2).astype(np.float32)
        heat=np.clip((s.air_temp+5)/40,0,1)
        wind_factor=1.15 if s.wind!=(0,0) else 1
        s.evaporation=(heat*(.001+.003*(1-s.humidity))*wind_factor).astype(np.float32)
        soil_evaporation=s.evaporation*(.1+.25*vegetation+.3*np.clip(s.water,0,1))
        s.humidity=np.clip(s.humidity+soil_evaporation*2-s.rainfall*.04,0,1)
        if s.weather=="drought": s.humidity=np.maximum(0,s.humidity-.025)
        s.clouds=np.clip(.72*s.clouds+.28*(s.humidity-.22)*1.45,0,1)
        s.rainfall*=.35

        season_rain={"winter":.005,"spring":.02,"summer":.006,"autumn":.025}[s.season]
        chance=np.clip(.008+s.clouds*.07+season_rain,0,.18)
        rain_mask=(s.r.random((H,W))<chance)&(s.clouds>.12)
        s.rainfall=np.maximum(s.rainfall,np.where(rain_mask,.08+.20*s.clouds,0))
        if s.weather=="storm":
            s.rainfall=np.maximum(s.rainfall,.12+.20*s.clouds)
        elif s.weather=="drought":
            s.rainfall*=.1
        s.humidity=np.clip(s.humidity-s.rainfall*.18,0,1)
        newly_wet=int(np.count_nonzero((s.rainfall>.1)&(s.rainfall<.5)))
        if newly_wet>20 and s.tick-s.last_climate_log_tick>=48:
            ys,xs=np.where(s.rainfall>.1)
            s.log("Rain moved across the landscape",pos=[int(xs.mean()),int(ys.mean())],kind="weather")
            s.last_climate_log_tick=s.tick

        if s.tick%120==0:
            directions=((-1,0),(1,0),(0,-1),(0,1))
            s.wind=directions[int(s.r.integers(len(directions)))]

    def environment_step(s):
        if s.wt: s.wt-=1
        else: s.weather="clear"
        r=s.r
        if s.tick%12==0: s.climate_step()
        if s.weather=="storm" and s.tick%4==0 and r.random()<.015:
            ys,xs=np.where(s.fuel>.2)
            if len(xs):
                i=int(r.integers(len(xs))); x=int(xs[i]); y=int(ys[i])
                s.log("Lightning struck naturally",pos=[x,y],kind="lightning")
                s.ignite(x,y,.8)
        if s.weather=="flood" and s.tick%4==0:
            s.water=np.minimum(1.5,s.water+np.maximum(0,.2-(s.elevation-s.elevation.min()))*.05)
        if s.weather=="drought" and s.tick%4==0:
            s.water=np.maximum(0,s.water-.015)
        if s.tick%4==0:
            s.water=np.minimum(1.5,s.water+s.rainfall*.08)
            delta=np.zeros_like(s.water)
            for y,x in np.argwhere(s.water>.08):
                source=float(s.water[y,x])
                available=.035 if source>.4 else max(0,source-.02)
                surface=float(s.elevation[y,x]+source)
                for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
                    nx,ny=x+dx,y+dy
                    if available<=0 or not (0<=nx<W and 0<=ny<H): continue
                    if s.elevation[ny,nx]+s.water[ny,nx]<surface-.03:
                        amount=min(available,.035,max(0,(surface-(s.elevation[ny,nx]+s.water[ny,nx]))*.08))
                        delta[y,x]-=amount; delta[ny,nx]+=amount; available-=amount
            evaporation=s.evaporation*(2 if s.weather=="drought" else 1)
            evaporated=np.minimum(np.maximum(0,s.water+delta),evaporation)
            infiltration=np.where(s.terrain==2,.001,.0015).astype(np.float32)
            s.water=np.clip(s.water+delta-evaporated-infiltration,0,1.5)
            s.humidity=np.clip(s.humidity+evaporated*6,0,1)
            flooded=s.water>.45
            s.food[flooded]*=.78
            for fy,fx in np.argwhere((s.water>1.15)&(s.buildings>0)):
                s.buildings[fy,fx]=0
                s.log("A shelter collapsed beneath floodwater",pos=[int(fx),int(fy)],kind="collapse")
        if s.tick%4==0:
            new_fire=s.fire.copy()
            for y,x in np.argwhere(s.fire>.01):
                intensity=float(s.fire[y,x]); fuel=float(s.fuel[y,x])
                if fuel<=.01:
                    new_fire[y,x]=max(0,intensity-.18); s.burned[y,x]=True
                    if s.buildings[y,x]:
                        s.buildings[y,x]=0
                        s.log("A shelter collapsed in the fire",pos=[int(x),int(y)],kind="collapse")
                    continue
                depth=float(s.water[y,x])
                if depth>MAX_WADING_DEPTH:
                    new_fire[y,x]=max(0,intensity-.25-depth*.55)
                    if new_fire[y,x]<=.01 and intensity>.01:
                        s.log("Water put out the fire at this tile",pos=[int(x),int(y)],kind="extinguish")
                    continue
                burn_rate=.035+.045*intensity
                s.fuel[y,x]=max(0,fuel-burn_rate)
                s.smoke[y,x]=min(1,s.smoke[y,x]+.22*intensity)
                s.food[y,x]=max(0,s.food[y,x]-.25)
                rain=float(s.rainfall[y,x])
                if rain<.3:
                    for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
                        nx,ny=x+dx,y+dy
                        if 0<=nx<W and 0<=ny<H and s.fuel[ny,nx]>.03 and s.fire[ny,nx]<=0 and s.water[ny,nx]<=MAX_WADING_DEPTH:
                            wind_boost=.045 if (dx,dy)==s.wind else 0
                            dampening=max(.12,1-.75*float(s.humidity[ny,nx]))
                            rain_dampening=.25 if s.rainfall[ny,nx]>.16 else 1
                            chance=(.025+.17*intensity+wind_boost)*min(1,float(s.fuel[ny,nx]))*dampening*rain_dampening
                            if r.random()<chance: new_fire[ny,nx]=max(new_fire[ny,nx],.3+intensity*.4)
                if rain>.12 or s.weather=="storm":
                    new_fire[y,x]=max(0,intensity-.12-rain*.55)
            s.fire=new_fire
            s.smoke*=.91
            for dy,dx in ((0,1),(0,-1),(1,0),(-1,0)):
                shifted=np.roll(s.smoke,(dy,dx),(0,1))
                if dy<0: shifted[dy:,:]=0
                elif dy>0: shifted[:dy,:]=0
                if dx<0: shifted[:,dx:]=0
                elif dx>0: shifted[:,:dx]=0
                s.smoke+=shifted*.02
            if s.weather=="storm" and r.random()<.03: s.wind=(-s.wind[0],s.wind[1])
        if s.tick%12==0:
            seasonal_growth={"winter":.002,"spring":.018,"summer":.01,"autumn":.008}[s.season]
            growth=seasonal_growth*(.4+.9*s.humidity)*(1 if s.weather!="drought" else .08)
            suitable=(s.air_temp>2)&(s.air_temp<38)
            grow=(r.random((H,W))<growth)&suitable&np.isin(s.terrain,[0,2])&(s.fire<.1)&(s.water<.4)
            s.food=np.minimum(3,s.food+grow)
    def step(s):
        s.tick+=1; r=s.r
        s.environment_step()
        for h in list(s.humans.values()):
            if h["id"] not in s.humans: continue
            h["age"]+=.02; g=h["genes"]; h["cool"]=max(0,h["cool"]-1)
            h["hunger"]+=.7+g["metabolism"]*.5
            x0,y0=h["pos"]
            local_temp=float(s.air_temp[y0,x0]); humidity=float(s.humidity[y0,x0])
            h["thirst"]+=1.2+max(0,local_temp-30)*.08+max(0,.35-humidity)*.3+(.35 if s.weather=="drought" else 0)
            h["energy"]-=.45 if s.buildings[y0,x0] else .8
            h["loneliness"]+=.4+h["personality"]["sociability"]*.5
            for k in("sadness","fear","anger","stress"): h[k]*=.96
            h["happiness"]+=(50-h["happiness"])*.02-h["loneliness"]*.005-h["sadness"]*.01
            for m in h["memories"]: m["strength"]*=1-.01*(1-abs(m["impact"]))
            if h["age"]<4:
                p=next((s.humans[i] for i in h["parents"] if i in s.humans),None)
                if p:
                    h["pos"]=list(p["pos"]); h["hunger"]=min(h["hunger"],40); h["thirst"]=min(h["thirst"],40)
            fire,depth=s.hazard(h["pos"])
            nearby_fire=s.perceived_fire(h["pos"])
            if nearby_fire>.05:
                h["fear"]=min(100,h["fear"]+8*nearby_fire)
                if nearby_fire>.45:
                    apply_injury(h,"burn",min(25,nearby_fire*12))
            update_physiology(s,h)
            if depth>MAX_WADING_DEPTH:
                h["fear"]=min(100,h["fear"]+6*depth)
            x=s.state(h); q=h["net"].forward(x)[-1]
            # Innate reflexes: a fixed bias so untrained networks do not die at once.
            bias=np.zeros(len(ACTS))
            bias[0]=6*x[1]**2; bias[1]=7*x[2]**2; bias[2]=4*(1-x[3])**2; bias[7]=bias[9]=2*x[8]
            if h["age"]>=18: bias[10]=1.6
            if h["hunger"]<60 and h["health"]>70 and h["energy"]>40:
                bias[6]=.8+.6*g["intelligence"]
            nearby=s.near(h)
            hx,hy=h["pos"]
            if h["food_store"]<1 and s.food[hy,hx]>=1: bias[5]=2.5
            if nearby and h["id"] in nearby["parents"]:
                bias[11]=2.5+2*h["personality"]["empathy"]
            if nearby and abs(nearby["pos"][0]-hx)+abs(nearby["pos"][1]-hy)<=2 and nearby["food_store"]>=1 and h["greed"]>.6 and h["hunger"]>30:
                bias[14]=1.5+2*h["greed"]
            bias[12]=10*x[15]+2*x[6]
            bias[13]=max(0,h["anger"]-50)*.08*h["personality"]["aggression"]
            z=(q+bias)/.35; p=np.exp(z-z.max()); p/=p.sum()
            i=int(r.integers(len(ACTS)) if r.random()<.05 else r.choice(len(ACTS),p=p))
            selected_action=ACTS[i]
            validation=s.action_registry.validate(s,h,selected_action)
            if not validation.allowed:
                selected_action="explore"
                h["decision"]=f"Action unavailable: {validation.reason}. Falling back to exploration."
            else:
                h["decision"]=s.explain(h,selected_action)
            h["action"]=selected_action; h["counts"][selected_action]=h["counts"].get(selected_action,0)+1
            R=s.act(h,selected_action)
            harm=sum(max(0,h[k]-85)*.12 for k in("hunger","thirst"))+max(0,-h["energy"])*.02
            harm+=max(0,fire-.1)*2.5+max(0,depth-MAX_WADING_DEPTH)*4
            if s.weather=="disease": harm+=.2*(1.5-g["resilience"])
            if s.weather=="storm": harm+=.05*(1.5-g["resilience"])
            h["health"]=min(100,h["health"]-harm+(.5 if harm==0 else 0))
            dead=h["health"]<=0 or h["age"]>55+35*g["longevity"]
            R-=harm*.3+(5 if dead else 0)
            target=np.clip(R,-5,5)+(0 if dead else .9*h["net"].forward(s.state(h))[-1].max())
            h["loss"]=h["net"].train(x,i,np.clip(target,-10,10)); h["updates"]+=1; h["reward"]=R; h["total"]+=R
            for k in("health","hunger","thirst","energy","happiness","sadness","fear","anger","loneliness","stress"): h[k]=float(np.clip(h[k],0,100))
            if h["pregnant"]:
                h["pregnant"][0]-=1
                if h["pregnant"][0]<=0 and not dead:
                    c=s.spawn(parents=(h,h["pregnant"][2])); h["pregnant"]=None; s.births+=1
                    h["happiness"]=min(100,h["happiness"]+25); s.remember(h,f"Gave birth to {c['name']}",1)
                    s.log(f"{c['name']} was born",pos=list(h["pos"]),kind="birth",person=h)
            if dead:
                if h["health"]>0: cause="old age"
                elif fire>.1: cause="fire"
                elif depth>.55: cause="flooding"
                elif s.weather=="disease": cause="disease"
                elif h["hunger"]>85: cause="starvation"
                elif h["thirst"]>85: cause="dehydration"
                else: cause="environmental harm"
                s.die(h,cause)
        if s.tick%50==0 and s.humans:
            v=list(s.humans.values())
            s.history=(s.history+[dict(tick=s.tick,pop=len(v),happiness=float(np.mean([h["happiness"] for h in v])),
              genes={k:float(np.mean([h["genes"][k] for h in v])) for k in TRAITS})])[-200:]
    def public(s,h):
        d={k:v for k,v in h.items() if k not in("net","pregnant")}
        d["pregnant"]=bool(h["pregnant"]); d["weightNorm"]=[float(np.linalg.norm(w)) for w in h["net"].w]
        return d
    def snapshot(s):
        return dict(seed=s.seed,tick=s.tick,day=s.tick//24,temp=s.temp,baseTemp=s.base_temp,
          season=s.season,seasonDay=s.season_day,weather=s.weather,avgHumidity=float(np.mean(s.humidity)),
          rainCover=float(np.mean(s.rainfall>.1)),wind=s.wind,births=s.births,deaths=s.deaths,
          terrain=s.terrain.tolist(),food=s.food.tolist(),fire=s.fire.tolist(),smoke=s.smoke.tolist(),
          water=s.water.tolist(),fuel=s.fuel.tolist(),rainfall=s.rainfall.tolist(),evaporation=s.evaporation.tolist(),
          burned=s.burned.tolist(),buildings=s.buildings.tolist(),
          graves=s.graves[-100:],events=s.events[-60:],eventCount=len(s.events),latestEventId=s.event_sequence,history=s.history,
          humans=[s.public(h) for h in s.humans.values()])
