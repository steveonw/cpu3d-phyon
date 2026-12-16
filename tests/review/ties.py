"""Two objects with exactly coincident faces, one in front of the other in draw order only."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
import cpu3d
from preview import Preview
doc={'camera':{'yaw':0,'pitch':0,'distance':4.5,'target':[0,0,0]},'objects':[
    {'id':f'obj_{i+1}','shape':{'type':'box'},'material':{'color':color,'emissive':1,'specular':0}}
    for i,color in enumerate(['#ff0000','#00ff00'])]}
preview=Preview(doc,64,64)
rgb=preview.frame()[32,32].tolist()
mesh=cpu3d.build(doc)
_,_,_,z,win=cpu3d.camera_pass(mesh,doc['camera'],64,64,'native')
color=cpu3d.StaticView(doc,64,64,shadows=False).frame().getpixel((32,32))
print(json.dumps(dict(scene=doc,previewRGB=rgb,previewDepth=float(preview.depth[32,32]),shadedRGB=color,shadedID=doc["objects"][mesh[3][win[32*64+32]]]['id'],shadedDepth=float(z[32*64+32])),indent=2))
