/*
 * What an application tells the boot recorder. The agent is not needed, and
 * without CONFIG_ZRI_BOOT the functions do nothing.
 */

#ifndef ZRI_BOOT_H
#define ZRI_BOOT_H

#ifdef __cplusplus
extern "C" {
#endif

#ifdef CONFIG_ZRI_BOOT
/* Call this from a thread once the application can be used. Only the first call counts. */
void zri_app_ready(void);
#else
static inline void zri_app_ready(void)
{
}
#endif

#ifdef __cplusplus
}
#endif

#endif
