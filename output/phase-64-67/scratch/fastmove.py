"""Lightweight player movement simulator (for search/planning only).

Mirrors the Game IR v0.22.1 player_update / animation_state / scroll /
exit-check semantics on a single room collision map. Room scripts, hazards,
lifts, pickups and minigame code are not simulated; every plan produced with
this simulator is replayed and verified through the real Engine/Room0Session.
"""
import json
from pathlib import Path

REPO = Path('C:/Leonov/ROM-Inspector-git')
IR_DIR = REPO / 'release/game_ir_0_22_2'
IR = json.loads((IR_DIR / 'game_ir.json').read_text(encoding='utf-8'))
ANIM_JSON = json.loads((IR_DIR / 'assets/sprites/animations.json').read_text(encoding='utf-8'))
ANIM = {int(k): v['script'] for k, v in ANIM_JSON['states'].items()}
SPEED = json.loads((IR_DIR / 'assets/metadata/move_speed_table.json').read_text())['values']
TILEMAPS = {t['id']: t for t in IR['resources']['tilemaps']}
SCENES = {s['room_id']: s for s in IR['scenes'] if 'room_id' in s}
_COLL_CACHE = {}


def collision_map(rid):
    if rid in _COLL_CACHE:
        return _COLL_CACHE[rid]
    sc = SCENES[rid]
    tm = TILEMAPS[sc['collision_map_ref']]
    raw = (IR_DIR / tm['collision_path']).read_bytes()
    obj = (raw, tm['width_tiles'], tm['height_tiles'])
    _COLL_CACHE[rid] = obj
    return obj


class Stuck(Exception):
    pass


class FastPlayer:
    __slots__ = ('rid', 'tx_w', 'tx_h', 'coll', 'wx', 'sy', 'vy', 'frac', 'accel',
                 'dir_req', 'dir_act', 'grounded', 'air', 'fall', 'astate', 'adesired',
                 'aindex', 'flip', 'tile', 'frame', 'left', 'right', 'ia', 'mode',
                 'submode', 'invert', 'map_col', 'ring_col', 'fine', 'pending',
                 'width_blocks', 'exits', 'locked', 'time', 'lift_overlap', 'lift_mode', 'lift_pos_y',
                 'loading_left', 'start_coord')

    def __init__(self, v, rid):
        self.rid = rid
        sc = SCENES[rid]
        raw, w, h = collision_map(rid)
        self.coll = raw
        self.tx_w = w
        self.tx_h = h
        self.wx = v.get('player.world_x', 160) & 0xFFFF
        self.sy = v.get('player.screen_y', 176) & 0xFF
        self.vy = v.get('player.vel_y', 15) & 0xFF
        self.frac = v.get('player.frac_x', 0) & 0xFF
        self.accel = v.get('accel', 0) & 0xFF
        self.dir_req = v.get('dir.request', 0) & 0xFF
        self.dir_act = v.get('dir.active', 0) & 0xFF
        self.grounded = v.get('player.grounded', 1) & 0xFF
        self.air = v.get('player.air_frames', 0) & 0xFF
        self.fall = v.get('fall.counter', 0) & 0xFF
        self.astate = v.get('player.anim_state', 0) & 0xFF
        self.adesired = v.get('player.anim_desired', 0) & 0xFF
        self.aindex = v.get('player.anim_index', 0) & 0xFF
        self.flip = v.get('player.anim_flip', 0) & 0xFF
        self.tile = v.get('player.anim_tile', 0) & 0xFF
        self.frame = v.get('frame', 0) & 0xFF
        self.left = v.get('input.left', 0) & 0xFF
        self.right = v.get('input.right', 0) & 0xFF
        self.ia = v.get('input.a', 0) & 0xFF
        self.mode = v.get('player.mode', 0) & 0xFF
        self.submode = v.get('player.submode', 0) & 0xFF
        self.invert = v.get('player.control_invert', 0) & 0xFF
        self.map_col = v.get('scroll.map_col', 0) & 0xFF
        self.ring_col = v.get('scroll.ring_col', 0) & 0xFF
        self.fine = v.get('scroll.fine', 0) & 0xFF
        self.pending = v.get('scroll.pending', 0) & 0xFF
        self.width_blocks = v.get('room.width_blocks', int(sc['load']['width_blocks'])) & 0xFF
        self.locked = v.get('player.lock', 0) & 0xFF
        self.lift_overlap = v.get('script.lift.overlap', 0) & 0xFF
        self.lift_mode = 0
        self.lift_pos_y = 0
        self.time = 0
        self.exits = self._load_exits(sc)
        self.start_coord = int(sc['load'].get('start_coord', 0))
        self.loading_left = 0

    @staticmethod
    def _load_exits(sc):
        out = {}
        for side in ('top', 'bottom'):
            spec = (sc.get('exit_lists') or {}).get(side) or {}
            recs = []
            for r in spec.get('records', []):
                recs.append({
                    'threshold': int(r.get('threshold', 65535)),
                    'target_room': r.get('target_room'),
                    'target_scene': r.get('target_scene'),
                    'special_entry': r.get('special_entry'),
                    'modeled': r.get('modeled', True),
                })
            out[side] = recs
        return out

    def copy(self):
        n = FastPlayer.__new__(FastPlayer)
        for k in self.__slots__:
            setattr(n, k, getattr(self, k))
        return n

    # -- helpers ---------------------------------------------------------
    def _left_x(self):
        return ((((self.map_col - 8) * 4) + (self.ring_col & 3)) * 8 + (self.fine & 7)) & 0xFFFF

    def _solid(self, x, y):
        # collision_pixel with scroll_left=left_x, screen x low byte
        y &= 0xFF
        if y >= 0xC0:
            return 0
        left = self._left_x()
        wx = left + (x & 0xFF)
        tx = wx >> 3
        ty = y >> 3
        if tx < 0 or tx >= self.tx_w or ty < 0 or ty >= self.tx_h:
            return 0
        return 1 if self.coll[ty * self.tx_w + tx] else 0

    def _screen_x(self):
        return (self.wx - self._left_x()) & 0xFF

    def _scroll_apply(self, pending, ring, map_col, fine):
        col_mask, left_mask, left_limit = 7, 31, 8
        width = self.width_blocks
        boundary = 0
        delta = pending - 256 if pending >= 0x80 else pending
        if delta == 0:
            return ring, map_col, fine, 0
        if delta < 0:
            for _ in range(-delta):
                if (fine & col_mask) == 0:
                    if (fine & left_mask) == 0 and map_col == left_limit:
                        pending = 0; boundary = 2; return ring, map_col, fine, boundary
                    ring = (ring - 1) & 0xFF
                    if (ring & 3) == 3:
                        map_col = (map_col - 1) & 0xFF
                        if map_col == 0xFF:
                            map_col = (width - 1) & 0xFF
                fine = (fine - 1) & 0xFF
        else:
            for _ in range(delta):
                if (fine & col_mask) == 0 and map_col == width:
                    pending = 0; boundary = 1; return ring, map_col, fine, boundary
                if (fine & col_mask) == col_mask:
                    ring = (ring + 1) & 0xFF
                    if (ring & 3) == 0:
                        map_col = (map_col + 1) & 0xFF
                        if (map_col - 1) & 0xFF == width:
                            map_col = 0
                fine = (fine + 1) & 0xFF
        return ring, map_col, fine, boundary

    # -- animation -------------------------------------------------------
    def _anim_step(self, depth=0):
        guard = 0
        while True:
            guard += 1
            if guard > 64 or depth > 16:
                raise Stuck('animation loop')
            sc = ANIM.get(self.astate)
            if sc is None:
                raise Stuck('anim state %d missing' % self.astate)
            byte = sc[self.aindex] if self.aindex < len(sc) else 0
            if byte < 0x80:
                self.flip = (byte & 0x40) << 1
                self.tile = byte & 0x3F
                if (self.frame & 3) == 0:
                    self.aindex = (self.aindex + 1) & 0xFF
                break
            arg = (byte - 128) & 0xFF
            self._set_anim_state(arg, depth + 1)
            # outer while continues reading (matches IR while loop)

    def _set_anim_state(self, arg, depth=0):
        self.astate = arg
        self.adesired = arg
        self.aindex = 0
        self._anim_step(depth)

    def _request_anim(self, arg):
        if arg == self.adesired:
            return
        if self.mode != 0:
            if arg == 0 or arg == 10:
                return
            if arg != 7 and arg != 9:
                if self.submode != 0:
                    arg = 8
                elif self.grounded == 0:
                    arg = 6
        self._set_anim_state(arg + 256 if False else arg)

    # -- movement --------------------------------------------------------
    def _horizontal_move(self):
        wx_prev = self.wx
        if self.dir_req == 0 or self.dir_req != self.dir_act:
            self.accel = (self.accel >> 1) & 0xFF
        elif self.accel != 48:
            self.accel = (self.accel + 1) & 0xFF
        step = 0 if self.accel == 0 else (2 if self.accel == 48 else 1)
        speed = SPEED[self.accel]
        down = (self.dir_act & 0x80) != 0
        invert = self.invert != 0
        right = ((not down) != invert)
        if right:
            w = self.frac + speed
            self.frac = w & 0xFF
            hi = (w >> 8) & 0xFF
            self.wx = (self.wx + step + hi) & 0xFFFF
        else:
            w = (self.frac + 256 - speed) & 0xFFFF
            self.frac = w & 0xFF
            borrow = 1 if w < 256 else 0
            self.wx = (self.wx - step - borrow) & 0xFFFF
        return wx_prev

    def _sync_screen(self, wx_prev):
        sx_prev = self._screen_x()
        sx = (self.wx - self._left_x()) & 0xFF
        if sx < 0x10 or sx >= 0xF5:
            self.wx = wx_prev
            sx = (self.wx - self._left_x()) & 0xFF
        return sx

    def _apply_vertical(self):
        if self.vy < 128:
            d = self.vy >> 2
            if self.astate < 3 and self.air < 8:
                d >>= 1
        else:
            v = self.vy - 256
            d = v >> 2  # arithmetic floor
        self.sy = (self.sy + d) & 0xFF
        if self.submode != 0:
            self.air = 1
        else:
            if self.air < 63:
                self.air = (self.air + 1) & 0xFF
            else:
                self.fall = (self.fall + 1) & 0xFF
                if self.fall >= 72:
                    self.fall = 70
                self.air = 63

    def _land(self):
        sx = self._screen_x()
        solid = self._solid(sx - 4, self.sy - 1) or self._solid(sx + 4, self.sy - 1)
        if solid:
            self.sy = (self.sy - 1) & 0xFF
        self.grounded = 1
        self.air = 0
        if self.fall != 0 and self.astate < 21 and self.mode == 0:
            self._request_anim(21)
            self.left = 0; self.right = 0

    def _fine_scroll_correction(self):
        sx = self._screen_x()
        if sx == 128:
            self.pending = 0
        elif sx < 128:
            self.pending = 0xFF if sx == 127 else 0xFE
        else:
            self.pending = 1 if sx == 129 else 2
        # screen_x = screen_x - pending (signed) in IR; actual var updated by sync next tick

    def _landing_stun(self):
        if self.sy >= 4 and self.fall != 0 and self.astate >= 21:
            if (self.frame & 7) == 0:
                self.dir_req = 0
                self.accel = 0
                self.fall = (self.fall - 1) & 0xFF
                if self.fall == 0:
                    self._request_anim(0)


    @classmethod
    def from_room(cls, rid, wx, sy, *, template=None, side=None, rec=None):
        sc = SCENES[rid]
        cfg = sc['load']
        width = int(cfg['width_blocks'])
        # scroll initialization identical to IR scene_load_finalize_scroll
        a = (wx >> 5) & 0xFF
        if 4 <= a <= 131:
            b = (a + 4) & 0xFF
            val = b if b < width else width
            map_col = (val - 8) & 0xFF
        else:
            map_col = 0
        for i in range(1, int(cfg['stream_columns']) + 1):
            if (i & 3) == 0:
                map_col = (map_col + 1) & 0xFF
        ring = int(cfg['ring_init']) & 0xFF
        fine = 0
        col_mask = int(cfg['column_fine_mask'])
        left_mask = int(cfg['left_boundary_fine_mask'])
        left_limit = int(cfg['left_limit_map_col'])
        for _ in range(int(cfg['adjust_iterations'])):
            left = ((((map_col - 8) * 4) + (ring & 3)) * 8 + (fine & 7)) & 0xFFFF
            sx = (wx - left) & 0xFF
            if sx == 0x80:
                delta = 0
            elif sx < 0x80:
                delta = -1 if sx == 0x7F else -2
            else:
                delta = 1 if sx == 0x81 else 2
            sx = (sx - delta) & 0xFF
            # inline scroll apply
            pv = delta & 0xFF
            if delta != 0:
                if delta < 0:
                    for _i in range(-delta):
                        if (fine & col_mask) == 0:
                            if (fine & left_mask) == 0 and map_col == left_limit:
                                break
                            ring = (ring - 1) & 0xFF
                            if (ring & 3) == 3:
                                map_col = (map_col - 1) & 0xFF
                                if map_col == 0xFF:
                                    map_col = (width - 1) & 0xFF
                        fine = (fine - 1) & 0xFF
                else:
                    for _i in range(delta):
                        if (fine & col_mask) == 0 and map_col == width:
                            break
                        if (fine & col_mask) == col_mask:
                            ring = (ring + 1) & 0xFF
                            if (ring & 3) == 0:
                                map_col = (map_col + 1) & 0xFF
                                if ((map_col - 1) & 0xFF) == width:
                                    map_col = 0
                        fine = (fine + 1) & 0xFF
        v = {}
        v['player.world_x'] = wx & 0xFFFF
        v['player.screen_y'] = sy & 0xFF
        v['room.width_blocks'] = width
        v['scroll.map_col'] = map_col
        v['scroll.ring_col'] = ring
        v['scroll.fine'] = fine
        v['scroll.pending'] = 0
        if template is not None:
            v['player.world_x_prev'] = wx & 0xFFFF
            v['player.screen_x_prev'] = (wx - ((((map_col - 8) * 4) + (ring & 3)) * 8 + (fine & 7))) & 0xFF
            v['player.vel_y'] = 0xF8 if (side == 'top' and template.submode != 0) else template.vy
            v['player.anim_state'] = template.astate
            v['player.anim_desired'] = template.adesired
            v['player.anim_index'] = template.aindex
            v['player.anim_tile'] = template.tile
            v['player.anim_flip'] = template.flip
            v['frame'] = template.frame
            v['accel'] = template.accel
            v['dir.request'] = template.dir_req
            v['dir.active'] = template.dir_act
            v['player.frac_x'] = template.frac
            v['player.grounded'] = template.grounded
            v['player.air_frames'] = template.air
            v['fall.counter'] = template.fall
            v['player.mode'] = template.mode
            v['player.submode'] = template.submode
            v['player.control_invert'] = template.invert
            v['input.left'] = template.left
            v['input.right'] = template.right
            v['input.a'] = template.ia
            v['player.lock'] = template.locked
        fp = cls(v, rid)
        fp.loading_left = 13
        if template is not None:
            # keep frac/accel etc already set via vars above; ensure direct attrs
            fp.frac = template.frac
            fp.accel = template.accel
            fp.dir_req = template.dir_req
            fp.dir_act = template.dir_act
            fp.grounded = template.grounded
            fp.air = template.air
            fp.fall = template.fall
            fp.mode = template.mode
            fp.submode = template.submode
            fp.invert = template.invert
            fp.left = template.left
            fp.right = template.right
            fp.ia = template.ia
            fp.locked = template.locked
        return fp

    def do_transition(self, side, rec):
        """Return (new FastPlayer, None) or (None, special_entry) for modeled exits."""
        target = rec.get('target_room')
        special = rec.get('special_entry')
        if special is not None or target is None or rec.get('target_scene') is None:
            return None, special if special is not None else (f'0x{target:02X}' if target else '?')
        if int(target) not in SCENES:
            return None, f'0x{int(target):02X}'
        new_sy = (self.sy + 0xA0) & 0xFF if side == 'top' else (self.sy - 0xA0) & 0xFF
        adjust_flag = 0  # exit paths keep loader.spawn_adjust_flag cleared
        new_start = int(SCENES[int(target)]['load'].get('start_coord', 0))
        new_wx = (self.wx + self.start_coord - new_start) & 0xFFFF
        v = {'player.world_x': new_wx, 'player.screen_y': new_sy}
        fp = FastPlayer.from_room(int(target), new_wx, new_sy, template=self, side=side, rec=rec)
        return fp, None

    def step(self, actions):
        """actions: set/frozenset of 'left','right','a','b','up','down','start','select'."""
        if self.loading_left > 0:
            self.loading_left -= 1
            return None
        self.time += 1
        self.frame = (self.frame + 1) & 0xFF
        raw = 0
        if 'right' in actions: raw |= 1
        if 'left' in actions: raw |= 2
        if 'down' in actions: raw |= 4
        if 'up' in actions: raw |= 8
        if 'start' in actions: raw |= 16
        if 'select' in actions: raw |= 32
        if 'b' in actions: raw |= 64
        if 'a' in actions: raw |= 128
        # ---- scroll_follow ----
        if self.pending:
            self.ring_col, self.map_col, self.fine, _ = self._scroll_apply(
                self.pending, self.ring_col, self.map_col, self.fine)
            self.pending = 0
        # ---- animation_step ----
        self._anim_step()
        # ---- player_update ----
        cond = False
        if self.astate < 16:
            if self.astate < 3:
                if self.submode == 2 or self.grounded != 0:
                    cond = True
            else:
                if self.aindex == 0 and (self.submode == 2 or self.grounded != 0):
                    cond = True
        if cond:
            self.left = 0; self.right = 0; self.ia = 0
            if (self.mode == 0) and self.astate == 0 and (raw & 0x80):
                # a_press (unused by movement)
                pass
            self.dir_req = 0
            if raw & 0x02:
                self.left = 1
                self.dir_req = 255
                if self.dir_req != self.dir_act:
                    self.dir_act = 255
                    self.accel = 255
            elif raw & 0x01:
                self.right = 1
                self.dir_req = 1
                if self.dir_req != self.dir_act:
                    self.dir_act = 1
                    self.accel = 255
            if raw & 0x80:
                self.ia = 1
            if self.left:
                tdir = 1
            elif self.right:
                tdir = 2
            else:
                tdir = 0
            if self.submode != 0:
                ta = 0
            elif self.ia:
                self.vy = 240
                ta = 3
            else:
                ta = 0
            arg = (ta + tdir) & 0xFF
            self._request_anim(arg)
        wx_prev = self._horizontal_move()
        sx = self._sync_screen(wx_prev)
        # horizontal collision
        if (wx_prev & 0xFF) != (self.wx & 0xFF):
            if (wx_prev & 0xFF) > (self.wx & 0xFF):
                probe_x = (sx - 8) & 0xFF
            else:
                probe_x = (sx + 8) & 0xFF
            probe_y = (self.sy - 12) & 0xFF
            if self._solid(probe_x, probe_y):
                self.wx = wx_prev
                sx = self._sync_screen(wx_prev)
        # lift coupling omitted (lift_overlap 0 in planner scenarios)
        self.vy = (self.vy + 1) & 0xFF
        if self.vy < 128:
            if self.submode == 2:
                if self.vy >= 5:
                    self.vy = 4
            else:
                if self.vy >= 16:
                    self.vy = 15
            sx = self._screen_x()
            s1 = self._solid(sx - 4, self.sy)
            s2 = self._solid(sx + 4, self.sy)
            if s1 or s2:
                self._land()
            else:
                self.grounded = 0
                self._apply_vertical()
        else:
            self.grounded = 0
            blocked = False
            if self.sy < 56 or (self.rid >= 8 and self.rid not in (19, 23, 32, 33)):
                sx = self._screen_x()
                py = (self.sy - 26) & 0xFF
                if self._solid(sx - 4, py) or self._solid(sx + 4, py):
                    self.sy = (self.sy) & 0xFF  # stays previous (sy_prev == sy before apply)
                    blocked = True
            if not blocked:
                self._apply_vertical()
        self._fine_scroll_correction()
        self._landing_stun()
        # exit check
        return self._exit_check()

    def _exit_check(self):
        if self.sy >= 0xBE:
            kind = 'bottom'
        elif self.sy < 0x1C:
            if self.astate in (3, 4, 5) and self.sy >= 0x14:
                kind = None
            else:
                kind = 'top'
        else:
            kind = None
            self.locked = 0
        if kind is None:
            return None
        if self.locked:
            return None
        recs = self.exits.get(kind) or []
        for r in recs:
            if r['threshold'] >= self.wx:
                if r['target_room'] == 255 or not r['modeled']:
                    self.locked = 1
                    return ('lock', kind, r)
                self.locked = 1
                return (kind, r)
        return None
