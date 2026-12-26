import numpy as np
from collections import deque
W,H=48,32
ACTS="eat drink sleep rest explore gather build socialize approach bond reproduce protect escape fight observe".split()
TRAITS="strength intelligence resilience fertility longevity metabolism curiosity sociability aggression risk empathy".split()
SIZES=[24,64,32,len(ACTS)]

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
        n=r.random((H,W))
        for _ in range(4): n=(n+np.roll(n,1,0)+np.roll(n,-1,0)+np.roll(n,1,1)+np.roll(n,-1,1))/5
        lo,mid,hi=np.quantile(n,[.14,.65,.93])
        s.terrain=np.select([n<lo,n>hi,n>mid],[1,3,2],0)
        s.food=((r.random((H,W))<.16)&np.isin(s.terrain,[0,2]))*3.0
        s.tick=s.births=s.deaths=s.nid=0
        s.temp=24.0; s.weather="clear"; s.wt=0; s.humans={}; s.events=[]; s.history=[]
        for i in range(20): s.spawn(age=float(r.uniform(18,30)),sex="FM"[i%2])
    def log(s,text):
        s.events=(s.events+[{"tick":s.tick,"text":text}])[-300:]
    def free(s):
        ys,xs=np.where(np.isin(s.terrain,[0,2])); i=s.r.integers(len(ys))
        return [int(xs[i]),int(ys[i])]
    def spawn(s,age=0.0,sex=None,parents=()):
        r=s.r; s.nid+=1
        if parents:
            a,b=parents
            genes={k:float(np.clip((a[["genes"][0]][k] if r.random()<.5 else b["genes"][k])+r.normal(0,.04),0,1)) for k in TRAITS}
            net=a["net"].child(b["net"],r); pos=list(a["pos"])
        else:
            genes={k:float(r.uniform(.2,.8)) for k in TRAITS}; net=Net(r); pos=s.free()
        h=dict(id=s.nid,name=f"{['Ari','Bel','Cai','Dara','Eli','Fen','Gil','Hana','Ivo','Juno'][r.integers(10)]} {s.nid}",
          sex=sex or "FM"[r.integers(2)],age=age,pos=pos,health=100.0,hunger=20.0,thirst=20.0,energy=90.0,
          happiness=55.0,sadness=5.0,fear=5.0,anger=5.0,loneliness=20.0,stress=10.0,
          genes=genes,personality={k:float(np.clip(genes.get(k,.5)+r.normal(0,.2),0,1)) for k in ["curiosity","sociability","aggression","risk","empathy"]},
          net=net,rel={},memories=[],parents=[p["id"] for p in parents],gen=1+max([p["gen"] for p in parents],default=0),
          action="observe",reward=0.0,total=0.0,loss=0.0,updates=0,pregnant=None,cool=0,counts={})
        s.humans[h["id"]]=h; return h
    def remember(s,h,text,impact):
        h["memories"].append(dict(tick=s.tick,text=text,impact=impact,strength=abs(impact),pos=list(h["pos"])))
        h["memories"]=sorted(h["memories"],key=lambda m:m["strength"],reverse=True)[:30]
    def rel(s,a,b):
        return a["rel"].setdefault(b["id"],dict(trust=20.0,attraction=0.0,friendship=0.0))
    def near(s,h):
        o=[x for x in s.humans.values() if x is not h]
        return min(o,key=lambda x:abs(x["pos"][0]-h["pos"][0])+abs(x["pos"][1]-h["pos"][1]),default=None)
    def move(s,h,goal):
        start=tuple(h["pos"]); prev={start:None}; q=deque([start])
        while q:
            c=q.popleft()
            if goal(c):
                while prev[c] and prev[c]!=start: c=prev[c]
                h["pos"]=list(c); return
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
                x,y=c[0]+dx,c[1]+dy
                if 0<=x<W and 0<=y<H and (x,y) not in prev and s.terrain[y,x] in(0,2): prev[(x,y)]=c; q.append((x,y))
    def wet(s,p):
        x,y=p
        return any(s.terrain[j,i]==1 for i,j in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)) if 0<=i<W and 0<=j<H)
    def state(s,h):
        o=s.near(h); re=s.rel(h,o) if o else {}; x,y=h["pos"]
        v=[h[k]/100 for k in "health hunger thirst energy happiness sadness fear anger loneliness stress".split()]
        v+=[h["age"]/90,s.temp/50,(s.tick%24)/24,float(s.food[y,x]>0),float(s.wet(h["pos"])),float(s.weather!="clear")]
        v+=[re.get(k,0)/100 for k in ("trust","attraction","friendship")]+list(h["personality"].values())
        return np.array(v[:24])
    def act(s,h,a):
        o=s.near(h); x,y=h["pos"]; R=0.0
        close=o is not None and abs(o["pos"][0]-x)+abs(o["pos"][1]-y)<=2
        if a=="eat":
            if s.food[y,x]>=1:
                R+=h["hunger"]/40; s.food[y,x]-=1
                if h["hunger"]>60: s.remember(h,"Found food while hungry",.5)
                h["hunger"]=max(0,h["hunger"]-45); h["happiness"]+=5
            else: s.move(h,lambda c:s.food[c[1],c[0]]>=1)
        elif a=="drink":
            if s.wet(h["pos"]): R+=h["thirst"]/40; h["thirst"]=max(0,h["thirst"]-60)
            else: s.move(h,s.wet)
        elif a in("sleep","rest"):
            R+=(100-h["energy"])/150; h["energy"]=min(100,h["energy"]+(18 if a=="sleep" else 8)); h["stress"]-=3
        elif a in("explore","escape","gather","build"):
            if a=="gather" and s.food[y,x]>=1: R+=.2
            elif a=="build" and s.terrain[y,x]==2: R+=.1; h["stress"]-=8
            else:
                t=tuple(s.free()); s.move(h,lambda c:c==t)
            R+=.1*h["personality"]["curiosity"]
        elif o and a in("approach","socialize","bond","protect","fight","reproduce"):
            if not close: s.move(h,lambda c:c==tuple(o["pos"])); return R
            mine,theirs=s.rel(h,o),s.rel(o,h)
            kin=o["id"] in h["parents"] or h["id"] in o["parents"] or bool(set(h["parents"])&set(o["parents"]))
            adults=h["age"]>=18 and o["age"]>=18
            if a=="fight":
                o["health"]-=4+8*h["genes"]["strength"]; o["fear"]+=25; theirs["trust"]-=30; R-=.6
                s.remember(o,f"Attacked by {h['name']}",-.9)
            elif a=="protect":
                if h["id"] in o["parents"]: o["hunger"]=max(0,o["hunger"]-30); o["thirst"]=max(0,o["thirst"]-30); R+=.8
            elif a=="reproduce":
                if adults and not kin and h["sex"]!=o["sex"]:
                    ok=min(mine["attraction"],theirs["attraction"])>25 and all(p["health"]>60 and p["hunger"]<60 and p["age"]<48 and not p["pregnant"] and not p["cool"] for p in(h,o))
                    if ok and s.r.random()<.3+.35*(h["genes"]["fertility"]+o["genes"]["fertility"]):
                        m,f=(h,o) if h["sex"]=="F" else (o,h)
                        m["pregnant"]=[40,f["id"],f]; h["cool"]=o["cool"]=150; R+=1.5
                        s.log(f"{m['name']} and {f['name']} are expecting a child")
                    elif theirs["attraction"]<=25: R-=.2; h["sadness"]+=8; s.remember(h,f"{o['name']} rejected my advance",-.4)
            else:
                if not mine["friendship"]: s.remember(h,f"Met {o['name']}",.3)
                mine["friendship"]=min(100,mine["friendship"]+4); mine["trust"]=min(100,mine["trust"]+3)
                theirs["trust"]=min(100,theirs["trust"]+2)
                if adults and not kin and h["sex"]!=o["sex"]:
                    mine["attraction"]=min(100,mine["attraction"]+12*(1-abs(h["personality"]["sociability"]-o["personality"]["sociability"])))
                h["loneliness"]-=20; h["happiness"]+=3; R+=.2+h["loneliness"]/150
        return R
    def die(s,h,why):
        s.humans.pop(h["id"],None); s.deaths+=1; s.log(f"{h['name']} died of {why}")
        for o in s.humans.values():
            bond=o["rel"].get(h["id"],{}).get("friendship",0)
            if bond>20 or h["id"] in o["parents"]:
                o["sadness"]+=40; s.remember(o,f"Lost {h['name']}",-1)
    def step(s):
        s.tick+=1; r=s.r
        if s.wt: s.wt-=1
        else: s.weather="clear"
        if s.tick%12==0:
            grow=(r.random((H,W))<(.001 if s.weather=="drought" else .012))&np.isin(s.terrain,[0,2])
            s.food=np.minimum(3,s.food+grow)
        for h in list(s.humans.values()):
            if h["id"] not in s.humans: continue
            h["age"]+=.02; g=h["genes"]; h["cool"]=max(0,h["cool"]-1)
            h["hunger"]+=.7+g["metabolism"]*.5; h["thirst"]+=1.2+max(0,s.temp-30)*.08; h["energy"]-=.8
            h["loneliness"]+=.4+h["personality"]["sociability"]*.5
            for k in("sadness","fear","anger","stress"): h[k]*=.96
            h["happiness"]+=(50-h["happiness"])*.02-h["loneliness"]*.005-h["sadness"]*.01
            for m in h["memories"]: m["strength"]*=1-.01*(1-abs(m["impact"]))
            if h["age"]<4:
                p=next((s.humans[i] for i in h["parents"] if i in s.humans),None)
                if p:
                    h["pos"]=list(p["pos"]); h["hunger"]=min(h["hunger"],40); h["thirst"]=min(h["thirst"],40)
            x=s.state(h); q=h["net"].forward(x)[-1]
            # Innate reflexes: a fixed bias so untrained networks do not die at once.
            bias=np.zeros(len(ACTS))
            bias[0]=6*x[1]**2; bias[1]=7*x[2]**2; bias[2]=4*(1-x[3])**2; bias[7]=bias[9]=2*x[8]
            if h["age"]>=18: bias[10]=1.6
            if x[6]>.3: bias[12]=3*x[6]
            z=(q+bias)/.35; p=np.exp(z-z.max()); p/=p.sum()
            i=int(r.integers(len(ACTS)) if r.random()<.05 else r.choice(len(ACTS),p=p))
            h["action"]=ACTS[i]; h["counts"][ACTS[i]]=h["counts"].get(ACTS[i],0)+1
            R=s.act(h,ACTS[i])
            harm=sum(max(0,h[k]-85)*.12 for k in("hunger","thirst"))+max(0,-h["energy"])*.02
            if s.weather in("storm","flood","wildfire","disease"):
                harm+={"storm":.3,"flood":.8,"wildfire":1.5,"disease":1.2}[s.weather]*(1.5-g["resilience"]); h["fear"]+=4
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
                    h["happiness"]=min(100,h["happiness"]+25); s.remember(h,f"Gave birth to {c['name']}",1); s.log(f"{c['name']} was born")
            if dead: s.die(h,"old age" if h["health"]>0 else "starvation, thirst or harm")
        if s.tick%50==0 and s.humans:
            v=list(s.humans.values())
            s.history=(s.history+[dict(tick=s.tick,pop=len(v),happiness=float(np.mean([h["happiness"] for h in v])),
              genes={k:float(np.mean([h["genes"][k] for h in v])) for k in TRAITS})])[-200:]
    def public(s,h):
        d={k:v for k,v in h.items() if k not in("net","pregnant")}
        d["pregnant"]=bool(h["pregnant"]); d["weightNorm"]=[float(np.linalg.norm(w)) for w in h["net"].w]
        return d
    def snapshot(s):
        return dict(seed=s.seed,tick=s.tick,temp=s.temp,weather=s.weather,births=s.births,deaths=s.deaths,
          terrain=s.terrain.tolist(),food=s.food.tolist(),events=s.events[-60:],history=s.history,
          humans=[s.public(h) for h in s.humans.values()])
