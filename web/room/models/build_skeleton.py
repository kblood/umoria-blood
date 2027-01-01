import bpy as b, os, math
from math import *
from mathutils import Vector as V
os.chdir(os.path.dirname(os.path.abspath(__file__)))
b.ops.wm.read_factory_settings(use_empty=True)
sc=b.context.scene
verts=[]; faces=[]; colors=[]; groups={}; joints={}
def joint(name,p,parent=None):
 global current
 current=name;joints[name]=(V(p),parent);groups[name]=[]
def mesh(v,f,c):
 i=len(verts);verts.extend(v);groups[current].extend(range(i,i+len(v)))
 for face in f: faces.append(tuple(i+x for x in face));colors.append(c)
def loft(rows,c,n=8):
 v=[V(p)+V((a*cos(t*2*pi/n),d*sin(t*2*pi/n),0)) for p,a,d in rows for t in range(n)]
 rings(v,n,c)
def rings(v,n,c):
 f=[list(reversed(range(n))),list(range(len(v)-n,len(v)))]
 for i in range(0,len(v)-n,n):
  for j in range(n):
   a=i+j;k=i+(j+1)%n;f.append((a,k,k+n,a+n))
 mesh(v,f,c)
def oval(p,r,c=0,n=8):
 x,y,z=p;a,d,h=r
 loft([((x,y,z+h*t),a*s,d*s) for t,s in [(-1,.35),(-.54,.87),(.21,1),(.81,.72),(1,.32)]],c,n)
def tube(points,r,c=0,n=6):
 ps=list(map(V,points));v=[];u=None
 for i,p in enumerate(ps):
  w=(ps[min(i+1,len(ps)-1)]-ps[max(0,i-1)]).normalized()
  u=w.orthogonal().normalized() if u is None else (u-w*u.dot(w)).normalized()
  a=w.cross(u);rad=r[i] if isinstance(r,list) else r
  for j in range(n):
   t=2*pi*j/n;v.append(p+rad*(u*cos(t)+a*sin(t)))
 rings(v,n,c)
def rod(a,d,r,c=0,n=6):tube([a,d],r,c,n)
def long(a,d,r):
 a=V(a);d=V(d)
 tube([a.lerp(d,t) for t in (0,.09,.24,.62,.86,.95,1)],[r*s for s in (1,1.22,.72,.56,.83,1.24,1)])
def plate(poly,axis,x,h,c):
 v=[]
 for offset in (-h,h):
  for p in poly:
   q=list(p);q.insert(axis,x+offset);v.append(q)
 rings(v,len(poly),c)
joint('hips',(0,0,1.47))
oval((0,0,1.45),(.19,.13,.17))
for s in (-1,1):
 tube([(0,-.08,1.36),(.16*s,-.12,1.32),(.28*s,0,1.47),(.32*s,.02,1.6)],[.046,.058,.099,.12])
 loft([((.26*s,0,1.49),.07,.08),((.3*s,.01,1.64),.135,.145),((.33*s,0,1.71),.09,.11)],0)
for z,r,h,c in [(1.608,.414,.156,3),(1.68,.42,.029,4),(1.545,.406,.025,4)]:
 loft([((0,0,z+t*h),r,.206) for t in (-.5,.5)],c,12)
oval((0,-.21,1.62),(.108,.036,.103),4,6)
oval((0,-.247,1.62),(.055,.016,.06),6,6)
for s in (-1,1):
 plate([(.01*s,1.55),(.19*s,1.55),(.21*s,1.19),(.09*s,1.08)],1,-.19,.018,5)
joint('chest',(0,0,1.65),'hips')
for i in range(11):
 z=1.71+i*.086;y=.105+.062*sin(i*.36)
 oval((0,y,z),(.086,.08,.054),0,6);rod((0,y,z),(0,y+.115,z-.03),[.044,.018],1,5)
tube([(0,-.193,1.902),(0,-.233,2.22),(0,-.19,2.42)],[.035,.069,.081])
for s in (-1,1):
 for i,w in enumerate([.31,.375,.416,.412,.355]):
  z=1.99+i*.1
  tube([(s*w*sin(t),.007+.208*cos(t),z-.11*sin(t*.92)-.028*t) for t in [0,.5,1,1.55,2.05,2.5,3.045 if i else 2.78]],.034,0,6)
 tube([(0,-.188,2.38),(.21*s,-.16,2.44),(.43*s,-.04,2.43)],.048)
 oval((.223*s,.15,2.31),(.144,.046,.138),1,6)
rod((0,.06,2.39),(0,.03,2.73),.082)
for i in range(3):oval((0,-.01,2.45+i*.07),(.335-i*.035,.266,.085),5 if i!=1 else 6,10)
tube([(.21,.12,2.54),(.46,.29,2.36),(.52,.38,2.07),(.68,.42,1.91)],[.104,.103,.08,.012],5,5)
joint('skull',(0,.01,2.59),'chest')
loft([((0,y,z),a,d) for z,y,a,d in [(2.74,-.08,.165,.163),(2.86,-.034,.272,.24),(3.04,-.019,.322,.292),(3.2,0,.303,.27),(3.31,.01,.215,.2),(3.35,.01,.116,.107)]],0,12)
oval((0,-.168,2.725),(.181,.13,.09),2)
for s in (-1,1):
 oval((s*.205,-.215,2.858),(.081,.066,.059))
 oval((s*.137,-.267,2.984),(.112,.051,.109),2,8)
 oval((s*.134,-.319,2.974),(.033,.014,.025),7,6)
 tube([(s*.014,-.31,3.043),(s*.147,-.306,3.09),(s*.266,-.21,3.085)],[.045,.054,.03])
 tube([(s*.213,-.12,2.85),(s*.166,-.21,2.669),(s*.09,-.26,2.64),(0,-.267,2.64)],[.046,.044,.048,.045])
 for i in range(3):
  x=s*(.027+i*.052);y=-.295+i*i*.006
  rod((x,y,2.816),(x,y,2.731+.01*(i==2)),[.037,.024],0,5)
  rod((x,y,2.659),(x,y,2.704),[.03,.022],1,5)
plate([(-.052,2.815),(0,2.926),(.052,2.815)],1,-.303,.013,2)
for z,r,c in [(3.166,.324,3),(3.201,.321,4),(3.134,.331,4)]:
 loft([((0,-.008,z+t),r,r*.921) for t in (-.012,.012)] if c==4 else [((0,-.008,z+t),r,r*.921) for t in (-.038,.038)],c,12)
plate([(-.066,3.17),(0,3.265),(.066,3.17),(0,3.093)],1,-.315,.016,4)
for s,L in [(-1,'L'),(1,'R')]:
 def p(x,y,z):return (s*x,y,z)
 hip=p(.245,0,1.425);k=p(.322,-.108,.815);ank=p(.359,.028,.172)
 joint('thigh'+L,hip,'hips');long(hip,k,.077)
 joint('shin'+L,k,'thigh'+L);long(k,ank,.065)
 rod(p(.388,-.087,.767),p(.415,.02,.203),[.033,.021])
 oval(p(.321,-.155,.82),(.086,.065,.09),1,6)
 for z in [.315,.391,.65]:
  y=.028-(z-.172)*.21;rod(p(.374,y,z),p(.374,y,z+.055),.091,3,8)
 joint('foot'+L,ank,'shin'+L);oval(p(.36,0,.104),(.103,.134,.089))
 for i in range(4):
  x=.292+i*.052;long(p(.36+(x-.36)*.57,-.06,.119),p(x,-.256+.018*i,.057),.027)
  rod(p(x,-.245+.018*i,.055),p(x,-.327+.023*i,.044),.034)
 sh=p(.494,0,2.404);el=p(.613,-.035,1.922);wr=p(.659,-.329,1.604)
 joint('arm'+L,sh,'chest');long(sh,el,.065);oval(sh,(.097,.099,.101))
 if s==-1:
  for i in range(2):
   z=2.27+i*.114
   loft([(p(.527,0,z),.232,.251),(p(.528,0,z+.079),.222,.244),(p(.489,0,z+.189),.139,.166),(p(.484,0,z+.222),.084,.092)],8,9)
   rod(p(.527,0,z),p(.527,0,z+.039),.254,4,9)
   for x in [.424,.583]:oval(p(x,-.228,z+.064),(.026,.023,.027),4,5)
 else:
  for z in [2.216,2.283]:rod(p(.54,0,z),p(.526,0,z+.052),.085,3)
 joint('forearm'+L,el,'arm'+L)
 for a in [-.037,.037]:long(p(.613+a,-.035,1.922),p(.659+a,-.329,1.604),.035)
 E=V(el);W=V(wr)
 for t,h,c in [(.48,.44,3),(.48,.063,4),(.86,.06,4)]:rod(E.lerp(W,t),E.lerp(W,t+h),[.101,.086] if c==3 else .105,c,8)
 joint('hand'+L,wr,'forearm'+L)
 oval(p(.66,-.369,1.524),(.069,.092,.09),1,6)
 for i in range(4):
  y=-.467+i*.052
  tube([p(.682,y,1.55),p(.729,y,1.466),p(.677,y,1.409),p(.615,y,1.438 if s>0 else 1.382)],.023,0,5)
 rod(p(.614,-.326,1.54),p(.589,-.451,1.463),.032)
 if s==1:
  rod((.66,-.1,1.46),(.66,-.72,1.46),.044,3,8)
  oval((.66,-.116,1.46),(.073,.074,.073),4,6)
  tube([(.66,-.676,1.242),(.66,-.617,1.46),(.66,-.57,1.665)],[.036,.068,.035],4)
  def blade(poly,x,h,c):plate([(y,1.46+z+.25*(y+.64)) for y,z in poly],0,x,h,c)
  blade([(-.64,.073),(-1.43,.121),(-1.675,.242),(-1.56,-.119),(-1.38,-.16),(-1.32,-.095),(-1.29,-.149),(-.79,-.116),(-.72,-.063),(-.64,-.063)],.66,.038,8)
  for x in [.62,.70]:
   blade([(-1.675,.242),(-1.56,-.119),(-1.38,-.16),(-1.32,-.095),(-1.29,-.149),(-.79,-.116),(-.72,-.063),(-1.49,-.048)],x,.003,9)
   blade([(-.695,.038),(-1.41,.076),(-1.22,.026)],x,.004,4)
def obj(data):
 o=b.data.objects.new(data.name,data);sc.collection.objects.link(o);return o
arm=obj(b.data.armatures.new('Cairn'));b.context.view_layer.objects.active=arm;arm.select_set(True)
b.ops.object.mode_set(mode='EDIT')
for name,(p,parent) in joints.items():
 j=arm.data.edit_bones.new(name);j.head=p;j.tail=p+V((0,.13,0))
 if parent:j.parent=arm.data.edit_bones[parent]
b.ops.object.mode_set(mode='OBJECT')
m=b.data.meshes.new('Tollkeeper');m.from_pydata(verts,[],faces);body=obj(m)
for i,col in enumerate(['ebd9b2','ba9968','170f18','542b24','d48b39','006263','0b9892','49ffdf','324059','bad8de']):
 mat=b.data.materials.new(col);mat.use_nodes=True;bs=mat.node_tree.nodes.get('Principled BSDF')
 rgba=[(x/255)**2.2 for x in bytes.fromhex(col)]+[1]
 bs.inputs['Base Color'].default_value=rgba;bs.inputs['Roughness'].default_value=.56
 if i==7:bs.inputs['Emission Color'].default_value=rgba;bs.inputs['Emission Strength'].default_value=3
 if i in (4,8,9):bs.inputs['Metallic'].default_value=.48
 m.materials.append(mat)
for f,c in zip(m.polygons,colors):f.material_index=c
for name,ids in groups.items():body.vertex_groups.new(name=name).add(ids,1,'REPLACE')
body.parent=arm;body.modifiers.new('Rig','ARMATURE').object=arm
arm.select_set(False);body.select_set(True);b.context.view_layer.objects.active=body
b.ops.object.mode_set(mode='EDIT');b.ops.mesh.select_all(action='SELECT');b.ops.mesh.normals_make_consistent();b.ops.object.mode_set(mode='OBJECT')
print('TRIS',sum(len(f)-2 for f in faces))
sc.render.fps=24;arm.animation_data_create()
for clip,length in [('idle',64),('walk',24),('attack',32)]:
 act=b.data.actions.new(clip);act.use_fake_user=True;arm.animation_data.action=act
 for frame in range(0,length+1,2):
  t=2*pi*frame/length;v=sin(t);w=cos(t);walk=clip=='walk'
  pose={'handR':(0,0,29),'chest':(3+2*v,0,-6),'skull':(-3,4*w,6),'armR':(-9+3*v,5,0),'armL':(8,-5,0),'forearmL':(-8,0,0)}
  loc=(0,0,.009*v)
  if walk:
   loc=(.047*v,0,-.051*cos(2*t)-.057);pose.update(chest=(7,3*v,11*w),skull=(-6,0,-10*w))
   for side,s in [('R',1),('L',-1)]:
    bend=9+36*max(0,s*v);a=23*s*w-bend*.42
    pose['thigh'+side]=(a,0,0);pose['shin'+side]=(bend,0,0);pose['foot'+side]=(-a-bend+13*max(0,s*v),0,0);pose['arm'+side]=(-24*s*w,6*s,0)
  if clip=='attack':
   keys=[(0,0,0),(6,.72,0),(12,1,0),(14,.74,.27),(18,0,1),(22,0,.91),(26,0,.42),(32,0,0)]
   for (a,u,h),(d,U,H) in zip(keys,keys[1:]):
    if a<=frame<=d:
     q=(frame-a)/(d-a);u+=(U-u)*q;h+=(H-h)*q;break
   loc=(-.06*u+.064*h,.066*u-.107*h,-.033*u-.049*h)
   pose.update(chest=(3-13*u+21*h,8*u-7*h,-6+41*u-42*h),skull=(-3+10*u-15*h,0,6-32*u+31*h),armR=(-9-113*u-40*h,5+26*u,17*u-24*h),forearmR=(-34*u+19*h,0,0),handR=(19*u+4*h,0,29*(1-u-h)),armL=(8-41*u+45*h,-5-21*h,0))
   for side in ['L','R']:
    pose['thigh'+side]=(-18*u-13*h,0,0);pose['shin'+side]=(30*u+33*h,0,0);pose['foot'+side]=(-12*u-20*h,0,0)
  for j in arm.pose.bones:
   j.rotation_mode='XYZ';j.rotation_euler=tuple(map(radians,pose.get(j.name,(0,0,0))));j.keyframe_insert('rotation_euler',frame=frame)
   if j.name=='hips':j.location=loc;j.keyframe_insert('location',frame=frame)
sc.frame_start=0;arm.animation_data.action=b.data.actions["idle"];sc.frame_set(0)
b.ops.export_scene.gltf(filepath=os.path.abspath('skeleton.glb'),export_animation_mode='ACTIONS',export_force_sampling=True,export_yup=True)
sc.render.engine='CYCLES';sc.cycles.samples=5;sc.cycles.use_denoising=True
sc.render.resolution_x=sc.render.resolution_y=640;sc.render.resolution_percentage=100
sc.world=b.data.worlds.new('Slate');sc.world.color=(.027,.04,.063)
def aim(o,p):o.rotation_euler=(V(p)-o.location).to_track_quat('-Z','Y').to_euler()
for p,power,color in [((-3,-4,6),520,(1,.84,.65)),((4,-2,4),310,(.65,.85,1)),((1,3,5),690,(.48,.8,1))]:
 l=obj(b.data.lights.new('Soft','AREA'));l.location=p;l.data.energy=power;l.data.size=4;l.data.color=color;aim(l,(0,0,1.7))
cam=obj(b.data.cameras.new('Portrait'));sc.camera=cam;cam.data.type='ORTHO'
os.makedirs('renders',exist_ok=True)
for name,ang,elev,clip,f,size in [('front',0,0,'idle',1,3.8),('game',-36,39,'idle',1,3.9),('side',90,0,'idle',1,4),('back',180,0,'idle',1,3.8),('quarter',-38,10,'idle',1,3.9),('walk',52,14,'walk',1,4),('walk2',52,14,'walk',13,4),('attack',48,14,'attack',13,5.7),('attack2',48,14,'attack',19,4.6)]:
 arm.animation_data.action=b.data.actions[clip];sc.frame_set(f-1);a,e=map(radians,(ang,elev));target=V((0,-.12,2.4 if name=='attack' else 1.65))
 cam.location=target+8*V((sin(a)*cos(e),-cos(a)*cos(e),sin(e)));aim(cam,target);cam.data.ortho_scale=size
 sc.render.filepath=os.path.abspath('renders/'+name+'.png');b.ops.render.render(write_still=True)
