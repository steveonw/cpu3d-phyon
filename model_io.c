/* Fast paths for the kit's flat JSON arrays and face-ordered smooth normals. */
#include <stdint.h>
#include <stdlib.h>
#include <math.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif

/* Each contribution is added in submission order, rounding to float32
 * after every corner, exactly as in procedural.normals and JS Geometry. */
API int kit_accumulate_v1(int64_t nv, int64_t nf, const double *v,
                          const int64_t *faces, float *sum) {
    for (int64_t i = 0; i < nf; i++) {
        const int64_t *f = faces + 3*i;
        for (int j = 0; j < 3; j++)
            if (f[j] < 0 || f[j] >= nv) return 0;
        double a[3], b[3];
        for (int j = 0; j < 3; j++) {
            a[j] = v[3*f[1]+j] - v[3*f[0]+j];
            b[j] = v[3*f[2]+j] - v[3*f[0]+j];
        }
        double n[] = {a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]};
        for (int k = 0; k < 3; k++)
            for (int j = 0; j < 3; j++)
                sum[3*f[k]+j] += n[j];
    }
    return 1;
}

static int space(char ch) {
    return ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n';
}

static int digit(char ch) { return '0' <= ch && ch <= '9'; }

/* A narrow fast path for the exact arrays exported by the kit.
 * Python supplies offsets into immutable bytes, with ']' at data[end].
 * Reject noncanonical or unsupported input to the regular JSON decoder. */
API int kit_numbers_v1(const char *data, size_t start, size_t end, size_t count,
                       double *values, int64_t *indices) {
    const char *p = data+start, *stop = data+end;
    for (size_t i = 0; i < count; i++) {
        while (p < stop && space(*p)) p++;
        if (p == stop) return 0;
        const char *first = p;
        if (!indices && *p == '-') p++;
        if (!digit(*p) || (*p == '0' && p+1 < stop && digit(p[1]))) return 0;
        if (indices) {
            /* Larger indices go through the normal range checks in Python. */
            int64_t value = 0;
            while (p < stop && digit(*p)) {
                if (p-first >= 9) return 0;
                value = value*10 + (*p++ - '0');
            }
            indices[i] = value;
        } else {
            while (p < stop && digit(*p)) p++;
            if (*p == '.') {
                if (!digit(*++p)) return 0;
                while (p < stop && digit(*p)) p++;
            }
            if (*p == 'e' || *p == 'E') {
                p++;
                if (*p == '+' || *p == '-') p++;
                if (!digit(*p)) return 0;
                while (p < stop && digit(*p)) p++;
            }
            char *after;
            values[i] = strtod(first, &after);
            if (after != p || !isfinite(values[i])) return 0;
        }
        while (p < stop && space(*p)) p++;
        if (i+1 < count && (p == stop || *p++ != ',')) return 0;
    }
    return p == stop;
}
