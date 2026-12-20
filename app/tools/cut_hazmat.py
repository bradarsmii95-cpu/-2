from pathlib import Path
from PIL import Image, ImageDraw, ImageChops, ImageFilter
import math

root=Path("assets/characters/hazmat")
out=Path("app/src/main/res/drawable-nodpi")
out.mkdir(parents=True,exist_ok=True)

# Legacy layer output is kept so older app builds remain reproducible.
polygons={
"head":[(438,24),(600,24),(642,90),(646,190),(620,258),(570,278),(470,270),(430,220),(425,100)],
"torso":[(390,218),(438,205),(480,235),(590,230),(650,205),(690,250),(710,420),(704,570),(670,665),(600,665),(470,650),(400,625),(380,500)],
"arm_l_upper":[(405,220),(450,225),(475,265),(445,345),(405,425),(360,495),(320,530),(285,515),(300,445),(335,350),(370,275)],
"arm_l_forearm":[(285,485),(330,505),(315,555),(292,620),(270,670),(245,670),(230,630),(242,560),(260,515)],
"arm_r_upper":[(620,220),(665,225),(710,280),(755,355),(790,430),(810,490),(780,525),(742,495),(710,430),(675,350),(640,295)],
"arm_r_forearm":[(770,465),(810,480),(832,535),(850,585),(850,625),(830,645),(805,620),(785,575),(770,525)],
"leg_l_upper":[(395,545),(470,555),(535,575),(545,720),(535,815),(490,860),(420,840),(390,760),(385,650)],
"leg_l_lower":[(415,785),(490,820),(505,900),(500,985),(490,1025),(445,1040),(410,1015),(395,960),(400,870)],
"leg_r_upper":[(525,560),(600,555),(690,545),(705,650),(700,770),(675,850),(610,865),(550,830),(525,740)],
"leg_r_lower":[(565,805),(650,820),(680,885),(690,960),(690,1005),(660,1035),(615,1030),(590,995),(575,925)]}
skins={"blue":"hazmatsuit_scientist.png","arctic":"hazmatsuit_scientist_arctic.png"}
for skin,file in skins.items():
    src=Image.open(root/file).convert("RGBA")
    if src.size!=(1080,1080): raise SystemExit(f"Unexpected legacy image size: {src.size}")
    alpha=src.getchannel("A")
    for part,points in polygons.items():
        mask=Image.new("L",src.size,0)
        ImageDraw.Draw(mask).polygon(points,fill=255)
        layer=src.copy()
        layer.putalpha(ImageChops.multiply(alpha,mask))
        layer.save(out/f"hazmat_{skin}_{part}.png",optimize=True)
