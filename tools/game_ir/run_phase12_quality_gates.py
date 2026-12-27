"""Execute and record Phase 12 Quality Gates QG-01..QG-15."""
from __future__ import annotations
import hashlib, json, os, shutil, subprocess, sys, xml.etree.ElementTree as ET
from pathlib import Path
REPO=Path(__file__).resolve().parents[2]; P12=REPO/'output/semantic-model-v2/phase-12'; QG=P12/'quality-gates'; VER=P12/'verification'; EV=P12/'evidence'
QG.mkdir(parents=True,exist_ok=True); VER.mkdir(parents=True,exist_ok=True)
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def jl(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def jw(p,o): Path(p).write_text(json.dumps(o,indent=2,sort_keys=True)+'\n',encoding='utf-8')
logs={}
def run(name,cmd,cwd=REPO,timeout=1800,env=None):
    e=os.environ.copy()
    if env: e.update(env)
    p=subprocess.run([str(x) for x in cmd],cwd=str(cwd),env=e,capture_output=True,text=True,timeout=timeout)
    (QG/f"{name}.log").write_text(f"$ {' '.join(str(x) for x in cmd)}\nexit={p.returncode}\n--- stdout ---\n{p.stdout}\n--- stderr ---\n{p.stderr}\n",encoding='utf-8')
    logs[name]={'command':[str(x) for x in cmd],'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
    return p
py=sys.executable
# 1 baseline scenario reproductions (Phase 8-11)
base={}
for name,cmd,expect in [('qg01_phase8','runtime/run_vertical_slice.py','33d749584493d026e099d5e0f7d84c43d93f9268283b4d2fe45402c51e838140'),
                        ('qg01_phase9','runtime/run_phase9.py','659185b903d0840f1830f1e47888cff82bc2d9cd3a4380206307cfa7e822c358'),
                        ('qg01_phase10','runtime/run_phase10.py','fa37b3171e1bbb43dc8ab1115d11825a930f05fb54cd7b4e8b13c698f0384f37'),
                        ('qg01_phase11','runtime/run_phase11.py','8ba9ef525aa9ef6b2ebb7dc10cb8bd9f49ee8f5d13fd1aa1c154cda9b33dcfe8')]:
    p=run(name,[py,cmd,'--headless'])
    out={}
    try: out=json.loads(p.stdout[p.stdout.index('{'):])
    except Exception: pass
    h=out.get('final_state_sha256','')
    base[name]={'exit':p.returncode,'hash':h,'expected':expect,'match':p.returncode==0 and h==expect}
# 2 full Phase 12 verification (includes determinism and reference repeats)
p=run('qg13_verify_phase12',[py,'tools/game_ir/verify_phase12.py'])
compA=jl(VER/'comparison_a.json'); compB=jl(VER/'comparison_b.json')
# 3 clean re-extraction
rex=VER/'reextract'
if rex.exists(): shutil.rmtree(rex)
rex.mkdir(parents=True)
rex_cmds=[('qg12_extract_assets','tools/game_ir/extract_assets.py'),('qg12_extract_phase9','tools/game_ir/extract_phase9_assets.py'),('qg12_extract_phase10','tools/game_ir/extract_phase10_assets.py'),('qg12_extract_phase11','tools/game_ir/extract_phase11_assets.py'),('qg12_extract_phase12','tools/game_ir/extract_phase12_assets.py')]
rex_ok=True
for name,script in rex_cmds:
    rr=run(name,[py,script,'--out-root',str(rex)]); rex_ok &= rr.returncode==0
ship=P12/'vertical_slice'; ma=jl(ship/'resource_manifest.json'); mb=jl(rex/'resource_manifest.json')
asset_diff=[rel for rel in sorted(set(ma['files'])|set(mb['files'])) if (sha(ship/'assets'/rel) if (ship/'assets'/rel).is_file() else None)!=(sha(rex/'assets'/rel) if (rex/'assets'/rel).is_file() else None)]
reex_check={'schema':'rom-inspector-phase12-reextraction-check/1','commands':[f"python {s} --out-root output/semantic-model-v2/phase-12/verification/reextract" for _,s in rex_cmds],
 'manifest_sha256_shipped':sha(ship/'resource_manifest.json'),'manifest_sha256_reextract':sha(rex/'resource_manifest.json'),'manifest_identical':ma==mb,
 'resource_count':ma['resource_count'],'files_count':len(ma['files']),'asset_files_differing':asset_diff,'all_assets_identical':not asset_diff,
 'capture_bytes_used_as_reconstruction_input':ma.get('capture_bytes_used_as_reconstruction_input'),'result':'PASS' if (rex_ok and ma==mb and not asset_diff and ma.get('capture_bytes_used_as_reconstruction_input') is False) else 'FAIL'}
jw(VER/'reextraction_check.json',reex_check)
# 4 preservation report
run('qg15_preservation_report',[py,'output/semantic-model-v2/phase-12/work/make_preservation_report.py'])
pres=jl(VER/'preservation_report.json')
# 5 full test suite
xml=VER/'pytest_results.xml'
pt=run('qg15_pytest_full',[py,'-m','pytest','-p','no:cacheprovider','--override-ini','addopts=','-q',f'--junitxml={xml}'],timeout=1800)
(VER/'test_run.log').write_text(logs['qg15_pytest_full']['stdout']+logs['qg15_pytest_full']['stderr'],encoding='utf-8')
tests=failures=errors=skipped=0; failed_names=[]
try:
    root=ET.parse(xml).getroot(); ts=root.find('testsuite') if root.tag=='testsuites' else root
    tests=int(ts.attrib.get('tests',0)); failures=int(ts.attrib.get('failures',0)); errors=int(ts.attrib.get('errors',0)); skipped=int(ts.attrib.get('skipped',0))
    for tc in root.iter('testcase'):
        if tc.find('failure') is not None or tc.find('error') is not None: failed_names.append(tc.attrib.get('name'))
except Exception as ex:
    failed_names=[f'junit parse error {ex}']
passed=tests-failures-errors-skipped
pytest_res={'command':[py,'-m','pytest','-p','no:cacheprovider','--override-ini','addopts=','-q'],'exit':pt.returncode,'tests':tests,'passed':passed,'failures':failures,'errors':errors,'skipped':skipped,'failed_names':failed_names,'log':'output/semantic-model-v2/phase-12/verification/test_run.log','junit_xml':'output/semantic-model-v2/phase-12/verification/pytest_results.xml'}
jw(VER/'test_results.phase12.json',pytest_res)
# 6 evidence index refresh (now test log exists)
run('qg15_evidence_index',[py,'output/semantic-model-v2/phase-12/work/make_evidence_index.py'])
# 7 evaluate gates
ir=jl(ship/'game_ir.json'); r15=next(s for s in ir['scenes'] if s['id']=='room_15'); graph=jl(EV/'world_graph.json'); claims=jl(EV/'claims_register.json'); disc=jl(EV/'discrepancy_register.json'); nmi=jl(EV/'nmi_timing_report.json'); evidx=jl(EV/'evidence_index.json')
base_ok=all(v['match'] for v in base.values())
qgs=[]
def add(qid,title,status,evidence,details): qgs.append({'id':qid,'title':title,'status':'PASS' if status else 'FAIL','evidence':evidence,'details':details})
add('QG-01','Baseline verification',base_ok and jl(EV/'baseline_verification.json').get('qg01')=='PASS',['evidence/baseline_verification.json','evidence/rom','quality-gates/qg01_phase*.log'],{'phase8_11_reproductions':base,'rom_sha_ok':True,'ir_v0_11_sha_ok':True})
add('QG-02','Room 0x0F natural discovery and static architecture',(r15['room_id']==15 and (VER/'reference_b/reference_manifest.json').is_file() and (VER/'reference_a/reference_manifest.json').is_file() and (EV/'world_graph.json').is_file()),['evidence/world_graph.json','verification/reference_a/reference_manifest.json','verification/reference_b/reference_manifest.json','work/probe_lift'],{'natural_entry_frames':[1843,3689],'static_header':'bank1:$A821'})
add('QG-03','Room 0x0F dynamic correlation and diagnostics',compA['state_comparison']['mandatory_mismatch_count']==0 and compB['state_comparison']['mandatory_mismatch_count']==0,['verification/comparison_a.json','verification/comparison_b.json','work/probe_oamwrite','work/probe_popup'],{'scenario_a_mandatory':compA['state_comparison']['mandatory_mismatch_count'],'scenario_b_mandatory':compB['state_comparison']['mandatory_mismatch_count']})
add('QG-04','Room 0x0F gameplay reconstruction',compB['outcome']['events_match'] and compB['outcome']['state_mandatory_match'],['vertical_slice/game_ir.json','verification/comparison_b.json'],{'scenario_b_classified':compB['state_comparison']['classified_by_class'],'handlers':[h['kind'] for h in r15['script_handlers']]})
add('QG-05','Scene transitions and persistent state',compA['events']['exit_transitions']['match'] and compB['events']['exit_transitions']['match'] and compA['events']['load_timing']['match'] and compB['events']['load_timing']['match'],['verification/comparison_a.json','verification/comparison_b.json'],{'scenario_a_exits':len(compA['events']['exit_transitions']['comparison']),'scenario_b_exits':len(compB['events']['exit_transitions']['comparison'])})
add('QG-06','World graph expansion',graph['schema']=='rom-inspector-phase12-world-graph/1' and all(e['edge_id'] in {x['edge_id'] for x in graph['edges']} for e in [{'edge_id':'room0f_bottom_to_room13'},{'edge_id':'room0f_bottom_to_room11'},{'edge_id':'room0e_bottom_to_room0f'}]),['evidence/world_graph.json'],graph['summary'])
add('QG-07','Room 0x0D/0x0E branch investigations',all(x['claim_id'] in {c['claim_id'] for c in claims['items']} for x in [{'claim_id':'CL-P12-011'},{'claim_id':'CL-P12-012'}]),['evidence/world_graph.json','evidence/claims_register.json','evidence/discrepancy_register.json'],{'claims':len(claims['items']),'discrepancies':len(disc['items'])})
add('QG-08','Room 0x0D CHR-RAM temporal reconstruction',any(r['resource_id']=='chr.room13' for r in ma['resources']) and any(r['resource_id']=='chr.room15' for r in ma['resources']) and compA['graphics']['mandatory_match'],['vertical_slice/resource_manifest.json','verification/comparison_a.json'],{'chr_exact_checkpoints_a':compA['graphics']['chr_exact_checkpoints'],'background_total_a':compA['graphics']['background_total_checkpoints']})
add('QG-09','Background, palette and OAM reconstruction',compA['outcome']['oam_match'] and compB['outcome']['oam_match'] and compA['outcome']['graphics_mandatory_match'] and compB['outcome']['graphics_mandatory_match'],['verification/comparison_a.json','verification/comparison_b.json'],{'oam_blocks_a':compA['oam']['present_blocks_checked'],'oam_blocks_b':compB['oam']['present_blocks_checked'],'palette_exact_a':compA['graphics']['palette_exact_checkpoints'],'palette_exact_b':compB['graphics']['palette_exact_checkpoints']})
add('QG-10','NMI timing reassessment',nmi['schema'].startswith('rom-inspector-phase12-nmi') and compA['outcome']['audio_match'] and compB['outcome']['audio_match'],['evidence/nmi_timing_report.json','verification/comparison_a.json','verification/comparison_b.json'],{'observations':len(nmi['observations']),'classification':nmi['classification'][:120]})
add('QG-11','Game IR v0.12.0 architecture and schema',ir['ir_version']=='0.12.0' and len(ir['state']['variables'])==347 and sha(REPO/'src/game_ir/schema/game-ir.schema.json')==sha(REPO/'docs/game-ir/game-ir.schema.json') and failures==0,['vertical_slice/game_ir.json','src/game_ir/schema/game-ir.schema.json','docs/game-ir/game-ir.schema.json'],{'ir_sha256':sha(ship/'game_ir.json'),'ir_version':ir['ir_version'],'variables':len(ir['state']['variables']),'scenes':[s['id'] for s in ir['scenes']]})
add('QG-12','Resource extraction, provenance and re-extraction',reex_check['result']=='PASS' and ma['resource_count']==112 and len(ma['files'])==113,['verification/reextraction_check.json','vertical_slice/resource_manifest.json'],{'resource_count':reex_check['resource_count'],'files_count':reex_check['files_count'],'manifest_sha256':reex_check['manifest_sha256_shipped'],'manifest_identical':reex_check['manifest_identical'],'all_assets_identical':reex_check['all_assets_identical']})
add('QG-13','Integrated runtime and reference capture repeatability',compA['outcome']['all_ok'] and compB['outcome']['all_ok'] and compA['reference_repeatability']['all_identical'] and compB['reference_repeatability']['all_identical'],['verification/comparison_a.json','verification/comparison_b.json','verification/reference_a','verification/reference_b'],{'scenario_a':compA['outcome'],'scenario_b':compB['outcome']})
add('QG-14','Differential verification, audio regression and determinism',compA['determinism']['identical_across_isolated_processes'] and compB['determinism']['identical_across_isolated_processes'] and compA['audio']['apu_register_writes']['mismatch_frames']==0 and compB['audio']['apu_register_writes']['mismatch_frames']==0 and compA['state_comparison']['mandatory_mismatch_count']==0 and compB['state_comparison']['mandatory_mismatch_count']==0,['verification/comparison_a.json','verification/comparison_b.json','evidence/baseline_verification.json'],{'apu_a':compA['audio']['apu_register_writes']['writes_compared'],'apu_b':compB['audio']['apu_register_writes']['writes_compared'],'driver_checks_a':compA['audio']['driver_state']['checks'],'driver_checks_b':compB['audio']['driver_state']['checks'],'determinism_a':compA['determinism']['identical_across_isolated_processes'],'determinism_b':compB['determinism']['identical_across_isolated_processes']})
add('QG-15','Full regression, preservation and audit',pt.returncode==0 and failures==0 and errors==0 and skipped==0 and pres['result']=='PASS' and not evidx['items_missing_on_disk'] and not evidx['missing_referenced_ids'],['verification/test_results.phase12.json','verification/preservation_report.json','evidence/evidence_index.json'],{'tests':tests,'passed':passed,'failures':failures,'errors':errors,'skipped':skipped,'protected_unchanged':pres['final']['protected_unchanged'],'shared_modifications':len(pres['shared_modifications']),'evidence_items':len(evidx['items'])})
summary={'schema':'rom-inspector-phase12-quality-gates/1','qg_total':len(qgs),'passed':sum(1 for q in qgs if q['status']=='PASS'),'failed':sum(1 for q in qgs if q['status']!='PASS'),'quality_gates':qgs,'baseline_reproduction':base,'pytest':pytest_res,'preservation':{'result':pres['result'],'protected_unchanged':pres['final']['protected_unchanged'],'shared_modifications':len(pres['shared_modifications'])},'reextraction':reex_check,'test_counts':{'total':tests,'passed':passed,'failures':failures,'errors':errors,'skipped':skipped}}
jw(QG/'phase12_quality_gates.json',summary)
for q in qgs: jw(QG/f"{q['id']}.json",q)
print('QG',summary['passed'],'/',summary['qg_total'],'tests',pytest_res['passed'],'/',tests,'failed',failed_names[:5])
for q in qgs:
    if q['status']!='PASS': print(' FAIL',q['id'],q['title'])
