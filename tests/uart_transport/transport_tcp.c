/*
 * A UART instead of TCP, for F01-7. The test puts this file in the place of
 * target/src/transport_tcp.c and changes nothing else. A UART does not tell
 * when a peer connects, so the peer has to send a byte first.
 */

#include <errno.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/util.h>

#include "transport.h"

/* The UART of native_sim loses what the other side has not read in time. */
#define SENT_IN_ONE_MS 64

static const struct device *const uart = DEVICE_DT_GET(DT_NODELABEL(uart1));

int zri_transport_listen(void)
{
	return device_is_ready(uart) ? 0 : -ENODEV;
}

int zri_transport_accept(void)
{
	unsigned char ignored;

	while (uart_poll_in(uart, &ignored) != 0) {
		k_msleep(1);
	}
	return 0;
}

int zri_transport_send(const char *data, size_t len)
{
	for (size_t i = 0; i < len; i++) {
		uart_poll_out(uart, data[i]);
		if ((i + 1) % SENT_IN_ONE_MS == 0) {
			k_msleep(1);
		}
	}
	return 0;
}

void zri_transport_flush(int timeout_ms)
{
	ARG_UNUSED(timeout_ms);
}

int zri_transport_receive(char *buffer, size_t size, int timeout_ms)
{
	const int64_t end = k_uptime_get() + timeout_ms;
	size_t received = 0;

	while (true) {
		while (received < size && uart_poll_in(uart, (unsigned char *)&buffer[received]) == 0) {
			received++;
		}
		if (received > 0 || k_uptime_get() >= end) {
			return received;
		}
		k_msleep(1);
	}
}

void zri_transport_close(void)
{
}
