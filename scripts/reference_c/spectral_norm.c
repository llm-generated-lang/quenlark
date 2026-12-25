/* C reference for spectral-norm. */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>

static double a(int i, int j) {
    double s = (double)(i + j);
    return 1.0 / (s * (s + 1.0) / 2.0 + (double)i + 1.0);
}
static void mul(int n, const double *v, double *out, int transpose) {
    for (int i = 0; i < n; i++) {
        double sum = 0.0;
        for (int j = 0; j < n; j++) sum += (transpose ? a(j, i) : a(i, j)) * v[j];
        out[i] = sum;
    }
}
static void at_a(int n, const double *v, double *out, double *tmp) {
    mul(n, v, tmp, 1);
    mul(n, tmp, out, 0);
}
int main(int argc, char **argv) {
    int n = argc > 1 ? atoi(argv[1]) : 5500;
    double *u = malloc(sizeof(double) * n), *v = malloc(sizeof(double) * n);
    double *tmp = malloc(sizeof(double) * n), *u2 = malloc(sizeof(double) * n), *v2 = malloc(sizeof(double) * n);
    for (int i = 0; i < n; i++) { u[i] = 1.0; v[i] = 1.0; }
    for (int k = 0; k < 10; k++) {
        at_a(n, u, v2, tmp);
        at_a(n, v2, u2, tmp);
        double *swap = u; u = u2; u2 = swap;
        swap = v; v = v2; v2 = swap;
    }
    double uv = 0.0, uu = 0.0;
    for (int i = 0; i < n; i++) { uv += u[i] * v[i]; uu += u[i] * u[i]; }
    printf("%.9f\n", sqrt(uv / uu));
    return 0;
}
