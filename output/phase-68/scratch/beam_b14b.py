import sys, copy, time, json
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src')); sys.path.insert(0,str(ROOT/'tools/game_ir')); sys.path.insert(0,str(ROOT/'output/phase-68/scratch'))
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
import phase64_67_mgplan as M
import plan_b14 as P
ACTS=P.ACTS; coord=P.coord; nstars=P.nstars
def water(v): return (0x90<=v<0xA2) or (0xC3<=v<0xC9)
RING=[(-32,-32),(0,-32),(32,-32),(-32,0),(32,0),(-32,32),(0,32),(32,32),(-16,0),(16,0),(0,16),(0,-16),(-48,0),(48,0),(0,48)]
def openness(e):
    a2=e._cget(0xA2); a3=e._cget(0xA3); save=e._cget(0x8C)
    n=0
    for dx,dy in RING:
        v=e._mg22_b14_dfe0((a2+dx)&0xFF,(a3+dy)&0xFF)
        if water(v): n+=1
    e._cset(0x008C,save)
    return n
def beam_run(width=32, chunk=4, max_ticks=12000, per_bucket=1, label='beam', time_limit=500):
    t0=time.perf_counter()
    base=Engine(copy.deepcopy(P.IR), ResourceManager(P.IR, P.IR_PATH.parent)); base._invoke_special_entry(0x7E)
    for _ in range(400):
        M.mg_step(base,set())
        if base._mg21_state().get('bank14',{}).get('phase')=='play': break
    beam=[(base, bytes())]
    maxc=coord(base)
    for step in range(1, max_ticks//chunk+1):
        cand={}
        for e,path in beam:
            for ai,acts in enumerate(ACTS):
                c=M.clone_mg(e); ok=True
                for _ in range(chunk):
                    M.mg_step(c,acts)
                    if c.get('mg.active')==0 or c._mg21_state().get('bank14',{}).get('phase') in ('f004_wait','mode_done'):
                        ok=False; break
                if not ok: continue
                ph=c._mg21_state().get('bank14',{}).get('phase')
                if ph=='completion':
                    out=list(path)+[ai]*chunk
                    print(label,'SUCCESS chunk',step,'ticks',len(out),'stars',nstars(c),'coord',coord(c),'sec',round(time.perf_counter()-t0,1), flush=True)
                    return out,c
                cc=coord(c); op=openness(c)
                key=(cc//16, c._cget(0xA2)//24, c._cget(0xA3)//24, nstars(c), c._cget(0x9B)//64, c._cget(0x8A)!=0, c.get('player.life_count'))
                sc=cc*10 + nstars(c)*2000 + c._cget(0x9B)*2 + op*150
                if c._cget(0x8A): sc-=4000
                lst=cand.setdefault(key, [])
                lst.append((sc, bytes(path)+bytes([ai]*chunk), c))
        if not cand:
            print(label,'NO STATES at chunk',step); break
        items=[]
        for key,lst in cand.items():
            lst.sort(key=lambda x:-x[0])
            items.extend(lst[:per_bucket])
        items.sort(key=lambda x:-x[0])
        beam=[(c,p) for sc,p,c in items[:width]]
        cc=coord(beam[0][0])
        if cc>maxc: maxc=cc
        if step%100==0:
            e=beam[0][0]
            print(label,'chunk',step,'t',step*chunk,'topcoord',cc,'maxcoord',maxc,'stars',nstars(e),'health',hex(e._cget(0x9B)),'mc',hex(e._cget(0x4E)),'A2',hex(e._cget(0xA2)),'A3',hex(e._cget(0xA3)),'beam',len(beam),'sec',round(time.perf_counter()-t0,1), flush=True)
        if time.perf_counter()-t0>time_limit:
            print(label,'TIME LIMIT'); break
    e=beam[0][0] if beam else base
    print(label,'FAILED maxcoord',maxc,'best stars',nstars(e),'coord',coord(e),'mc',hex(e._cget(0x4E)))
    return None,e
if __name__=='__main__':
    w=int(sys.argv[1]) if len(sys.argv)>1 else 32
    out,e=beam_run(width=w, chunk=4, max_ticks=12000)
    if out:
        (ROOT/'output/phase-68/scratch/b14_plan.json').write_text(json.dumps({'actions':out,'stars':nstars(e)}))
