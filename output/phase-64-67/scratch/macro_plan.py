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
        if hasattr(e,k): setattr(n,k,copy.deepcopy(getattr(e,k)))
    for k in MUT_LIST:
        if hasattr(e,k): setattr(n,k,list(getattr(e,k)))
    n._current_actions=set()
    if getattr(e,'_audio_core',None) is not None:
        n._audio_core=copy.copy(e._audio_core)
        n._audio_core.state=list(e._audio_core.state)
    n.events=EventLog(); n.trace=RunTrace()
    return n
def pstep(e, acts):
    e._current_actions=acts
    e.tick+=1
    if e._v23 and e.get('dialog.mode')!=0:
        e._dialogue_modal_tick()
    else:
        try: e.run_steps(e.tick_steps)
        except _ReturnProc: pass
# macros: (name, list of action sets per tick)
def mac(name, n=3, first=None, rest=None):
    return (name, [first or rest or frozenset()] + [rest or frozenset()]*(n-1))
MACROS=[
    mac('L',3,rest=frozenset({'left'})),
    mac('R',3,rest=frozenset({'right'})),
    mac('W',3,rest=frozenset()),
    mac('JL',3,first=frozenset({'left','a'}),rest=frozenset({'left'})),
    mac('JR',3,first=frozenset({'right','a'}),rest=frozenset({'right'})),
    mac('J',3,first=frozenset({'a'}),rest=frozenset()),
]
def qkey(e):
    v=e.vars
    wx=v['player.world_x']; sy=v['player.screen_y']; vy=v['player.vel_y']
    return (wx//4, sy//2, vy//12, v['player.grounded'], v['player.anim_state'] if v['player.anim_state']<16 else 16,
            v['scene.room_id'], (v.get('secret.popup_value',0), v.get('t13.record_09_active',1)))

def search(start, goal, hfn=None, max_nodes=30000, w=1.5, extra_key=None):
    t0=time.perf_counter()
    cnt=1; exp=0
    h0=hfn(start) if hfn else 0
    pq=[(h0*w,0,0,start)]
    parents={0:(None,[])}
    def K(e):
        k=qkey(e)
        if extra_key: k=k+(extra_key(e),)
        return k
    seen={K(start):0}
    while pq:
        f,g,idx,e=heapq.heappop(pq)
        exp+=1
        if goal(e):
            acts=[]; cur=idx
            while parents[cur][0] is not None:
                p,ms=parents[cur]; acts=ms+acts; cur=p
            return e,acts,{'exp':exp,'nodes':cnt,'sec':round(time.perf_counter()-t0,2),'steps':len(acts)}
        if exp>max_nodes: break
        for name,ms in MACROS:
            c=clone(e)
            for a in ms: pstep(c,a)
            k=K(c)
            ng=g+1
            if k in seen and seen[k]<=ng: continue
            seen[k]=ng; cnt+=1
            parents[cnt]=(idx,ms)
            h=hfn(c) if hfn else 0
            heapq.heappush(pq,(ng+h*w,ng,cnt,c))
    return None,None,{'exp':exp,'nodes':cnt,'sec':round(time.perf_counter()-t0,2)}
