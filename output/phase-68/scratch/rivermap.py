import sys, copy, json, functools
sys.path.insert(0,'output/phase-68/scratch')
import plan_b14 as P
from game_ir.runtime.engine import Engine
from game_ir.systems.resources import ResourceManager
_base=None
def base():
    global _base
    if _base is None:
        _base=Engine(copy.deepcopy(P.IR), ResourceManager(P.IR, P.IR_PATH.parent)); _base._invoke_special_entry(0x7E)
    return _base
def r(addr): return base()._mg20_r(14, addr)
@functools.lru_cache(maxsize=None)
def rec_for(row,xchunk):
    mb=r(0xAC53 + 8*row + xchunk)
    taddr=(0x99B1+2*mb)&0xFFFF
    return r(taddr)|(r((taddr+1)&0xFFFF)<<8)
def col_at(x,wy):
    if wy<0: return 0
    row=wy//32
    if row<0 or row>=140: return 0
    rec=rec_for(row,x&0x1F)
    # careful: map byte depends on x>>5 (0..7) within the row's 8 bytes
    rec=rec_for(row,(x>>5)&7)
    off=((wy&31)//8)*4 + ((x&31)//8)
    return r((rec+off)&0xFFFF)
def water_at(x,wy):
    v=col_at(x,wy)
    return (0x90<=v<0xA2) or (0xC3<=v<0xC9)
def water_like(v): return (0x90<=v<0xA2) or (0xC3<=v<0xC9)
STARS=[(96,288),(176,576),(80,880),(106,1424),(80,1792),(42,2040),(106,2416),(120,3008),(128,3512),(128,4160)]
if __name__=='__main__':
    import sys as _s
    y0=int(_s.argv[1]) if len(_s.argv)>1 else 0
    y1=int(_s.argv[2]) if len(_s.argv)>2 else 4400
    step=int(_s.argv[3]) if len(_s.argv)>3 else 16
    for wy in range(y0,y1,step):
        chars=[]
        for x in range(0,256,8):
            v=col_at(x+4,wy+step//2)
            chars.append('.' if water_like(v) else '#')
        line=chars
        for i,(sx,sy) in enumerate(STARS):
            if abs(sy-wy)<=step//2: line[sx//8]='S'
        # start marker / goal
        if abs(wy-52)<=step//2: line[0x10//8]='@'
        if 4320<=wy<=4360: line[0xB4//8]='G'
        print(f'{wy:4d} {"".join(line)}')
