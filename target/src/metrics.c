/* Reports the metrics that Zephyr itself collects. Nothing is measured here. */

#include <inttypes.h>
#include <stdarg.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/net_mgmt.h>
#include <zephyr/net/net_stats.h>
#include <zephyr/stats/stats.h>
#include <zephyr/sys/mem_stats.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/sys_heap.h>

#include "json.h"
#include "metrics.h"

/* Keeps each message below the longest line that the Host accepts. */
#define VALUES_IN_MESSAGE 16
#define LONGEST_NAME      64

#define SOURCE(option, name) (IS_ENABLED(option) ? "\"" name "\"" : "")

static struct {
	int (*send)(const char *data, size_t len);
	int err;
	char text[256]; /* Larger pieces fail on devices with few network buffers. */
	size_t len;
	int values; /* in the message that is being written */
} out;

static void flush(void)
{
	if (out.err == 0) {
		out.err = out.send(out.text, out.len);
	}
	out.len = 0;
}

static bool try_to_put(const char *format, va_list args)
{
	const size_t left = sizeof(out.text) - out.len;
	const size_t len = vsnprintk(&out.text[out.len], left, format, args);

	if (len >= left) {
		return false;
	}
	out.len += len;
	return true;
}

/* The text must fit into an empty buffer. */
static void put(const char *format, ...)
{
	va_list args;
	bool is_put;

	va_start(args, format);
	is_put = try_to_put(format, args);
	va_end(args);
	if (!is_put) {
		flush();
		va_start(args, format);
		try_to_put(format, args);
		va_end(args);
	}
}

static void put_name(const char *name)
{
	char copy[LONGEST_NAME + 1];
	size_t i = 0;

	if (name == NULL || name[0] == '\0') {
		put("null");
		return;
	}
	for (; i < LONGEST_NAME && name[i] != '\0'; i++) {
		copy[i] = zri_json_char(name[i]);
	}
	copy[i] = '\0';
	put("\"%s\"", copy);
}

static __maybe_unused void begin(const char *source, uintptr_t id, const char *name)
{
	put("{\"type\": \"metric\", \"source\": \"%s\", \"id\": %" PRIuPTR ", \"name\": ", source,
	    id);
	put_name(name);
	put(", \"values\": {");
	out.values = 0;
}

static void put_key(const char *key)
{
	put(out.values++ > 0 ? ", " : "");
	put_name(key);
}

static __maybe_unused void put_value(const char *key, uint64_t value)
{
	put_key(key);
	put(": %" PRIu64, value);
}

static __maybe_unused void end(void)
{
	put("}}\n");
	flush();
}

static __maybe_unused void send_memory(const char *source, uintptr_t id,
				       const struct sys_memory_stats *stats, bool has_max)
{
	begin(source, id, NULL);
	put_value("free", stats->free_bytes);
	put_value("allocated", stats->allocated_bytes);
	if (has_max) {
		put_value("max", stats->max_allocated_bytes);
	} else {
		put_key("max");
		put(": null");
	}
	end();
}

#ifdef CONFIG_ZRI_METRICS_HEAP
static struct sys_heap **heaps;
static int heap_count;

static uint32_t find_heaps(void)
{
	heap_count = sys_heap_array_get(&heaps);
	return heap_count;
}

static bool heaps_full(void)
{
	return heap_count == CONFIG_SYS_HEAP_ARRAY_SIZE;
}

static void send_heaps(void)
{
	for (int i = 0; i < heap_count; i++) {
		struct sys_memory_stats stats = {0};

		sys_heap_runtime_stats_get(heaps[i], &stats);
		send_memory("heap", (uintptr_t)heaps[i], &stats, true);
	}
}
#else
static uint32_t find_heaps(void)
{
	return 0;
}

static bool heaps_full(void)
{
	return false;
}

static void send_heaps(void)
{
}
#endif

static uint32_t lost_slabs;

#ifdef CONFIG_ZRI_METRICS_SLAB
/* Copied before anything is sent, because a slab may be gone by the time the network is ready. */
static struct {
	uintptr_t id;
	struct sys_memory_stats stats;
} slabs[CONFIG_ZRI_METRICS_SLABS_MAX];
static uint32_t slab_count;

static int record_slab(struct k_obj_core *core, void *data)
{
	struct k_mem_slab *slab = CONTAINER_OF(core, struct k_mem_slab, obj_core);

	if (slab_count == ARRAY_SIZE(slabs)) {
		lost_slabs++;
		return 0;
	}
	slabs[slab_count].id = (uintptr_t)slab;
	k_mem_slab_runtime_stats_get(slab, &slabs[slab_count].stats);
	slab_count++;
	return 0;
}

static uint32_t find_slabs(void)
{
	slab_count = 0;
	lost_slabs = 0;
	k_obj_type_walk_locked(k_obj_type_find(K_OBJ_TYPE_MEM_SLAB_ID), record_slab, NULL);
	return slab_count;
}

static void send_slabs(void)
{
	for (uint32_t i = 0; i < slab_count; i++) {
		send_memory("slab", slabs[i].id, &slabs[i].stats,
			    IS_ENABLED(CONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION));
	}
}
#else
static uint32_t find_slabs(void)
{
	return 0;
}

static void send_slabs(void)
{
}
#endif

#ifdef CONFIG_ZRI_METRICS_CPU
static uint32_t find_cpus(void)
{
	return arch_num_cpus();
}

static void send_cpus(void)
{
	for (unsigned int i = 0; i < arch_num_cpus(); i++) {
		k_thread_runtime_stats_t stats;

		k_thread_runtime_stats_cpu_get(i, &stats);
		begin("cpu", i, NULL);
		put_value("total", stats.execution_cycles);
		put_value("busy", stats.total_cycles);
		end();
	}
}
#else
static uint32_t find_cpus(void)
{
	return 0;
}

static void send_cpus(void)
{
}
#endif

#ifdef CONFIG_ZRI_METRICS_STATS
static uint32_t stats_messages; /* announced, and not sent yet */

static int count_value(struct stats_hdr *group, void *count, const char *name, uint16_t offset)
{
	(*(uint32_t *)count)++;
	return 0;
}

static int count_messages(struct stats_hdr *group, void *arg)
{
	uint32_t values = 0;

	stats_walk(group, count_value, &values);
	stats_messages += DIV_ROUND_UP(values, VALUES_IN_MESSAGE);
	return 0;
}

static uint32_t find_stats(void)
{
	stats_messages = 0;
	stats_group_walk(count_messages, NULL);
	return stats_messages;
}

static int send_value(struct stats_hdr *group, void *count, const char *name, uint16_t offset)
{
	const void *value = (const uint8_t *)group + offset;
	int *const sent = count;

	if (*sent % VALUES_IN_MESSAGE == 0) {
		if (*sent > 0) {
			end();
		}
		begin("stats", (uintptr_t)group, group->s_name);
		stats_messages--;
	}
	(*sent)++;
	/* The size has no accessor. Zephyr's own shell and MCUmgr read it in the same way. */
	switch (group->s_size) {
	case sizeof(uint16_t):
		put_value(name, *(const uint16_t *)value);
		break;
	case sizeof(uint32_t):
		put_value(name, *(const uint32_t *)value);
		break;
	case sizeof(uint64_t):
		put_value(name, *(const uint64_t *)value);
		break;
	}
	return 0;
}

static int send_group(struct stats_hdr *group, void *arg)
{
	int sent = 0;

	if (stats_messages == 0) {
		return 1; /* This group is new. It joined the end of the list after the count. */
	}
	stats_walk(group, send_value, &sent);
	if (sent > 0) {
		end();
	}
	return out.err;
}

static void send_stats(void)
{
	stats_group_walk(send_group, NULL);
}
#else
static uint32_t find_stats(void)
{
	return 0;
}

static void send_stats(void)
{
}
#endif

#ifdef CONFIG_ZRI_METRICS_NET
#define MESSAGES_PER_INTERFACE 2

static void count_interface(struct net_if *iface, void *count)
{
	*(uint32_t *)count += MESSAGES_PER_INTERFACE;
}

static uint32_t find_interfaces(void)
{
	uint32_t count = 0;

	net_if_foreach(count_interface, &count);
	return count;
}

static void send_interface(struct net_if *iface, void *arg)
{
	static struct net_stats stats; /* too large for the stack */
	const int id = net_if_get_by_iface(iface);
	char name[LONGEST_NAME + 1] = "";

	net_mgmt(NET_REQUEST_STATS_GET_ALL, iface, &stats, sizeof(stats));
	net_if_get_name(iface, name, sizeof(name));

	begin("net", id, name);
	put_value("bytes_sent", stats.bytes.sent);
	put_value("bytes_received", stats.bytes.received);
	put_value("processing_errors", stats.processing_error);
	put_value("ip_header_errors", stats.ip_errors.vhlerr);
	put_value("ip_length_high_errors", stats.ip_errors.hblenerr);
	put_value("ip_length_low_errors", stats.ip_errors.lblenerr);
	put_value("ip_fragment_errors", stats.ip_errors.fragerr);
	put_value("ip_checksum_errors", stats.ip_errors.chkerr);
	put_value("ip_protocol_errors", stats.ip_errors.protoerr);
#ifdef CONFIG_NET_STATISTICS_IPV4
	put_value("ipv4_sent", stats.ipv4.sent);
	put_value("ipv4_received", stats.ipv4.recv);
	put_value("ipv4_dropped", stats.ipv4.drop);
#endif
#ifdef CONFIG_NET_STATISTICS_IPV6
	put_value("ipv6_sent", stats.ipv6.sent);
	put_value("ipv6_received", stats.ipv6.recv);
	put_value("ipv6_dropped", stats.ipv6.drop);
#endif
	end();

	begin("net", id, name);
#ifdef CONFIG_NET_STATISTICS_ICMP
	put_value("icmp_sent", stats.icmp.sent);
	put_value("icmp_received", stats.icmp.recv);
	put_value("icmp_dropped", stats.icmp.drop);
#endif
#ifdef CONFIG_NET_STATISTICS_UDP
	put_value("udp_sent", stats.udp.sent);
	put_value("udp_received", stats.udp.recv);
	put_value("udp_dropped", stats.udp.drop);
	put_value("udp_checksum_errors", stats.udp.chkerr);
#endif
#ifdef CONFIG_NET_STATISTICS_TCP
	put_value("tcp_bytes_sent", stats.tcp.bytes.sent);
	put_value("tcp_bytes_received", stats.tcp.bytes.received);
	put_value("tcp_segments_sent", stats.tcp.sent);
	put_value("tcp_segments_received", stats.tcp.recv);
	put_value("tcp_segments_sent_again", stats.tcp.rexmit);
	put_value("tcp_segments_dropped", stats.tcp.seg_drop);
	put_value("tcp_checksum_errors", stats.tcp.chkerr);
	put_value("tcp_connections_dropped", stats.tcp.conndrop);
#endif
	end();
}

static void send_interfaces(void)
{
	net_if_foreach(send_interface, NULL);
}
#else
static uint32_t find_interfaces(void)
{
	return 0;
}

static void send_interfaces(void)
{
}
#endif

static void put_sources(void)
{
	const char *const sources[] = {
		SOURCE(CONFIG_ZRI_METRICS_HEAP, "heap"),   SOURCE(CONFIG_ZRI_METRICS_SLAB, "slab"),
		SOURCE(CONFIG_ZRI_METRICS_CPU, "cpu"),     SOURCE(CONFIG_ZRI_METRICS_STATS, "stats"),
		SOURCE(CONFIG_ZRI_METRICS_NET, "net"),
	};
	const char *separator = "";

	ARRAY_FOR_EACH(sources, i) {
		if (sources[i][0] != '\0') {
			put("%s%s", separator, sources[i]);
			separator = ", ";
		}
	}
}

int zri_metrics_report(int (*send)(const char *data, size_t len))
{
	const uint32_t records =
		find_heaps() + find_slabs() + find_cpus() + find_stats() + find_interfaces();

	out.send = send;
	out.err = 0;
	out.len = 0;

	put("{\"type\": \"metrics\", \"sources\": [");
	put_sources();
	put("], \"records\": %" PRIu32 ", \"lost\": %" PRIu32 ", \"heaps_full\": %s}\n", records,
	    lost_slabs, heaps_full() ? "true" : "false");
	flush();

	send_heaps();
	send_slabs();
	send_cpus();
	send_stats();
	send_interfaces();
	return out.err;
}
