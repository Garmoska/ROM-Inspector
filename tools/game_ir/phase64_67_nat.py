"""Natural-input gameplay harness: routes through Room0Session + InputAdapter."""
import copy, json, sys, time
from pathlib import Path
ROOT = Path('C:/Leonov/ROM-Inspector-git')
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'tools/game_ir'))
from game_ir.presentation import Room0Session
from game_ir.presentation.savegame import (SaveManager, build_save_payload,
                                           restore_engine_from_save)
import phase64_67_fastmove as F
import phase64_67_nav as nav

IR_PATH = ROOT / 'release/game_ir_0_22_2/game_ir.json'
IR_DATA = F.IR
STARS = json.loads((ROOT / 'output/phase-56-59/star_inventory.json').read_text())['entries']
WORLD_STARS = [e for e in STARS if e['source'] == 'world']
ROOM_STARS = {}
for e in WORLD_STARS:
    ROOM_STARS.setdefault(e['room_id'], []).append(e)

class Runner:
    def __init__(self, ir_path=IR_PATH, key_bindings=None):
        self.session = Room0Session(str(ir_path), key_bindings={} if key_bindings is None else key_bindings)
        self.ad = self.session.input_adapter
        self.eng = self.session.engine
        self.windows = []      # compressed route: [start_tick, end_tick, actions list]
        self.held = set()
        self.tick = 0
        self.log = []          # event summaries
        self.segments = []     # save/load boundaries etc
        self.dialogs_seen = []
        self._last_dialog = None

    # -- low level ------------------------------------------------------
    def step_raw(self, acts):
        acts = set(acts)
        for a in list(self.held):
            if a not in acts:
                self.ad.on_action_up(a, source='route')
                self.held.discard(a)
        for a in acts:
            if a not in self.held:
                self.ad.on_action_down(a, source='route')
                self.held.add(a)
        tr = self.session.step(self.ad.sample_actions())
        self.tick += 1
        self._record_window(acts)
        self._scan_events(tr)
        return tr

    def _record_window(self, acts):
        key = tuple(sorted(acts))
        if self.windows and self.windows[-1][2] == key and self.windows[-1][1] == self.tick - 1:
            self.windows[-1][1] = self.tick
        else:
            self.windows.append([self.tick, self.tick, key])

    def _scan_events(self, tr):
        for ev in tr.events:
            if ev.get('type') == 'emit':
                name = ev.get('event'); vals = ev.get('values') or {}
                if name in ('f004.start', 'f004.exit', 'game.over', 'player.respawn',
                            'player.mode_changed', 'scene.room_loaded', 'scene.transition'):
                    if name == 'player.mode_changed':
                        continue
                    self.log.append({'tick': self.tick, 'event': name, 'values': vals})
                elif name in ('object.picked_up', 'item.used', 'dialogue.closed'):
                    self.log.append({'tick': self.tick, 'event': name, 'values': vals})
            elif ev.get('type') == 'music' and ev.get('event') == 'music.request':
                self.log.append({'tick': self.tick, 'event': 'music', 'music_id': ev.get('music_id')})
        did = int(self.eng.vars.get('dialog.mode', 0))
        if did and self._last_dialog is None:
            self.dialogs_seen.append({'tick': self.tick, 'id': int(self.eng.get('dialog.id'))})
        self._last_dialog = did if did else None

    @property
    def room(self):
        return int(self.eng.vars['scene.room_id'])

    def events_since(self, tick):
        return [e for e in self.log if e['tick'] > tick]

    def close_dialogs(self, max_presses=20):
        n = 0
        while int(self.eng.vars.get('dialog.mode', 0)) != 0 and n < max_presses:
            self.step_raw({'a'})
            self.step_raw(set())
            n += 1
        return n


    def _resolve_blocking(self, max_ticks=500):
        """Resolve dialogs / room loading / death-respawn without forcing idle."""
        for _ in range(max_ticks):
            if int(self.eng.vars.get('dialog.mode', 0)) != 0:
                self.close_dialogs(); continue
            if int(self.eng.vars.get('scene.loading', 0)) != 0:
                self.step_raw(set()); continue
            if int(self.eng.vars.get('player.mode', 0)) != 0:
                self.step_raw(set()); continue
            break
        return self.eng

    def settle(self, max_ticks=260):
        """Wait out loading, dialogs, and stabilise to grounded idle state."""
        for _ in range(max_ticks):
            if int(self.eng.vars.get('dialog.mode', 0)) != 0:
                self.close_dialogs()
                continue
            if int(self.eng.vars.get('scene.loading', 0)) != 0:
                self.step_raw(set()); continue
            if int(self.eng.vars.get('player.mode', 0)) != 0:
                self.step_raw(set()); continue
            if not int(self.eng.vars.get('player.grounded', 0)):
                self.step_raw(set()); continue
            st = int(self.eng.vars.get('player.anim_state', 0))
            if st != 0:
                self.step_raw(set()); continue
            if int(self.eng.vars.get('queue.f2', 0)) != 0:
                self.step_raw(set()); continue
            break
        return self.eng

    def fast(self):
        return F.FastPlayer(self.eng.vars, self.room)

    # -- execution of planned actions --------------------------------
    def execute(self, actions, *, check_goal=None, allow_script_sync=True, max_ticks=None):
        """Feed planned per-tick action sets through InputAdapter."""
        done = 0
        for act in actions:
            if int(self.eng.vars.get('dialog.mode', 0)) != 0:
                self.close_dialogs()
            self.step_raw(act)
            done += 1
            if int(self.eng.vars.get('scene.loading', 0)) != 0:
                # wait out loading
                for _ in range(30):
                    if int(self.eng.vars.get('scene.loading', 0)) == 0:
                        break
                    tr = self.step_raw(set())
                    self._scan_events(tr)
                if allow_script_sync:
                    return done, 'loading'
            if int(self.eng.vars.get('player.life_count', 2)) != 2 or int(self.eng.vars.get('player.mode', 0)) != 0:
                return done, 'death'
            if check_goal is not None and check_goal():
                return done, 'goal'
        return done, 'end'

    # -- navigation helpers --------------------------------------------
    def plan_and_go(self, goal_fn, h_fn, *, max_nodes=80000, weight=1.35, macros=None,
                    label='', max_attempts=6, verify_goal=None, forbid=None,
                    planner=None, max_expansions=60000, after_goal=None, post_goal=None):
        """Plan in FastPlayer from current real state, execute, replan on divergence."""
        for attempt in range(max_attempts):
            self._resolve_blocking()
            start_room = self.room
            fp = self.fast()
            if forbid is None:
                forbid = self.room_forbid()
            mode = planner or getattr(self, '_planner', 'bfs')
            if mode == 'global':
                acts = nav.bfs_global_plan(fp, goal_fn, forbid=forbid,
                                           max_expansions=max_expansions,
                                           post_goal=post_goal)
            elif mode == 'bfs':
                acts = nav.bfs_plan(fp, goal_fn, forbid=forbid, max_expansions=max_expansions, post_goal=post_goal)
                if acts is None:
                    acts = nav.plan(fp, goal_fn, h_fn, max_nodes=min(max_nodes, 30000), weight=weight, macros=macros, forbid=forbid)
            else:
                acts = nav.plan(fp, goal_fn, h_fn, max_nodes=max_nodes, weight=weight, macros=macros, forbid=forbid)
            if acts is not None and after_goal is not None:
                endst = nav.replay(fp, acts)
                extra = after_goal(endst)
                if extra:
                    acts = list(acts) + list(extra)
            if acts is None:
                return False, {'reason': 'no_plan', 'label': label, 'attempt': attempt,
                               'room': start_room, 'pos': (fp.wx, fp.sy)}
            # execute with divergence tracking against fast sim
            sim = fp.copy()
            reason = 'end'
            for i, act in enumerate(acts):
                if int(self.eng.vars.get('dialog.mode', 0)) != 0:
                    self.close_dialogs()
                self.step_raw(act)
                try:
                    ex = sim.step(act)
                except F.Stuck:
                    ex = 'stuck'
                if int(self.eng.vars.get('scene.loading', 0)) != 0:
                    reason = 'loading'; break
                if int(self.eng.vars.get('player.mode', 0)) != 0 or int(self.eng.vars.get('player.life_count', 2)) != 2:
                    reason = 'death'; break
                # divergence check
                v = self.eng.vars
                if (abs(int(v['player.world_x']) - sim.wx) > 1 or
                        int(v['player.screen_y']) != sim.sy or
                        int(v['player.anim_state']) != sim.astate):
                    reason = 'diverged'; break
                if goal_fn(sim) and i == len(acts) - 1:
                    reason = 'goal'; break
            if reason in ('loading', 'death'):
                # let load/death resolve via settle; report
                if reason == 'death':
                    self.settle(400)
                else:
                    for _ in range(30):
                        if int(self.eng.vars.get('scene.loading', 0)) == 0:
                            break
                        self.step_raw(set())
                self.settle()
                if verify_goal and verify_goal():
                    return True, {'label': label, 'reason': reason, 'ticks': self.tick}
                if reason == 'death':
                    return False, {'label': label, 'reason': reason}
                continue
            if verify_goal is not None:
                ok = bool(verify_goal())
            else:
                ok = bool(goal_fn(sim))
            if ok:
                return True, {'label': label, 'reason': reason, 'attempt': attempt, 'ticks': self.tick}
            # if we diverged / ended without goal, loop replans from real state
        return False, {'label': label, 'reason': 'failed_attempts', 'room': self.room}

    def room_forbid(self):
        def f(p):
            if p.rid == 0x0E:
                # ROM $AE0B trigger: meter full when 0<=1300-wx<3 and 136<sy<=216
                if 1298 <= p.wx <= 1300 and 137 <= p.sy <= 216:
                    return True
            return False
        return f

    def collect_star(self, ent, **kw):
        """Plan and collect one world star entry."""
        rid = ent['room_id']
        if self.room != rid:
            return False, {'reason': 'wrong_room', 'room': self.room, 'need': rid}
        fv = ent['flag_var']; fm = ent['flag_bit_mask']
        def goal_eng():
            return not (int(self.eng.get(fv)) & fm)
        def goal(p):
            return nav.star_goal(ent['world_x'], ent['y'])(p)
        def h(p):
            return nav.star_h(ent['world_x'], ent['y'])(p)
        forbid = self.room_forbid()
        cache = {}
        def _land(st):
            key = (st.wx // 4, st.sy // 2, st.vy // 12, st.grounded, st.astate, st.aindex, st.frame & 3)
            if key in cache:
                return cache[key]
            if st.grounded and st.astate == 0 and st.sy < 190:
                res = []
            else:
                res = nav.bfs_plan(st, lambda q: q.grounded and q.astate == 0 and q.sy < 190,
                                   forbid=forbid, max_expansions=12000)
            cache[key] = res
            return res
        ok, info = self.plan_and_go(goal, h, label=f"star r{rid} idx{ent.get('table_index')}",
                                    verify_goal=goal_eng, post_goal=_land, **kw)
        info['star'] = {'room_id': rid, 'world_x': ent['world_x'], 'y': ent['y'],
                        'flag': fv, 'mask': fm, 'table_index': ent.get('table_index')}
        return ok, info

    def pickup_ready_goal(self, obj_x, obj_y):
        def goal(p):
            if not p.grounded:
                return False
            dx = (obj_x - p.wx + 0x18) & 0xFFFF
            dy = (obj_y - p.sy) & 0xFF
            return dx < 0x20 and dy >= 0xE0 and p.astate in (0, 1, 2)
        def h(p):
            dx = (obj_x - p.wx + 0x18) & 0xFFFF
            if dx >= 0x8000: dx = 0x10000 - dx
            # want dx in [0,31] -> wx near obj_x+24
            tx = obj_x + 24
            ddx = abs(p.wx - tx)
            # want sy in [obj_y+1, obj_y+32]
            best = 999
            for sy in range((obj_y + 1) & 0xFF, (obj_y + 33) & 0xFF):
                d = ((sy - p.sy + 128) & 0xFF) - 128
                if abs(d) < abs(best): best = d
            return ddx / 2.0 + abs(best) / 1.5
        return goal, h

    def pickup_object(self, obj_x, obj_y, record_index, active_var=None, **kw):
        """Plan to a B-pressable spot, press B and let the world-object pickup hook fire."""
        self.settle()
        active_var = active_var or f't13.record_{record_index:02d}_active'
        if int(self.eng.get(active_var)) == 0:
            return True, {'already_inactive': True, 'record': record_index}
        goal, h = self.pickup_ready_goal(obj_x, obj_y)
        ok, info = self.plan_and_go(goal, h, label=f'pickup_ready_rec{record_index}', **kw)
        if not ok:
            return False, info
        self.settle()
        # press B (fresh press) then wait in place until pickup happens (state16->17)
        before = int(self.eng.get(active_var))
        self.step_raw({'b'})
        self.step_raw(set())
        for _ in range(80):
            if int(self.eng.get(active_var)) == 0:
                break
            self.step_raw(set())
        ok = int(self.eng.get(active_var)) == 0
        self.settle()
        info.update({'record': record_index, 'picked': ok, 'before': before,
                     'after': int(self.eng.get(active_var))})
        return ok, info


    def exit_goal(self, side, wx_min=None, wx_max=None, exit_target=None):
        if side == 'top':
            def g(p):
                if p.sy < 0x1C and not (p.astate in (3, 4, 5) and p.sy >= 0x14):
                    ok = True
                else:
                    ok = False
                if not ok: return False
                if wx_min is not None and p.wx < wx_min: return False
                if wx_max is not None and p.wx > wx_max: return False
                if exit_target is not None:
                    recs = p.exits.get('top') or []
                    for r in recs:
                        if r['threshold'] >= p.wx:
                            return r['target_room'] == exit_target
                    return False
                return True
        else:
            def g(p):
                if p.sy >= 0xBE:
                    ok = True
                else:
                    ok = False
                if not ok: return False
                if wx_min is not None and p.wx < wx_min: return False
                if wx_max is not None and p.wx > wx_max: return False
                if exit_target is not None:
                    recs = p.exits.get('bottom') or []
                    for r in recs:
                        if r['threshold'] >= p.wx:
                            return r['target_room'] == exit_target
                    return False
                return True
        return g

    def exit_h(self, side, wx_target=0):
        def h(p):
            if side == 'top':
                return max(0.0, wx_target - p.wx) / 2.0 + p.sy / 1.5
            else:
                return abs(p.wx - wx_target) / 2.0 + (192 - p.sy) / 1.5
        return h

    def take_exit(self, side, *, wx_min=None, wx_max=None, exit_target=None,
                  wx_target=None, **kw):
        """Plan to and perform an exit-list transition, then settle loading."""
        self.settle()
        if wx_target is None:
            wx_target = wx_min if wx_min is not None else (wx_max if wx_max is not None else None)
            if wx_target is None:
                wx_target = 64 if side == 'top' else 0
        goal = self.exit_goal(side, wx_min=wx_min, wx_max=wx_max, exit_target=exit_target)
        h = self.exit_h(side, wx_target)
        start_room = self.room
        ok, info = self.plan_and_go(goal, h, label=f'exit_{side}_{start_room:02x}',
                                    verify_goal=lambda: self.room != start_room, **kw)
        if not ok:
            return False, info
        # the planned last tick triggered the exit; wait for load and room resume
        for _ in range(40):
            if int(self.eng.vars.get('scene.loading', 0)) == 0:
                break
            self.step_raw(set())
        arrived = self.room
        self.settle()
        if self.room != arrived:
            info.update({'from_room': start_room, 'to_room': arrived,
                         'bounced_to': self.room, 'tick': self.tick})
            return False, info
        info.update({'from_room': start_room, 'to_room': self.room,
                     'wx': int(self.eng.get('player.world_x')),
                     'sy': int(self.eng.get('player.screen_y')),
                     'tick': self.tick})
        return True, info

    # -- save / load -----------------------------------------------------
    def save(self, sm, tag=''):
        payload = sm.save(self.eng, IR_PATH)
        self.segments.append({'tick': self.tick, 'action': 'save', 'tag': tag,
                              'room': self.room, 'score': int(self.eng.get('score')),
                              'stars_left': int(self.eng.get('secret.popup_value'))})
        return payload

    def load(self, sm):
        payload = sm.load(IR_DATA, IR_PATH)
        restored = restore_engine_from_save(payload, self.session.ir_data, self.session.resources)
        self.session.engine = restored
        self.eng = restored
        self.session.scheduler.reset()
        self.tick = int(restored.tick)
        self.segments.append({'tick': self.tick, 'action': 'load', 'room': self.room,
                              'score': int(self.eng.get('score')),
                              'stars_left': int(self.eng.get('secret.popup_value'))})
        self.ad.clear(); self.held.clear()
        return payload

    def snapshot_summary(self):
        e = self.eng
        return {
            'tick': self.tick, 'room': self.room, 'room_hex': f"0x{self.room:02X}",
            'world_x': int(e.get('player.world_x')), 'screen_y': int(e.get('player.screen_y')),
            'score': int(e.get('score')), 'stars_left': int(e.get('secret.popup_value')),
            'stars_collected': 250 - int(e.get('secret.popup_value')),
            'life_count': int(e.get('player.life_count')),
            'queue_b': [int(e.get(f'queue.b{i}')) for i in range(4)],
            'queue_a': [int(e.get(f'queue.a{i}')) for i in range(4)],
            'flags': {k: int(v) for k, v in e.vars.items()
                      if (k.startswith('item.flag_') or k.startswith('script.handler_') or k.startswith('progress.visited_flag'))
                      and int(v) != 0},
            'dialogs_seen': list(self.dialogs_seen),
        }

    def route_json(self):
        return {
            'classification': 'natural_controller_input_only',
            'input_architecture': 'Room0Session + InputAdapter (key_bindings={} with controller action sources)',
            'ticks': self.tick,
            'windows': [{'start_tick': w[0], 'end_tick': w[1], 'actions': list(w[2])} for w in self.windows],
            'events': self.log,
            'segments': self.segments,
        }
