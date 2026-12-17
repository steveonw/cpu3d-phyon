#include <stddef.h>
/*
 * CPU kernels for cpu3d.py. The Python/C interface and row partitioning
 * follow steveonw/map-on-video (tools/terrain_raster.c). Coverage follows
 * alparn/cpu3d. See LICENSE-cpu3d and LICENSE for the MIT notices.
 */
#include <stdint.h>
#include <math.h>
#ifdef _OPENMP
#include <omp.h>
#endif
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif

typedef int64_t I;
/* See scene_records.py. Material bits refer to the original submitted face. */
enum { TWO_SIDED = 1, FLAT = 2 };
static inline I imin(I a, I b) { return a < b ? a : b; }
static inline I imax(I a, I b) { return a > b ? a : b; }
static inline I floor_div(I n, I d) { return n / d - (n % d < 0); }

API int thread_count(void) {
#ifdef _OPENMP
    int n = omp_get_max_threads();
    return n < 8 ? n : 8;
#else
    return 1;
#endif
}

/* Explicit floor division with a positive divisor gives the same inclusive edge
 * decisions as Python's //, even for triangles partly outside the view. */
static inline void trim(I ax, I ay, I bx, I by, I sy, I *lo, I *hi) {
    I dx = bx-ax, dy = by-ay;
    I e = dx * (sy-ay) - dy * (8-ax) - (dy > 0 || (dy == 0 && dx < 0));
    if (dy < 0) *lo = imax(*lo, -floor_div(e, -16*dy));
    else if (dy > 0) *hi = imin(*hi, floor_div(e, 16*dy));
    else if (e < 0) *hi = -1;
}

/* Camera and shadow passes share coverage. Threads own disjoint row bands
 * and visit all the faces in submission order within each band. */
static void raster_impl(int w, int h, int n, const I *faces, const I *xy, const double *z,
                        float *camera, double *shadow, int32_t *winner, int ortho,
                        const uint8_t *modes) {
#ifdef _OPENMP
    #pragma omp parallel num_threads(thread_count())
#endif
    {
        int start = 0, stop = h;
#ifdef _OPENMP
        int id = omp_get_thread_num(), count = omp_get_num_threads();
        start = id*h/count;
        stop = (id+1)*h/count;
#endif
        for (int i = start*w; i < stop*w; ++i) {
            if (camera) camera[i] = 0;
            else shadow[i] = -INFINITY;
            winner[i] = -1;
        }
        for (int t=0; t<n; ++t) {
            I a = faces[3*t+2], b = faces[3*t+1], c = faces[3*t];
            if (camera) {
                /* Same winding and plane origin as the reference camera pass. */
                a = faces[3*t]; b = faces[3*t+2]; c = faces[3*t+1];
            }
            I ay = xy[2*a+1], by = xy[2*b+1], cy = xy[2*c+1];
            I low = imin(ay, imin(by,cy)), high = imax(ay, imax(by,cy));
            if (high < 16*start+8 || low > 16*(stop-1)+8) continue;
            I ax = xy[2*a], bx = xy[2*b], cx = xy[2*c];
            I ux = bx-ax, uy = by-ay, vx = cx-ax, vy = cy-ay;
            I area = ux*vy-vx*uy;
            if (modes && area < 0 && (modes[t] & TWO_SIDED)) {
                /* Reverse a camera triangle in registers after rejecting other
                 * row bands. Keep corner zero and the submitted face ID. */
                I tmp=b; b=c; c=tmp;
                tmp=bx; bx=cx; cx=tmp;
                tmp=by; by=cy; cy=tmp;
                ux=bx-ax; uy=by-ay; vx=cx-ax; vy=cy-ay;
                area=-area;
            }
            if (shadow && area < 0) {
                /* A reversed caster has the same plane. Keep the original
                 * input corner zero (c) fixed, as in the NumPy path. */
                I tmp=a; a=b; b=tmp;
                tmp=ax; ax=bx; bx=tmp;
                tmp=ay; ay=by; by=tmp;
                ux=bx-ax; uy=by-ay; vx=cx-ax; vy=cy-ay;
                area=-area;
            }
            if (area <= 0) continue;
            I first = imax(start, floor_div(low+7,16));
            I last = imin(stop-1, floor_div(high-8,16));
            if (first > last) continue;
            double base = 0, zdx = 0, zdy = 0;
            if (camera) {
                double scale = 16. / area;
                zdx = ((z[b]-z[a])*vy - (z[c]-z[a])*uy) * scale;
                zdy = ((z[c]-z[a])*ux - (z[b]-z[a])*vx) * scale;
                base = z[a] + zdx*(.5-ax/16.) + zdy*(.5-ay/16.);
            }
            for (I y=first; y<=last; ++y) {
                I sy = 16*y+8, lo=0, hi=w-1;
                trim(ax,ay,bx,by,sy,&lo,&hi);
                trim(bx,by,cx,cy,sy,&lo,&hi);
                trim(cx,cy,ax,ay,sy,&lo,&hi);
                if (lo > hi) continue;
                if (camera) {
                    double d = base + zdx*lo + zdy*y;
                    for (I p=y*w+lo; p<=y*w+hi; ++p, d+=zdx) {
                        /* Compare in double. Round only when writing a winner. */
                        double inv = ortho ? 1. / d : d;
                        if (inv > camera[p]) {
                            camera[p] = (float)inv;
                            winner[p] = t;
                        }
                    }
                    continue;
                }
                I dy = sy-ay;
                for (I x=lo; x<=hi; ++x) {
                    I dx = 16*x+8-ax, p = y*w+x;
                    double u = (double)(dx*vy-dy*vx)/area;
                    double v = (double)(dy*ux-dx*uy)/area;
                    double d = (1-u-v)*z[a] + u*z[b] + v*z[c];
                    if (d >= shadow[p]) {
                        shadow[p] = d;
                        winner[p] = t;
                    }
                }
            }
        }
    }
}

API void raster(int w, int h, int n, const I *faces, const I *xy, const double *z,
                double *depth, int32_t *winner) {
    raster_impl(w, h, n, faces, xy, z, 0, depth, winner, 0, NULL);
}

API void raster_camera(int w, int h, int n, const I *faces, const I *xy, const double *z,
                       float *depth, int32_t *winner) {
    raster_impl(w, h, n, faces, xy, z, depth, 0, winner, 0, NULL);
}

API void raster_ortho_v1(int w, int h, int n, const I *faces, const I *xy, const double *z,
                         float *depth, int32_t *winner) {
    raster_impl(w, h, n, faces, xy, z, depth, 0, winner, 1, NULL);
}

API void raster_modes_v1(int w, int h, int n, const I *faces, const I *xy, const double *z,
                         float *depth, int32_t *winner, const uint8_t *modes, int ortho) {
    raster_impl(w, h, n, faces, xy, z, depth, 0, winner, ortho, modes);
}

/* Fuse interpolation, lighting, shadow filtering and display conversion.
 * The inputs are the same NumPy arrays as the reference renderer uses. */
typedef struct { double x,y,z; } Vec;
static inline Vec vec(const double *p) {
    return (Vec){p[0],p[1],p[2]};
}
static inline Vec add(Vec a, Vec b) {
    return (Vec){a.x+b.x,a.y+b.y,a.z+b.z};
}
static inline Vec mul(Vec a, double b) {
    return (Vec){a.x*b,a.y*b,a.z*b};
}
static inline double dot(Vec a, Vec b) {
    return a.x*b.x + a.y*b.y + a.z*b.z;
}
static inline Vec unit(Vec a) {
    double d = sqrt(dot(a,a));
    if (d < 1.e-12) d = 1.e-12;
    return (Vec){a.x/d, a.y/d, a.z/d};
}
static inline Vec blend(const double *src, I a, I b, I c, double u, double v, double w) {
    return add(add(mul(vec(src+3*a),u),mul(vec(src+3*b),v)),mul(vec(src+3*c),w));
}
static inline double clip(double x) {
    return x>1 ? 1 : x>0 ? x : 0;
}

/* Display-space fog. Match the fast reference for coincident endpoints
 * without dividing by zero. Distances are Euclidean, even off axis. */
static inline double fog_fraction(Vec relative, const double *fog) {
    if (fog[0] < 0) return 0;
    double d = sqrt(dot(relative,relative));
    if (d == 0) d = 1;
    if (fog[0] == fog[1]) return d > fog[0];
    return clip((d-fog[0])/(fog[1]-fog[0]));
}

static inline double visibility(Vec point, Vec normal, int size, const double *params,
                                const double *shadow) {
    const double scale = params[11];
    Vec p = add(point, mul(normal,1.1/scale));
    double sx = (dot(p,vec(params))-params[9])*scale + size*.5;
    double sy = (params[10]-dot(p,vec(params+3)))*scale + size*.5;
    if (!(sx >= 1 && sx < size-1 && sy >= 1 && sy < size-1)) return 1.;
    int x = (int)sx, y = (int)sy, lit = 0;
    double d = dot(p,vec(params+6)) + .55/scale;
    for (int dy=-1; dy<=1; ++dy) {
        int offset = (y+dy)*size + x;
        lit += (d >= shadow[offset-1]) + (d >= shadow[offset]) + (d >= shadow[offset+1]);
    }
    return lit/9.;
}

#if defined(_OPENMP) && defined(CPU3D_DYNAMIC_SHADING)
/* Lets benchmark tools distinguish this build from the fixed-row control. */
API int dynamic_shading_v1(void) { return 2; }
#endif

/* Borrowed image storage remains live for one shade call. Coordinates are local
 * even when projection split the source face. See textures.py and LICENSE-cpu3d. */
typedef struct {
    const uint8_t *pixels;
    int width, height, mode, thin;
    double ru, rv, big, lo[3], inverse[3], center[3], columns[9];
} Texture;

static inline int address(int i, int size, int wrap) {
    if (i < 0) return wrap ? size-1 : 0;
    if (i >= size) return wrap ? 0 : size-1;
    return i;
}

static inline Vec texel(const Texture *t, double u, double v, int wrap) {
    if (!isfinite(u) || !isfinite(v)) return (Vec){0,0,0};
    if (wrap) { u -= floor(u); v -= floor(v); }
    else { u = clip(u); v = clip(v); }
    double x = u*t->width-.5, y = v*t->height-.5;
    int i = (int)floor(x), j = (int)floor(y);
    double a = x-i, b = y-j;
    int x0 = address(i,t->width,wrap), x1 = address(i+1,t->width,wrap);
    int y0 = address(j,t->height,wrap), y1 = address(j+1,t->height,wrap);
    const uint8_t *p = t->pixels;
    double val[3];
    for (int k=0; k<3; ++k) {
        val[k] = (p[3*(y0*t->width+x0)+k]*((1-a)*(1-b)) +
                  p[3*(y0*t->width+x1)+k]*(a*(1-b)) +
                  p[3*(y1*t->width+x0)+k]*((1-a)*b) +
                  p[3*(y1*t->width+x1)+k]*(a*b))/255.;
    }
    return vec(val);
}

static inline Vec project_texture(const Texture *t, Vec p, Vec n) {
    const double ru=t->ru, rv=t->rv, pi=3.14159265358979323846;
    if (t->mode == 0) {
        double x=(p.x-t->lo[0])*t->inverse[0], y=(p.y-t->lo[1])*t->inverse[1];
        double z=(p.z-t->lo[2])*t->inverse[2];
        return texel(t, (t->thin==0 ? 1-z : x)*ru, (t->thin==1 ? z : 1-y)*rv, ru!=1 || rv!=1);
    }
    if (t->mode >= 2) {
        Vec d=add(p,mul(vec(t->center),-1));
        double u=.5+atan2(d.x,d.z)/(2*pi), v;
        if (t->mode==2) v=1-(p.y-t->lo[1])*t->inverse[1];
        else {
            double length=sqrt(dot(d,d)), q=length ? d.y/length : 0;
            v=acos(fmin(1,fmax(-1,q)))/pi;
        }
        return texel(t,u*ru,v*rv,1);
    }
    double weight[3], total=0, k=t->big;
    for (int i=0; i<3; ++i) {
        double a=dot(vec(t->columns+3*i),n);
        weight[i]=a*a*a*a;
        total+=weight[i];
    }
    Vec sum={0,0,0};
    if (weight[0]>.01*total) sum=add(sum,mul(texel(t,-p.z*k*ru,1-p.y*k*rv,1),weight[0]));
    if (weight[1]>.01*total) sum=add(sum,mul(texel(t,p.x*k*ru,p.z*k*rv,1),weight[1]));
    if (weight[2]>.01*total) sum=add(sum,mul(texel(t,p.x*k*ru,1-p.y*k*rv,1),weight[2]));
    return total ? mul(sum,1/total) : sum;
}

API void shade_camera_v2(int width, int height, const I *tri, const I *grid, const double *inv,
               const int32_t *winner, const double *vertices, const double *normals,
               const I *ids, const double *materials, const double *eye,
               int nlights, const double *lights, int studio, int shadow_size,
               const double *params, const double *shadow, const uint8_t *modes,
               const double *flat_normals, const double *fog, const uint8_t *sky, uint8_t *rgb,
               const double *colors, const double *local, const Texture *maps,
               const double *parallel, int unlit) {
    const Vec camera = vec(eye);
    const double rim_tint[] = {.76, .86, 1.};
    const double panel_tint[] = {.88, .95, 1.};
#ifdef _OPENMP
    /* Only pixel shading can redistribute rows. Each pixel is independent. */
    #ifdef CPU3D_DYNAMIC_SHADING
    #pragma omp parallel for schedule(dynamic, 2) num_threads(thread_count())
    #else
    #pragma omp parallel for schedule(static, 4) num_threads(thread_count())
    #endif
#endif
    for (int y=0; y<height; ++y) {
        for (int x=0; x<width; ++x) {
            int index = y*width+x, face = winner[index];
            uint8_t *dst = rgb + 3*index;
            if (face < 0) {
                for (int k=0; k<3; ++k) dst[k] = sky[3*y+k];
                continue;
            }

            I a=tri[3*face], b=tri[3*face+1], c=tri[3*face+2];
            I ax=grid[2*a], ay=grid[2*a+1];
            I ux=grid[2*b]-ax, uy=grid[2*b+1]-ay;
            I vx=grid[2*c]-ax, vy=grid[2*c+1]-ay;
            I dx=16*x+8-ax, dy=16*y+8-ay;
            double area = (double)(ux*vy-vx*uy);
            double b1 = (dx*vy-dy*vx)/area, b2 = (dy*ux-dx*uy)/area;
            double u = (1-b1-b2)*inv[a], v = b1*inv[b], w = b2*inv[c];
            if (parallel) { u = 1-b1-b2; v = b1; w = b2; }
            double total = u+v+w;
            u /= total; v /= total; w /= total;
            Vec point = blend(vertices,a,b,c,u,v,w);
            Vec normal = (modes[face] & FLAT) ? vec(flat_normals+3LL*face) :
                         unit(blend(normals,a,b,c,u,v,w));
            Vec relative = add(camera,mul(point,-1));
            Vec view = parallel ? vec(parallel) : unit(relative);
            if (parallel) relative = mul(view,dot(relative,view));
            double haze = fog_fraction(relative,fog);
            if ((modes[face] & TWO_SIDED) && dot(normal,view)<0) normal = mul(normal,-1);

            const double *m = materials + 6*ids[face];
            double tinted[6];
            if (colors) {
                Vec albedo = blend(colors,a,b,c,u,v,w);
                tinted[0]=albedo.x; tinted[1]=albedo.y; tinted[2]=albedo.z;
                tinted[3]=m[3]; tinted[4]=m[4]; tinted[5]=m[5];
                m = tinted;
            }
            if (maps && maps[ids[face]].pixels) {
                Vec tex = project_texture(maps+ids[face],blend(local,a,b,c,u,v,w),normal);
                tinted[0]=m[0]*pow(tex.x,2.2); tinted[1]=m[1]*pow(tex.y,2.2);
                tinted[2]=m[2]*pow(tex.z,2.2);
                tinted[3]=m[3]; tinted[4]=m[4]; tinted[5]=m[5];
                m = tinted;
            }
            if (unlit) {
                for (int k=0; k<3; ++k)
                    dst[k]=(uint8_t)nearbyint(255*pow(clip(m[k]),1./2.2));
                continue;
            }
            double ambient = .10 + .18*clip(normal.y*.5+.5) + m[5];
            double color[3] = {ambient*m[0], ambient*m[1], ambient*m[2]};
            for (int j=0; j<nlights; ++j) {
                const double *light = lights+6*j;
                Vec dir = vec(light);
                double diffuse = dot(normal,dir);
                if (diffuse <= 0) continue;
                double vis = (j==0 && shadow_size) ?
                    visibility(point,normal,shadow_size,params,shadow) : 1.;
                if (!vis) continue;
                double gloss = dot(normal,unit(add(view,dir)));
                double spec = m[3]*pow(gloss>0 ? gloss : 0,m[4]);
                for (int k=0; k<3; ++k)
                    color[k] += (m[k]*diffuse + spec)*light[3+k]*vis;
            }
            double nv = dot(normal,view), f = 1-clip(nv);
            double rim = .13*(f*f*f*f)*m[3], panel = 0;
            if (studio) {
                Vec r = add(mul(normal,2*nv),mul(view,-1));
                double t = (r.x+.67)/.13;
                panel = .22*exp(-t*t)*clip((r.y-.02)*4)*clip((r.z+.1)*4)*m[3];
            }
            for (int k=0; k<3; ++k) {
                double light = color[k] + rim*rim_tint[k] + panel*panel_tint[k];
                double excess = light-.62;
                double tone = excess > 0 ? .62+.38*excess/(.38+excess) : light;
                double channel = pow(clip(tone),1./2.2);
                if (haze > 0) channel += (fog[2+k]/255. - channel)*haze;
                dst[k] = (uint8_t)nearbyint(255*channel);
            }
        }
    }
}

API void shade_textures_v1(int width, int height, const I *tri, const I *grid, const double *inv,
               const int32_t *winner, const double *vertices, const double *normals,
               const I *ids, const double *materials, const double *eye,
               int nlights, const double *lights, int studio, int shadow_size,
               const double *params, const double *shadow, const uint8_t *modes,
               const double *flat_normals, const double *fog, const uint8_t *sky, uint8_t *rgb,
               const double *colors, const double *local, const Texture *maps) {
    shade_camera_v2(width,height,tri,grid,inv,winner,vertices,normals,ids,materials,eye,
                    nlights,lights,studio,shadow_size,params,shadow,modes,flat_normals,fog,sky,
                    rgb,colors,local,maps,0,0);
}

API void shade_colors_v1(int width, int height, const I *tri, const I *grid, const double *inv,
               const int32_t *winner, const double *vertices, const double *normals,
               const I *ids, const double *materials, const double *eye,
               int nlights, const double *lights, int studio, int shadow_size,
               const double *params, const double *shadow, const uint8_t *modes,
               const double *flat_normals, const double *fog, const uint8_t *sky, uint8_t *rgb,
               const double *colors) {
    shade_textures_v1(width, height, tri, grid, inv, winner, vertices, normals, ids,
                      materials, eye, nlights, lights, studio, shadow_size, params,
                      shadow, modes, flat_normals, fog, sky, rgb, colors, NULL, NULL);
}

/* Keep the original ABI for material-only draws and experimental kernels. */
API void shade(int width, int height, const I *tri, const I *grid, const double *inv,
               const int32_t *winner, const double *vertices, const double *normals,
               const I *ids, const double *materials, const double *eye,
               int nlights, const double *lights, int studio, int shadow_size,
               const double *params, const double *shadow, const uint8_t *modes,
               const double *flat_normals, const double *fog, const uint8_t *sky, uint8_t *rgb) {
    shade_colors_v1(width, height, tri, grid, inv, winner, vertices, normals, ids,
                    materials, eye, nlights, lights, studio, shadow_size, params,
                    shadow, modes, flat_normals, fog, sky, rgb, 0);
}

/*
 * Preview: projected vertices and Gouraud colours are produced once, then
 * interpolated together with inverse depth while writing each visible span.
 * The screen-space colour interpolation mirrors cpu3d's fast path.
 */
static inline float display(const double *lut, double x) {
    return (float)lut[x >= 16 ? 65535 : x > 0 ? (int)(x*(65535./16.)) : 0];
}

/* For clipped frames, Python supplies the projected triangle list and the
 * original face of each fan piece. Uncut frames enter here directly from C. */
API void preview_projected_v6(int w, int h, int nf, const I *faces, const I *source,
                           const uint8_t *modes, const I *xy, const double *inv, const double *colors,
                           const uint8_t *sky, float *depth, uint8_t *rgb, int32_t *winner, int ortho) {
#ifdef _OPENMP
    #pragma omp parallel num_threads(thread_count())
#endif
    {
        int y0=0, y1=h;
#ifdef _OPENMP
        int rank=omp_get_thread_num(), workers=omp_get_num_threads();
        y0=h*rank/workers; y1=h*(rank+1)/workers;
#endif
        for (int y=y0; y<y1; ++y) {
            const uint8_t *bg = sky+3*y;
            for (int p=y*w; p<(y+1)*w; ++p) {
                depth[p]=0;
                if (winner) winner[p]=-1;
                rgb[p*3]=bg[0]; rgb[p*3+1]=bg[1]; rgb[p*3+2]=bg[2];
            }
        }
        for (int t=0; t<nf; ++t) {
            I a=faces[3LL*t], b=faces[3LL*t+2], c=faces[3LL*t+1];
            I ay=xy[2*a+1], by=xy[2*b+1], cy=xy[2*c+1];
            I low=imin(ay,imin(by,cy)), high=imax(ay,imax(by,cy));
            if (high<y0*16+8 || low>(y1-1)*16+8) continue;
            I ax=xy[2*a], bx=xy[2*b], cx=xy[2*c];
            I ux=bx-ax, uy=by-ay, vx=cx-ax, vy=cy-ay;
            I area=ux*vy-vx*uy;
            /* Decide after clipping and subpixel snapping. Preserve the first
             * corner, the span depth origin and the original source rank. */
            if (area<0 && (modes[source ? source[t] : t] & TWO_SIDED)) {
                I tmp=b; b=c; c=tmp;
                tmp=bx; bx=cx; cx=tmp;
                tmp=by; by=cy; cy=tmp;
                tmp=ux; ux=vx; vx=tmp;
                tmp=uy; uy=vy; vy=tmp;
                area=-area;
            }
            if (area<=0) continue;
            I first=imax(y0,floor_div(low+7,16)), last=imin(y1-1,floor_div(high-8,16));
            if (first>last) continue;
            double f=16./area, ox=.5-ax/16., oy=.5-ay/16.;
            double dx[4], dy[4], base[4];
            for (int k=0; k<4; ++k) {
                double va=k==3 ? inv[a] : colors[3*a+k];
                double vb=k==3 ? inv[b] : colors[3*b+k];
                double vc=k==3 ? inv[c] : colors[3*c+k];
                dx[k]=((vb-va)*vy-(vc-va)*uy)*f;
                dy[k]=((vc-va)*ux-(vb-va)*vx)*f;
                base[k]=va+dx[k]*ox+dy[k]*oy;
            }
            for (I y=first; y<=last; ++y) {
                I sy=16*y+8, lo=0, hi=w-1;
                trim(ax,ay,bx,by,sy,&lo,&hi);
                trim(bx,by,cx,cy,sy,&lo,&hi);
                trim(cx,cy,ax,ay,sy,&lo,&hi);
                if (lo>hi) continue;
                double r=base[0]+dx[0]*lo+dy[0]*y, g=base[1]+dx[1]*lo+dy[1]*y;
                double bl=base[2]+dx[2]*lo+dy[2]*y, z=base[3]+dx[3]*lo+dy[3]*y;
                for (I p=y*w+lo; p<=y*w+hi; ++p) {
                    double value = ortho ? 1./z : z;
                    if (value > depth[p]) {
                        depth[p]=(float)value;
                        if (winner) winner[p]=source ? source[t] : t;
                        rgb[3*p]=(uint8_t)(int)r;
                        rgb[3*p+1]=(uint8_t)(int)g;
                        rgb[3*p+2]=(uint8_t)(int)bl;
                    }
                    z+=dx[3]; r+=dx[0]; g+=dx[1]; bl+=dx[2];
                }
            }
        }
    }
}

API int preview_v7(int w, int h, int nv, int nf, int stride, const I *faces, const uint8_t *modes,
                const double *vertices, const double *attributes,
                const double *view, const double *light, const double *lut, const double *fog,
                const uint8_t *sky, I *xy, double *inv, double *colors, uint8_t *codes,
                float *depth, uint8_t *rgb, int32_t *winner, int ortho) {
    Vec eye = vec(view), right = vec(view+3), up = vec(view+6), back = vec(view+9);
    Vec sun = vec(light);
    int needs_clip = 0;
    const double gx=64.*w/view[12], gy=64.*h/view[12];
#ifdef _OPENMP
    #pragma omp parallel for num_threads(thread_count()) reduction(|:needs_clip)
#endif
    for (int i=0; i<nv; ++i) {
        Vec rel = add(eye, mul(vec(vertices+3*i),-1));
        double dist=dot(rel,back), x=dot(rel,right), y=dot(rel,up);
        double extent = ortho ? 1. : dist;
        if (dist>=view[13] && dist<=view[14] && fabs(x)<=gx*extent && fabs(y)<=gy*extent) {
            double iw = ortho ? dist : 1./dist, scale = ortho ? view[12] : view[12]*iw;
            xy[2*i] = (I)floor(w*8.-scale*x+.5);
            xy[2*i+1] = (I)floor(h*8.+scale*y+.5);
            inv[i] = iw;
            codes[i] = 0;
        } else {
            /* Match clipping.project's six bits. Never read an invalid slot. */
            if (!isfinite(x) || !isfinite(y) || !isfinite(dist)) {
                codes[i] = 0xff;
                needs_clip |= 2;
            } else {
                codes[i] = (dist < view[13]) | ((dist > view[14]) << 1)
                         | ((x > gx*extent) << 2) | ((x < -gx*extent) << 3)
                         | ((y > gy*extent) << 4) | ((y < -gy*extent) << 5);
                needs_clip |= 1;
            }
        }
        /* Colors are needed even for outside vertices that define a cut edge. */
        const double *a = attributes+(I)stride*i;
        Vec normal = vec(a+3);
        Vec v = add(eye, mul(vec(a),-1));
        if (ortho) v = mul(back,dot(v,back));
        int reverse = stride>=16 && a[11]!=0 && dot(normal,v)<0;
        const double *base = a + (reverse ? 12 : 6);
        double spec = 0;
        if (base[3]>0) {
            if (reverse) normal = mul(normal,-1);
            Vec halfway = add(sun,unit(v));
            double c = dot(normal,unit(halfway));
            if (c>0) spec = base[3]*pow(c,a[10]);
        }
        /* v points from the source vertex or original face centroid to the
         * eye. Smooth colors pass through float32 before clipping. The flat
         * path keeps the unrounded value until integer display conversion. */
        double haze = fog_fraction(v,fog);
        int flat = fog[0]>=0 && a[stride-1]!=0;
        for (int k=0; k<3; ++k) {
            double channel = display(lut,base[k]+spec*light[3+k]);
            if (haze > 0) {
                channel += (fog[2+k] - channel)*haze;
                if (!flat) channel = (float)channel;
            }
            colors[3*i+k] = channel;
        }
    }
    if (needs_clip) return needs_clip;
    preview_projected_v6(w,h,nf,faces,0,modes,xy,inv,colors,sky,depth,rgb,winner,ortho);
    return 0;
}

API void preview_projected_v5(int w, int h, int nf, const I *faces, const I *source,
                           const uint8_t *modes, const I *xy, const double *inv, const double *colors,
                           const uint8_t *sky, float *depth, uint8_t *rgb, int32_t *winner) {
    preview_projected_v6(w,h,nf,faces,source,modes,xy,inv,colors,sky,depth,rgb,winner,0);
}

API int preview_v6(int w, int h, int nv, int nf, int stride, const I *faces, const uint8_t *modes,
                const double *vertices, const double *attributes,
                const double *view, const double *light, const double *lut, const double *fog,
                const uint8_t *sky, I *xy, double *inv, double *colors, uint8_t *codes,
                float *depth, uint8_t *rgb, int32_t *winner) {
    return preview_v7(w,h,nv,nf,stride,faces,modes,vertices,attributes,view,light,lut,fog,
                      sky,xy,inv,colors,codes,depth,rgb,winner,0);
}
