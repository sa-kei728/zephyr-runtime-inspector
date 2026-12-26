/* Prints the state of the boot signal of target/app before and after main() starts. */

#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/gpio/gpio_emul.h>
#include <zephyr/init.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

static const struct gpio_dt_spec boot_signal =
	GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), boot_signal_gpios);

static void print_signal(const char *when)
{
	printk("signal %s main: %d\n", when,
	       gpio_emul_output_get(boot_signal.port, boot_signal.pin));
}

/* The time does not advance on native_sim, except while waiting. */
static int before_main(void)
{
	k_busy_wait(5000);
	print_signal("before");
	return 0;
}

SYS_INIT(before_main, APPLICATION, 99);

static void after_main(void)
{
	print_signal("after");
}

K_THREAD_DEFINE(after_main_thread, 1024, after_main, NULL, NULL, NULL, 0, 0, 10);
