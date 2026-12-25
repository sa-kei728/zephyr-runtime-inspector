cmake_minimum_required(VERSION 3.20.0)

list(APPEND EXTRA_ZEPHYR_MODULES ${CMAKE_CURRENT_SOURCE_DIR}/../../target)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(boot_app)

target_sources(app PRIVATE src/main.c)
target_include_directories(app PRIVATE ../../target/src)
