import sys, copy, time, json
from collections import deque
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src')); sys.path.insert(0,str(ROOT/'tools/game_ir')); sys.path.insert(0,str(ROOT/'output/phase-68/scratch'))
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
import phase64_67_mgplan as M
import plan_b14 as P
ACTS=P.ACTS; coord=P.coord
def start_state(use_greedy=False):
    base=Engine(copy.deepcopy(P.IR), ResourceManager(P.IR, P.IR_PATH.parent)); base._invoke_special_entry(0x7E)
    for _ in range(400):
        M.mg_step(base,set())
        if base._mg21_state().get('bank14',{}).get('phase')=='play': break
    if use_greedy:
        import greedy_b14 as G
        # use greedy saved actions up to trap
        acts=json.load(open(ROOT/'output/phase-68/scratch/b14_greedy.json'))['actions']
        e=M.clone_mg(base)
        for ai in acts: M.mg_step(e,ACTS[ai])
        return e
    path=json.load(open(ROOT/'output/phase-68/scratch/b14_stuck.json'))['path']
    e=M.clone_mg(base)
    for ai in path: M.mg_step(e,ACTS[ai])
    return e
def key(e):
    return (e._cget(0x4E), e._cget(0x3B8)&3, e._cget(0x0F), e._cget(0xA2), e._cget(0xA3),
            e._cget(0x62), e._cget(0x63), e._cget(0x64), e._cget(0x45), e._cget(0x5B),
            e.get('frame')&1, e._cget(0x9B)//16, e._cget(0x8A)!=0, e.get('player.life_count'))
def bfs(start, goal_coord, max_nodes=200000, chunk=2, time_limit=120):
    t0=time.perf_counter()
    q=deque([start]); paths=[[]]
    seen={key(start)}
    exp=0
    while q and exp<max_nodes and time.perf_counter()-t0<time_limit:
        st=q.popleft(); path=paths.pop(0); exp+=1
        for ai,acts in enumerate(ACTS):
            c=M.clone_mg(st); ok=True
            for _ in range(chunk):
                M.mg_step(c,acts)
                if c.get('mg.active')==0 or c._mg21_state().get('bank14',{}).get('phase') in ('f004_wait','mode_done'):
                    ok=False; break
            if not ok: continue
            np=path+[ai]*chunk
            if coord(c)>=goal_coord and not c._cget(0x8A):
                print('FOUND',len(np),'exp',exp,'coord',coord(c),'mc',hex(c._cget(0x4E)),'A2',hex(c._cget(0xA2)),'A3',hex(c._cget(0xA3)),'sec',round(time.perf_counter()-t0,1))
                return np,c
            k=key(c)
            if k in seen: continue
            seen.add(k); q.append(c); paths.append(np)
        if exp%20000==0:
            print('exp',exp,'queue',len(q),'seen',len(seen),'sec',round(time.perf_counter()-t0,1), flush=True)
    print('NOT FOUND exp',exp,'queue',len(q))
    return None,None
if __name__=='__main__':
    e=start_state()
    print('start coord',coord(e),'mc',hex(e._cget(0x4E)),'A2',hex(e._cget(0xA2)),'A3',hex(e._cget(0xA3)))
    goal=int(sys.argv[1]) if len(sys.argv)>1 else 1600
    np,c=bfs(e,goal)
    if np is not None:
        # collapse runs
        runs=[]
        for a in np:
            if runs and runs[-1][0]==a: runs[-1][1]+=1
            else: runs.append([a,1])
        print('runs:',[(sorted(ACTS[a]),n) for a,n in runs])
        (ROOT/'output/phase-68/scratch/b14_escape.json').write_text(json.dumps({'actions':np}))
