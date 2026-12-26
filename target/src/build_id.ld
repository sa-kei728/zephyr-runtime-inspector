	/* The linker's build ID, a note of a 16-byte header and the 20-byte ID. */
	. = ALIGN(4);
	KEEP(*(.note.gnu.build-id))
	zri_build_id = . - 20;
