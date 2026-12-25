/*
 * What the agent needs from a transport. One implementation is linked in, and
 * it serves one peer at a time. Functions that return int give 0 or -errno.
 */

#ifndef ZRI_TRANSPORT_H
#define ZRI_TRANSPORT_H

#include <stddef.h>

int zri_transport_listen(void);

/* Blocks until a peer connects. Others that connect meanwhile wait their turn. */
int zri_transport_accept(void);

int zri_transport_send(const char *data, size_t len);

/*
 * Waits until the peer has confirmed what was sent, but not longer than
 * timeout_ms. Does not wait when the network cannot tell.
 */
void zri_transport_flush(int timeout_ms);

/*
 * Waits for data from the peer. Returns how many bytes it has put into the
 * buffer, 0 when none came within timeout_ms, or -errno when the peer is gone.
 */
int zri_transport_receive(char *buffer, size_t size, int timeout_ms);

void zri_transport_close(void);

#endif
