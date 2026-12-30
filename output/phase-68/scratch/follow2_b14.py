import sys, copy, json, time
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src')); sys.path.insert(0,str(ROOT/'tools/game_ir')); sys.path.insert(0,str(ROOT/'output/phase-68/scratch'))
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
import phase64_67_mgplan as M
import plan_b14 as P
ROUTE=json.load(open(ROOT/'output/phase-68/scratch/b14_route_8.json'))['points']
STAR_WY=[a-192 for a in P.STAR_ABS]; STAR_X=P.STAR_X
def wpos(e):
    mc=e._cget(0x4E); b8=e._cget(0x3B8); fine=e._cget(0x0F)&7; a2=e._cget(0xA2); a3=e._cget(0xA3)
    y0=32*(mc-6)+8*(b8&3)+fine
    return a2, y0+a3, y0
def avail(e,i):
    g=30 if i<8 else 31; bit=(1<<i) if i<8 else (1<<(i-8))
    return bool(e.get(f'secret.flag_byte{g}') & bit)
def nearest_route_idx(route,x,wy):
    besti=0; bestd=1e18
    for i,(rx,ry) in enumerate(route):
        d=(rx-x)*(rx-x) + (ry-wy)*(ry-wy)
        if d<bestd: bestd=d; besti=i
    return besti
def decide(e, route=ROUTE, lead=12, mid=0x60):
    x,wy,y0=wpos(e); mc=e._cget(0x4E); a3=e._cget(0xA3)
    if mc>=0x8B: return {'down'}, (x,wy,0,0,'endgame')
    # next available star near ahead
    ts=None
    bi=nearest_route_idx(route,x,wy)
    ti=bi+lead
    while ti<len(route) and route[ti][1] < wy+4: ti+=1
    ti=min(ti,len(route)-1)
    tx,ty=route[ti]
    dx=tx-x; dy=ty-wy
    acts=set()
    tol=4
    if dx > tol or dx < -tol:
        h='right' if dx>0 else 'left'
        # vertical component: regulate A3 toward mid / toward dy
        if a3 < mid-8: v='down'
        elif a3 > mid+8: v='up'
        elif dy > 6: v='down'
        elif dy < -6: v='up'
        else: v='down' if (e.tick % 2 == 0) else 'up'
        acts.add(h); acts.add(v)
    else:
        if dy > 4: acts.add('down')
        elif dy < -4: acts.add('up')
        else: acts.add('down')
    return acts,(x,wy,dx,dy,ts)
def run(lead=12, verbose=True, max_ticks=15000, log_every=500, route=ROUTE):
    base=Engine(copy.deepcopy(P.IR), ResourceManager(P.IR, P.IR_PATH.parent)); base._invoke_special_entry(0x7E)
    e=base; t=0; t0=time.perf_counter(); log=[]
    while t<max_ticks:
        ph=e._mg21_state().get('bank14',{}).get('phase')
        if ph=='completion':
            if verbose: print('COMPLETION t',t,'stars',P.nstars(e),'sec',round(time.perf_counter()-t0,1))
            return log,e
        if e.get('mg.active')==0:
            if verbose: print('ENDED t',t,'res',e.get('mg.result'),'stars',P.nstars(e))
            return log,e
        acts,info=decide(e,route=route,lead=lead)
        if verbose and t%log_every==0:
            x,wy=info[0],info[1]
            print(t,'mc',hex(e._cget(0x4E)),'x',x,'wy',wy,'A3',hex(e._cget(0xA3)),'9B',hex(e._cget(0x9B)),'8A',e._cget(0x8A),'stars',P.nstars(e),'dx/dy',info[2:4],'ts',info[4],'acts',sorted(acts),'sec',round(time.perf_counter()-t0,1), flush=True)
        M.mg_step(e,acts); log.append(tuple(sorted(acts))); t+=1
    print('TIMEOUT t',t,'stars',P.nstars(e),'mc',hex(e._cget(0x4E)),'pos',wpos(e),'phase',e._mg21_state().get('bank14',{}).get('phase'))
    return log,e
if __name__=='__main__':
    lead=int(sys.argv[1]) if len(sys.argv)>1 else 12
    log,e=run(lead=lead)
    (ROOT/'output/phase-68/scratch/b14_follow2.json').write_text(json.dumps({'actions':[list(a) for a in log],'stars':P.nstars(e),'result':e.get('mg.result'),'room':e.get('scene.room_id'),'phase':e._mg21_state().get('bank14',{}).get('phase')}))
