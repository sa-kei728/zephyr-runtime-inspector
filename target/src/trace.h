#ifndef ZRI_TRACE_REPORT_H
#define ZRI_TRACE_REPORT_H

#include <stddef.h>

/* Only one thread at a time may call these. Starting discards what was recorded before. */
void zri_trace_start(void);
void zri_trace_stop(void);

/*
 * Sends what was recorded: one message, then the events as they are, in pieces.
 * Stops when send does not return 0, and returns that value.
 * The recording must have been stopped.
 */
int zri_trace_report(int (*send)(const char *data, size_t len));

#endif
