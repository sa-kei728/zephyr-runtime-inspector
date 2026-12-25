#include <inttypes.h>
#include <string.h>

#include <zephyr/app_version.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/printk.h>
#include <zephyr/version.h>

#include "boot.h"
#include "threads.h"
#include "transport.h"

LOG_MODULE_REGISTER(zri_agent);

static const char hello[] = "{\"type\": \"hello\", \"proto\": 4, \"fw\": \"" APP_VERSION_STRING
			    "\", \"board\": \"" CONFIG_BOARD
			    "\", \"zephyr\": \"" KERNEL_VERSION_STRING "\"}\n";

#ifdef CONFIG_ZRI_AGENT_PRIORITY_OVERRIDE
#define AGENT_PRIORITY CONFIG_ZRI_AGENT_PRIORITY
#else
/* Disturbs the application least. */
#define AGENT_PRIORITY K_LOWEST_APPLICATION_THREAD_PRIO
#endif

static int report_threads(void)
{
	return IS_ENABLED(CONFIG_ZRI_THREADS) ? zri_threads_report(zri_transport_send) : 0;
}

static void serve_peer(void)
{
	char beat[80];
	uint32_t seq = 0;
	int err = zri_transport_send(hello, strlen(hello));

	if (IS_ENABLED(CONFIG_ZRI_BOOT) && err == 0) {
		err = zri_boot_report(zri_transport_send);
	}
	if (err == 0) {
		err = report_threads();
	}
	while (err == 0 && !zri_transport_wait_closed(CONFIG_ZRI_AGENT_BEAT_INTERVAL_MS)) {
		seq++;
		snprintk(beat, sizeof(beat),
			 "{\"type\": \"beat\", \"seq\": %" PRIu32 ", \"uptime_ms\": %" PRId64 "}\n",
			 seq, k_uptime_get());
		err = zri_transport_send(beat, strlen(beat));
		if (err == 0) {
			err = report_threads();
		}
	}
}

static void run_agent(void *p1, void *p2, void *p3)
{
	int err = zri_transport_listen();

	if (err != 0) {
		LOG_ERR("Cannot listen for the Host: %d", err);
		return;
	}
	LOG_INF("Waiting for the Host");

	while (true) {
		err = zri_transport_accept();
		if (err != 0) {
			LOG_ERR("Cannot accept the Host: %d", err);
			k_sleep(K_SECONDS(1));
			continue;
		}
		serve_peer();
		zri_transport_close();
	}
}

K_THREAD_DEFINE(zri_agent, CONFIG_ZRI_AGENT_STACK_SIZE, run_agent, NULL, NULL, NULL,
		AGENT_PRIORITY, 0, 0);
