// wbtopo: hybrid CPU topology and affinity probe.
// Build: make    Run: ./wbtopo > out.json
#define _GNU_SOURCE
#include <cpuid.h>
#include <sched.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/utsname.h>

enum core_type { CT_UNKNOWN = 0, CT_ATOM = 0x20, CT_CORE = 0x40 };

typedef struct {
    int cpu;            // logical CPU id
    bool pin_ok;        // sched_setaffinity succeeded AND sched_getcpu()==cpu
    uint8_t cpuid_type; // CPUID.1A:EAX[31:24], 0 if unavailable
    uint8_t apic_id;    // CPUID.1:EBX[31:24]
    int sysfs_type;     // CT_CORE / CT_ATOM / CT_UNKNOWN from /sys/devices/cpu_{core,atom}/cpus
    int siblings;       // count from thread_siblings_list, -1 if missing
    long max_khz;       // cpuinfo_max_freq, -1 if missing
    bool sysfs_present; // cpu_core/cpu_atom lists exist
} cpu_info;

static bool cpu_is_hybrid(void) {
    unsigned a, b, c, d;
    if (!__get_cpuid_count(7, 0, &a, &b, &c, &d)) return false;
    return (d >> 15) & 1u;
}

static bool hypervisor_present(void) {
    unsigned a, b, c, d;
    if (!__get_cpuid(1, &a, &b, &c, &d)) return false;
    return (c >> 31) & 1u; // CPUID.1:ECX[31]
}

static bool pin_to(int cpu) {
    cpu_set_t s;
    CPU_ZERO(&s);
    CPU_SET(cpu, &s);
    if (sched_setaffinity(0, sizeof s, &s) != 0) return false;
    return sched_getcpu() == cpu;
}

static void read_cpuid(cpu_info *ci) {
    unsigned a, b, c, d;
    ci->cpuid_type = 0;
    ci->apic_id = 0;
    if (__get_cpuid(1, &a, &b, &c, &d)) ci->apic_id = (uint8_t)(b >> 24);
    unsigned max = __get_cpuid_max(0, NULL);
    if (max >= 0x1A && __get_cpuid_count(0x1A, 0, &a, &b, &c, &d))
        ci->cpuid_type = (uint8_t)(a >> 24);
}

static bool cpu_in_list_file(const char *path, int cpu, bool *present) {
    FILE *f = fopen(path, "r");
    *present = false;
    if (!f) return false;
    char buf[4096];
    if (!fgets(buf, sizeof buf, f)) { fclose(f); return false; }
    fclose(f);
    *present = true;
    char *p = buf;
    while (*p && *p != '\n') {
        char *e;
        long lo = strtol(p, &e, 10);
        if (e == p) break;
        long hi = lo;
        p = e;
        if (*p == '-') { hi = strtol(p + 1, &e, 10); p = e; }
        if (cpu >= lo && cpu <= hi) return true;
        if (*p == ',') p++;
    }
    return false;
}

static void read_sysfs(cpu_info *ci) {
    char path[256];
    bool pc, pa;
    ci->sysfs_type = CT_UNKNOWN;
    bool inc = cpu_in_list_file("/sys/devices/cpu_core/cpus", ci->cpu, &pc);
    bool ina = cpu_in_list_file("/sys/devices/cpu_atom/cpus", ci->cpu, &pa);
    ci->sysfs_present = pc || pa;
    if (inc) ci->sysfs_type = CT_CORE;
    else if (ina) ci->sysfs_type = CT_ATOM;

    ci->siblings = -1;
    snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/topology/thread_siblings_list", ci->cpu);
    FILE *f = fopen(path, "r");
    if (f) {
        char buf[256];
        if (fgets(buf, sizeof buf, f)) {
            int n = 0;
            char *p = buf;
            while (*p && *p != '\n') {
                char *e;
                long lo = strtol(p, &e, 10);
                if (e == p) break;
                long hi = lo;
                p = e;
                if (*p == '-') { hi = strtol(p + 1, &e, 10); p = e; }
                n += (int)(hi - lo + 1);
                if (*p == ',') p++;
            }
            ci->siblings = n;
        }
        fclose(f);
    }

    ci->max_khz = -1;
    snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/cpufreq/cpuinfo_max_freq", ci->cpu);
    f = fopen(path, "r");
    if (f) {
        long v;
        if (fscanf(f, "%ld", &v) == 1) ci->max_khz = v;
        fclose(f);
    }
}

static const char *type_name(int t) {
    return t == CT_CORE ? "P" : t == CT_ATOM ? "E" : "unknown";
}

static void json_str(const char *s) {
    putchar('"');
    for (; *s; s++) {
        if (*s == '"' || *s == '\\') putchar('\\');
        if ((unsigned char)*s >= 0x20) putchar(*s);
    }
    putchar('"');
}

static int emit_json(const cpu_info *cpus, int n, bool hybrid) {
    struct utsname u;
    const char *rel = "unknown";
    if (uname(&u) == 0) rel = u.release;
    bool is_wsl = strstr(rel, "microsoft") || strstr(rel, "Microsoft") || strstr(rel, "WSL");

    int p = 0, e = 0, unk = 0, pinfail = 0, disagree = 0, sysfs_any = 0;
    bool hv = hypervisor_present();
    printf("{\n  \"tool\": \"wbtopo\",\n  \"version\": \"0.2\",\n");
    printf("  \"host\": { \"kernel\": "); json_str(rel);
    printf(", \"is_wsl\": %s, \"hypervisor_present\": %s },\n",
           is_wsl ? "true" : "false", hv ? "true" : "false");
    printf("  \"hybrid_flag\": %s,\n  \"cpus\": [\n", hybrid ? "true" : "false");
    for (int i = 0; i < n; i++) {
        const cpu_info *c = &cpus[i];
        int t = hybrid ? c->cpuid_type : CT_UNKNOWN;
        if (t == CT_CORE) p++; else if (t == CT_ATOM) e++; else unk++;
        if (!c->pin_ok) pinfail++;
        if (c->sysfs_present) {
            sysfs_any = 1;
            if (c->sysfs_type != CT_UNKNOWN && t != CT_UNKNOWN && c->sysfs_type != t) disagree++;
        }
        printf("    { \"cpu\": %d, \"pin_ok\": %s, \"apic_id\": %u, \"cpuid_type\": \"%s\", "
               "\"cpuid_type_raw\": \"0x%02x\", \"sysfs_type\": \"%s\", \"siblings\": %d, \"max_khz\": %ld }%s\n",
               c->cpu, c->pin_ok ? "true" : "false", c->apic_id, type_name(t), c->cpuid_type,
               c->sysfs_present ? type_name(c->sysfs_type) : "missing",
               c->siblings, c->max_khz, i + 1 < n ? "," : "");
    }
    const char *verdict;
    int rc;
    if (pinfail || disagree) { verdict = "inconsistent"; rc = 3; }
    else if (hybrid && p > 0 && e > 0 && unk == 0) { verdict = "hybrid_visible"; rc = 0; }
    else if (!hybrid && !is_wsl && !hv) { verdict = "not_hybrid"; rc = 4; }
    else { verdict = "hybrid_hidden"; rc = 2; }

    char notes[256];
    if (rc == 2)
        snprintf(notes, sizeof notes, "%s; CPUID core type not exposed%s",
                 hybrid ? "hybrid flag set" : "hybrid flag clear",
                 is_wsl ? " (likely masked by WSL2/Hyper-V; try native Linux)" : "");
    else if (rc == 3)
        snprintf(notes, sizeof notes, "%d pin failures, %d CPUID/sysfs disagreements", pinfail, disagree);
    else if (rc == 4)
        snprintf(notes, sizeof notes, "single core type: CPUID hybrid flag clear on bare metal");
    else
        snprintf(notes, sizeof notes, "sysfs hybrid lists %s", sysfs_any ? "present and agree" : "missing");

    printf("  ],\n  \"summary\": {\n    \"logical_cpus\": %d,\n    \"p_threads\": %d,\n    \"e_threads\": %d,\n"
           "    \"unknown\": %d,\n    \"pin_failures\": %d,\n    \"cpuid_sysfs_disagreements\": %d,\n"
           "    \"verdict\": \"%s\",\n    \"notes\": ", n, p, e, unk, pinfail, disagree, verdict);
    json_str(notes);
    printf("\n  }\n}\n");
    return rc;
}

int main(void) {
    cpu_set_t allowed;
    if (sched_getaffinity(0, sizeof allowed, &allowed) != 0) {
        perror("sched_getaffinity");
        return 1;
    }
    int ncpu = CPU_COUNT(&allowed);
    cpu_info *cpus = calloc((size_t)ncpu, sizeof *cpus);
    if (!cpus) return 1;

    bool hybrid = cpu_is_hybrid();
    int n = 0;
    for (int cpu = 0; cpu < CPU_SETSIZE && n < ncpu; cpu++) {
        if (!CPU_ISSET(cpu, &allowed)) continue;
        cpu_info *ci = &cpus[n++];
        ci->cpu = cpu;
        ci->pin_ok = pin_to(cpu);
        if (ci->pin_ok) read_cpuid(ci);
        read_sysfs(ci);
    }

    sched_setaffinity(0, sizeof allowed, &allowed); // restore
    int rc = emit_json(cpus, n, hybrid);
    free(cpus);
    return rc;
}
