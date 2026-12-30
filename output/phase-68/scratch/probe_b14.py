import sys, copy, json
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src'))
from game_ir.loader import load_game_ir
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
IR_PATH=ROOT/'release/game_ir_0_22_2/game_ir.json'; IR=load_game_ir(IR_PATH).data
def new(): return Engine(copy.deepcopy(IR), ResourceManager(IR, IR_PATH.parent))

# simple trace with per-tick control
def run(fn, max_ticks=12000, log_every=500, label=''):
    e=new(); e._invoke_special_entry(0x7E)
    for t in range(max_ticks):
        acts=fn(t,e)
        if e.get('mg.active')==0:
            print(label,'END',t,'res',e.get('mg.result'),'room',hex(e.get('scene.room_id'))); return e
        before=len(e.events)
        e.step(acts)
        for ev in e.events[before:]:
            if ev.get('type')=='emit' and ev.get('event') in ('minigame.bank14.hidden_secret','minigame.bank14.life_lost','minigame.bank14.respawn','minigame.bank14.mode_8a_start','minigame.bank14.special_completion_start','minigame.bank14.exit2','minigame.bank14.exit3','minigame.result','f004.start'):
                print(' ',t,ev.get('event'),ev.get('values'))
        if t%log_every==0:
            print(label,t,'phase',e._mg21_state().get('bank14',{}).get('phase'),'mc',hex(e._cget(0x4E)),'fine',hex(e._cget(0x0F)),'colcnt',e._cget(0x3B8),'A2',hex(e._cget(0xA2)),'A3',hex(e._cget(0xA3)),'res',hex(e._cget(0x9B)),'8A',e._cget(0x8A),'lives',e.get('player.life_count'))
    print(label,'TIMEOUT',max_ticks,'phase',e._mg21_state().get('bank14'))
    return e

# hold right
run(lambda t,e: {'right'}, max_ticks=4000, label='right')
