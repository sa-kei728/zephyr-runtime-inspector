/*
 * What the agent needs from a transport. One implementation is linked in, and
 * it serves one peer at a time. Functions that return int give 0 or -errno.
 */

#ifndef ZRI_TRANSPORT_H
#define ZRI_TRANSPORT_H

#include <stdbool.h>
#include <stddef.h>

int zri_transport_listen(void);

/* Blocks until a peer connects. Others that connect meanwhile wait their turn. */
int zri_transport_accept(void);

int zri_transport_send(const char *data, size_t len);

/* Returns true as soon as the peer is gone, or false after timeout_ms. */
bool zri_transport_wait_closed(int timeout_ms);

void zri_transport_close(void);

#endif
