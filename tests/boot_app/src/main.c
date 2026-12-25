/* Boots in known times. test_f02_target.py and test_f03_target.py expect these values. */

#include <zephyr/device.h>
#include <zephyr/init.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include <zri/boot.h>

#include "boot.h"

#ifdef CONFIG_ARCH_POSIX
/* Time stands still in native_sim, except here. */
#define SPEND_MS(ms) k_busy_wait((ms) * 1000)
#else
/*
 * Takes about 9 times as long as asked for on qemu_cortex_m3. It must not
 * read the clock, because SysTick loses no time while somebody reads it.
 */
#define SPEND_MS(ms)                                                                               \
	for (volatile int i = 0; i < (ms) * 20000; i++) {                                          \
	}
#endif

#ifndef STEP_PRE_KERNEL_1_MS
#define STEP_PRE_KERNEL_1_MS 2
#endif

#define STEP(name, level, ms, result)                                                              \
	static int name(void)                                                                      \
	{                                                                                          \
		SPEND_MS(ms);                                                                      \
		return result;                                                                     \
	}                                                                                          \
	SYS_INIT(name, level, 99)

STEP(step_early, EARLY, 1, 0);
STEP(step_pre_kernel_1, PRE_KERNEL_1, STEP_PRE_KERNEL_1_MS, 0);
STEP(step_pre_kernel_2, PRE_KERNEL_2, 3, 0);
STEP(step_post_kernel, POST_KERNEL, 4, -5);
STEP(step_application, APPLICATION, 5, 0);

static int init_device(const struct device *dev)
{
	return -ENODEV;
}

/* Zephyr does not build with a longer name. */
#define LONGEST_NAME device_with_the_longest_name_in_a_zephyr_boot
DEVICE_DEFINE(LONGEST_NAME, STRINGIFY(LONGEST_NAME), init_device, NULL, NULL, NULL, POST_KERNEL, 98,
	      NULL);

#ifndef CONFIG_ZRI_AGENT
static int print(const char *data, size_t len)
{
	printk("%.*s", (int)len, data);
	return 0;
}
#endif

int main(void)
{
	SPEND_MS(7);
#ifndef NEVER_READY
	zri_app_ready();
	SPEND_MS(1);
	zri_app_ready();
#endif
#ifndef CONFIG_ZRI_AGENT
	zri_boot_report(print);
	printk("end of report\n");
#endif
	return 0;
}
