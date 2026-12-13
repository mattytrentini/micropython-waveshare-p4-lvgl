// SPDX-License-Identifier: MIT
#include <stdlib.h>
#include <string.h>

// Only ThorVG C++ translation units route allocation APIs through these
// functions. Their native new/std owners cannot trace GC-backed arrays or
// strings. Keep all such allocations on one heap, including strdup results.
// Widget destruction and the VM pre-sweep hook close native ownership.
void *p4_thorvg_malloc(size_t size) {
    return malloc(size);
}

void *p4_thorvg_zalloc(size_t size) {
    return calloc(1, size);
}

void *p4_thorvg_realloc(void *ptr, size_t size) {
    return realloc(ptr, size);
}

char *p4_thorvg_strdup(const char *source) {
    return strdup(source);
}

void p4_thorvg_free(void *ptr) {
    free(ptr);
}
