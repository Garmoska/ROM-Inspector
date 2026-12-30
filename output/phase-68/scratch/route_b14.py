import sys, heapq, json
from collections import deque
sys.path.insert(0,'output/phase-68/scratch')
import rivermap as RM
STEP=4
W=256//STEP
YMAX=4500
def passable_val(v): return (0x90<=v<0xA2) or (v>=0xC3)
def ok(x,y,clear):
    if x<6 or x>249 or y<0 or y>=YMAX: return False
    for dx,dy in ((0,0),(clear,0),(-clear,0),(0,clear),(0,-clear)):
        xx=x+dx; yy=y+dy
        if xx<0 or xx>=256 or yy<0 or yy>=YMAX: return False
        if not passable_val(RM.col_at(xx,yy)): return False
    return True
def plan(clear=4):
    # cache ok
    cache={}
    def okc(x,y):
        k=(x,y)
        if k not in cache: cache[k]=ok(x,y,clear)
        return cache[k]
    def idx(x,y): return (x//STEP)+(y//STEP)*W
    def xy(i): return (i%W)*STEP,(i//W)*STEP
    def bfs(sx,sy,tx,ty,maxexp=400000):
        # A* with vertical progress heuristic; find path to any cell within 16px of target
        start=(sx//STEP,sy//STEP); goal=(tx//STEP,ty//STEP)
        pq=[(abs(sx-tx)+abs(sy-ty),0,start)]
        parent={start:None}
        g={start:0}
        exp=0
        while pq and exp<maxexp:
            f,c,cur=heapq.heappop(pq); exp+=1
            cx,cy=cur
            if abs(cx*STEP-tx)<=16 and abs(cy*STEP-ty)<=16:
                path=[]
                while cur is not None:
                    path.append((cur[0]*STEP,cur[1]*STEP)); cur=parent[cur]
                return path[::-1]
            if g.get(cur,1e9)<c: continue
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1)):
                nx,ny=cx+dx,cy+dy
                if nx<0 or nx>=W or ny<0 or ny>=YMAX//STEP: continue
                px,py=nx*STEP,ny*STEP
                if not okc(px,py): continue
                nc=c+(14 if dx and dy else 10)
                if nc<g.get((nx,ny),1e9):
                    g[(nx,ny)]=nc; parent[(nx,ny)]=cur
                    h=abs(px-tx)+abs(py-ty)
                    heapq.heappush(pq,(nc+h,nc,(nx,ny)))
        return None
    pts=[(96,112)]+list(RM.STARS)+[(180,4340)]
    full=[]
    for i in range(len(pts)-1):
        a=pts[i]; b=pts[i+1]
        p=bfs(a[0],a[1],b[0],b[1])
        if p is None:
            print('NO PATH leg',i,a,b); return None
        print('leg',i,a,'->',b,'len',len(p))
        if full: p=p[1:]
        full+=p
    print('total points',len(full))
    return full
if __name__=='__main__':
    for clear in (4,8):
        print('=== clear',clear)
        p=plan(clear)
        if p:
            json.dump({'clear':clear,'points':p}, open(f'output/phase-68/scratch/b14_route_{clear}.json','w'))
            # print x at each Y every 64px
            prof={}
            for x,y in p:
                prof[y//64*64]=x
            print('profile:',sorted(prof.items())[:100])
