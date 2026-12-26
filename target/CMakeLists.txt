zephyr_include_directories(include)

if(CONFIG_ZRI_AGENT)
  zephyr_library_named(zri_agent)
  zephyr_library_sources(
    src/agent.c
    src/transport_tcp.c
  )
  # The Host uses it to tell whether an ELF file is that of the running firmware.
  zephyr_link_libraries(-Wl,--build-id=sha1)
  zephyr_linker_sources(RODATA src/build_id.ld)
endif()

if(CONFIG_ZRI_BOOT)
  zephyr_library_named(zri_boot)
  zephyr_library_sources(src/boot.c)
  # zephyr_ld_options() does not reach the link for native_sim.
  zephyr_link_libraries(
    -Wl,--wrap=main,--wrap=sys_trace_sys_init_enter,--wrap=sys_trace_sys_init_exit
  )
endif()

if(CONFIG_ZRI_THREADS)
  zephyr_library_named(zri_threads)
  zephyr_library_sources(src/threads.c)
endif()

if(CONFIG_ZRI_METRICS)
  zephyr_library_named(zri_metrics)
  zephyr_library_sources(src/metrics.c)
endif()

if(CONFIG_ZRI_TRACE)
  zephyr_library_named(zri_trace)
  zephyr_library_sources(src/trace.c)
endif()
