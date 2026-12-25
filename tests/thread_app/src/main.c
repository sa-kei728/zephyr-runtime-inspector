/* Runs threads that behave in known ways. test_f04_target.py expects these values. */

#include <zephyr/kernel.h>

#include <zri/boot.h>

#define STACK_SIZE 1024
#define DEEP_STACK_SIZE 2048

static void wait_forever(void *p1, void *p2, void *p3)
{
	k_sleep(K_FOREVER);
}

static void use_most_of_the_stack(void *p1, void *p2, void *p3)
{
	volatile char block[DEEP_STACK_SIZE / 8 * 7];

	for (size_t i = 0; i < sizeof(block); i++) {
		block[i] = 0;
	}
	k_sleep(K_FOREVER);
}

/* Does not wait by the clock, because that goes on while QEMU itself has to wait. */
static void work(int amount)
{
	for (volatile int i = 0; i < amount; i++) {
	}
}

static void work_now_and_then(void *p1, void *p2, void *p3)
{
	while (true) {
		work(100000);
		k_sleep(K_MSEC(20));
	}
}

static void work_once(void *p1, void *p2, void *p3)
{
	work(2000000);
	k_sleep(K_FOREVER);
}

static void never_pause(void *p1, void *p2, void *p3)
{
	while (true) {
	}
}

#define THREAD(name, stack_size, entry, prio)                                                      \
	K_THREAD_DEFINE(name, stack_size, entry, NULL, NULL, NULL, prio, 0, 0)

THREAD(urgent, STACK_SIZE, wait_forever, -2);
THREAD(deep, DEEP_STACK_SIZE, use_most_of_the_stack, 2);
THREAD(twin, STACK_SIZE, work_now_and_then, 3);
THREAD(twin_2, STACK_SIZE, work_once, 4);
THREAD(quoted, STACK_SIZE, wait_forever, 5);
THREAD(busy, STACK_SIZE, never_pause, K_LOWEST_APPLICATION_THREAD_PRIO);

static struct k_thread unnamed;
static K_THREAD_STACK_DEFINE(unnamed_stack, STACK_SIZE);

int main(void)
{
	k_thread_name_set(twin_2, "twin");
	k_thread_name_set(quoted, "say \"hi\"");
	k_thread_create(&unnamed, unnamed_stack, STACK_SIZE, wait_forever, NULL, NULL, NULL, 6, 0,
			K_NO_WAIT);
	zri_app_ready();
	return 0;
}
