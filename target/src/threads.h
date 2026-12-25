#ifndef ZRI_THREADS_REPORT_H
#define ZRI_THREADS_REPORT_H

#include <stddef.h>

/*
 * Looks at all threads, then sends what it saw, one message in each call of send.
 * Stops when send does not return 0, and returns that value.
 * Only one thread at a time may call this.
 */
int zri_threads_report(int (*send)(const char *data, size_t len));

#endif
