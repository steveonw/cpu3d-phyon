"""Compare current Python output with the saved Step 08B upstream-equivalent hashes.

No live Node renderer required. This checks exact RGBA/depth, foreground and
view names; it does not recheck upstream camera matrix differences or Node.
"""
import argparse
from hashlib import sha1, sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from check_kit import ARCHIVES, BLOBS, HERE, image, run, require, cpu3d

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kit",type=Path)
    p.add_argument("--cases",nargs="+",choices=("round1","small","full","mug"),default=["round1","small","full","mug"])
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    kit=a.kit.resolve()
    reference=json.loads((HERE/"results/views.json").read_text())
    require(cpu3d.native.threads()>0,"requires native build")
    required={k:v for k,v in BLOBS.items() if k not in ARCHIVES.values() or k in [ARCHIVES[c] for c in a.cases if c in ARCHIVES]}
    for name,blob in required.items():
        data=(kit/name).read_bytes()
        require(sha1(b"blob %d\0"%len(data)+data).hexdigest()==blob,"reference input",name)
    report=dict(reference="Step 08B frozen upstream-equivalent hashes",workers=cpu3d.native.threads(),cases={},all_290=False)
    with TemporaryDirectory() as tmp:
        for case in a.cases:
            expected=reference["cases"][case]["views"]
            py=run(case,Path(tmp)/case,kit,Path(tmp),True,False)
            names=set(json.loads((py/"matrices.json").read_text()))
            require(names==set(expected),case,"view names")
            w,h=reference["cases"][case]["size"]
            rows={}
            for name,row in expected.items():
                rgba=image(py/(name+".png"));z=np.fromfile(py/(name+".depth"),"<f4").reshape(h,w)
                mask=image(py/(name+".mask.png"))
                require(rgba.shape==(h,w,4),case,name,"shape")
                actual=sha256(rgba.tobytes()+z.tobytes()).hexdigest()
                rows[name]=dict(hash_equal=actual==row["rgba_depth_sha256"],mask_equal=bool(np.array_equal(mask,(z>0).astype("uint8")*255)),coverage_equal=int((z>0).sum())==row["covered"],finite_depth=bool(np.isfinite(z).all() and (z>=0).all()))
            report["cases"][case]=dict(views=len(rows),matches=sum(all(r.values()) for r in rows.values()),failures=[n for n,r in rows.items() if not all(r.values())])
            print(case,report["cases"][case],flush=True)
    report["total_views"]=sum(v["views"] for v in report["cases"].values())
    report["total_matches"]=sum(v["matches"] for v in report["cases"].values())
    report["all_290"]=report["total_views"]==report["total_matches"]==290
    a.output.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    require(report["total_views"]==report["total_matches"],"frozen hash mismatch")
if __name__=="__main__":main()
