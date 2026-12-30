import heapq, time
import phase64_67_fastmove as F

ACTIONS = (
    frozenset(),
    frozenset({'left'}),
    frozenset({'right'}),
    frozenset({'left', 'a'}),
    frozenset({'right', 'a'}),
    frozenset({'a'}),
)

def key_of(p):
    return (p.wx, p.sy, p.vy, p.grounded, p.astate, p.aindex, p.dir_act, p.accel, p.frame & 3)


# Macro action sequences: list of (name, list_of_action_sets)
def _mac_pattern(acts, n):
    return [acts] * n
L = frozenset({'left'}); R = frozenset({'right'}); A = frozenset({'a'})
LA = frozenset({'left','a'}); RA = frozenset({'right','a'}); N = frozenset()
_MACROS_4 = [
    ('L', [L]*4), ('R', [R]*4), ('W', [N]*4),
    ('JL', [LA] + [L]*3), ('JR', [RA] + [R]*3), ('J', [A] + [N]*3),
    ('HL', [LA]*4), ('HR', [RA]*4), ('HA', [A]*4),
]
_MACROS_8 = [
    ('L', [L]*8), ('R', [R]*8), ('W', [N]*8),
    ('JL', [LA] + [L]*7), ('JR', [RA] + [R]*7), ('J', [A] + [N]*7),
    ('HL', [LA]*8), ('HR', [RA]*8), ('HA', [A]*8),
]

def plan(start, goal, h, max_nodes=200000, weight=1.4, max_ticks=3000, macros=None, keyfn=None, forbid=None):
    t0 = time.perf_counter()
    macros = macros or _MACROS_8
    root = start.copy()
    if goal(root):
        return []
    if keyfn is None:
        def keyfn(p):
            return (p.wx // 2, p.sy // 2, p.vy // 8, p.grounded,
                    p.astate if p.astate < 16 else 16 + (p.aindex // 4),
                    p.dir_act >> 7, p.accel >> 3)
    pq = [(h(root) * weight, 0, 0)]
    states = [root]
    parent = [-1]
    pact = [None]
    seen = {keyfn(root): 0}
    exp = 0
    while pq:
        f, g, idx = heapq.heappop(pq)
        exp += 1
        if exp > max_nodes:
            break
        if g > max_ticks:
            continue
        st = states[idx]
        for name, seq in macros:
            c = st.copy()
            ok = True
            seq2 = []
            for k, act in enumerate(seq):
                try:
                    ex = c.step(act)
                except F.Stuck:
                    ok = False; break
                seq2.append(act)
                if forbid is not None and forbid(c):
                    ok = False; break
                if goal(c):
                    # reconstruct prefix + seq2
                    acts = []
                    cur = idx
                    while parent[cur] != -1:
                        acts.append(pact[cur]); cur = parent[cur]
                    acts.reverse()
                    out = []
                    for a in acts: out.extend(a)
                    out.extend(seq2)
                    return out
                if ex is not None:
                    ok = False; break
            if not ok:
                continue
            if forbid is not None and forbid(c):
                continue
            k2 = keyfn(c)
            ng = g + len(seq)
            if k2 in seen and seen[k2] <= ng:
                continue
            seen[k2] = ng
            nid = len(states)
            states.append(c)
            parent.append(idx)
            pact.append(seq)
            heapq.heappush(pq, (ng + h(c) * weight, ng, nid))
    return None

def star_goal(star_wx, star_y, tol_x=None):
    def g(p):
        sx_star = (star_wx - p._left_x()) & 0xFFFF
        if sx_star >> 8:
            return False
        sx = sx_star & 0xFF
        # engine screen_x variable after fine_scroll_correction
        px = (p._screen_x() - _signed_pending(p)) & 0xFF
        return (((sx - px + 0x14) & 0xFF) < 0x20) and (((star_y - p.sy + 0x1E) & 0xFF) < 0x10)
    return g

def star_h(star_wx, star_y):
    def h(p):
        # approximate camera follows player -> star screen ~ star_wx - wx + 128
        dx = abs(p.wx - star_wx)
        # desired feet y in [star_y+15, star_y+30] mod 256
        target_lo = (star_y + 15) & 0xFF
        target_hi = (star_y + 30) & 0xFF
        # find signed vertical distance to band near current sy
        best_dy = 999
        for ty in range(target_lo, target_hi + 1):
            dy = ((ty - p.sy + 128) & 0xFF) - 128
            if abs(dy) < abs(best_dy):
                best_dy = dy
        return max(0.0, dx - 8) / 2.0 + abs(best_dy) / 1.2
    return h

def _signed_pending(p):
    v = p.pending
    return v - 256 if v >= 128 else v

def replay(fast, acts):
    p = fast.copy()
    for a in acts:
        p.step(a)
    return p


def bfs_plan(start, goal, forbid=None, max_expansions=60000, macros=None, max_ticks=4000, post_goal=None):
    from collections import deque
    import time
    t0 = time.perf_counter()
    macros = macros or _MACROS_4
    root = start.copy()
    if goal(root):
        if post_goal is None:
            return []
        extra = post_goal(root)
        if extra is not None:
            return list(extra)
    def key(c):
        ai = c.aindex if c.astate >= 3 else 0
        ph = c.frame & 3
        if c.grounded:
            return (c.wx // 4, c.sy // 2, 0, c.astate if c.astate < 16 else 16, ai, ph)
        return (c.wx // 4, c.sy // 2, 1, c.astate, c.vy // 12, ai, ph)
    q = deque()
    states = [root]
    parent = [-1]
    pact = [None]
    depth = [0]
    seen = {key(root)}
    q.append(0)
    exp = 0
    while q and exp < max_expansions:
        idx = q.popleft()
        exp += 1
        st = states[idx]
        if depth[idx] >= max_ticks:
            continue
        for name, seq in macros:
            c = st.copy()
            ok = True
            seq2 = []
            for act in seq:
                try:
                    ex = c.step(act)
                except F.Stuck:
                    ok = False; break
                seq2.append(act)
                if forbid is not None and forbid(c):
                    ok = False; break
                if goal(c):
                    extra = [] if post_goal is None else post_goal(c)
                    if extra is not None:
                        acts = []
                        cur = idx
                        while parent[cur] != -1:
                            acts.append(pact[cur]); cur = parent[cur]
                        acts.reverse()
                        out = []
                        for a in acts: out.extend(a)
                        out.extend(seq2)
                        out.extend(extra)
                        return out
                if ex is not None:
                    ok = False; break
            if not ok:
                continue
            k = key(c)
            if k in seen:
                continue
            seen.add(k)
            nid = len(states)
            states.append(c)
            parent.append(idx)
            pact.append(seq)
            depth.append(depth[idx] + len(seq))
            q.append(nid)
    return None


def bfs_global_plan(start, goal, forbid=None, max_expansions=200000, macros=None,
                    max_ticks=12000, post_goal=None, allow_special=None, stats=None):
    """Multi-room BFS over FastPlayer states with exit-list transitions."""
    from collections import deque
    import time
    t0 = time.perf_counter()
    macros = macros or _MACROS_4
    root = start.copy()
    if goal(root):
        return []
    def key(c):
        ai = c.aindex if c.astate >= 3 else 0
        ph = c.frame & 3
        if c.grounded:
            return (c.rid, c.wx // 4, c.sy // 2, 0, c.astate if c.astate < 16 else 16, ai, ph)
        return (c.rid, c.wx // 4, c.sy // 2, 1, c.astate, c.vy // 12, ai, ph)
    q = deque()
    states = [root]
    parent = [-1]
    pact = [None]
    depth = [0]
    seen = {key(root)}
    q.append(0)
    exp = 0
    while q and exp < max_expansions:
        idx = q.popleft()
        exp += 1
        st = states[idx]
        if depth[idx] >= max_ticks:
            continue
        for name, seq in macros:
            c = st.copy()
            ok = True
            seq2 = []
            for act in seq:
                try:
                    ex = c.step(act)
                except F.Stuck:
                    ok = False; break
                seq2.append(act)
                if ex is not None:
                    if len(ex) == 3 and ex[0] == 'lock':
                        ok = False; break
                    kind, rec = ex
                    if kind in ('top', 'bottom'):
                        nfp, spec = c.do_transition(kind, rec)
                        if nfp is None:
                            if allow_special is not None and spec is not None and allow_special(c, spec):
                                # terminal special reached: treat as goal hit
                                if goal(c):
                                    acts = []
                                    cur = idx
                                    while parent[cur] != -1:
                                        acts.append(pact[cur]); cur = parent[cur]
                                    acts.reverse()
                                    out = []
                                    for a in acts: out.extend(a)
                                    out.extend(seq2)
                                    return out
                            ok = False; break
                        c = nfp
                        # remaining macro ticks are consumed by loading; emit them as empty actions?
                        # execution replans after load, so represent loading ticks with no input
                        # (they are ignored by the engine while loading).
                        # still allow goal check on arrival? do it at end of macro
                        continue
                    ok = False; break
                if forbid is not None and forbid(c):
                    ok = False; break
                if goal(c):
                    extra = [] if post_goal is None else post_goal(c)
                    if extra is not None:
                        acts = []
                        cur = idx
                        while parent[cur] != -1:
                            acts.append(pact[cur]); cur = parent[cur]
                        acts.reverse()
                        out = []
                        for a in acts: out.extend(a)
                        out.extend(seq2)
                        out.extend(extra)
                        return out
            if not ok:
                continue
            if forbid is not None and forbid(c):
                continue
            k = key(c)
            if k in seen:
                continue
            seen.add(k)
            nid = len(states)
            states.append(c)
            parent.append(idx)
            pact.append(seq)
            depth.append(depth[idx] + len(seq))
            q.append(nid)
    if stats is not None:
        stats.update({'exp': exp, 'states': len(states), 'sec': time.perf_counter() - t0,
                      'rooms': sorted(set(st.rid for st in states))})
    return None



def replay_global(fp, acts):
    p = fp.copy()
    for act in acts:
        ex = p.step(act)
        if ex is not None:
            if len(ex) == 3 and ex[0] == 'lock':
                break
            kind, rec = ex
            if kind in ('top', 'bottom'):
                nfp, spec = p.do_transition(kind, rec)
                if nfp is None:
                    return None
                p = nfp
    return p
