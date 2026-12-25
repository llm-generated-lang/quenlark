/* C reference for fasta (same official single-threaded algorithm). */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>

#define IM 139968
#define IA 3877
#define IC 29573

static uint32_t seed = 42;
static double fasta_rand(void) {
    seed = (seed * IA + IC) % IM;
    return (double)seed / (double)IM;
}

static const char *alu =
    "GGCCGGGCGCGGTGGCTCACGCCTGTAATCCCAGCACTTTGGGAGGCCGAGGCGGGCGGATCACCTGAGGTCAGGAGTTCGAGACCAGCCTGGCCAACATGGTGAAACCCCGTCTCTACTAAAAATACAAAAATTAGCCGGGCGTGGTGGCGCGCGCCTGTAATCCCAGCTACTCGGGAGGCTGAGGCAGGAGAATCGCTTGAACCCGGGAGGCGGAGGTTGCAGTGAGCCGAGATCGCGCCACTGCACTCCAGCCTGGGCGACAGAGCGAGACTCCGTCTCAAAAA";

static void repeat_fasta(const char *header, int n, const char *seq) {
    int len = 0;
    while (seq[len]) len++;
    printf("%s\n", header);
    for (int i = 0; i < n; i++) {
        putchar(seq[i % len]);
        if (i % 60 == 59 || i == n - 1) putchar('\n');
    }
}

static void random_fasta(const char *header, int n, const char *table, const double *probs, int count) {
    double limits[32];
    double sum = 0.0;
    for (int i = 0; i < count; i++) { sum += probs[i]; limits[i] = sum; }
    printf("%s\n", header);
    for (int i = 0; i < n; i++) {
        double r = fasta_rand();
        int j = 0;
        while (r >= limits[j]) j++;
        putchar(table[j]);
        if (i % 60 == 59 || i == n - 1) putchar('\n');
    }
}

int main(int argc, char **argv) {
    int n = argc > 1 ? atoi(argv[1]) : 25000000;
    static const char *iub = "acgtBDHKMNRSVWY";
    static const double iub_p[] = {0.27,0.12,0.12,0.27,0.02,0.02,0.02,0.02,0.02,0.02,0.02,0.02,0.02,0.02,0.02};
    static const double hom_p[] = {0.3029549426680,0.1979883004921,0.1975473066391,0.3015094502008};
    repeat_fasta(">ONE Homo sapiens alu", 2 * n, alu);
    random_fasta(">TWO IUB ambiguity codes", 3 * n, iub, iub_p, 15);
    random_fasta(">THREE Homo sapiens frequency", 5 * n, "acgt", hom_p, 4);
    return 0;
}
