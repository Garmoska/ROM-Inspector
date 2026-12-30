import sys, copy, json
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git')
sys.path.insert(0,str(ROOT/'src'))
from game_ir.loader import load_game_ir
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
IR_PATH=ROOT/'release/game_ir_0_22_2/game_ir.json'
IR=load_game_ir(IR_PATH).data

def engine():
    return Engine(copy.deepcopy(IR), ResourceManager(IR, IR_PATH.parent))

def probe(bank_entry, input_fn, max_ticks=15000, label=''):
    e=engine()
    assert e._invoke_special_entry(bank_entry)
    res=None; events=[]
    for t in range(max_ticks):
        acts=set(input_fn(t,e))
        if e.get('mg.active')==0:
            res=e.get('mg.result'); break
        before=len(e.events)
        e.step(acts)
        for ev in e.events[before:]:
            if ev.get('type')=='emit' and ev.get('event') in ('minigame.result','minigame.start','f004.start','game.over','ending.ready'):
                events.append((t,ev.get('event'),ev.get('values')))
        if e.get('dialog.mode'):
            events.append((t,'dialog',e.get('dialog.id')))
            break
        if e.get('mg.active')==0:
            res=e.get('mg.result'); break
    st=e._mg21_state()
    print(label or bank_entry, 'ticks',t,'active',e.get('mg.active'),'res',res,'room',hex(e.get('scene.room_id')),
          'bankstate', json.dumps({k:v for k,v in st.items() if k in ('bank9','bank10','bank13','bank14')})[:400], 'events', events[:10])

# bank 9: hold left
probe(0x7B, lambda t,e: {'left'} if t>400 else set(), 6000, 'b9 left')
