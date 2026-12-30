import json,sys,copy,time,heapq
sys.path.insert(0,'C:/Leonov/ROM-Inspector-git/src')
from game_ir.loader import load_game_ir
from game_ir.systems.resources import ResourceManager
from game_ir.runtime.engine import Engine, _ReturnProc, RunTrace
from game_ir.runtime.event_log import EventLog

IR='C:/Leonov/ROM-Inspector-git/release/game_ir_0_22_1/game_ir.json'
D=load_game_ir(IR).data
RES=ResourceManager(D,'C:/Leonov/ROM-Inspector-git/release/game_ir_0_22_1')

MUT_DICT={'vars','_mg_saved_world','_mg21_hidden','_mg_ctx','_mg22_ramcache','_mg20_tabcache','_mg20_romcache'}
MUT_LIST={'ppu_queue','_proc_stack'}
def clone(e):
    n=Engine.__new__(Engine)
    n.__dict__.update(e.__dict__)
    for k in MUT_DICT:
        if hasattr(e,k):
            setattr(n,k,copy.deepcopy(getattr(e,k)))
    for k in MUT_LIST:
        if hasattr(e,k):
            setattr(n,k,list(getattr(e,k)))
    n._current_actions=set()
    if hasattr(e,'_audio_core') and e._audio_core is not None:
        n._audio_core=copy.deepcopy(e._audio_core)
    n.events=EventLog()
    n.trace=RunTrace()
    return n

def pstep(e, acts):
    e._current_actions=acts
    e.tick+=1
    if e._v23 and e.get('dialog.mode')!=0:
        e._dialogue_modal_tick()
    else:
        try: e.run_steps(e.tick_steps)
        except _ReturnProc: pass

ACTIONS=[frozenset(),frozenset({'left'}),frozenset({'right'}),frozenset({'left','a'}),frozenset({'right','a'}),frozenset({'a'})]

def key(e):
    v=e.vars
    return (v['player.world_x'], v['player.screen_y'], v['player.vel_y'], v['player.grounded'],
            v['player.anim_state'], v['player.anim_index'], v.get('dir.request',0), v.get('dir.active',0),
            v.get('accel',0), v['scene.room_id'])

def astar(start, goal, max_nodes=200000, verbose=False):
    # goal(e, events) -> bool; returns (engine, actions_list, stats)
    t0=time.perf_counter()
    goals=goal
    best_key=key(start)
    pq=[(0,0,0,start)]
    seen={best_key:0}
    parents={0:None}
    acts_of={}
    nodes={0:(start,None)}
    cnt=1; exp=0
    while pq:
        f,g,idx,e=heapq.heappop(pq)
        exp+=1
        cur=idx
        # reconstruct on goal
        if goals(e):
            # reconstruct
            out=[]
            while parents[cur] is not None:
                out.append(acts_of[cur]); cur=parents[cur]
            out.reverse()
            return e,out,{'exp':exp,'nodes':cnt,'sec':time.perf_counter()-t0}
        if exp>max_nodes:
            break
        for ai,a in enumerate(ACTIONS):
            c=clone(e)
            pstep(c,a)
            k=key(c)
            if k in seen and seen[k]<=g+1: continue
            seen[k]=g+1
            cnt+=1
            parents[cnt]=idx
            acts_of[cnt]=a
            # heuristic: max(0, (goal_dx)/2.5 ...)
            h=goals.h(c) if hasattr(goals,'h') else 0
            heapq.heappush(pq,(g+1+h,g+1,cnt,c))
    return None,None,{'exp':exp,'nodes':cnt,'sec':time.perf_counter()-t0}

if __name__=='__main__':
    e=Engine(copy.deepcopy(D),RES)
    # simulate room load? room 0 initial without loading -> fine? start tick0
    def goal_key(e): return e.vars['t13.record_09_active']==0
    def h_key(e):
        wx=e.vars['player.world_x']; sy=e.vars['player.screen_y']
        return (abs(wx-100)+abs(sy-56))//4
    goal_key.h=h_key
    res,acts,stats=astar(e,goal_key,max_nodes=200000)
    print('key pickup found?',res is not None,stats)
    if res:
        print('final',res.vars['player.world_x'],res.vars['player.screen_y'],'q',[res.vars[f'queue.b{i}'] for i in range(4)],'actions',len(acts))
        # compress
        runs=[]
        for a in acts:
            s='+'.join(sorted(a)) or '.'
            if runs and runs[-1][0]==s: runs[-1][1]+=1
            else: runs.append([s,1])
        print(runs[:40])
