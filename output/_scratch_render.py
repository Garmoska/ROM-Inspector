
import json,sys
sys.path.insert(0,'src')
from game_ir.presentation.session import Room0Session
from PIL import Image
from collections import Counter
ROOM_BACKDROP={0:0x0D,14:0x2C,13:0x2C,15:0x2C,17:0x2C,45:0x2C,46:0x2C,47:0x2C}
ROOM_SPRITE_PAL={0:'palette.room0_sprites_nmi'}
def render_room(session, events=None, tick=None, room=None):
    R=session.renderer; res=session.resources; pres=session.presentation
    v=session.engine.vars; ev=session.engine.events if events is None else events; tick=session.engine.tick if tick is None else tick
    scene=R.scene_for(v)
    W,H=256,224; y_off=8
    rid=int(v.get('scene.room_id',0))
    idx=bytearray([13]*(W*H)); opaque=bytearray(W*H)
    bg_layer=R._layer_for(scene,'background'); bg_tm=res.tilemap(bg_layer['tilemap_ref'])
    bg_chr=R._chr(bg_layer['tileset_ref']); bg_pt=int(bg_layer['pattern_table'])
    bg_pal=[c&0x3f for c in res.palette_colors(bg_layer['palette_ref'])]
    backdrop=ROOM_BACKDROP.get(rid,bg_pal[0])
    idx[:]=bytes([backdrop])*(W*H)
    left=(v['scroll.left_x_hi']<<8)|v['scroll.left_x']; col0=left//8
    for ty in range(bg_tm.height):
        for tx in range(col0,min(bg_tm.width,col0+33)):
            sx0=tx*8-left
            if sx0+8<=0 or sx0>=W: continue
            tile=bg_tm.tiles[ty*bg_tm.width+tx]
            attr=bg_tm.attributes[(ty//4)*(bg_tm.width//4)+(tx//4)] if bg_tm.attributes else 0
            pidx=R._attr_palette(attr,tx,ty)
            for py in range(8):
                ppu_y=ty*8+py
                if ppu_y<8 or ppu_y>191: continue
                cy=ppu_y-y_off
                for px in range(8):
                    sx=sx0+px
                    if 0<=sx<W:
                        c=R._tile_pixel_color(bg_chr,bg_pt,tile,px,py)
                        i=cy*W+sx; idx[i]=backdrop if c==0 else bg_pal[pidx*4+c]&0x3f
                        if c: opaque[i]=1
    oam=R.build_semantic_oam(pres.semantic_oam_vars(v),events=ev,current_tick=tick)['sources']
    sp_ref=ROOM_SPRITE_PAL.get(rid) or scene.get('sprite_palette_ref')
    sp_pal=[c&0x3f for c in res.palette_colors(sp_ref)]
    for src in R.sprite_draw_order(oam):
        recs=oam[src['id']]
        if not recs: continue
        if src['kind']=='metasprite':
            pt=int(src['pattern_table']); pal_ref=src.get('palette_ref')
        elif src['kind']=='world_object_quad':
            obj=R._scene_object(scene,src['object_id']); pt=int(obj['rendering']['pattern_table']); pal_ref=src.get('palette_ref') or obj['rendering']['palette_ref']
        else:
            pt=int(src['pattern_table']); pal_ref=src.get('palette_ref') or R._sprite_palette_ref(src,scene,bg_layer)
        if pal_ref in (None,'$scene.sprites','palette.room0_sprites') or pal_ref==scene.get('sprite_palette_ref'):
            sppal=sp_pal
        else:
            sppal=[c&0x3f for c in res.palette_colors(pal_ref)]
        for y,tile,attr,x in reversed(recs):
            pal_idx=attr&3; hflip=bool(attr&0x40); vflip=bool(attr&0x80); behind=bool(attr&0x20)
            yd=int(y)+1
            for py in range(8):
                ppu_y=yd+py
                if ppu_y<8 or ppu_y>191: continue
                cy=ppu_y-y_off
                for px in range(8):
                    sx=int(x)+px
                    if 0<=sx<W:
                        i=cy*W+sx
                        if behind and opaque[i]: continue
                        c=R._tile_pixel_color(bg_chr,pt,tile,px,py,hflip,vflip)
                        if c==0: continue
                        idx[i]=sppal[pal_idx*4+c]&0x3f
    # transition row 184
    tr_row=184
    bg3=bg_pal[3]&0x3f
    for x in range(W): idx[tr_row*W+x]=backdrop; opaque[tr_row*W+x]=0
    for x in range(1,8): idx[tr_row*W+x]=bg3; opaque[tr_row*W+x]=1
    idx[tr_row*W+0]=13
    # forced blank: ppu 193-194 backdrop, 195-196 13, 229-239 13
    for ppu_y,color in [(193,backdrop),(194,backdrop),(195,13),(196,13)]+[(y,13) for y in range(229,240)]:
        cy=ppu_y-y_off
        if 0<=cy<H:
            idx[cy*W:(cy+1)*W]=bytes([color])*W
            opaque[cy*W:(cy+1)*W]=bytes(W)
    hud=pres.hud_tiles(v)
    hud_meta=R._tilemap_meta('tilemap.hud_raster'); hud_chr=R._chr(hud_meta['tileset_ref']); hud_pt=int(hud_meta['pattern_table'])
    hud_pal=[c&0x3f for c in res.palette_colors('palette.hud_raster')]
    for idx_row,tm_row in enumerate(range(1,5)):
        ppu_base=197+idx_row*8
        for c in range(32):
            tile=hud['tiles'][tm_row][c]; pidx=hud['palette_indices'][tm_row][c]
            for py in range(8):
                ppu_y=ppu_base+py
                if ppu_y>228: continue
                cy=ppu_y-y_off
                if not (0<=cy<H): continue
                left_clipped=197<=ppu_y<=204
                for px in range(8):
                    sx=c*8+px; i=cy*W+sx
                    if left_clipped and sx<8:
                        idx[i]=13; opaque[i]=0; continue
                    col=R._tile_pixel_color(hud_chr,hud_pt,tile,px,py)
                    idx[i]=hud_pal[pidx*4+col]&0x3f
                    if col: opaque[i]=1
    slots=pres.hud_oam_slots(v)
    for slot in sorted(slots,reverse=True):
        if slot==0: continue
        y,tile,attr,x=slots[slot]; pidx=attr&3; behind=True
        yd=int(y)+1
        for py in range(8):
            ppu_y=yd+py
            if ppu_y<205 or ppu_y>220: continue
            cy=ppu_y-y_off
            for px in range(8):
                sx=int(x)+px
                if 0<=sx<W:
                    i=cy*W+sx
                    if behind and opaque[i]: continue
                    col=R._tile_pixel_color(hud_chr,0,tile,px,py)
                    if col==0: continue
                    idx[i]=sp_pal[pidx*4+col]&0x3f
    return idx
