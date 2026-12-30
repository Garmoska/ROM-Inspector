import sys, copy, json, math, time
from pathlib import Path
ROOT=Path('C:/Leonov/ROM-Inspector-git'); sys.path.insert(0,str(ROOT/'src')); sys.path.insert(0,str(ROOT/'tools/game_ir')); sys.path.insert(0,str(ROOT/'output/phase-68/scratch'))
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
import phase64_67_mgplan as M
import plan_b14 as P
ACTS=P.ACTS; nstars=P.nstars
ROUTE=json.load(open(ROOT/'output/phase-68/scratch/b14_route_8.json'))['points']
STARS=P.STAR_ABS  # abs coord; worldY = abs-192
STAR_WY=[a-192 for a in STARS]
STAR_X=P.STAR_X
def wpos(e):
    mc=e._cget(0x4E); b8=e._cget(0x3B8); fine=e._cget(0x0F)&7; a2=e._cget(0xA2); a3=e._cget(0xA3)
    y0=32*(mc-6)+8*(b8&3)+fine
    return a2, y0+a3, y0
def run(lead=10, verbose=True, max_ticks=15000, log_every=500, route=ROUTE):
    base=Engine(copy.deepcopy(P.IR), ResourceManager(P.IR, P.IR_PATH.parent)); base._invoke_special_entry(0x7E)
    actlog=[]
    e=base; t=0; t0=time.perf_counter()
    # precompute nearest route index quickly by scanning
    while t<max_ticks:
        ph=e._mg21_state().get('bank14',{}).get('phase')
        if ph=='completion':
            if verbose: print('COMPLETION at t',t,'stars',nstars(e),'sec',round(time.perf_counter()-t0,1))
            return actlog,e
        if e.get('mg.active')==0:
            if verbose: print('ENDED t',t,'res',e.get('mg.result'),'stars',nstars(e))
            return actlog,e
        x,wy,y0=wpos(e)
        mc=e._cget(0x4E)
        if mc>=0x8B:
            acts={'down'}
        else:
            # find nearest route index by 2D distance (prefer route points near wy)
            besti=0; bestd=1e9
            for i,(rx,ry) in enumerate(route):
                d=(rx-x)**2 + ((ry-wy)*0.35)**2
                if d<bestd: bestd=d; besti=i
            ti=min(len(route)-1, besti+lead)
            tx,ty=route[ti]
            # star targeting: if near an uncollected star (within 120 y and ahead/behind), aim at it
            target_star=None
            for i in range(10):
                g=30 if i<8 else 31
                bit=1<<i if i<8 else (1<<(i-8))
                if not (e.get(f'secret.flag_byte{g}') & bit): continue
                if abs(STAR_WY[i]-wy) < 130:
                    target_star=i; break
            if target_star is not None:
                sx=STAR_X[target_star]; sy=STAR_WY[target_star]
                tx=sx
                # vertical target: aim to pass through sy
                if wy < sy-6: ty=sy+20
                elif wy > sy+6: ty=sy-40
                else: ty=wy
            dx=tx-x; dy=ty-wy
            # hysteresis thresholds
            acts=set()
            right = dx > 3
            left = dx < -3
            down = dy > -2
            up = dy < -6
            if right and not left:
                acts.add('right')
                if up: acts.add('up')
                elif down: acts.add('down')
            elif left and not right:
                acts.add('left')
                if up: acts.add('up')
                elif down: acts.add('down')
            else:
                if up and not down: acts.add('up')
                elif down: acts.add('down')
        e=M.clone_mg(e)  # avoid mutating? actually can step e directly; mg_step mutates in place
        M.mg_step(e,acts)
        actlog.append(tuple(sorted(acts)))
        t+=1
        if verbose and t%log_every==0:
            x,wy,y0=wpos(e)
            print(t,'mc',hex(e._cget(0x4E)),'x',x,'wy',wy,'A3',hex(e._cget(0xA3)),'9B',hex(e._cget(0x9B)),'8A',e._cget(0x8A),'stars',nstars(e),'phase',e._mg21_state().get('bank14',{}).get('phase'),'sec',round(time.perf_counter()-t0,1), flush=True)
    print('TIMEOUT t',t,'stars',nstars(e),'mc',hex(e._cget(0x4E)),'x/wy',wpos(e),'phase',e._mg21_state().get('bank14',{}).get('phase'))
    return actlog,e
if __name__=='__main__':
    lead=int(sys.argv[1]) if len(sys.argv)>1 else 10
    log,e=run(lead=lead)
    (ROOT/'output/phase-68/scratch/b14_follow.json').write_text(json.dumps({'actions':[list(a) for a in log],'stars':nstars(e),'result':e.get('mg.result'),'room':e.get('scene.room_id'),'phase':e._mg21_state().get('bank14',{}).get('phase')}))
