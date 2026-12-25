/* Runs threads at known times. test_f05_target.py expects these values. */

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/net/socket.h>

#include <zri/boot.h>

LOG_MODULE_REGISTER(schedule_app);

#define STACK_SIZE 1024

static void work_periodically(void *period_ms, void *work_ms, void *p3)
{
	const k_timeout_t period = K_MSEC(POINTER_TO_INT(period_ms));
	struct k_timer timer;

	k_timer_init(&timer, NULL, NULL);
	k_timer_start(&timer, period, period);
	while (true) {
		k_timer_status_sync(&timer);
		k_busy_wait(POINTER_TO_INT(work_ms) * 1000);
	}
}

#define PERIODIC_THREAD(name, prio, period_ms, work_ms)                                            \
	K_THREAD_DEFINE(name, STACK_SIZE, work_periodically, INT_TO_POINTER(period_ms),            \
			INT_TO_POINTER(work_ms), NULL, prio, 0, 0)

PERIODIC_THREAD(worker, 5, 10, 1);
#ifndef NO_HOG
/* Both are due at the same time, and this one goes first. */
PERIODIC_THREAD(hog, 4, 100, 5);
#endif

/*
 * Sends to nobody, so that the trace has events with a network address. Logs,
 * because the logging thread needs most of its stack while it is recorded.
 */
int main(void)
{
	const struct net_sockaddr_in address = {
		.sin_family = NET_AF_INET,
		.sin_port = net_htons(9),
		.sin_addr = {{{127, 0, 0, 1}}},
	};
	const int sock = zsock_socket(NET_AF_INET, NET_SOCK_DGRAM, NET_IPPROTO_UDP);

	zri_app_ready();
	for (int i = 0;; i++) {
		zsock_sendto(sock, "x", 1, 0, (const struct net_sockaddr *)&address, sizeof(address));
		if (i % 10 == 0) { /* Each character is several events. */
			LOG_INF("sent %d", i);
		}
		k_sleep(K_MSEC(100));
	}
	return 0;
}
