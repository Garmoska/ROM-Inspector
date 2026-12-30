"""Fast minigame search helpers (clone + direct minigame tick)."""
import copy, heapq
from game_ir.runtime.engine import Engine, RunTrace, EventLog
BIT = {'right': 1, 'left': 2, 'down': 4, 'up': 8, 'start': 16, 'select': 32, 'b': 64, 'a': 128}
MG_INS = {'op': 'minigame_tick'}

def mg_step(eng, acts):
    raw = 0
    for a in acts:
        raw |= BIT[a]
    eng.set('input_raw', raw)
    if (eng.get('system.script_mode_8e') == 0 and eng.get('scene.loading') == 0
            and eng.get('loader.exit_resume') == 0):
        eng.set('frame', (eng.get('frame') + 1) & 0xFF)
    before = len(eng.events)
    eng._op_minigame_tick(MG_INS)
    eng.tick += 1
    return list(eng.events[before:])

def clone_mg(e):
    n = Engine.__new__(Engine)
    n.__dict__.update(e.__dict__)
    n.vars = dict(e.vars)
    n._mg21_hidden = copy.deepcopy(e._mg21_hidden)
    if hasattr(e, '_mg20_hid_state'):
        n._mg20_hid_state = copy.deepcopy(e._mg20_hid_state)
    n._current_actions = set()
    n._proc_stack = []
    n.ppu_queue = list(getattr(e, 'ppu_queue', []))
    n.events = EventLog()
    n.trace = RunTrace()
    return n
