#ifndef ZRI_METRICS_H
#define ZRI_METRICS_H

#include <stddef.h>

/*
 * Reads the metrics that Zephyr itself collects, and sends them. One message may take several
 * calls of send. Stops when send does not return 0, and returns that value.
 * Only one thread at a time may call this.
 */
int zri_metrics_report(int (*send)(const char *data, size_t len));

#endif
