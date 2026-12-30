import os, sys, json
os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT','1')
os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')
sys.path.insert(0,'src'); sys.path.insert(0,'tests/game_ir')
from pathlib import Path
import pygame
pygame.init()
ROOT=Path('C:/Leonov/ROM-Inspector-git')
OUT=ROOT/'output/phase-68/screens'; OUT.mkdir(parents=True,exist_ok=True)
IR=ROOT/'release/game_ir_0_22_2/game_ir.json'
from game_ir.presentation.game_app import GameApplication, STATE_TITLE, STATE_PLAYING
from game_ir.presentation import Room0Session
import test_phase68 as T
shots=[]
def save_surface(surf,name,desc):
    p=OUT/name; pygame.image.save(surf,str(p)); shots.append({'file':name,'description':desc,'size':list(surf.get_size())})
# app screens
tmp=ROOT/'output/phase-68/_tmp_app'
app=GameApplication(data_dir=tmp,audio_enabled=False)
save_surface(app.logical_render(),'01_title.png','Title screen: New Game / Options / Exit')
app.new_game()
app.update(1/60)
save_surface(app.logical_render(),'02_gameplay_room0.png','New game in room 0x00 with player, HUD score/lives and treehouse interior')
app.session.engine._bc_dialog(4)
app.session.step(set())
save_surface(app.logical_render(),'03_dialogue_overlay.png','Modal dialogue overlay (A/Enter advance)')
while int(app.session.engine.get('dialog.mode'))!=0:
    app.session.step({'a'}); app.session.step(set())
app.pause()
save_surface(app.logical_render(),'04_pause_menu.png','Pause menu: Resume / Restart / Save Game / Return to Title')
app.resume()
eng=app.session.engine
eng.set('secret.popup_value',0); eng.set('ending.ready',1)
app._on_tick(app.session.step(set()))
save_surface(app.logical_render(),'05_ending_page1.png','Ending credits page 1/8 (controlled ending-ready state)')
app.close()
# minigame screens via session
for bank,entry,name,desc,ticks in [
    (9,0x7B,'06_bank9_showdown_play.png','Bank 9 Showdown gameplay (controlled entry)',820),
    (10,0x7F,'07_bank10_bubble_play.png','Bank 10 Bubble Dizzy gameplay (controlled entry)',1400),
    (11,0x7C,'08_bank11_archery_play.png','Bank 11 Archery gameplay (controlled entry doorway state)',60),
    (13,0x7D,'09_bank13_minecart_play.png','Bank 13 Mine Cart gameplay (controlled entry)',80),
    (14,0x7E,'10_bank14_rapids_play.png','Bank 14 Down the Rapids gameplay (controlled entry)',420),
]:
    try:
        s=Room0Session(str(IR),key_bindings={})
        if bank==11:
            e=T._controlled(0x1D,1784,144); e.set('item.flag_0722',0x82); e.set('queue.b1',37)
            for t in range(45):
                e.step({'b'} if t<4 else set())
                if e.get('mg.active')!=0: break
            s.engine=e
        else:
            s.engine._invoke_special_entry(entry)
        for t in range(ticks):
            s.step(set())
        frame=s.render()
        if frame is not None:
            surf=pygame.image.frombuffer(frame.rgb,(256,224),'RGB').copy()
            save_surface(surf,name,desc)
        else:
            shots.append({'file':name,'error':'render returned None'})
    except Exception as ex:
        shots.append({'file':name,'error':repr(ex)})
pygame.quit()
(ROOT/'output/phase-68/scratch/_shots.json').write_text(json.dumps(shots,indent=1))
print(json.dumps(shots,indent=1))
