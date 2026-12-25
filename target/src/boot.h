#ifndef ZRI_BOOT_REPORT_H
#define ZRI_BOOT_REPORT_H

#include <stddef.h>

/*
 * Sends what was recorded while booting, one message in each call of send.
 * Stops when send does not return 0, and returns that value.
 */
int zri_boot_report(int (*send)(const char *data, size_t len));

#endif
