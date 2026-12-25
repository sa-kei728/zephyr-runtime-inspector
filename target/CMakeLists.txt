if(CONFIG_ZRI_AGENT)
  zephyr_library_named(zri_agent)
  zephyr_library_sources(
    src/agent.c
    src/transport_tcp.c
  )
endif()
