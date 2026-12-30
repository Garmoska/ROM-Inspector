import sys, copy, time, json
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src')); sys.path.insert(0,str(ROOT/'tools/game_ir'))
from game_ir.loader import load_game_ir
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
import phase64_67_mgplan as M
sys.path.insert(0,str(ROOT/'output/phase-68/scratch'))
import plan_b14 as P
def main():
    base=Engine(copy.deepcopy(P.IR), ResourceManager(P.IR, P.IR_PATH.parent))
    base._invoke_special_entry(0x7E)
    for _ in range(400):
        M.mg_step(base,set())
        if base._mg21_state().get('bank14',{}).get('phase')=='play': break
    beam=[(base, b'')]
    for chunk in range(1, 700):
        cand={}
        for e,path in beam:
            for ai,acts in enumerate(P.ACTS):
                c=M.clone_mg(e); ok=True
                for _ in range(4):
                    M.mg_step(c,acts)
                    if c.get('mg.active')==0 or c._mg21_state().get('bank14',{}).get('phase') in ('f004_wait','mode_done'):
                        ok=False; break
                if not ok: continue
                k=P.key(c); sc=P.score(c, chunk*4)
                if k not in cand or sc>cand[k][0]:
                    cand[k]=(sc,c,bytes(path)+bytes([ai])*4)
        items=sorted(cand.values(), key=lambda x:-x[0])[:16]
        beam=[(c,p) for sc,c,p in items]
        if chunk==650:
            e=beam[0][0]
            print('chunk',chunk,'mc',hex(e._cget(0x4E)),'fine',hex(e._cget(0x0F)),'b8',e._cget(0x3B8),'A2',hex(e._cget(0xA2)),'A3',hex(e._cget(0xA3)),'5B',hex(e._cget(0x5B)),'60',e._cget(0x60),'62',e._cget(0x62),'63',e._cget(0x63),'64',e._cget(0x64),'9B',hex(e._cget(0x9B)),'45',e._cget(0x45),'76',e._cget(0x76),'6C',e._cget(0x6C),'81',e._cget(0x81),'86',e._cget(0x86),'8C',hex(e._cget(0x8C)))
            (ROOT/'output/phase-68/scratch/b14_stuck.json').write_text(json.dumps({'path':list(beam[0][1])}))
            # test each action for 600 ticks from stuck state
            for ai,acts in enumerate(P.ACTS):
                c=M.clone_mg(e)
                for i in range(600): M.mg_step(c,acts)
                print(' act',ai,sorted(acts),'mc',hex(c._cget(0x4E)),'fine',hex(c._cget(0x0F)),'A2',hex(c._cget(0xA2)),'A3',hex(c._cget(0xA3)),'9B',hex(c._cget(0x9B)),'phase',c._mg21_state().get('bank14',{}).get('phase'))
            break
main()
