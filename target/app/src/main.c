#include <errno.h>

#include <zephyr/devicetree.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/init.h>
#include <zephyr/kernel.h>
#include <zephyr/stats/stats.h>

#include <zri/boot.h>

/*
 * The boot signal is a pin that is high from the step raise_boot_signal() to the start of main().
 * A logic analyzer can measure it, to check the times that the boot command shows.
 */
#if DT_NODE_HAS_PROP(DT_PATH(zephyr_user), boot_signal_gpios)
static const struct gpio_dt_spec boot_signal =
	GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), boot_signal_gpios);

static int raise_boot_signal(void)
{
	int err;

	if (!gpio_is_ready_dt(&boot_signal)) {
		return -ENODEV;
	}
	err = gpio_pin_configure_dt(&boot_signal, GPIO_OUTPUT_INACTIVE);
	return err != 0 ? err : gpio_pin_set_dt(&boot_signal, 1);
}

/* As early as possible, but the GPIO driver must be ready. */
#define BOOT_SIGNAL_PRIORITY 41
BUILD_ASSERT(BOOT_SIGNAL_PRIORITY > CONFIG_GPIO_INIT_PRIORITY);
SYS_INIT(raise_boot_signal, POST_KERNEL, BOOT_SIGNAL_PRIORITY);

static void lower_boot_signal(void)
{
	(void)gpio_pin_set_dt(&boot_signal, 0);
}
#else
static void lower_boot_signal(void)
{
}
#endif

/* A value of the application. The metrics command shows it without knowing it. */
STATS_SECT_START(demo)
STATS_SECT_ENTRY32(wakeups)
STATS_SECT_END;
STATS_NAME_START(demo)
STATS_NAME(demo, wakeups)
STATS_NAME_END(demo);
static STATS_SECT_DECL(demo) demo;

/* The agent runs in its own thread, so the demo is ready at once. */
int main(void)
{
	struct k_timer timer;

	lower_boot_signal();
	(void)STATS_INIT_AND_REG(demo, STATS_SIZE_32, "demo");
	zri_app_ready();

	/* Wake up every 100 ms, so that a trace has something to show. */
	k_timer_init(&timer, NULL, NULL);
	k_timer_start(&timer, K_MSEC(100), K_MSEC(100));
	while (true) {
		k_timer_status_sync(&timer);
		STATS_INC(demo, wakeups);
	}
	return 0;
}
