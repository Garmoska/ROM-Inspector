import sys, copy, json, time
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src')); sys.path.insert(0,str(ROOT/'tools/game_ir')); sys.path.insert(0,str(ROOT/'output/phase-68/scratch'))
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
import phase64_67_mgplan as M
import plan_b14 as P
ACTS=[set(),{'left'},{'right'},{'up'},{'down'},{'left','up'},{'right','up'},{'left','down'},{'right','down'}]
def progress(e):
    mc=e.get('scroll.map_col') & 0xFF; fine=e._mgv('mg.c0f') & 0xFF
    return (0xFE*240+0x18) - (mc*240+fine)
def outcome(e):
    # mg phase: 9/10 in progress with c81 result; final result when active 0
    ph=e.get('mg.phase') & 0xFF
    c81=e._mgv('mg.c81') & 0xFF
    if e.get('mg.active')==0: return e.get('mg.result')
    if ph in (9,10,12,14) and c81 in (1,2,3,4): return c81
    return None
def dead_or_crash(e):
    if e.get('mg.active')==0: return True
    ph=e.get('mg.phase') & 0xFF
    if ph==11: return True
    return False
def score(e):
    return progress(e) + (5000 if (e._mgv('mg.c6e')&0xFF)==0 else 0)
def key(e):
    return (e.get('scroll.map_col'), e._mgv('mg.c0f')//4, e.get('player.screen_x')//4, e.get('player.screen_y')//4,
            e._mgv('mg.c6e'), e._mgv('mg.c62'), e._mgv('mg.c61')//4, e._mgv('mg.c60'), e._mgv('mg.c63'), e._mgv('mg.c75'),
            e.get('frame')&3, e.get('player.life_count'))
def run(width=32, chunk=4, max_ticks=8000, label='b13', time_limit=300, log_every=100):
    t0=time.perf_counter()
    base=Engine(copy.deepcopy(P.IR), ResourceManager(P.IR, P.IR_PATH.parent)); base._invoke_special_entry(0x7D)
    beam=[(base,bytes())]; best_p=0
    for step in range(1, max_ticks//chunk+1):
        cand={}
        for e,path in beam:
            for ai,acts in enumerate(ACTS):
                c=M.clone_mg(e); ok=True; res=None
                for _ in range(chunk):
                    M.mg_step(c,acts)
                    r=outcome(c)
                    if r is not None:
                        res=r; break
                    if dead_or_crash(c): ok=False; break
                if res is not None:
                    if res in (1,2,3,4):
                        out=list(path)+[ai]*chunk
                        print(label,'SUCCESS chunk',step,'result',res,'ticks',len(out),'mc',hex(c.get('scroll.map_col')),'sx',hex(c.get('player.screen_x')),'stars',250-c.get('secret.popup_value'),'sec',round(time.perf_counter()-t0,1), flush=True)
                        return out,c,res
                    ok=False
                if not ok: continue
                k=key(c); sc=score(c)
                if k not in cand or sc>cand[k][0]:
                    cand[k]=(sc,bytes(path)+bytes([ai]*chunk),c)
        if not cand:
            print(label,'NO STATES at chunk',step); break
        items=sorted(cand.values(), key=lambda x:-x[0])[:width]
        beam=[(c,p) for sc,p,c in items]
        pr=progress(beam[0][0]);
        if pr>best_p: best_p=pr
        if step%log_every==0:
            e=beam[0][0]
            print(label,step,'t',step*chunk,'mc',hex(e.get('scroll.map_col')),'fine',hex(e._mgv('mg.c0f')),'sx',hex(e.get('player.screen_x')),'sy',hex(e.get('player.screen_y')),'prog',progress(e),'c6e',hex(e._mgv('mg.c6e')),'beam',len(beam),'stars',250-e.get('secret.popup_value'),'sec',round(time.perf_counter()-t0,1), flush=True)
        if time.perf_counter()-t0>time_limit:
            print('TIME LIMIT'); break
    print(label,'FAILED bestprog',best_p)
    return None,(beam[0][0] if beam else base),None
if __name__=='__main__':
    w=int(sys.argv[1]) if len(sys.argv)>1 else 32
    out,c,res=run(width=w)
    if out:
        (ROOT/'output/phase-68/scratch/b13_plan.json').write_text(json.dumps({'actions':[list(ACTS[a]) for a in out],'result':res,'stars':250-c.get('secret.popup_value')}))
