import sys, copy, time, json, heapq
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src')); sys.path.insert(0,str(ROOT/'tools/game_ir')); sys.path.insert(0,str(ROOT/'output/phase-68/scratch'))
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
import phase64_67_mgplan as M
import plan_b14 as P
ACTS=P.ACTS; coord=P.coord; nstars=P.nstars
def run(H=24, decide=4, max_ticks=12000, verbose=True):
    base=Engine(copy.deepcopy(P.IR), ResourceManager(P.IR, P.IR_PATH.parent)); base._invoke_special_entry(0x7E)
    for _ in range(400):
        M.mg_step(base,set())
        if base._mg21_state().get('bank14',{}).get('phase')=='play': break
    e=base; out=[]; t=0; t0=time.perf_counter()
    visits={}
    while t<max_ticks:
        ph=e._mg21_state().get('bank14',{}).get('phase')
        if ph=='completion':
            print('COMPLETION at',t,'stars',nstars(e),'coord',coord(e)); return out,e
        if e.get('mg.active')==0: print('ENDED',t,'res',e.get('mg.result'),'stars',nstars(e)); return out,e
        best=None
        for ai,acts in enumerate(ACTS):
            c=M.clone_mg(e)
            alive=True
            for k in range(H):
                M.mg_step(c,acts)
                if c.get('mg.active')==0 or c._mg21_state().get('bank14',{}).get('phase') in ('f004_wait','mode_done'):
                    alive=False; break
            if not alive: continue
            cc=coord(c)
            # main score: coordinate progress; A3 bottom preference; health; stars
            vk=(hex(c._cget(0x4E)),c._cget(0xA2)//8,c._cget(0xA3)//8)
            visits[vk]=visits.get(vk,0)+1
            sc = cc*10 + c._cget(0xA3)*3 + nstars(c)*500 + c._cget(0x9B)*1.0
            sc -= min(visits[vk],20)*20
            if c._cget(0x8A): sc-=5000
            if best is None or sc>best[0]: best=(sc,ai,cc)
        if best is None:
            print('NO ALIVE ACTION at',t,'phase',ph,'mc',hex(e._cget(0x4E))); return out,e
        ai=best[1]
        for k in range(decide):
            M.mg_step(e,ACTS[ai]); out.append(ai); t+=1
            if e.get('mg.active')==0 or e._mg21_state().get('bank14',{}).get('phase') in ('f004_wait','mode_done','completion'): break
        if verbose and t%(decide*100)==0:
            print(t,'mc',hex(e._cget(0x4E)),'fine',hex(e._cget(0x0F)),'A2',hex(e._cget(0xA2)),'A3',hex(e._cget(0xA3)),'9B',hex(e._cget(0x9B)),'8A',e._cget(0x8A),'stars',nstars(e),'coord',coord(e),'act',best[1],'sec',round(time.perf_counter()-t0,1), flush=True)
    print('TIMEOUT',t,'mc',hex(e._cget(0x4E)),'stars',nstars(e))
    return out,e
if __name__=='__main__':
    out,e=run(H=int(sys.argv[1]) if len(sys.argv)>1 else 24, max_ticks=int(sys.argv[2]) if len(sys.argv)>2 else 8000)
    (ROOT/'output/phase-68/scratch/b14_greedy.json').write_text(json.dumps({'actions':out,'stars':nstars(e),'coord':coord(e),'phase':e._mg21_state().get('bank14',{}).get('phase'),'result':e.get('mg.result'),'room':e.get('scene.room_id')}))
