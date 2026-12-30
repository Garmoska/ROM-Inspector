import sys, copy, json, time
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src'))
from game_ir.presentation import Room0Session
IR_PATH=ROOT/'release/game_ir_0_22_2/game_ir.json'
ACTS=[set(),{'right'},{'left'},{'up'},{'down'},{'right','up'},{'right','down'},{'left','up'},{'left','down'}]
def make_session():
    s=Room0Session(str(IR_PATH),key_bindings={}); return s
def step(s,acts):
    ad=s.input_adapter
    for a in list(ad.held_actions()):
        if a not in acts: ad.on_action_up(a,source='ctl')
    for a in acts:
        if a not in ad.held_actions(): ad.on_action_down(a,source='ctl')
    return s.step(ad.sample_actions())
def clone_engine(e):
    n=e.__class__.__new__(e.__class__)
    n.__dict__.update(e.__dict__)
    n.vars=dict(e.vars)
    n._mg21_hidden=copy.deepcopy(e._mg21_hidden)
    if hasattr(e,'_mg20_hid_state'): n._mg20_hid_state=copy.deepcopy(e._mg20_hid_state)
    n._current_actions=set(); n._proc_stack=[]; n.ppu_queue=list(getattr(e,'ppu_queue',[]))
    from game_ir.runtime.event_log import EventLog
    from game_ir.runtime.engine import RunTrace
    n.events=EventLog(); n.trace=RunTrace(); return n
def mg_step(eng, acts):
    from game_ir.runtime.engine import TickTrace
    raw=0
    bit={'right':1,'left':2,'down':4,'up':8,'start':16,'select':32,'b':64,'a':128}
    for a in acts: raw|=bit[a]
    eng.set('input_raw',raw)
    if eng.get('system.script_mode_8e')==0 and eng.get('scene.loading')==0 and eng.get('loader.exit_resume')==0:
        eng.set('frame',(eng.get('frame')+1)&0xFF)
    eng._op_minigame_tick({'op':'minigame_tick'}); eng.tick+=1
# --- bank 9 ---
s=make_session(); s.engine._invoke_special_entry(0x7B); t=0
while s.engine.get('mg.active')!=0 and t<6000:
    st=s.engine._mg21_state().get('bank9',{})
    acts={'left'} if st.get('phase')=='play' else set()
    step(s,acts); t+=1
print('BANK9 t',t,'active',s.engine.get('mg.active'),'res',s.engine.get('mg.result'),'room',hex(s.engine.get('scene.room_id')))
# --- bank 13 ---
plan=json.load(open(ROOT/'output/phase-68/scratch/b13_plan.json'))['actions']
s=make_session(); s.engine._invoke_special_entry(0x7D); t=0
for a in plan:
    if s.engine.get('mg.active')==0: break
    step(s,set(a)); t+=1
print('BANK13 t',t,'active',s.engine.get('mg.active'),'res',s.engine.get('mg.result'),'room',hex(s.engine.get('scene.room_id')))
# --- bank 10 ---
STARS=[(448,176),(448,80),(520,42),(768,176),(896,100),(1072,80),(1216,160),(1344,74),(1544,160),(1648,74)]
def avail(e,i):
    g=26 if i<6 else 27; bit=(4<<i) if i<6 else (1<<(i-6))
    return bool(e.get(f'secret.flag_byte{g}') & bit)
def bubbles(e):
    out=[]
    for i in range(12):
        a=0x0517+4*i; x=e._cget(a)
        if x: out.append((i,x,e._cget(a+1)))
    return out
def b10_policy(e):
    mc=e.get('scroll.map_col')&0xFF; sx=e.get('player.screen_x')&0xFF; sy=e.get('player.screen_y')&0xFF
    if mc<=0x08: return {'right','a'}
    bs=bubbles(e)
    if bs:
        def key(b):
            dy=(b[2]-sy)&0xFF
            return dy if dy<0x40 else 1000+dy
        b=min(bs,key=key); acts=set()
        if b[1]>sx+1: acts.add('right')
        elif b[1]<sx-1: acts.add('left')
    else: acts={'left'}
    acts.add('a'); return acts
s=make_session(); s.engine._invoke_special_entry(0x7F); t=0; ending_t=None
while s.engine.get('mg.active')!=0 and t<12000:
    ph=s.engine._mg21_state().get('bank10',{}).get('phase')
    if ph=='ending' and ending_t is None: ending_t=t
    acts=b10_policy(s.engine) if ph=='play' else set()
    step(s,acts); t+=1
print('BANK10 t',t,'ending_dur',(t-ending_t) if ending_t else None,'active',s.engine.get('mg.active'),'res',s.engine.get('mg.result'),'room',hex(s.engine.get('scene.room_id')),'stars',sum(1 for i in range(10) if not avail(s.engine,i)))
# --- bank 14 MPC ---
sys.path.insert(0,str(ROOT/'output/phase-68/scratch'))
import plan_b14 as P, mpc_b14 as C
ROUTE=json.load(open(ROOT/'output/phase-68/scratch/b14_route_8.json'))['points']
STAR_WY=[a-192 for a in P.STAR_ABS]; STAR_X=P.STAR_X
def wpos(e):
    mc=e._cget(0x4E); b8=e._cget(0x3B8); fine=e._cget(0x0F)&7; a2=e._cget(0xA2); a3=e._cget(0xA3)
    return a2, 32*(mc-6)+8*(b8&3)+fine+a3, 32*(mc-6)+8*(b8&3)+fine
def wps_build():
    wps=[]; stars=set((STAR_X[i],STAR_WY[i]) for i in range(10))
    for idx,p in enumerate(ROUTE):
        if idx%4==0 or (p[0],p[1]) in stars: wps.append((p[0],p[1],(p[0],p[1]) in stars))
    return wps
def mpc_action(e,tx,ty,H=12):
    best_ai=0; best=-1e18
    for ai,acts in enumerate(ACTS):
        c=clone_engine(e); ok=True
        for _ in range(H):
            mg_step(c,acts)
            if c.get('mg.active')==0 or c._mg21_state().get('bank14',{}).get('phase') in ('f004_wait','mode_done'): ok=False; break
        if not ok: continue
        x,wy,_=wpos(c); d2=(tx-x)**2+(ty-wy)**2
        pen=(5000 if c._cget(0x8A) else 0)+(c.get('player.life_count') or 0)*200
        sc=-d2-pen
        if sc>best: best=sc; best_ai=ai
    return best_ai
wps=wps_build()
s=make_session(); s.engine._invoke_special_entry(0x7E); t=0; wi=0; t0=time.perf_counter()
while t<12000:
    e=s.engine; ph=e._mg21_state().get('bank14',{}).get('phase')
    if ph=='completion': break
    if e.get('mg.active')==0: break
    x,wy,_=wpos(e); mc=e._cget(0x4E)
    if mc>=0x8B: acts={'down'}
    else:
        while wi<len(wps)-1:
            tx,ty,isstar=wps[wi]
            if (tx-x)**2+(ty-wy)**2<=144:
                if isstar:
                    si=[i for i in range(10) if abs(STAR_X[i]-tx)<2 and abs(STAR_WY[i]-ty)<2]
                    if si and (e.get('secret.flag_byte%d'%(30+si[0]//8)) & (1<<(si[0]%8))): break
                wi+=1
            else: break
        tx,ty,isstar=wps[wi]
        if isstar:
            si=[i for i in range(10) if abs(STAR_X[i]-tx)<2 and abs(STAR_WY[i]-ty)<2]
            if si and (e.get('secret.flag_byte%d'%(30+si[0]//8)) & (1<<(si[0]%8))): tx,ty=STAR_X[si[0]],STAR_WY[si[0]]
        acts=ACTS[mpc_action(e,tx,ty)]
    for _ in range(3):
        step(s,acts); t+=1
        if s.engine.get('mg.active')==0 or s.engine._mg21_state().get('bank14',{}).get('phase') in ('f004_wait','mode_done','completion'): break
print('BANK14 t',t,'phase',s.engine._mg21_state().get('bank14',{}).get('phase'),'active',s.engine.get('mg.active'),'res',s.engine.get('mg.result'),'room',hex(s.engine.get('scene.room_id')),'stars',sum(1 for i in range(10) if not (s.engine.get('secret.flag_byte%d'%(30+i//8)) & (1<<(i%8)))),'sec',round(time.perf_counter()-t0,1))
# continue completion cutscene to active 0
while s.engine.get('mg.active')!=0 and t<16000:
    step(s,set()); t+=1
print('BANK14 final t',t,'active',s.engine.get('mg.active'),'res',s.engine.get('mg.result'),'room',hex(s.engine.get('scene.room_id')))
