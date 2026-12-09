/*
 * Reference implementation of the per-trigger nearest-pulse scan.
 *
 * The production matcher lives in coincidence/compute/native.py: it processes
 * trigger gates in earliest-deadline order and assigns each one the earliest
 * still-unused arrival in its window through a disjoint-set successor
 * structure.  It enforces that a trigger and an arrival are never reused
 * inside one sheet and produces a maximum cardinality one-to-one matching.
 * This C file is kept as a readable statement of the original nearest-in-gate
 * rule; it is no longer built or loaded by the application.
 */
#include <stddef.h>
#include <stdint.h>

struct trigger {
    uint64_t time;
    uint64_t opening;
    uint64_t closing;
};

void match_pulses(const struct trigger *triggers, size_t trigger_count,
                  const uint64_t *times, size_t arrival_count, int32_t *matches) {
    for (size_t i = 0; i < trigger_count; ++i) {
        int32_t selected = -1;
        uint64_t best = UINT64_MAX;
        for (size_t j = 0; j < arrival_count; ++j) {
            uint64_t time = times[j];
            if (time < triggers[i].opening || time > triggers[i].closing) continue;
            uint64_t distance = time >= triggers[i].time ? time - triggers[i].time : triggers[i].time - time;
            if (distance < best) {
                best = distance;
                selected = (int32_t)j;
            }
        }
        matches[i] = selected;
    }
}
