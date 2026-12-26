cmake_minimum_required(VERSION 3.20.0)

list(APPEND EXTRA_ZEPHYR_MODULES ${CMAKE_CURRENT_SOURCE_DIR}/../../target)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(boot_app)

target_sources(app PRIVATE src/main.c)
target_include_directories(app PRIVATE ../../target/src)
if(NOT CONFIG_ZRI_AGENT)
  # As the module does with the agent, so that the Host accepts the ELF file.
  zephyr_link_libraries(-Wl,--build-id=sha1)
  zephyr_linker_sources(RODATA ../../target/src/build_id.ld)
endif()
