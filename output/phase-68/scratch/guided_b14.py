import sys, copy, json, time, math
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src')); sys.path.insert(0,str(ROOT/'tools/game_ir')); sys.path.insert(0,str(ROOT/'output/phase-68/scratch'))
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
import phase64_67_mgplan as M
import plan_b14 as P
ACTS=P.ACTS
ROUTE=json.load(open(ROOT/'output/phase-68/scratch/b14_route_8.json'))['points']
STAR_WY=[a-192 for a in P.STAR_ABS]; STAR_X=P.STAR_X
# precompute route arrays
RX=[p[0] for p in ROUTE]; RY=[p[1] for p in ROUTE]
def wpos(e):
    mc=e._cget(0x4E); b8=e._cget(0x3B8); fine=e._cget(0x0F)&7; a2=e._cget(0xA2); a3=e._cget(0xA3)
    y0=32*(mc-6)+8*(b8&3)+fine
    return a2, y0+a3, y0
def avail(e,i):
    g=30 if i<8 else 31; bit=(1<<i) if i<8 else (1<<(i-8))
    return bool(e.get(f'secret.flag_byte{g}') & bit)
def nearest_idx(x,wy):
    besti=0; bestd=1e18
    for i in range(len(ROUTE)):
        dx=RX[i]-x; dy=RY[i]-wy
        d=dx*dx+dy*dy
        if d<bestd: bestd=d; besti=i
    return besti,bestd
def eval_state(e):
    ph=e._mg21_state().get('bank14',{}).get('phase')
    if e.get('mg.active')==0 or ph in ('f004_wait','mode_done'): return -1e9
    if ph=='completion': return 1e12
    mc=e._cget(0x4E)
    if mc>=0x8B: return 1e11 + (mc-0x8B)*1000
    x,wy,y0=wpos(e)
    bi,bd=nearest_idx(x,wy)
    sc = bi*4.0 - min(bd,2500)*0.15
    # stars: reward/collect and penalize misses
    coll=0; near=0; missed=0
    for i in range(10):
        if not avail(e,i): coll+=1; continue
        swy=STAR_WY[i]
        if wy > swy + 18: missed+=1
        elif abs(wy-swy) < 60:
            near += abs(x-STAR_X[i])
    sc += coll*5000 - missed*3000 - near*1.5
    h=e._cget(0x9B)
    if e._cget(0x8A): sc -= 8000
    sc += h*0.5 - (e.get('player.life_count') or 0)*100
    return sc
def run(H=16, decide=2, max_ticks=15000, verbose=True, log_every=500):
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
        mc=e._cget(0x4E)
        if mc>=0x8B:
            best_ai=4; best_sc=0
        else:
            best_sc=-1e18; best_ai=0
            for ai,acts in enumerate(ACTS):
                c=M.clone_mg(e); ok=True
                for _ in range(H):
                    M.mg_step(c,acts)
                    if c.get('mg.active')==0 or c._mg21_state().get('bank14',{}).get('phase') in ('f004_wait','mode_done','completion'):
                        break
                sc=eval_state(c)
                # slight preference for down / no-input at equal score to avoid jitter
                if sc>best_sc: best_sc=sc; best_ai=ai
        acts=ACTS[best_ai]
        for _ in range(decide):
            M.mg_step(e,acts); log.append(tuple(sorted(acts))); t+=1
            if e.get('mg.active')==0 or e._mg21_state().get('bank14',{}).get('phase') in ('f004_wait','mode_done','completion'): break
        if verbose and t%log_every==0:
            x,wy,y0=wpos(e); bi,bd=nearest_idx(x,wy)
            print(t,'mc',hex(e._cget(0x4E)),'x',x,'wy',wy,'A3',hex(e._cget(0xA3)),'9B',hex(e._cget(0x9B)),'8A',e._cget(0x8A),'stars',P.nstars(e),'ri',bi,'dist',round(bd**.5,1),'act',best_ai,'sec',round(time.perf_counter()-t0,1), flush=True)
    print('TIMEOUT t',t,'stars',P.nstars(e),'mc',hex(e._cget(0x4E)),'pos',wpos(e),'phase',e._mg21_state().get('bank14',{}).get('phase'))
    return log,e
if __name__=='__main__':
    H=int(sys.argv[1]) if len(sys.argv)>1 else 16
    log,e=run(H=H)
    (ROOT/'output/phase-68/scratch/b14_guided.json').write_text(json.dumps({'actions':[list(a) for a in log],'stars':P.nstars(e),'result':e.get('mg.result'),'room':e.get('scene.room_id'),'phase':e._mg21_state().get('bank14',{}).get('phase')}))
