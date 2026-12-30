import sys, json, hashlib, time
from pathlib import Path
sys.path.insert(0, 'src')
from game_ir.presentation import Room0Session

REPO = Path.cwd()
out = {}
def h(frame):
    return hashlib.sha256(frame.rgb).hexdigest() + ":" + hashlib.sha256(frame.color_indices).hexdigest()

def actions_from_scenario(path, key='windows'):
    doc = json.loads(Path(path).read_text(encoding='utf-8'))
    acts = {}
    wins = doc.get(key) or doc.get('input_script', {}).get('windows', [])
    for w in wins:
        for t in range(int(w['start_tick']), int(w['end_tick']) + 1):
            acts.setdefault(t, set()).update(w.get('actions', []))
    return doc, acts

# v0.13
p13 = REPO/'output/semantic-model-v2/phase-14/vertical_slice/game_ir.json'
s = Room0Session(p13, key_bindings={})
res = {}
for t in range(0, 201):
    if t > 0:
        acts = {'right'} if 20 <= t <= 80 else ({'a'} if t in (81, 82) else set())
        s.step(acts)
    if t in (0, 1, 50, 81, 82, 100, 200):
        res[t] = h(s.render())
out['v013'] = res

# v0.14 S4 scenario
p14 = REPO/'output/semantic-model-v2/phase-16-19/game_ir.json'
s = Room0Session(p14, key_bindings={})
doc, acts = actions_from_scenario(REPO/'output/semantic-model-v2/phase-16-19/scenarios/s4_key_interaction.json')
res = {}
watch = {0, 1, 100, 331, 332, 400, 576, 577, 600, int(doc.get('ticks', 600))}
for t in range(0, int(doc.get('ticks', 600)) + 1):
    if t > 0: s.step(acts.get(t, set()))
    if t in watch: res[t] = h(s.render())
out['v014'] = res

# v0.15 m1 scenario
p15 = REPO/'output/semantic-model-v2/phase-20-23/game_ir.json'
s = Room0Session(p15, key_bindings={})
doc, acts = actions_from_scenario(REPO/'output/semantic-model-v2/phase-20-23/scenarios/m1_room0e_room0d.json')
res = {}
watch = {0, 331, 332, 576, 577, 671, 672, 676, 683, 684, 685, 686, 687, 690, 691}
for t in range(0, 701):
    if t > 0: s.step(acts.get(t, set()))
    if t in watch: res[t] = h(s.render())
out['v015'] = res

# v0.16 n1 natural route checkpoints only frames rendered at watch ticks (still step all)
p16 = REPO/'output/semantic-model-v2/phase-24-27/game_ir.json'
s = Room0Session(p16, key_bindings={})
doc, acts = actions_from_scenario(REPO/'output/semantic-model-v2/phase-24-27/scenarios/n1_natural_route_0_to_0x2F.json')
res = {}
watch = {3261, 5260, 7241, 7328, 7420}
for t in range(1, 7421):
    s.step(acts.get(t, set()))
    if t in watch: res[t] = h(s.render())
out['v016_n1'] = res

# v0.17 and v0.22 all 50 rooms static loading + normal gameplay
def all_rooms(irpath):
    s = Room0Session(irpath, key_bindings={})
    rid_out = {}
    for rid in range(50):
        vars_ = {v['id']: int(v['init']) for v in s.ir_data['state']['variables']}
        vars_['scene.room_id'] = rid
        vars_['scene.loading'] = 1
        vars_['scene.load_ticks_left'] = 2
        vars_['tmp.load_step'] = 13
        vars_['scroll.left_x'] = 0
        vars_['scroll.left_x_hi'] = 0
        vars_['scroll.fine'] = 0
        vars_['scroll.map_col'] = 0
        f1 = s.renderer.render(vars_, events=[], current_tick=1)
        v2 = dict(vars_); v2['scene.loading'] = 0; v2['scene.load_ticks_left'] = 0
        f2 = s.renderer.render(v2, events=[], current_tick=10)
        rid_out[str(rid)] = [h(f1), h(f2)]
    return rid_out
out['v017_rooms'] = all_rooms(REPO/'output/semantic-model-v2/phase-28-31/game_ir.json')
out['v022_rooms'] = all_rooms(REPO/'output/semantic-model-v2/phase-48-51/game_ir.json')

# v0.22 gameplay short run
p22 = REPO/'output/semantic-model-v2/phase-48-51/game_ir.json'
s = Room0Session(p22, key_bindings={})
res = {}
for t in range(0, 601):
    if t > 0:
        acts = {'right'} if 20 <= t <= 120 else ({'a'} if t in (121, 122) else ({'b'} if 400 <= t <= 420 else set()))
        s.step(acts)
    if t in (0, 1, 50, 121, 122, 200, 400, 576, 600):
        res[t] = h(s.render())
out['v022_gameplay'] = res

# timing baseline (v0.22 steady gameplay)
s = Room0Session(p22, key_bindings={})
for _ in range(30): s.step(set()); s.render()
t0 = time.perf_counter()
N = 120
for _ in range(N): s.step(set()); s.render()
t1 = time.perf_counter()
out['timing_step_render_120'] = t1 - t0
t0 = time.perf_counter()
for _ in range(N): s.render()
t1 = time.perf_counter()
out['timing_render_120'] = t1 - t0
t0 = time.perf_counter()
for _ in range(N): s.step(set())
t1 = time.perf_counter()
out['timing_step_120'] = t1 - t0
Path('output/_phase5255_scratch/render_refs.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
print("wrote refs; timing:", out['timing_step_render_120'], out['timing_render_120'], out['timing_step_120'])
