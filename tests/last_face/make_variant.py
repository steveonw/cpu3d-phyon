"""Apply the experimental last-face variant only to a disposable copy."""
from pathlib import Path
from hashlib import sha256
import sys

path = Path(sys.argv[1]) / 'render_cpu.c'
if sha256(path.read_bytes()).hexdigest() != 'fac70e0152fee01c23aef1af4cd487fa3e9897aa5cae289b8ffe4464b8d9298d':
    raise SystemExit('Use cpu3d-phyon 16b745e as the baseline.')
src = path.read_text()
lo = src.index('    for (int y=0; y<height; ++y) {', src.index('API void shade('))
hi = src.index('            double b1 = ',lo)
src = src[:lo] + """    for (int y=0; y<height; ++y) {
        int previous = -1;
        I a=0, b=0, c=0, ax=0, ux=0, uy=0, vx=0, vy=0, dy=0;
        double area=0, ia=0, ib=0, ic=0;
        const double *m = materials;
        for (int x=0; x<width; ++x) {
            int index = y*width+x, face = winner[index];
            uint8_t *dst = rgb + 3*index;
            if (face < 0) {
                for (int k=0; k<3; ++k) dst[k] = sky[3*y+k];
                previous = -1;
                continue;
            }
            if (face != previous) {
                a=tri[3*face]; b=tri[3*face+1]; c=tri[3*face+2];
                ax=grid[2*a]; I ay=grid[2*a+1];
                ux=grid[2*b]-ax; uy=grid[2*b+1]-ay;
                vx=grid[2*c]-ax; vy=grid[2*c+1]-ay;
                dy=16*y+8-ay; area=(double)(ux*vy-vx*uy);
                ia=inv[a]; ib=inv[b]; ic=inv[c];
                m=materials+6*ids[face];
                previous=face;
            }
            I dx=16*x+8-ax;
""" + src[hi:]
src = src.replace('double u = (1-b1-b2)*inv[a], v = b1*inv[b], w = b2*inv[c];',
                  'double u = (1-b1-b2)*ia, v = b1*ib, w = b2*ic;')
src = src.replace('            const double *m = materials + 6*ids[face];\n','')
path.write_text(src)
