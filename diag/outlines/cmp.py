import sys
sys.path.insert(0,'diag/outlines')
import viz
from PIL import Image
def side(case, box, name, passes, scale=64, tag='x1', out=None):
    a=viz.load('diag/outlines/base_%s.pkl'%case); b=viz.load('diag/outlines/%s_%s.pkl'%(tag,case))
    viz.closeup(a,box,'diag/outlines/_a.png',scale=scale,passes=passes,dots=True,title='BASELINE '+name)
    viz.closeup(b,box,'diag/outlines/_b.png',scale=scale,passes=passes,dots=True,title=tag.upper()+' '+name)
    A=Image.open('diag/outlines/_a.png'); B=Image.open('diag/outlines/_b.png')
    t=Image.new('RGB',(A.width*2+6,A.height),'white'); t.paste(A,(0,0)); t.paste(B,(A.width+6,0)); t.save(out or 'diag/outlines/cmp_%s_%s_%s.png'%(tag,case,name))
if __name__=='__main__':
    tag=sys.argv[1] if len(sys.argv)>1 else 'x1'
    side('bull',(15,15,24,22),'hornjunc',[2],tag=tag)
    side('bull',(13,25,21,32),'earjunc',[2],tag=tag)
    side('bull',(5,1,12,8),'horntip',[2],tag=tag)
    side('frog',(21,9,28,16),'eyes',[5],tag=tag)
    side('frog',(55,45,63,55),'hand_r',[5],tag=tag,scale=56)
    side('saints',(14.5,9.5,20.5,18.5),'tipjunc',[9],scale=80,tag=tag)
    side('saints',(8,18.5,14,24.5),'hook',[9],scale=80,tag=tag)
    side('saints',(22,0.5,29,6.5),'tipA',[9],scale=80,tag=tag)
    side('saints',(13,22.5,20,28.5),'D',[9],scale=80,tag=tag)
