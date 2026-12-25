/* Records the initialization steps, main(), and when the application is ready. */

#include <inttypes.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/init.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include <zri/boot.h>

#include "boot.h"

struct step {
	const struct init_entry *entry;
	uint32_t start;
	uint32_t end;
	int result;
	uint8_t level;
};

struct moment {
	bool reached;
	uint32_t cycles;
};

static struct step steps[CONFIG_ZRI_BOOT_RECORDS];
static uint32_t recorded;
static uint32_t lost;
static struct moment main_start;
static struct moment app_ready;

/* The linker option --wrap sends the calls of the kernel here. */
void __real_sys_trace_sys_init_enter(const struct init_entry *entry, int level);
void __real_sys_trace_sys_init_exit(const struct init_entry *entry, int level, int result);
int __real_main(void);

void __wrap_sys_trace_sys_init_enter(const struct init_entry *entry, int level)
{
	__real_sys_trace_sys_init_enter(entry, level);
	if (recorded < ARRAY_SIZE(steps)) {
		steps[recorded].entry = entry;
		steps[recorded].level = level;
		steps[recorded].start = k_cycle_get_32();
	}
}

void __wrap_sys_trace_sys_init_exit(const struct init_entry *entry, int level, int result)
{
	const uint32_t end = k_cycle_get_32();

	if (recorded < ARRAY_SIZE(steps)) {
		steps[recorded].end = end;
		steps[recorded].result = result;
		recorded++;
	} else {
		lost++;
	}
	__real_sys_trace_sys_init_exit(entry, level, result);
}

int __wrap_main(void)
{
	main_start = (struct moment){.reached = true, .cycles = k_cycle_get_32()};
	return __real_main();
}

void zri_app_ready(void)
{
	if (!app_ready.reached) {
		app_ready = (struct moment){.reached = true, .cycles = k_cycle_get_32()};
	}
}

static bool is_trusted(int level, uint32_t start)
{
	if (IS_ENABLED(CONFIG_ARCH_POSIX)) {
		return true;
	}
	/* k_cycle_get_32() gives 0 until the system timer runs. */
	if (start == 0) {
		return false;
	}
	/* SysTick loses time while interrupts are locked, as they are before POST_KERNEL. */
	return !IS_ENABLED(CONFIG_CORTEX_M_SYSTICK) || level >= INIT_LEVEL_ORD(POST_KERNEL);
}

#define CYCLES_SIZE sizeof("4294967295")

static const char *cycles_or_null(char buffer[CYCLES_SIZE], bool known, uint32_t cycles)
{
	if (!known) {
		return "null";
	}
	snprintk(buffer, CYCLES_SIZE, "%" PRIu32, cycles);
	return buffer;
}

static const char *moment_or_null(char buffer[CYCLES_SIZE], const struct moment *moment)
{
	return cycles_or_null(buffer,
			      moment->reached &&
				      is_trusted(INIT_LEVEL_ORD(APPLICATION), moment->cycles),
			      moment->cycles);
}

static void format_step(char *line, size_t size, const struct step *step)
{
	static const char *const levels[] = {
		[INIT_LEVEL_ORD(EARLY)] = "EARLY",
		[INIT_LEVEL_ORD(PRE_KERNEL_1)] = "PRE_KERNEL_1",
		[INIT_LEVEL_ORD(PRE_KERNEL_2)] = "PRE_KERNEL_2",
		[INIT_LEVEL_ORD(POST_KERNEL)] = "POST_KERNEL",
		[INIT_LEVEL_ORD(APPLICATION)] = "APPLICATION",
		[INIT_LEVEL_ORD(SMP)] = "SMP",
	};
	const struct device *dev = step->entry->dev;
	const uintptr_t fn = dev != NULL ? (uintptr_t)dev->ops.init : (uintptr_t)step->entry->init_fn;
	const char *quote = dev != NULL ? "\"" : "";
	const bool trusted = is_trusted(step->level, step->start);
	char start[CYCLES_SIZE];
	char end[CYCLES_SIZE];

	/* The length of the name is limited, so that every message fits and stays valid JSON. */
	snprintk(line, size,
		 "{\"type\": \"init\", \"level\": \"%s\", \"fn\": %" PRIuPTR
		 ", \"dev\": %s%.48s%s, \"start\": %s, \"end\": %s, \"result\": %d}\n",
		 levels[step->level], fn, quote, dev != NULL ? dev->name : "null", quote,
		 cycles_or_null(start, trusted, step->start),
		 cycles_or_null(end, trusted, step->end), step->result);
}

int zri_boot_report(int (*send)(const char *data, size_t len))
{
	/* Another CPU may still run steps of the SMP level. */
	const uint32_t count = recorded;
	char main_cycles[CYCLES_SIZE];
	char ready_cycles[CYCLES_SIZE];
	char line[256];
	int err;

	snprintk(line, sizeof(line),
		 "{\"type\": \"boot\", \"hz\": %u, \"records\": %" PRIu32 ", \"lost\": %" PRIu32
		 ", \"main\": %s, \"ready\": %s}\n",
		 sys_clock_hw_cycles_per_sec(), count, lost,
		 moment_or_null(main_cycles, &main_start),
		 moment_or_null(ready_cycles, &app_ready));
	err = send(line, strlen(line));

	for (uint32_t i = 0; err == 0 && i < count; i++) {
		format_step(line, sizeof(line), &steps[i]);
		err = send(line, strlen(line));
	}
	return err;
}
