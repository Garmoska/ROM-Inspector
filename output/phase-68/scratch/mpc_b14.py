import sys, copy, json, time, math, heapq
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src')); sys.path.insert(0,str(ROOT/'tools/game_ir')); sys.path.insert(0,str(ROOT/'output/phase-68/scratch'))
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
import phase64_67_mgplan as M
import plan_b14 as P
ACTS=P.ACTS
ROUTE=json.load(open(ROOT/'output/phase-68/scratch/b14_route_8.json'))['points']
STAR_WY=[a-192 for a in P.STAR_ABS]; STAR_X=P.STAR_X
def wpos(e):
    mc=e._cget(0x4E); b8=e._cget(0x3B8); fine=e._cget(0x0F)&7; a2=e._cget(0xA2); a3=e._cget(0xA3)
    y0=32*(mc-6)+8*(b8&3)+fine
    return a2, y0+a3, y0
def avail(e,i):
    g=30 if i<8 else 31; bit=(1<<i) if i<8 else (1<<(i-8))
    return bool(e.get(f'secret.flag_byte{g}') & bit)
def build_waypoints():
    wps=[]
    # start at route[0]; every 4th point (16px path); always include star points
    star_pos=[(STAR_X[i],STAR_WY[i]) for i in range(10)]
    last=ROUTE[0]
    for idx,p in enumerate(ROUTE):
        if idx%4==0 or p in star_pos:
            wps.append((p[0],p[1],p in star_pos))
    return wps
def step_action(e, acts):
    M.mg_step(e,acts)
def dead(e):
    return (e.get('mg.active')==0 or e._mg21_state().get('bank14',{}).get('phase') in ('f004_wait','mode_done'))
def mpc_action(e, tx, ty, H=12):
    best_ai=0; best=-1e18
    for ai,acts in enumerate(ACTS):
        c=M.clone_mg(e)
        ok=True
        for _ in range(H):
            M.mg_step(c,acts)
            if dead(c): ok=False; break
        if not ok: continue
        x,wy,y0=wpos(c)
        dx=tx-x; dy=ty-wy
        d2=dx*dx+dy*dy
        # small penalty on mode/health
        pen=0.0
        if c._cget(0x8A): pen+=5000
        pen += (c.get('player.life_count') or 0)*200
        sc=-d2 - pen
        if sc>best: best=sc; best_ai=ai
    return best_ai
def local_beam(e, tx, ty, max_macros=120, width=12):
    """Beam search over 2-tick action macros to reach (tx,ty). Returns list of acts per tick."""
    beam=[(e,[])]
    for step in range(max_macros):
        cand={}
        for st,path in beam:
            for ai,acts in enumerate(ACTS):
                c=M.clone_mg(st); ok=True
                for _ in range(2):
                    if dead(c): ok=False; break
                    M.mg_step(c,acts)
                    if dead(c): ok=False; break
                if not ok: continue
                x,wy,y0=wpos(c); d2=(tx-x)**2+(ty-wy)**2
                sc=-d2
                if c._cget(0x8A): sc-=5000
                key=(x//6, wy//6, c._cget(0x4E))
                if key not in cand or sc>cand[key][0]:
                    cand[key]=(sc,c,path+[ai,ai])
        if not cand: return None
        items=sorted(cand.values(), key=lambda z:-z[0])[:width]
        beam=[(c,p) for sc,c,p in items]
        for c,p in beam:
            x,wy,y0=wpos(c)
            if (tx-x)**2+(ty-wy)**2 <= 100:
                return p
    return None
def run(verbose=True, max_ticks=30000, log_every=200, time_limit=600):
    base=Engine(copy.deepcopy(P.IR), ResourceManager(P.IR, P.IR_PATH.parent)); base._invoke_special_entry(0x7E)
    e=base
    wps=build_waypoints()
    wi=0; t=0; t0=time.perf_counter(); log=[]; stuck=0
    # advance wi to first waypoint not yet at
    while t<max_ticks:
        ph=e._mg21_state().get('bank14',{}).get('phase')
        if ph=='completion':
            if verbose: print('COMPLETION t',t,'stars',P.nstars(e),'sec',round(time.perf_counter()-t0,1))
            return log,e
        if e.get('mg.active')==0:
            if verbose: print('ENDED t',t,'res',e.get('mg.result'),'stars',P.nstars(e))
            return log,e
        mc=e._cget(0x4E)
        x,wy,y0=wpos(e)
        if mc>=0x8B:
            acts={'down'}
        else:
            # advance waypoint if close
            while wi < len(wps)-1:
                tx,ty,isstar=wps[wi]
                if (tx-x)**2+(ty-wy)**2 <= 144:
                    # if star waypoint, require collected before advancing
                    if isstar:
                        si=[i for i in range(10) if abs(STAR_X[i]-tx)<2 and abs(STAR_WY[i]-ty)<2]
                        if si and avail(e,si[0]) and stuck<200:
                            break
                    wi+=1; stuck=0
                else: break
            # if passed waypoint significantly without reaching (e.g., star skipped) rewind target to earlier
            tx,ty,isstar=wps[wi]
            # if star not collected and we are past it in wy, target it directly (go back)
            if isstar:
                si=[i for i in range(10) if abs(STAR_X[i]-tx)<2 and abs(STAR_WY[i]-ty)<2]
                if si and avail(e,si[0]):
                    tx,ty=STAR_X[si[0]],STAR_WY[si[0]]
            ai=mpc_action(e,tx,ty,H=12)
            acts=ACTS[ai]
            # detect stuck: if distance not decreasing over a while, run beam fallback
            d2=(tx-x)**2+(ty-wy)**2
            if stuck>=150:
                path=local_beam(e,tx,ty)
                if path:
                    for a_i in path:
                        M.mg_step(e,ACTS[a_i]); log.append(tuple(sorted(ACTS[a_i]))); t+=1
                        if dead(e) or e._mg21_state().get('bank14',{}).get('phase')=='completion': break
                    stuck=0
                    continue
                stuck=0
            if verbose and t%log_every==0:
                print(t,'mc',hex(e._cget(0x4E)),'x',x,'wy',wy,'A3',hex(e._cget(0xA3)),'9B',hex(e._cget(0x9B)),'8A',e._cget(0x8A),'stars',P.nstars(e),'wp',wi,'tgt',(tx,ty),'d',round(d2**.5,1),'acts',sorted(acts),'sec',round(time.perf_counter()-t0,1), flush=True)
        M.mg_step(e,acts); log.append(tuple(sorted(acts))); t+=1; stuck+=1
        if time.perf_counter()-t0>time_limit: print('TIME LIMIT'); break
    print('TIMEOUT/END t',t,'stars',P.nstars(e),'mc',hex(e._cget(0x4E)),'pos',wpos(e),'wp',wi,'phase',e._mg21_state().get('bank14',{}).get('phase'))
    return log,e
if __name__=='__main__':
    log,e=run()
    (ROOT/'output/phase-68/scratch/b14_mpc.json').write_text(json.dumps({'actions':[list(a) for a in log],'stars':P.nstars(e),'result':e.get('mg.result'),'room':e.get('scene.room_id'),'phase':e._mg21_state().get('bank14',{}).get('phase')}))
