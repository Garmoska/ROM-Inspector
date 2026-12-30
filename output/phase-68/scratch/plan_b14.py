import sys, copy, time, json, heapq
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src')); sys.path.insert(0,str(ROOT/'tools/game_ir'))
from game_ir.loader import load_game_ir
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
import phase64_67_mgplan as M
IR_PATH=ROOT/'release/game_ir_0_22_2/game_ir.json'; IR=load_game_ir(IR_PATH).data
ACTS=[set(),{'right'},{'left'},{'up'},{'down'},{'right','up'},{'right','down'},{'left','up'},{'left','down'}]
STAR_ABS=[480,768,1072,1616,1984,2232,2608,3200,3704,4352]
STAR_X=[96,176,80,106,80,42,106,120,128,128]
STAR_FLAGS=[(30,1<<0),(30,1<<1),(30,1<<2),(30,1<<3),(30,1<<4),(30,1<<5),(30,1<<6),(30,1<<7),(31,1),(31,2)]
def coord(e):
    return (((e._cget(0x4E)<<2)+(e._cget(0x3B8)&3))<<3)+(e._cget(0x0F)&7)
def nstars(e):
    return sum(1 for g,m in STAR_FLAGS if not (e.get(f'secret.flag_byte{g}') & m))
def alive(e):
    return e.get('mg.active')!=0 and e._mg21_state().get('bank14',{}).get('phase') not in ('f004_wait','mode_done')
def score(e, t):
    ph=e._mg21_state().get('bank14',{}).get('phase')
    if ph=='completion': return 1e12
    c=coord(e); s=nstars(e)
    # progress score: strongly reward coord and stars
    health=e._cget(0x9B)
    mode=e._cget(0x8A)
    return c*10 + s*200000 + health*30 - (1000 if mode else 0) + (e.get('player.life_count') or 0)*5000
def key(e):
    return (e._cget(0x4E), e._cget(0x3B8)&3, e._cget(0x0F)&7, e._cget(0xA2)//2, e._cget(0xA3)//2,
            e._cget(0x62), e._cget(0x63), e._cget(0x64), e._cget(0x5B), e._cget(0x45), e.get('frame')&1,
            nstars(e), e._cget(0x9B)//16)
def run(beam_width=24, chunk=4, max_ticks=12000):
    t0=time.perf_counter()
    base=Engine(copy.deepcopy(IR), ResourceManager(IR, IR_PATH.parent))
    base._invoke_special_entry(0x7E)
    # advance to play
    for _ in range(400):
        M.mg_step(base,set())
        if base._mg21_state().get('bank14',{}).get('phase')=='play': break
    print('play at tick', base.get('mg.ticks'), 'coord', coord(base), 'stars', nstars(base))
    beam=[(base, b'')]
    chunks=0
    while beam and chunks*chunk < max_ticks:
        chunks+=1
        cand={}
        for e,path in beam:
            for ai,acts in enumerate(ACTS):
                c=M.clone_mg(e)
                ok=True
                for _ in range(chunk):
                    M.mg_step(c,acts)
                    if c.get('mg.active')==0 or c._mg21_state().get('bank14',{}).get('phase') in ('f004_wait','mode_done'):
                        ok=False; break
                if not ok: continue
                ph=c._mg21_state().get('bank14',{}).get('phase')
                if ph=='completion':
                    out=bytes(path)+bytes([ai])*chunk
                    print('SUCCESS at chunk',chunks,'ticks',chunks*chunk,'stars',nstars(c),'coord',coord(c),'time',time.perf_counter()-t0)
                    return out,c
                k=key(c)
                sc=score(c, chunks*chunk)
                if k not in cand or sc>cand[k][0]:
                    cand[k]=(sc,c,bytes(path)+bytes([ai])*chunk)
        items=sorted(cand.values(), key=lambda x:-x[0])[:beam_width]
        beam=[(c,p) for sc,c,p in items]
        if chunks%100==0:
            e=beam[0][1] and beam[0][0]
            print('chunk',chunks,'t',chunks*chunk,'bestcoord',coord(e),'stars',nstars(e),'health',hex(e._cget(0x9B)),'mc',hex(e._cget(0x4E)),'A2',hex(e._cget(0xA2)),'A3',hex(e._cget(0xA3)),'beam',len(beam),'elapsed',round(time.perf_counter()-t0,1), flush=True)
    print('FAILED');
    return None,None
if __name__=='__main__':
    res=run(beam_width=int(sys.argv[1]) if len(sys.argv)>1 else 20)
    if res[0]:
        out,c=res
        (ROOT/'output/phase-68/scratch').mkdir(parents=True,exist_ok=True)
        (ROOT/'output/phase-68/scratch/b14_plan.json').write_text(json.dumps({'actions':list(out)}))
        print('saved', len(out))
