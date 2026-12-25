/* C reference for mandelbrot, binary PBM output. */
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv) {
    int n = argc > 1 ? atoi(argv[1]) : 16000;
    printf("P4\n%d %d\n", n, n);
    for (int y = 0; y < n; y++) {
        double ci = 2.0 * y / n - 1.0;
        int bit_num = 7;
        unsigned char byte_acc = 0;
        for (int x = 0; x < n; x++) {
            double cr = 2.0 * x / n - 1.5;
            double zr = 0.0, zi = 0.0, tr = 0.0, ti = 0.0;
            for (int i = 0; i < 50; i++) {
                zi = 2.0 * zr * zi + ci;
                zr = tr - ti + cr;
                tr = zr * zr;
                ti = zi * zi;
                if (tr + ti > 4.0) break;
            }
            if (tr + ti <= 4.0) byte_acc |= (1u << bit_num);
            bit_num--;
            if (bit_num < 0) { putchar(byte_acc); byte_acc = 0; bit_num = 7; }
        }
        if (bit_num != 7) putchar(byte_acc);
    }
    return 0;
}
