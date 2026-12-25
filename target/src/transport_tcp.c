#include <errno.h>

#include <zephyr/kernel.h>
#include <zephyr/net/socket.h>

#include "transport.h"

#define WAITING_PEERS 1

static int listener;
static int peer;

int zri_transport_listen(void)
{
	const struct net_sockaddr_in address = {
		.sin_family = NET_AF_INET,
		.sin_port = net_htons(CONFIG_ZRI_AGENT_TCP_PORT),
	};
	const int on = 1;

	listener = zsock_socket(NET_AF_INET, NET_SOCK_STREAM, NET_IPPROTO_TCP);
	if (listener < 0 ||
	    zsock_setsockopt(listener, ZSOCK_SOL_SOCKET, ZSOCK_SO_REUSEADDR, &on, sizeof(on)) < 0 ||
	    zsock_bind(listener, (const struct net_sockaddr *)&address, sizeof(address)) < 0 ||
	    zsock_listen(listener, WAITING_PEERS) < 0) {
		return -errno;
	}
	return 0;
}

int zri_transport_accept(void)
{
	peer = zsock_accept(listener, NULL, NULL);
	return peer < 0 ? -errno : 0;
}

int zri_transport_send(const char *data, size_t len)
{
	while (len > 0) {
		ssize_t sent = zsock_send(peer, data, len, 0);

		if (sent < 0) {
			return -errno;
		}
		data += sent;
		len -= sent;
	}
	return 0;
}

void zri_transport_flush(int timeout_ms)
{
	const int64_t end = k_uptime_get() + timeout_ms;
	int unconfirmed;

	while (zsock_ioctl(peer, ZFD_IOCTL_FIONWRITE, &unconfirmed) == 0 && unconfirmed > 0 &&
	       k_uptime_get() < end) {
		k_msleep(1);
	}
}

int zri_transport_receive(char *buffer, size_t size, int timeout_ms)
{
	struct zsock_pollfd pollfd = {.fd = peer, .events = ZSOCK_POLLIN};
	const int ready = zsock_poll(&pollfd, 1, timeout_ms);
	ssize_t received;

	if (ready <= 0) {
		return ready < 0 ? -errno : 0;
	}
	received = zsock_recv(peer, buffer, size, 0);
	if (received == 0) {
		return -ENOTCONN;
	}
	return received < 0 ? -errno : (int)received;
}

void zri_transport_close(void)
{
	zsock_close(peer);
}
