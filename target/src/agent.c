#include <ctype.h>
#include <inttypes.h>
#include <stdlib.h>
#include <string.h>

#include <zephyr/app_version.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>
#include <zephyr/version.h>

#include "boot.h"
#include "metrics.h"
#include "threads.h"
#include "trace.h"
#include "transport.h"

LOG_MODULE_REGISTER(zri_agent);

#ifdef CONFIG_ZRI_TRACE
#define TRACE_BUFFER STRINGIFY(CONFIG_ZRI_TRACE_BUFFER_SIZE)
#else
#define TRACE_BUFFER "null"
#endif

/* The build ID follows. It is not known before the firmware is linked. */
static const char hello[] = "{\"type\": \"hello\", \"proto\": 7, \"fw\": \"" APP_VERSION_STRING
			    "\", \"board\": \"" CONFIG_BOARD
			    "\", \"zephyr\": \"" KERNEL_VERSION_STRING
			    "\", \"trace_buffer\": " TRACE_BUFFER ", \"build\": \"";

#define BUILD_ID_SIZE 20
extern const uint8_t zri_build_id[]; /* from build_id.ld */

#ifdef CONFIG_ZRI_AGENT_PRIORITY_OVERRIDE
#define AGENT_PRIORITY CONFIG_ZRI_AGENT_PRIORITY
#else
/* Disturbs the application least. */
#define AGENT_PRIORITY K_LOWEST_APPLICATION_THREAD_PRIO
#endif

#define LONGEST_TRACE_MS 600000
#define FLUSH_TIMEOUT_MS 1000

/* What the Host has sent and nobody has read yet. */
struct input {
	char data[32]; /* Longer lines are not valid. */
	size_t len;
	bool is_too_long; /* The data is the rest of such a line. */
};

/* What changes while the firmware runs. */
static int report_state(void)
{
	int err = 0;

	if (IS_ENABLED(CONFIG_ZRI_THREADS)) {
		err = zri_threads_report(zri_transport_send);
	}
	if (IS_ENABLED(CONFIG_ZRI_METRICS) && err == 0) {
		err = zri_metrics_report(zri_transport_send);
	}
	return err;
}

/* Returns how many ms to record, or 0 when the line up to end is not a valid request. */
static int parse_request(const char *line, const char *end)
{
	const char *const time = &line[strlen("trace ")];
	char *time_end;
	long ms;

	/* strtol() would accept spaces and a sign. */
	if (strncmp(line, "trace ", strlen("trace ")) != 0 || !isdigit((unsigned char)*time)) {
		return 0;
	}
	ms = strtol(time, &time_end, 10);
	return time_end == end && ms <= LONGEST_TRACE_MS ? ms : 0;
}

/* Reads lines up to the first valid request. Returns how many ms to record, or 0. */
static int read_request(struct input *input)
{
	const char *end;

	while ((end = memchr(input->data, '\n', input->len)) != NULL) {
		const int ms = input->is_too_long ? 0 : parse_request(input->data, end);

		input->is_too_long = false;
		input->len -= end + 1 - input->data;
		memmove(input->data, end + 1, input->len);
		if (IS_ENABLED(CONFIG_ZRI_TRACE) && ms > 0) {
			return ms;
		}
	}
	if (input->len == sizeof(input->data)) {
		input->is_too_long = true;
		input->len = 0;
	}
	return 0;
}

/*
 * Waits for a request until this uptime. Returns how many ms to record, 0 when
 * none came, or -errno as soon as the peer is gone.
 */
static int wait_for_request(struct input *input, int64_t until)
{
	while (true) {
		const int ms = read_request(input);
		const int64_t left = until - k_uptime_get();
		int received;

		if (ms > 0 || left <= 0) {
			return ms;
		}
		received = zri_transport_receive(&input->data[input->len],
						 sizeof(input->data) - input->len, (int)left);
		if (received < 0) {
			return received;
		}
		input->len += received;
	}
}

/* Returns the same as wait_for_request(), as the next request may have come meanwhile. */
static int serve_request(struct input *input, int ms)
{
	int64_t end;
	int next;
	int err;

	/* Otherwise, the confirmation of earlier messages would be in the recording. */
	zri_transport_flush(FLUSH_TIMEOUT_MS);

	end = k_uptime_get() + ms;
	zri_trace_start();
	next = wait_for_request(input, end);
	if (next > 0) {
		k_sleep(K_TIMEOUT_ABS_MS(end));
	}
	zri_trace_stop();
	if (next < 0) {
		return next;
	}
	err = zri_trace_report(zri_transport_send);
	return err != 0 ? err : next;
}

/* Returns 0 when the next beat is due, or -errno as soon as the peer is gone. */
static int serve_requests(struct input *input)
{
	int request = wait_for_request(input, k_uptime_get() + CONFIG_ZRI_AGENT_BEAT_INTERVAL_MS);

	while (IS_ENABLED(CONFIG_ZRI_TRACE) && request > 0) {
		request = serve_request(input, request);
	}
	return request;
}

static int send_hello(void)
{
	char rest[2 * BUILD_ID_SIZE + sizeof("\"}\n")];
	const size_t len = bin2hex(zri_build_id, BUILD_ID_SIZE, rest, sizeof(rest));
	int err = zri_transport_send(hello, strlen(hello));

	strcpy(&rest[len], "\"}\n");
	return err != 0 ? err : zri_transport_send(rest, strlen(rest));
}

static void serve_peer(void)
{
	struct input input = {.len = 0};
	char beat[80];
	uint32_t seq = 0;
	int err = send_hello();

	if (IS_ENABLED(CONFIG_ZRI_BOOT) && err == 0) {
		err = zri_boot_report(zri_transport_send);
	}
	if (err == 0) {
		err = report_state();
	}
	while (err == 0 && serve_requests(&input) == 0) {
		seq++;
		snprintk(beat, sizeof(beat),
			 "{\"type\": \"beat\", \"seq\": %" PRIu32 ", \"uptime_ms\": %" PRId64 "}\n",
			 seq, k_uptime_get());
		err = zri_transport_send(beat, strlen(beat));
		if (err == 0) {
			err = report_state();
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
