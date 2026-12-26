import json,os
W='/tmp/w/wan/';S='/tmp/w/st/';K='/tmp/w/keep/'
def s(n): return W+n+'.mp4' if os.path.exists(W+n+'.mp4') else S+n+'.jpg'
v=lambda n:f'/tmp/w/v/{n}.wav'
L=[dict(who='f',wav=v('f1_Zephyr'),gap=0,speed=1.22,subs=[['자기야, 우리'],['캠핑카에서 잘래?']]),
dict(who='m',wav=v('m1b'),gap=0,subs=[['비싸잖아']]),
dict(who='f',wav=v('f2_Zephyr'),gap=0,subs=[['55,000원']]),
dict(who='m',wav=v('m2_Puck'),gap=.03,subs=[['진짜? 어딘데?']]),
dict(who='f',wav=v('f3_Zephyr'),gap=.03,subs=[['강화 석모도'],['바다 앞에 캠핑카가'],['서른 대 넘게 서 있는데'],['이게 다 방이야']]),
dict(who='m',wav=v('m3_Puck'),gap=.03,subs=[['그럼 나'],['운전 안 해도 돼?']]),
dict(who='f',wav=v('f4b'),gap=.03,subs=[['응',.55],['해 질 때 해먹에 누워서',1.38],['노을 보고',.62],['밤엔 불멍하자',1.3]]),
dict(who='m',wav=v('m4_Puck'),gap=.03,subs=[['오, 언제 갈까?']]),
dict(who='f',wav=v('f5_Zephyr'),gap=.03,subs=[['이거 받은 사람이'],['연차 쓰기!']])]
C=[dict(line=0,src=s('hero'),z0=1.0,z1=1.1,px=.6,py=.75),dict(line=1,src=S+'e_in.jpg',z0=1.24,z1=1.32,py=0.0),dict(line=2,src=s('sun'),z0=1.0,z1=1.05,slow=1.2),
dict(line=3,src=S+'c_coast.jpg',z0=1.02,z1=1.09,py=.7),dict(line=4,sub=1,src=s('row2'),slow=1.3),dict(line=4,sub=2,src=S+'d_night.jpg',z0=1.05,z1=1.14,py=.4),dict(line=4,sub=3,src=s('b_out'),z0=1.0,z1=1.05,px=.3,py=.75),
dict(line=5,src=K+'k5c-x4.jpg',z0=1.03,z1=1.08,py=.9,warm=1),dict(line=6,sub=1,src=s('g_ham'),slow=1.3),dict(line=6,sub=2,src=s('j_sun'),z0=1.05,z1=1.1,px=.9,py=.4),dict(line=6,sub=3,src=s('i_fire'),z0=1.3,z1=1.4,px=.8,py=1.0,slow=1.3),
dict(line=7,src=S+'k_deck.jpg',z0=1.03,z1=1.08),dict(line=8,src=s('hero'),z0=1.1,z1=1.0,px=.6,py=.75,slow=1.3)]
json.dump(dict(lines=L,cuts=C,price=dict(line=2,sub=0,big='55,000원',small='평일 1박 · 2인'),title=[['자기야, 우리',96,440],['캠핑카에서 잘래?',124,550],['평일 1박 5만원대',76,712]],speed=1.12,bgm='/tmp/w/mus/Funkeriffic.mp3',bgm_below=9,out='/tmp/w/out4'),open('d.json','w'),ensure_ascii=False)
