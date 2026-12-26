/* Uses known amounts of what Zephyr counts. test_f07_target.py expects these values. */

#include <zephyr/kernel.h>
#include <zephyr/net/socket.h>
#include <zephyr/stats/stats.h>

#define STATE_MS       1000
#define HEAP_BYTES     200
#define SLAB_BLOCKS    3
#define LATE_BLOCKS    2
#define DATAGRAMS      10
#define DATAGRAM_BYTES 100
#define DISCARD_PORT   9

/* The app goes from one state to the next, over and over. */
enum state {
	STATE_REST,
	STATE_USED, /* Memory is allocated. Datagrams were sent at the start of this state. */
	STATE_BUSY, /* A thread uses the CPU all the time. */
};

K_HEAP_DEFINE(demo_heap, 1024);
K_MEM_SLAB_DEFINE(demo_slab, 32, 8, 8);
static struct k_mem_slab late_slab; /* initialized at run time */
static char __aligned(8) late_slab_buffer[4 * 64];

STATS_SECT_START(demo)
STATS_SECT_ENTRY32(state)
STATS_SECT_ENTRY32(reads)
STATS_SECT_ENTRY32(datagrams)
STATS_SECT_END;
STATS_NAME_START(demo)
STATS_NAME(demo, state)
STATS_NAME(demo, reads)
STATS_NAME(demo, datagrams)
STATS_NAME_END(demo);
static STATS_SECT_DECL(demo) demo;

STATS_SECT_START(wide)
STATS_SECT_ENTRY64(large)
STATS_SECT_END;
STATS_NAME_START(wide)
STATS_NAME(wide, large)
STATS_NAME_END(wide);
static STATS_SECT_DECL(wide) wide;

/* More values than fit into one message, and without names. */
#define MANY 40
static struct {
	struct stats_hdr s_hdr;
	uint16_t values[MANY];
} many;

static K_SEM_DEFINE(busy_begins, 0, 1);

static void keep_busy(void *p1, void *p2, void *p3)
{
	while (true) {
		k_sem_take(&busy_begins, K_FOREVER);
		while (*(volatile uint32_t *)&demo.state == STATE_BUSY) {
		}
	}
}

K_THREAD_DEFINE(busy, 1024, keep_busy, NULL, NULL, NULL, K_LOWEST_APPLICATION_THREAD_PRIO, 0, 0);

static void send_datagrams(void)
{
	static const char data[DATAGRAM_BYTES];
	struct net_sockaddr_in to = {
		.sin_family = NET_AF_INET,
		.sin_port = net_htons(DISCARD_PORT),
	};
	const int sock = zsock_socket(NET_AF_INET, NET_SOCK_DGRAM, NET_IPPROTO_UDP);

	/* The computer that runs this, on native_sim and in QEMU. */
	zsock_inet_pton(NET_AF_INET, IS_ENABLED(CONFIG_ARCH_POSIX) ? "127.0.0.1" : "10.0.2.2",
			&to.sin_addr);
	for (int i = 0; i < DATAGRAMS; i++) {
		if (zsock_sendto(sock, data, sizeof(data), 0, (struct net_sockaddr *)&to,
				 sizeof(to)) == sizeof(data)) {
			STATS_INC(demo, datagrams);
		}
	}
	zsock_close(sock);
}

static void stay_in(enum state state)
{
	STATS_SET(demo, state, state);
	k_msleep(STATE_MS);
}

int main(void)
{
	void *from_heap;
	void *from_slab[SLAB_BLOCKS];
	void *from_late_slab[LATE_BLOCKS];

	(void)STATS_INIT_AND_REG(demo, STATS_SIZE_32, "demo");
	(void)STATS_INIT_AND_REG(wide, STATS_SIZE_64, "wide");
	stats_init_and_reg(&many.s_hdr, sizeof(uint16_t), MANY, NULL, 0, "many \"16\"");
	STATS_SET(demo, reads, 42);
	STATS_SET(wide, large, 1ULL << 40);
	ARRAY_FOR_EACH(many.values, i) {
		many.values[i] = i;
	}
	k_mem_slab_init(&late_slab, late_slab_buffer, 64, 4);

	while (true) {
		stay_in(STATE_REST);

		from_heap = k_heap_alloc(&demo_heap, HEAP_BYTES, K_NO_WAIT);
		ARRAY_FOR_EACH(from_slab, i) {
			k_mem_slab_alloc(&demo_slab, &from_slab[i], K_NO_WAIT);
		}
		ARRAY_FOR_EACH(from_late_slab, i) {
			k_mem_slab_alloc(&late_slab, &from_late_slab[i], K_NO_WAIT);
		}
		send_datagrams();
		stay_in(STATE_USED);

		k_heap_free(&demo_heap, from_heap);
		ARRAY_FOR_EACH(from_slab, i) {
			k_mem_slab_free(&demo_slab, from_slab[i]);
		}
		ARRAY_FOR_EACH(from_late_slab, i) {
			k_mem_slab_free(&late_slab, from_late_slab[i]);
		}
		/* On native_sim, the thread would stop the time. */
		if (!IS_ENABLED(CONFIG_ARCH_POSIX)) {
			k_sem_give(&busy_begins);
			stay_in(STATE_BUSY);
		}
	}
	return 0;
}
