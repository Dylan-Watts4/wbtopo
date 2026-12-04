// wbtopo_win: Windows-native hybrid CPU topology and affinity probe.
// Same JSON shape as the Linux wbtopo; "sysfs_type" is replaced by "os_type"
// (from GetLogicalProcessorInformationEx EfficiencyClass).
// Build (MSVC):  cl /O2 /W4 wbtopo_win.c powrprof.lib
// Build (MinGW): gcc -O2 -Wall -Wextra -o wbtopo_win.exe wbtopo_win.c -lpowrprof
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <powrprof.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <stddef.h>
#ifdef _MSC_VER
#include <intrin.h>
static void cpuidex(unsigned leaf, unsigned sub, unsigned r[4]) {
    int x[4]; __cpuidex(x, (int)leaf, (int)sub);
    for (int i = 0; i < 4; i++) r[i] = (unsigned)x[i];
}
#else
#include <cpuid.h>
static void cpuidex(unsigned leaf, unsigned sub, unsigned r[4]) {
    __cpuid_count(leaf, sub, r[0], r[1], r[2], r[3]);
}
#endif

enum { CT_UNKNOWN = 0, CT_ATOM = 0x20, CT_CORE = 0x40 };

typedef struct {               // mingw/SDK may not expose this struct
    ULONG Number, MaxMhz, CurrentMhz, MhzLimit, MaxIdleState, CurrentIdleState;
} PPI;

typedef struct {
    int cpu;            // flat index: group*64 + number
    WORD group; BYTE number;
    bool pin_ok;
    uint8_t cpuid_type, apic_id;
    int eff_class;      // EfficiencyClass, -1 if unknown
    int os_type;        // CT_CORE / CT_ATOM / CT_UNKNOWN derived from eff_class
    int siblings;       // logical processors in the same core
    long max_khz;
} cpu_info;

static unsigned cpuid_max(void) { unsigned r[4]; cpuidex(0, 0, r); return r[0]; }

static bool cpu_is_hybrid(void) {
    if (cpuid_max() < 7) return false;
    unsigned r[4]; cpuidex(7, 0, r);
    return (r[3] >> 15) & 1u;
}

static bool hypervisor_present(void) {
    unsigned r[4]; cpuidex(1, 0, r);
    return (r[2] >> 31) & 1u;
}

static bool pin_to(WORD group, BYTE number) {
    GROUP_AFFINITY ga; ZeroMemory(&ga, sizeof ga);
    ga.Group = group; ga.Mask = (KAFFINITY)1 << number;
    if (!SetThreadGroupAffinity(GetCurrentThread(), &ga, NULL)) return false;
    Sleep(0); // let the scheduler move us
    PROCESSOR_NUMBER pn; GetCurrentProcessorNumberEx(&pn);
    return pn.Group == group && pn.Number == number;
}

static void read_cpuid(cpu_info *ci) {
    unsigned r[4];
    cpuidex(1, 0, r); ci->apic_id = (uint8_t)(r[1] >> 24);
    ci->cpuid_type = 0;
    if (cpuid_max() >= 0x1A) { cpuidex(0x1A, 0, r); ci->cpuid_type = (uint8_t)(r[0] >> 24); }
}

/* EfficiencyClass is the byte at offset 1 of PROCESSOR_RELATIONSHIP, immediately
 * after Flags. MSVC and newer MinGW name that field EfficiencyClass followed by
 * Reserved[20]. Older MinGW (Ubuntu mingw-w64 11.x and headers that still match
 * it) has no EfficiencyClass member; the same byte is Reserved[0] of Reserved[21].
 * Reading offset 1 builds on old MinGW, new MinGW, and MSVC without editing a
 * system header. GroupCount is at 22 and GroupMask at 24 in both layouts; if a
 * header moves them, the typedefs below fail the build instead of reading the
 * wrong byte.
 */
static int efficiency_class_of(const SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX *e) {
    const unsigned char *rel = (const unsigned char *)&e->Processor;
    return (int)rel[1];
}

typedef char wbtopo_layout_groupcount[(offsetof(PROCESSOR_RELATIONSHIP, GroupCount) == 22) ? 1 : -1];
typedef char wbtopo_layout_groupmask[(offsetof(PROCESSOR_RELATIONSHIP, GroupMask) == 24) ? 1 : -1];
typedef char wbtopo_layout_groupaffinity[(sizeof(GROUP_AFFINITY) == 16) ? 1 : -1];

// Fill eff_class and siblings for every cpu from RelationProcessorCore records.
static void read_os_topology(cpu_info *cpus, int n) {
    DWORD len = 0;
    GetLogicalProcessorInformationEx(RelationProcessorCore, NULL, &len);
    BYTE *buf = malloc(len);
    if (!buf || !GetLogicalProcessorInformationEx(RelationProcessorCore,
            (PSYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX)buf, &len)) { free(buf); return; }
    for (BYTE *p = buf; p < buf + len;) {
        PSYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX e = (PSYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX)p;
        int sib = 0;
        for (WORD g = 0; g < e->Processor.GroupCount; g++)
            for (int b = 0; b < 64; b++)
                if (e->Processor.GroupMask[g].Mask & ((KAFFINITY)1 << b)) sib++;
        for (WORD g = 0; g < e->Processor.GroupCount; g++) {
            WORD grp = e->Processor.GroupMask[g].Group;
            for (int i = 0; i < n; i++)
                if (cpus[i].group == grp &&
                    (e->Processor.GroupMask[g].Mask & ((KAFFINITY)1 << cpus[i].number))) {
                    cpus[i].eff_class = efficiency_class_of(e);
                    cpus[i].siblings = sib;
                }
        }
        p += e->Size;
    }
    free(buf);
    // Map classes: if more than one class exists, highest = P, others = E.
    int lo = 255, hi = -1;
    for (int i = 0; i < n; i++) if (cpus[i].eff_class >= 0) {
        if (cpus[i].eff_class < lo) lo = cpus[i].eff_class;
        if (cpus[i].eff_class > hi) hi = cpus[i].eff_class;
    }
    for (int i = 0; i < n; i++) {
        if (hi > lo && cpus[i].eff_class >= 0)
            cpus[i].os_type = cpus[i].eff_class == hi ? CT_CORE : CT_ATOM;
        else cpus[i].os_type = CT_UNKNOWN;
    }
}

static void read_max_mhz(cpu_info *cpus, int n) {
    DWORD total = GetActiveProcessorCount(ALL_PROCESSOR_GROUPS);
    PPI *ppi = calloc(total, sizeof *ppi);
    if (!ppi) return;
    if (CallNtPowerInformation(ProcessorInformation, NULL, 0, ppi, (ULONG)(total * sizeof *ppi)) == 0) {
        // Entries are in flat order across groups; only reliable for a single group.
        for (int i = 0; i < n; i++)
            if (cpus[i].group == 0 && cpus[i].number < total)
                cpus[i].max_khz = (long)ppi[cpus[i].number].MaxMhz * 1000L;
    }
    free(ppi);
}

static const char *type_name(int t) { return t == CT_CORE ? "P" : t == CT_ATOM ? "E" : "unknown"; }

int main(void) {
    WORD groups = GetActiveProcessorGroupCount();
    DWORD total = GetActiveProcessorCount(ALL_PROCESSOR_GROUPS);
    cpu_info *cpus = calloc(total, sizeof *cpus);
    if (!cpus) return 1;

    DWORD_PTR procmask = 0, sysmask = 0;
    GetProcessAffinityMask(GetCurrentProcess(), &procmask, &sysmask);
    GROUP_AFFINITY orig; GetThreadGroupAffinity(GetCurrentThread(), &orig);

    int n = 0;
    for (WORD g = 0; g < groups; g++) {
        DWORD cnt = GetActiveProcessorCount(g);
        for (DWORD b = 0; b < cnt && b < 64; b++) {
            if (groups == 1 && !(procmask & ((DWORD_PTR)1 << b))) continue; // respect start /affinity
            cpu_info *ci = &cpus[n++];
            ci->cpu = g * 64 + (int)b; ci->group = g; ci->number = (BYTE)b;
            ci->eff_class = -1; ci->siblings = -1; ci->max_khz = -1;
        }
    }
    bool hybrid = cpu_is_hybrid();
    for (int i = 0; i < n; i++) {
        cpus[i].pin_ok = pin_to(cpus[i].group, cpus[i].number);
        if (cpus[i].pin_ok) read_cpuid(&cpus[i]);
    }
    SetThreadGroupAffinity(GetCurrentThread(), &orig, NULL);
    read_os_topology(cpus, n);
    read_max_mhz(cpus, n);

    int p = 0, e = 0, unk = 0, pinfail = 0, disagree = 0, os_p = 0, os_e = 0;
    printf("{\n  \"tool\": \"wbtopo\",\n  \"version\": \"0.2-win\",\n");
    printf("  \"host\": { \"kernel\": \"windows\", \"is_wsl\": false, \"hypervisor_present\": %s, \"groups\": %u },\n",
           hypervisor_present() ? "true" : "false", groups);
    printf("  \"hybrid_flag\": %s,\n  \"cpus\": [\n", hybrid ? "true" : "false");
    for (int i = 0; i < n; i++) {
        cpu_info *c = &cpus[i];
        int t = hybrid ? c->cpuid_type : CT_UNKNOWN;
        if (t == CT_CORE) p++; else if (t == CT_ATOM) e++; else unk++;
        if (c->os_type == CT_CORE) os_p++; else if (c->os_type == CT_ATOM) os_e++;
        if (!c->pin_ok) pinfail++;
        if (t != CT_UNKNOWN && c->os_type != CT_UNKNOWN && t != c->os_type) disagree++;
        printf("    { \"cpu\": %d, \"pin_ok\": %s, \"apic_id\": %u, \"cpuid_type\": \"%s\", \"cpuid_type_raw\": \"0x%02x\", "
               "\"os_type\": \"%s\", \"efficiency_class\": %d, \"siblings\": %d, \"max_khz\": %ld }%s\n",
               c->cpu, c->pin_ok ? "true" : "false", c->apic_id, type_name(t), c->cpuid_type,
               type_name(c->os_type), c->eff_class, c->siblings, c->max_khz, i + 1 < n ? "," : "");
    }
    const char *verdict, *notes; int rc;
    if (pinfail || disagree) { verdict = "inconsistent"; rc = 3; notes = "pin failures or CPUID/OS type disagreements"; }
    else if (p && e && unk == 0) { verdict = "hybrid_visible"; rc = 0; notes = "CPUID and Windows EfficiencyClass agree"; }
    else if (os_p && os_e) { verdict = "hybrid_hidden"; rc = 2; notes = "Windows reports P/E classes but CPUID core type is not exposed"; }
    else if (!hybrid) { verdict = "not_hybrid"; rc = 4; notes = "single core type: CPUID hybrid flag clear and one EfficiencyClass"; }
    else { verdict = "hybrid_hidden"; rc = 2; notes = "hybrid flag set but core types not exposed"; }
    printf("  ],\n  \"summary\": {\n    \"logical_cpus\": %d,\n    \"p_threads\": %d,\n    \"e_threads\": %d,\n"
           "    \"os_p_threads\": %d,\n    \"os_e_threads\": %d,\n    \"unknown\": %d,\n    \"pin_failures\": %d,\n"
           "    \"cpuid_os_disagreements\": %d,\n    \"verdict\": \"%s\",\n    \"notes\": \"%s\"\n  }\n}\n",
           n, p, e, os_p, os_e, unk, pinfail, disagree, verdict, notes);
    free(cpus);
    return rc;
}
