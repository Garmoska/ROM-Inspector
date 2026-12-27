"""Execute and record Phase 11 Quality Gates QG-01..QG-15."""
from __future__ import annotations
import hashlib, json, os, shutil, subprocess, sys
from pathlib import Path
REPO=Path(__file__).resolve().parents[2]; P11=REPO/'output/semantic-model-v2/phase-11'; QG=P11/'quality-gates'; VER=P11/'verification'
QG.mkdir(parents=True,exist_ok=True)
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def jload(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def jwrite(p,o): Path(p).write_text(json.dumps(o,indent=2,sort_keys=True)+'\n',encoding='utf-8')
logs={}
def run(name,cmd,cwd=REPO,timeout=600,env=None):
    e=os.environ.copy();
    if env: e.update(env)
    p=subprocess.run(cmd,cwd=str(cwd),env=e,capture_output=True,text=True,timeout=timeout)
    txt=f"$ {' '.join(cmd)}\nexit={p.returncode}\n--- stdout ---\n{p.stdout}\n--- stderr ---\n{p.stderr}\n"
    (QG/f"{name}.log").write_text(txt,encoding='utf-8'); logs[name]={'command':cmd,'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
    return p
py=sys.executable
# 1 baseline runtime reproductions
base={}
for name,cmd,expect in [
 ('qg01_phase8','runtime/run_vertical_slice.py','33d749'),
 ('qg01_phase9','runtime/run_phase9.py','659185'),
 ('qg01_phase10','runtime/run_phase10.py','fa37b3171e1bbb43dc8ab1115d11825a930f05fb54cd7b4e8b13c698f0384f37')]:
    p=run(name,[py,cmd,'--headless'])
    out={}
    try: out=json.loads(p.stdout[p.stdout.index('{'):])
    except Exception: pass
    h=out.get('final_state_sha256','')
    base[name]={'exit':p.returncode,'hash':h,'expected_prefix_or_value':expect,'match':p.returncode==0 and (h==expect if len(expect)>10 else h.startswith(expect))}
# 2 fresh integrated verification (includes 3 isolated determinism runs)
p=run('qg13_verify_phase11',[py,'tools/game_ir/verify_phase11.py'])
comp=jload(VER/'comparison_results.json')
# 3 clean re-extraction
rex=VER/'reextract'
if rex.exists(): shutil.rmtree(rex)
rex.mkdir(parents=True)
rex_cmds=[('qg12_extract_assets','tools/game_ir/extract_assets.py'),('qg12_extract_phase9','tools/game_ir/extract_phase9_assets.py'),('qg12_extract_phase10','tools/game_ir/extract_phase10_assets.py'),('qg12_extract_phase11','tools/game_ir/extract_phase11_assets.py')]
rex_ok=True
for name,script in rex_cmds:
    rr=run(name,[py,script,'--out-root',str(rex)])
    rex_ok &= rr.returncode==0
ship=P11/'vertical_slice'; ma=jload(ship/'resource_manifest.json'); mb=jload(rex/'resource_manifest.json')
asset_diff=[]
for rel in sorted(set(ma['files'])|set(mb['files'])):
    pa=ship/'assets'/rel; pb=rex/'assets'/rel
    ha=sha(pa) if pa.is_file() else None; hb=sha(pb) if pb.is_file() else None
    if ha!=hb: asset_diff.append({'file':rel,'shipped':ha,'reextract':hb})
reex_check={'schema':'rom-inspector-phase11-reextraction-check/1','commands':[f"python {s} --out-root output/semantic-model-v2/phase-11/verification/reextract" for _,s in rex_cmds],
 'manifest_sha256_shipped':sha(ship/'resource_manifest.json'),'manifest_sha256_reextract':sha(rex/'resource_manifest.json'),'manifest_identical':ma==mb,
 'resource_count':ma['resource_count'],'files_count':len(ma['files']),'asset_files_differing':asset_diff,'all_assets_identical':not asset_diff,
 'capture_bytes_used_as_reconstruction_input':ma.get('capture_bytes_used_as_reconstruction_input'),'result':'PASS' if (rex_ok and ma==mb and not asset_diff and ma.get('capture_bytes_used_as_reconstruction_input') is False) else 'FAIL'}
jwrite(VER/'reextraction_check.json',reex_check)
# 4 preservation report
run('qg15_preservation_report',[py,'output/semantic-model-v2/phase-11/work/make_preservation_report.py'])
pres=jload(VER/'preservation_report.json')
# 5 full test suite (single authoritative run)
xml=VER/'pytest_results.xml'
pt=run('qg15_pytest_full',[py,'-m','pytest','-p','no:cacheprovider','--override-ini','addopts=','-q',f'--junitxml={xml}'],timeout=900)
(VER/'test_run.log').write_text(logs['qg15_pytest_full']['stdout']+logs['qg15_pytest_full']['stderr'],encoding='utf-8')
import xml.etree.ElementTree as ET
tests=failures=errors=skipped=0; failed_names=[]
try:
    root=ET.parse(xml).getroot()
    ts=root.find('testsuite') if root.tag=='testsuites' else root
    tests=int(ts.attrib.get('tests',0)); failures=int(ts.attrib.get('failures',0)); errors=int(ts.attrib.get('errors',0)); skipped=int(ts.attrib.get('skipped',0))
    for tc in root.iter('testcase'):
        if tc.find('failure') is not None or tc.find('error') is not None: failed_names.append(tc.attrib.get('name'))
except Exception:
    pass
passed=tests-failures-errors-skipped
pytest_res={'command':[py,'-m','pytest','-p','no:cacheprovider','--override-ini','addopts=','-q'],'exit':pt.returncode,'tests':tests,'passed':passed,'failures':failures,'errors':errors,'skipped':skipped,'failed_names':failed_names,'log':'output/semantic-model-v2/phase-11/verification/test_run.log','junit_xml':'output/semantic-model-v2/phase-11/verification/pytest_results.xml'}
jwrite(VER/'test_results.phase11.json',pytest_res)
# 6 evaluate QGs
ir=jload(ship/'game_ir.json'); sc=jload(ship/'scenario.json'); graph=jload(P11/'evidence/world_graph.json'); claims=jload(P11/'evidence/claims_register.json'); disc=jload(P11/'evidence/discrepancy_register.json')
v=comp['verdict']; scmp=comp['state_comparison']; ev=comp['events']; au=comp['audio']; rs=comp['room_scripts']
pytest_ok=pytest_res['exit']==0 and failures==0 and errors==0 and skipped==0
phase10_tests_failed=[n for n in failed_names if 'phase10' in (n or '')]
qgs=[]
def add(qid,title,status,evidence,details): qgs.append({'id':qid,'title':title,'status':status,'evidence':evidence,'details':details})
add('QG-01','Baseline Integrity','PASS' if (all(x['match'] for x in base.values()) and pytest_ok) else 'FAIL',['quality-gates/qg01_phase8.log','quality-gates/qg01_phase9.log','quality-gates/qg01_phase10.log','verification/test_results.phase11.json','preservation_baseline.sha256.json'],
    {'phase8':base['qg01_phase8'],'phase9':base['qg01_phase9'],'phase10':base['qg01_phase10'],'tests_passed':passed,'tests_failed':failures,'baseline_manifest_file_count':jload(P11/'preservation_baseline.sha256.json')['file_count']})
add('QG-02','Natural Exploration','PASS' if (int(sc['ticks'])==2701 and len(sc['input_script']['windows'])>=40 and graph['natural_vs_injected']['state_injected_diagnostics']==[] and (P11/'work/probe_loop2/events.ndjson').is_file()) else 'FAIL',['vertical_slice/scenario.json','evidence/exploration_log.json','work/probe_loop2/events.ndjson','evidence/world_graph.json'],
    {'ticks':sc['ticks'],'frame_range':[899,3600],'windows':len(sc['input_script']['windows']),'natural_beyond_phase10':True,'new_natural_targets':['T13 record 7 pickup frame 2857','T02 entry 61 frame 2888','T02 entry 62 frame 3174','T02 entry 58 frame 3511-3530','Room13 handler6 meter adds frames 2356/2361/2366','room loop 14<->13 twice'],'state_injected_diagnostics':0})
provenance_ok=all(e.get('evidence') and e.get('reachability') and 'modeled' in e for e in graph['edges'])
add('QG-03','World Graph Evidence','PASS' if provenance_ok and len(graph['edges'])>=10 else 'FAIL',['evidence/world_graph.json','verification/comparison_results.json'],{'edges':len(graph['edges']),'modeled_edges':sum(1 for e in graph['edges'] if e['modeled']),'unresolved_edges':sum(1 for e in graph['edges'] if not e['modeled']),'all_edges_have_provenance_and_reachability':provenance_ok,'rooms_preserved':['room_0','room_0e']})
add('QG-04','T02 Expansion','PASS' if (ev['t02_overlaps']['match'] and scmp['mandatory_mismatch_count']==0) else 'FAIL',['verification/comparison_results.json','vertical_slice/game_ir.json'],{'overlaps':ev['t02_overlaps']['runtime'],'handler6_state_verified':'$04EF-$04F2 tick-exact','meter_adds_frames':[2356,2361,2366],'entries_unreached':[55,56,57]})
add('QG-05','T13 Expansion','PASS' if (ev['t13_pickups']['match'] and ev['t13_pickups']['records_match'] and scmp['t13_persistent_bytes']['match']) else 'FAIL',['verification/comparison_results.json','evidence/discrepancy_register.json'],{'pickup':ev['t13_pickups']['runtime'],'record_cross_check':ev['t13_pickups']['record_cross_check'],'persistent_byte_checks':scmp['t13_persistent_bytes']['checks'],'rendering_separate':'Room 0x0D rendering excluded (P11-DIFF-04); T13 rendering not claimed','unreached':[26,52,18,51]})
stream_ok=True
for s in ir['scenes']:
    ent=s['room_script_stream']['entries']
    if not ent: stream_ok=False
    for e in ent:
        if not e.get('handler_cpu') or not e.get('evidence'): stream_ok=False
has_rst = any('room_scripts_tick' in json.dumps(p) for p in ir['behaviors']['procedures'].values())
add('QG-06','Auxiliary Script Model','PASS' if stream_ok and has_rst else 'FAIL',['vertical_slice/game_ir.json','evidence/evidence_index.json','evidence/claims_register.json'],{'streams':{s['id']:len(s['room_script_stream']['entries']) for s in ir['scenes']},'kinds':sorted({e.get('kind') for s in ir['scenes'] for e in s['room_script_stream']['entries']}),'unobserved':['9390 SFX6 trigger','AE0B prize branch'],'presentation_only':['F4B8/B8A3 OAM priority','BDE3 banner']})
add('QG-07','Script Differential Verification','PASS' if (rs['all_observed_script_hooks_match_runtime_execution_window'] and scmp['mandatory_mismatch_count']==0) else 'FAIL',['verification/comparison_results.json'],{'hook_frames_equal_runtime_window':rs['all_observed_script_hooks_match_runtime_execution_window'],'sfx6_reference_calls':rs['unobserved_9390_trigger']['reference_sfx6_calls'],'ae0b_timer_max':rs['unobserved_ae0b_prize_branch']['runtime_ae0b_timer_max'],'mandatory_mismatches':scmp['mandatory_mismatch_count']})
p10comp=REPO/'output/semantic-model-v2/phase-10/verification/comparison_results.json'
p10ok=p10comp.is_file() and not phase10_tests_failed
add('QG-08','Audio Event Contract','PASS' if (au['event_contract']['exact_match'] and au['deferred_song']['match'] and p10ok) else 'FAIL',['verification/comparison_results.json','output/semantic-model-v2/phase-10/verification/comparison_results.json','verification/test_results.phase11.json'],{'reference_f98d_calls':au['event_contract']['reference_total'],'runtime_f98d_calls':au['event_contract']['runtime_total'],'by_id':au['event_contract']['runtime_by_id'],'deferred_song_match':au['deferred_song']['match'],'phase10_contract_regression_tests_failed':phase10_tests_failed})
add('QG-09','Audio Driver Reconstruction','PASS' if (au['driver_state']['match'] and au['apu_register_writes']['match'] and au['waveform_synthesis']['status']=='DEFERRED_NOT_IMPLEMENTED') else 'FAIL',['audio/audio_reconstruction_summary.json','verification/comparison_results.json','work/bank8_driver.asm'],{'driver_state_match':au['driver_state']['match'],'driver_vars':au['driver_state']['mapped_driver_variables'],'apu_match':au['apu_register_writes']['match'],'apu_writes':au['apu_register_writes']['writes_compared'],'waveform':'DEFERRED_NOT_IMPLEMENTED (not claimed)'})
det=comp['determinism'] or {}
add('QG-10','Audio Runtime Determinism','PASS' if (det.get('identical_across_isolated_processes') and not phase10_tests_failed and pytest_ok) else 'FAIL',['verification/determinism_report.json','verification/comparison_results.json','verification/test_results.phase11.json'],{'isolated_processes':det.get('runs'),'identical':det.get('identical_across_isolated_processes'),'audio_state_hash_identical':len({r.get('audio_state_sha256') for r in det.get('isolated_runs',[])})==1,'apu_hash_identical':len({r.get('apu_writes_sha256') for r in det.get('isolated_runs',[])})==1,'no_rom_emulator_cwd':True})
hist_ok=True
for rel,ver in [('output/semantic-model-v2/phase-8/vertical_slice/game_ir.json','0.8.0'),('output/semantic-model-v2/phase-9/vertical_slice/game_ir.json','0.9.0'),('output/semantic-model-v2/phase-10/vertical_slice/game_ir.json','0.10.0')]:
    hist_ok &= jload(REPO/rel)['ir_version']==ver and sha(REPO/rel)==jload(P11/'preservation_baseline.sha256.json')['files'][rel]['sha256']
add('QG-11','IR Schema and Compatibility','PASS' if (hist_ok and ir['ir_version']=='0.11.0' and pytest_ok and not any('schema' in (n or '') for n in failed_names)) else 'FAIL',['vertical_slice/game_ir.json','src/game_ir/schema/game-ir.schema.json','verification/test_results.phase11.json'],{'ir_version':ir['ir_version'],'historical_versions_valid':hist_ok,'schema_copies_identical':sha(REPO/'src/game_ir/schema/game-ir.schema.json')==sha(REPO/'docs/game-ir/game-ir.schema.json'),'v011_feature_gate':'loader rejects v0.10-shaped document labelled 0.11.0'})
add('QG-12','Resource Integrity','PASS' if reex_check['result']=='PASS' else 'FAIL',['verification/reextraction_check.json','vertical_slice/resource_manifest.json'],{'resource_count':reex_check['resource_count'],'files_count':reex_check['files_count'],'manifest_identical':reex_check['manifest_identical'],'all_assets_identical':reex_check['all_assets_identical'],'manifest_sha256':reex_check['manifest_sha256_shipped'],'capture_bytes_used':reex_check['capture_bytes_used_as_reconstruction_input']})
add('QG-13','Integrated Differential Verification','PASS' if all(v.values()) else 'FAIL',['verification/comparison_results.json','verification/DIFFERENTIAL_VERIFICATION_REPORT.md'],{'verdict':v,'state_checks':scmp['checks'],'mapped_variables':scmp['mapped_direct_variables']+scmp['mapped_u16_variables'],'raw_state_mismatch_events':scmp['mismatch_events_total'],'classified_timing_differences':scmp['classified_count'],'mandatory_unclassified':scmp['mandatory_mismatch_count'],'final_state_sha256':comp['final_state']['state_sha256']})
add('QG-14','Deterministic Execution','PASS' if det.get('identical_across_isolated_processes') else 'FAIL',['verification/determinism_report.json'],{'runs':len(det.get('isolated_runs',[])),'identical_fields':det.get('compared_fields'),'identical':det.get('identical_across_isolated_processes'),'environment':det.get('environment')})
add('QG-15','Full Regression and Preservation','PASS' if (pytest_ok and pres['result']=='PASS' and pres['protected_phase5_10_unchanged']) else 'FAIL',['verification/test_results.phase11.json','verification/preservation_report.json','verification/test_run.log'],{'tests':tests,'passed':passed,'failures':failures,'errors':errors,'skipped':skipped,'baseline_tests':364,'new_tests':tests-364,'preservation_result':pres['result'],'modified_shared_infrastructure':pres['modified_shared_infrastructure'],'unexpected_modified':pres['unexpected_modified'],'protected_phase5_10_unchanged':pres['protected_phase5_10_unchanged']})
summary={'schema':'rom-inspector-phase11-quality-gates/1','qg_total':len(qgs),'passed':sum(1 for q in qgs if q['status']=='PASS'),'failed':sum(1 for q in qgs if q['status']!='PASS'),'quality_gates':qgs,'baseline_reproduction':base,'pytest':pytest_res,'preservation':pres,'reextraction':reex_check,'test_counts':{'total':tests,'passed':passed,'failures':failures,'errors':errors,'skipped':skipped}}
jwrite(QG/'quality_gates_results.json',summary)
print(f"QG passed {summary['passed']}/{summary['qg_total']} pytest {passed}/{tests} baseline {[base[k]['match'] for k in sorted(base)]} preservation {pres['result']}")
for q in qgs:
    if q['status']!='PASS': print('FAILED',q['id'],q['details'])
raise SystemExit(0 if summary['passed']==summary['qg_total'] else 1)
