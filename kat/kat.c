/* Known-answer workloads for wbbench selftest.
 *
 * kat_compute ITERS   integer/FP loop. The printed value depends on the loop.
 * kat_memory ITERS    pointer chase through a 64 MiB buffer (1,048,576 nodes of
 *                     64 bytes). 64 MiB is larger than the i9-12900K last-level
 *                     cache (30 MiB). It may still hit in cache on a CPU with a
 *                     larger LLC. This program does not detect cache size.
 *                     The chase order is an LCG Fisher-Yates permutation so the
 *                     stride is not fixed. That is not a claim that a hardware
 *                     prefetcher cannot follow it.
 *
 * Build names: argv[0] starting with kat_compute or kat_memory selects the
 * workload. Otherwise: kat compute|memory ITERS.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct Node {
    struct Node *next;
    unsigned char pad[64 - sizeof(void *)];
} Node;

typedef char kat_node_is_64[(sizeof(Node) == 64) ? 1 : -1];

static const char *base_name(const char *path) {
    const char *s = path ? path : "";
    for (const char *p = s; *p; p++) {
        if (*p == '/' || *p == '\\') s = p + 1;
    }
    return s;
}

static int starts_with(const char *s, const char *prefix) {
    while (*prefix) {
        if (*s++ != *prefix++) return 0;
    }
    return 1;
}

static int parse_u64(const char *s, uint64_t *out) {
    if (!s || !*s) return -1;
    uint64_t v = 0;
    for (const char *p = s; *p; p++) {
        if (*p < '0' || *p > '9') return -1;
        uint64_t d = (uint64_t)(*p - '0');
        if (v > (UINT64_MAX - d) / 10ull) return -1;
        v = v * 10ull + d;
    }
    if (v == 0) return -1;
    *out = v;
    return 0;
}

static void usage(void) {
    fprintf(stderr, "usage: kat_compute ITERS | kat_memory ITERS | kat compute|memory ITERS\n");
}

static int run_compute(uint64_t iters) {
    uint64_t x = 0x123456789abcdefULL;
    double d = 1.0;
    for (uint64_t i = 0; i < iters; i++) {
        x = x * 6364136223846793005ULL + (i ^ 0x9e3779b97f4a7c15ULL);
        d = d * 1.0000001 + (double)(x >> 33);
    }
    printf("compute %llu -> %llu %.17g\n",
           (unsigned long long)iters, (unsigned long long)x, d);
    return 0;
}

static int run_memory(uint64_t iters) {
    const size_t bytes = (size_t)64 << 20;
    const size_t n = bytes / sizeof(Node);
    if (n == 0 || n > UINT32_MAX) {
        fprintf(stderr, "kat_memory: node count %zu is outside the shuffle's uint32 index\n", n);
        return 1;
    }
    Node *nodes = calloc(n, sizeof(Node));
    uint32_t *idx = malloc(n * sizeof *idx);
    if (!nodes || !idx) {
        fprintf(stderr, "kat_memory: allocation of %zu bytes failed\n", bytes);
        free(nodes);
        free(idx);
        return 1;
    }
    for (size_t i = 0; i < n; i++) idx[i] = (uint32_t)i;
    uint32_t state = 1u;
    for (size_t i = n - 1; i > 0; i--) {
        state = state * 1664525u + 1013904223u;
        size_t j = (size_t)(state % (uint32_t)(i + 1));
        uint32_t tmp = idx[i];
        idx[i] = idx[j];
        idx[j] = tmp;
    }
    for (size_t i = 0; i < n; i++) {
        nodes[idx[i]].next = &nodes[idx[(i + 1) % n]];
    }
    Node *p = &nodes[idx[0]];
    for (uint64_t i = 0; i < iters; i++) p = p->next;
    printf("memory %zu bytes chase %llu -> %lld\n",
           bytes, (unsigned long long)iters, (long long)(p - nodes));
    free(idx);
    free(nodes);
    return 0;
}

int main(int argc, char **argv) {
    const char *base = base_name(argc > 0 ? argv[0] : "");
    const char *mode = NULL;
    const char *iters_s = NULL;
    if (starts_with(base, "kat_compute")) {
        mode = "compute";
        iters_s = argc >= 2 ? argv[1] : NULL;
    } else if (starts_with(base, "kat_memory")) {
        mode = "memory";
        iters_s = argc >= 2 ? argv[1] : NULL;
    } else if (argc >= 3) {
        mode = argv[1];
        iters_s = argv[2];
    }
    uint64_t iters = 0;
    if (!mode || parse_u64(iters_s, &iters) != 0) {
        usage();
        return 2;
    }
    if (strcmp(mode, "compute") == 0) return run_compute(iters);
    if (strcmp(mode, "memory") == 0) return run_memory(iters);
    usage();
    return 2;
}
