import math
LAT0, LON0 = 33.2420, -8.4981
def ll(dx, dy): return LAT0 + dy/111320.0, LON0 + dx/(111320.0*math.cos(math.radians(LAT0)))
nodes, ways, n = {}, [], [2000]
def node(name, dx, dy, tags=None):
    n[0]+=1; nodes[name]=(n[0],*ll(dx,dy),tags or {})
R=25
ring=[]
for k in range(8):
    a=2*math.pi*k/8; node(f"R{k}",R*math.cos(a),R*math.sin(a)); ring.append(f"R{k}")
# 4 bras du rond-point
for nm,(dx,dy,k) in {"E":(250,0,0),"N":(0,250,2),"W":(-250,0,4),"S":(0,-250,6)}.items():
    node(nm,dx,dy); ways.append(([nm,f"R{k}"],{"highway":"secondary","lanes":"2","maxspeed":"50"}))
ways.append((ring+[ring[0]],{"highway":"secondary","junction":"roundabout","oneway":"yes","lanes":"2"}))
# carrefour en croix classique à 150 m à l'est, sur une rue qui part du bras E
node("X",150,0); node("XN",150,120); node("XS",150,-120)
ways.append((["XN","X","XS"],{"highway":"residential","maxspeed":"30"}))
# on coupe le bras E en deux pour passer par X
ways[0]=(["E","X","R0"],{"highway":"secondary","lanes":"2","maxspeed":"50"})
out=['<?xml version="1.0" encoding="UTF-8"?>','<osm version="0.6" generator="fixture">']
for nm,(i,la,lo,t) in nodes.items(): out.append(f'  <node id="{i}" lat="{la:.7f}" lon="{lo:.7f}" version="1"/>')
for k,(ns,t) in enumerate(ways,start=7000):
    out.append(f'  <way id="{k}" version="1">'); out+= [f'    <nd ref="{nodes[x][0]}"/>' for x in ns]
    out+= [f'    <tag k="{a}" v="{b}"/>' for a,b in t.items()]; out.append("  </way>")
out.append("</osm>")
import pathlib; p=pathlib.Path("sumo_networks/fixture_roundabout/map.osm"); p.parent.mkdir(parents=True,exist_ok=True); p.write_text("\n".join(out)+"\n")
print("ok")
