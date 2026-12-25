#include <zri/boot.h>

/* The agent runs in its own thread, so the demo is ready at once. */
int main(void)
{
	zri_app_ready();
	return 0;
}
