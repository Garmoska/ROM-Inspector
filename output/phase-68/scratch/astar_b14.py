import sys, copy, time, json, heapq
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src')); sys.path.insert(0,str(ROOT/'tools/game_ir')); sys.path.insert(0,str(ROOT/'output/phase-68/scratch'))
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
import phase64_67_mgplan as M
import plan_b14 as P
ACTS=P.ACTS; coord=P.coord; nstars=P.nstars
def make_key(e):
    return (e._cget(0x4E), e._cget(0x3B8)&3, e._cget(0x0F)&7, e._cget(0xA2)//2, e._cget(0xA3)//2,
            e._cget(0x62), e._cget(0x63), e._cget(0x64), e._cget(0x45), e._cget(0x5B),
            e.get('frame')&1, nstars(e), e._cget(0x9B)//16, e._cget(0x8A)!=0, e.get('player.life_count'))
def search(start, max_exp=200000, chunk=4, label='', target_coord=None, time_limit=240):
    t0=time.perf_counter()
    nodes=[start]; parent=[-1]; pact=[None]
    k0=make_key(start)
    seen={k0}
    # priority: prefer high coord, then low steps; penalty for low health/mode/dead
    c0=coord(start)
    heap=[(-c0*10, 0, 0)]
    exp=0; best_coord=c0; best_node=0
    while heap:
        neg, g, idx = heapq.heappop(heap)
        if exp>=max_exp or time.perf_counter()-t0>time_limit: break
        exp+=1
        st=nodes[idx]
        for ai,acts in enumerate(ACTS):
            c=M.clone_mg(st)
            ok=True
            for _ in range(chunk):
                M.mg_step(c,acts)
                if c.get('mg.active')==0 or c._mg21_state().get('bank14',{}).get('phase') in ('f004_wait','mode_done'):
                    ok=False; break
            if not ok: continue
            ph=c._mg21_state().get('bank14',{}).get('phase')
            if ph=='completion':
                # reconstruct
                acts_out=[]
                cur=idx
                while parent[cur]!=-1:
                    acts_out.append(pact[cur]); cur=parent[cur]
                acts_out.reverse()
                out=[]
                for a in acts_out: out.extend(a)
                out.extend([ai]*chunk)
                print(label,'SUCCESS exp',exp,'steps',len(out),'stars',nstars(c),'coord',coord(c),'sec',round(time.perf_counter()-t0,1), flush=True)
                return out,c,exp
            k=make_key(c)
            if k in seen: continue
            seen.add(k)
            nid=len(nodes); nodes.append(c); parent.append(idx); pact.append([ai]*chunk)
            cc=coord(c)
            if cc>best_coord:
                best_coord=cc; best_node=nid
            # priority: progress (weight 10), stars bonus, health/mode penalty, step cost small
            heal=0
            if c._cget(0x8A): heal-=3000
            heal += (c.get('player.life_count') or 0)*2000
            prio = -(cc*10 + nstars(c)*4000 + c._cget(0x9B)*5 + heal) + g*0.02
            heapq.heappush(heap, (prio, g+chunk, nid))
        if exp%20000==0:
            print(label,'exp',exp,'states',len(nodes),'best_coord',best_coord,'seen',len(seen),'sec',round(time.perf_counter()-t0,1), flush=True)
    print(label,'FAILED/TIMEOUT exp',exp,'best_coord',best_coord,'seen',len(seen),'sec',round(time.perf_counter()-t0,1))
    return None,None,exp
if __name__=='__main__':
    base=Engine(copy.deepcopy(P.IR), ResourceManager(P.IR, P.IR_PATH.parent)); base._invoke_special_entry(0x7E)
    for _ in range(400):
        M.mg_step(base,set())
        if base._mg21_state().get('bank14',{}).get('phase')=='play': break
    res=search(base, max_exp=int(sys.argv[1]) if len(sys.argv)>1 else 120000, chunk=4, label='start')
    if res[0]:
        (ROOT/'output/phase-68/scratch/b14_plan.json').write_text(json.dumps({'actions':res[0]}))
        print('saved',len(res[0]))
