/* Reports the CPU time and the stack that each thread has used. */

#include <ctype.h>
#include <inttypes.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "threads.h"

#ifdef CONFIG_THREAD_NAME
#define NAME_SIZE CONFIG_THREAD_MAX_NAME_LEN
#else
#define NAME_SIZE 1
#endif

struct record {
	uint64_t cycles;
	uintptr_t id;
	uint32_t stack;
	uint32_t used;
	bool is_measured;
	int8_t prio;
	char name[NAME_SIZE];
};

static struct record records[CONFIG_ZRI_THREADS_MAX];
static uint32_t recorded;
static uint32_t lost;

static void copy_name(char copy[NAME_SIZE], const char *name)
{
	size_t i = 0;

	while (name != NULL && i < NAME_SIZE - 1 && name[i] != '\0') {
		const bool fits_json = isprint((unsigned char)name[i]) && name[i] != '"' && name[i] != '\\';

		copy[i] = fits_json ? name[i] : '?';
		i++;
	}
	copy[i] = '\0';
}

static void record_thread(const struct k_thread *thread, void *user_data)
{
	const k_tid_t tid = (k_tid_t)thread;
	k_thread_runtime_stats_t stats;
	struct record *record;
	size_t unused = 0;

	if (recorded == ARRAY_SIZE(records)) {
		lost++;
		return;
	}
	record = &records[recorded++];
	k_thread_runtime_stats_get(tid, &stats);
	record->cycles = stats.execution_cycles;
	record->id = (uintptr_t)thread;
	record->stack = thread->stack_info.size;
	record->is_measured = k_thread_stack_space_get(tid, &unused) == 0;
	record->used = record->stack - unused;
	record->prio = k_thread_priority_get(tid);
	copy_name(record->name, k_thread_name_get(tid));
}

static void format_record(char *line, size_t size, const struct record *record)
{
	const char *quote = record->name[0] != '\0' ? "\"" : "";
	char used[sizeof("4294967295")] = "null";

	if (record->is_measured) {
		snprintk(used, sizeof(used), "%" PRIu32, record->used);
	}
	snprintk(line, size,
		 "{\"type\": \"thread\", \"id\": %" PRIuPTR ", \"name\": %s%s%s, \"prio\": %d"
		 ", \"cycles\": %" PRIu64 ", \"stack\": %" PRIu32 ", \"used\": %s}\n",
		 record->id, quote, record->name[0] != '\0' ? record->name : "null", quote,
		 record->prio, record->cycles, record->stack, used);
}

int zri_threads_report(int (*send)(const char *data, size_t len))
{
	k_thread_runtime_stats_t all;
	char line[160 + NAME_SIZE]; /* enough for the largest numbers */
	int err;

	recorded = 0;
	lost = 0;
	k_thread_runtime_stats_all_get(&all);
	k_thread_foreach_unlocked(record_thread, NULL);

	/* Sending may take long, so it starts after the kernel's list has been left. */
	snprintk(line, sizeof(line),
		 "{\"type\": \"threads\", \"cycles\": %" PRIu64 ", \"records\": %" PRIu32
		 ", \"lost\": %" PRIu32 "}\n",
		 all.execution_cycles, recorded, lost);
	err = send(line, strlen(line));

	for (uint32_t i = 0; err == 0 && i < recorded; i++) {
		format_record(line, sizeof(line), &records[i]);
		err = send(line, strlen(line));
	}
	return err;
}
