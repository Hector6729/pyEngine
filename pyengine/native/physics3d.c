/* The 3D physics solver. This is the same method as solve() in runtime/physics3d.py: a change
   to one must be made to the other (tests/test_physics.py compares them). */
#include <math.h>
#include <stdlib.h>

#define MAX_SPEED 200.0
#define TOUCH 0.05
#define MARGIN (-1e-6)
#define WIDE 16.0
#define ANCHORED 1
#define SOLID 2

typedef struct { double x; int i; } Entry;

typedef struct {
    const double *pos, *size;
    const int *flags;
    Entry *narrow;          /* anchored parts, sorted along x */
    int *always;            /* wide or moving parts */
    int narrow_count, always_count;
} Nearby;

static int by_x(const void *a, const void *b) {
    const Entry *p = a, *q = b;
    if (p->x != q->x) return p->x < q->x ? -1 : 1;
    return p->i - q->i;
}

static int overlaps(const Nearby *n, int i, const double *at, const double *extent, double margin) {
    for (int a = 0; a < 3; a++)
        if (!(fabs(at[a] - n->pos[i * 3 + a]) < (extent[a] + n->size[i * 3 + a]) / 2 + margin))
            return 0;
    return 1;
}

/* The lowest index from start on that overlaps the box, or -1. */
static int first(const Nearby *n, const double *at, const double *extent, double margin,
                 int start, int skip, int need) {
    double reach = (extent[0] + WIDE) / 2 + margin;
    double from = at[0] - reach, to = at[0] + reach;
    int low = 0, high = n->narrow_count, best = -1;
    while (low < high) {
        int middle = (low + high) / 2;
        if (n->narrow[middle].x < from) low = middle + 1; else high = middle;
    }
    for (int k = 0; k < n->always_count; k++) {
        int i = n->always[k];
        if (i < start || i == skip || (best >= 0 && i >= best) || (n->flags[i] & need) != need)
            continue;
        if (overlaps(n, i, at, extent, margin)) best = i;
    }
    for (int k = low; k < n->narrow_count && n->narrow[k].x <= to; k++) {
        int i = n->narrow[k].i;
        if (i < start || i == skip || (best >= 0 && i >= best) || (n->flags[i] & need) != need)
            continue;
        if (overlaps(n, i, at, extent, margin)) best = i;
    }
    return best;
}

/* Returns the number of touching pairs (which may repeat). Only the first `room` are written,
   so a caller with too little room should ask find_touching() again. -1: out of memory. */
static int touching(const Nearby *n, int count, int *pairs, int room) {
    int found = 0;
    for (int i = 0; i < count; i++) {
        if (n->flags[i] & ANCHORED) continue;
        const double *at = n->pos + i * 3, *extent = n->size + i * 3;
        for (int j = first(n, at, extent, TOUCH, 0, i, 0); j >= 0;
             j = first(n, at, extent, TOUCH, j + 1, i, 0)) {
            if (found < room) {
                pairs[found * 2] = i < j ? i : j;
                pairs[found * 2 + 1] = i < j ? j : i;
            }
            found++;
        }
    }
    return found;
}

static int build(Nearby *n, const double *pos, const double *size, const int *flags, int count) {
    n->pos = pos; n->size = size; n->flags = flags;
    n->narrow = malloc(sizeof(Entry) * (count + 1));
    n->always = malloc(sizeof(int) * (count + 1));
    n->narrow_count = n->always_count = 0;
    if (!n->narrow || !n->always) return 0;
    for (int i = 0; i < count; i++) {
        if ((flags[i] & ANCHORED) && size[i * 3] <= WIDE) {
            n->narrow[n->narrow_count].x = pos[i * 3];
            n->narrow[n->narrow_count++].i = i;
        } else {
            n->always[n->always_count++] = i;
        }
    }
    qsort(n->narrow, n->narrow_count, sizeof(Entry), by_x);
    return 1;
}

int find_touching(const double *pos, const double *size, const int *flags, int count,
                  int *pairs, int room) {
    Nearby n;
    int found = build(&n, pos, size, flags, count) ? touching(&n, count, pairs, room) : -1;
    free(n.narrow); free(n.always);
    return found;
}

int solve(double *pos, const double *size, double *velocity, const int *flags, int *ground,
          double *ground_at, int *grounded, int count, const double *gravity, double dt,
          int *pairs, int room) {
    Nearby n;
    if (!build(&n, pos, size, flags, count)) { free(n.narrow); free(n.always); return -1; }
    for (int i = 0; i < count; i++) {
        grounded[i] = 0;
        if (flags[i] & ANCHORED) continue;
        double at[3], speed[3];
        const double *extent = size + i * 3;
        int stood = ground[i];
        for (int a = 0; a < 3; a++) at[a] = pos[i * 3 + a];
        if (stood >= 0) {
            for (int a = 0; a < 3; a++) at[a] += pos[stood * 3 + a] - ground_at[i * 3 + a];
            ground[i] = -1;
        }
        for (int a = 0; a < 3; a++) {
            double v = velocity[i * 3 + a] + gravity[a] * dt;
            speed[a] = v > MAX_SPEED ? MAX_SPEED : v < -MAX_SPEED ? -MAX_SPEED : v;
        }
        int steps = 1;
        if (flags[i] & SOLID) {
            for (int j = first(&n, at, extent, MARGIN, 0, i, SOLID); j >= 0;
                 j = first(&n, at, extent, MARGIN, j + 1, i, SOLID)) {
                double depth[3];
                for (int a = 0; a < 3; a++)
                    depth[a] = (extent[a] + size[j * 3 + a]) / 2 - fabs(at[a] - pos[j * 3 + a]);
                int axis = 0;
                if (depth[1] < depth[axis]) axis = 1;
                if (depth[2] < depth[axis]) axis = 2;
                int direction = at[axis] >= pos[j * 3 + axis] ? 1 : -1;
                at[axis] += direction * depth[axis];
                if (speed[axis] * direction < 0) speed[axis] = 0.0;
                if (axis == 2 && direction > 0) {
                    grounded[i] = 1; ground[i] = j;
                    for (int a = 0; a < 3; a++) ground_at[i * 3 + a] = pos[j * 3 + a];
                }
            }
            double travel = 0, smallest = extent[0];
            for (int a = 0; a < 3; a++) {
                if (fabs(speed[a]) * dt > travel) travel = fabs(speed[a]) * dt;
                if (extent[a] < smallest) smallest = extent[a];
            }
            double limit = smallest / 2.5 > 0.05 ? smallest / 2.5 : 0.05;
            double wanted = ceil(travel / limit);
            steps = wanted > 40 ? 40 : wanted < 1 ? 1 : (int)wanted;
        }
        for (int step = 0; step < steps; step++) {
            static const int order[3] = {2, 0, 1};
            for (int k = 0; k < 3; k++) {
                int axis = order[k];
                at[axis] += speed[axis] * dt / steps;
                if (!(flags[i] & SOLID) || speed[axis] == 0) continue;
                int j = first(&n, at, extent, MARGIN, 0, i, SOLID);
                if (j < 0) continue;
                double reach = (extent[axis] + size[j * 3 + axis]) / 2;
                int direction = speed[axis] > 0 ? 1 : -1;
                at[axis] = pos[j * 3 + axis] - direction * reach;
                if (axis == 2 && direction < 0) {
                    grounded[i] = 1; ground[i] = j;
                    for (int a = 0; a < 3; a++) ground_at[i * 3 + a] = pos[j * 3 + a];
                }
                speed[axis] = 0.0;
            }
        }
        for (int a = 0; a < 3; a++) { pos[i * 3 + a] = at[a]; velocity[i * 3 + a] = speed[a]; }
    }
    int found = touching(&n, count, pairs, room);
    free(n.narrow); free(n.always);
    return found;
}
