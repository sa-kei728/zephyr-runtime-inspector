#include <zephyr/kernel.h>

#include <zri/boot.h>

/* The agent runs in its own thread, so the demo is ready at once. */
int main(void)
{
	struct k_timer timer;

	zri_app_ready();

	/* Wake up every 100 ms, so that a trace has something to show. */
	k_timer_init(&timer, NULL, NULL);
	k_timer_start(&timer, K_MSEC(100), K_MSEC(100));
	while (true) {
		k_timer_status_sync(&timer);
	}
	return 0;
}
