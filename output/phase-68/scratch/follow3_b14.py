import sys, copy, json, time
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src')); sys.path.insert(0,str(ROOT/'tools/game_ir')); sys.path.insert(0,str(ROOT/'output/phase-68/scratch'))
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
import phase64_67_mgplan as M
import plan_b14 as P
def load_route(path=None):
    return json.load(open(path or (ROOT/'output/phase-68/scratch/b14_route_8.json')))['points']
def wpos(e):
    mc=e._cget(0x4E); b8=e._cget(0x3B8); fine=e._cget(0x0F)&7; a2=e._cget(0xA2); a3=e._cget(0xA3)
    y0=32*(mc-6)+8*(b8&3)+fine
    return a2, y0+a3, y0
def decide(e, route, lead=4, tol=3):
    x,wy,y0=wpos(e); mc=e._cget(0x4E); a3=e._cget(0xA3); fr=e.get('frame')&1
    if mc>=0x8B: return {'down'}, (x,wy,0,0,'end')
    # nearest route index globally
    besti=0; bestd=1e18
    for i,(rx,ry) in enumerate(route):
        d=(rx-x)*(rx-x)+(ry-wy)*(ry-wy)
        if d<bestd: bestd=d; besti=i
    ti=min(len(route)-1,besti+lead)
    tx,ty=route[ti]
    dx=tx-x; dy=ty-wy
    acts=set()
    if dx > tol or dx < -tol:
        h='right' if dx>0 else 'left'
        # lateral hover: alternate vertical by frame parity to keep worldY steady
        v='up'
        acts={h,v}
    else:
        if dy > 2: acts={'down'}
        elif dy < -2: acts={'up'}
        else: acts={'down'}
    return acts,(x,wy,dx,dy,besti)
def run(lead=8, verbose=True, max_ticks=20000, log_every=500, route=None):
    route=route or load_route()
    base=Engine(copy.deepcopy(P.IR), ResourceManager(P.IR, P.IR_PATH.parent)); base._invoke_special_entry(0x7E)
    e=base; t=0; t0=time.perf_counter(); log=[]
    while t<max_ticks:
        ph=e._mg21_state().get('bank14',{}).get('phase')
        if ph=='completion':
            if verbose: print('COMPLETION t',t,'stars',P.nstars(e),'coord',hex(e._cget(0x4E)),'sec',round(time.perf_counter()-t0,1))
            return log,e
        if e.get('mg.active')==0:
            if verbose: print('ENDED t',t,'res',e.get('mg.result'),'stars',P.nstars(e))
            return log,e
        acts,info=decide(e,route,lead=lead)
        if verbose and t%log_every==0:
            print(t,'mc',hex(e._cget(0x4E)),'x',info[0],'wy',info[1],'A3',hex(e._cget(0xA3)),'9B',hex(e._cget(0x9B)),'8A',e._cget(0x8A),'stars',P.nstars(e),'dx/dy',info[2:4],'ri',info[4],'acts',sorted(acts),'sec',round(time.perf_counter()-t0,1), flush=True)
        M.mg_step(e,acts); log.append(tuple(sorted(acts))); t+=1
    print('TIMEOUT t',t,'stars',P.nstars(e),'mc',hex(e._cget(0x4E)),'pos',wpos(e),'phase',e._mg21_state().get('bank14',{}).get('phase'))
    return log,e
if __name__=='__main__':
    lead=int(sys.argv[1]) if len(sys.argv)>1 else 8
    log,e=run(lead=lead)
    (ROOT/'output/phase-68/scratch/b14_follow3.json').write_text(json.dumps({'actions':[list(a) for a in log],'stars':P.nstars(e),'result':e.get('mg.result'),'room':e.get('scene.room_id'),'phase':e._mg21_state().get('bank14',{}).get('phase')}))
