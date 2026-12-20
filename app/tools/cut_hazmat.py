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

# Extract the complete right-facing side-profile from each newly uploaded character sheet.
# It is then isolated from the neutral studio background and normalized to a 1080x1080 canvas.
sheets={
    "blue":"IMG_20261220_205618_124.png",
    "arctic":"IMG_20261220_205645_710.png",
}
for skin,file in sheets.items():
    sheet=Image.open(root/file).convert("RGB")
    # The uploaded turnarounds can have different resolutions/aspect ratios.
    # Keep the profile region proportional to the reference 716x606 layout.
    ref_w,ref_h=716,606
    if sheet.width < 200 or sheet.height < 200:
        raise SystemExit(f"{file}: character sheet is unexpectedly small: {sheet.size}")
    sx,sy=sheet.width/ref_w,sheet.height/ref_h
    profile_box=(round(480*sx),round(0*sy),sheet.width,round(255*sy))
    profile=sheet.crop(profile_box)
    px=profile.load()
    corners=[px[2,2],px[profile.width-3,2],px[2,profile.height-3],px[profile.width-3,profile.height-3]]
    bg=tuple(sum(p[i] for p in corners)//len(corners) for i in range(3))
    mask=Image.new("L",profile.size,0)
    mp=mask.load()
    for y in range(profile.height):
        for x in range(profile.width):
            p=px[x,y]
            distance=math.sqrt(sum((p[i]-bg[i])**2 for i in range(3)))
            mp[x,y]=255 if distance>27 else 0
    mask=mask.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(3))
    bbox=mask.getbbox()
    if not bbox:
        raise SystemExit(f"{file}: could not isolate side profile")
    left,top,right,bottom=bbox
    pad=5
    left=max(0,left-pad); top=max(0,top-pad)
    right=min(profile.width,right+pad); bottom=min(profile.height,bottom+pad)
    character=profile.crop((left,top,right,bottom)).convert("RGBA")
    character.putalpha(mask.crop((left,top,right,bottom)).filter(ImageFilter.GaussianBlur(0.45)))
    target_h=1000
    target_w=max(1,round(character.width*target_h/character.height))
    character=character.resize((target_w,target_h),Image.Resampling.LANCZOS)
    canvas=Image.new("RGBA",(1080,1080),(0,0,0,0))
    x=(1080-target_w)//2
    canvas.alpha_composite(character,(x,40))
    canvas.save(out/f"hazmat_{skin}_full.png",optimize=True)
    print(f"{skin}: extracted side profile {character.size} -> hazmat_{skin}_full.png")
