from pathlib import Path
import json,hashlib
from PIL import Image,ImageDraw,ImageFont
p=Path('reports');m=json.loads(Path('manifests/copernicus-verified.json').read_text());tiles={(x['lon'],x['lat']):x for x in m['tiles']}
w,s,e,n=70,5,140,55
scale=14; x0=88;y0=127;img=Image.new('RGB',(1160,958),'#0d202a');d=ImageDraw.Draw(img)
font=ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',20);small=ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',15);big=ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf',28)
d.text((42,25),'China Terrain V0.2 | verified source coverage',font=big,fill='#e2edf3')
d.text((42,64),'Official Copernicus GLO-90 degree tiles, rectangle and 1 degree halo; not a political boundary.',font=font,fill='#b6c8d1')
for lat in range(4,56):
 for lon in range(69,141):
    x=x0+(lon-69)*scale;y=y0+(55-lat)*scale
    color=('#5a9db2' if lat>=50 else '#409a73') if (lon,lat) in tiles else '#354b65'
    d.rectangle((x,y,x+scale-1,y+scale-1),fill=color)
d.rectangle((x0+scale,y0+scale,x0+(140-69)*scale-1,y0+(56-5)*scale-1),outline='#f4bd72',width=3)
for lon in range(70,141,10):
 x=x0+(lon-69)*scale;d.line((x,y0-5,x,y0),fill='white');d.text((x-14,y0-23),str(lon)+'E',font=small,fill='white')
for lat in range(5,56,10):
 y=y0+(56-lat)*scale;d.line((x0-5,y,x0,y),fill='white');d.text((x0-47,y-9),str(lat)+'N',font=small,fill='white')
count_aoi=sum(w<=lon<e and s<=lat<n for lon,lat in tiles)
d.text((42,876),f'Green: 3 x 3 arcsec   Blue: 3 x 4.5 arcsec (50N+)   Slate: ETOPO fallback   Gold: AOI',font=small,fill='#e2edf3')
d.text((42,902),f'{len(tiles):,} verified native tiles incl. halo | {count_aoi:,} of 3,500 AOI degree cells native | {3500-count_aoi:,} fallback cells',font=small,fill='#e2edf3')
d.text((42,928),'Source: Copernicus GLO-90 inventory and NOAA ETOPO 2022. See ATTRIBUTION.txt.',font=small,fill='#b6c8d1')
img.save(p/'native90-coverage.png')
o={'aoi_degree_cells':3500,'native_aoi_cells':count_aoi,'official_inventory_absent_aoi_cells':3500-count_aoi,'selected_including_halo':len(tiles),'halo_only_native':len(tiles)-count_aoi,'outside_aoi_coarse_context':True,'note':'Grid inventory coverage only; degree cell absence does not establish bathymetry or exact coastline. Native coastal DSM water surface not ocean floor.'}
(p/'native90-coverage.json').write_text(json.dumps(o,indent=2),encoding='utf8');print(json.dumps(o))
