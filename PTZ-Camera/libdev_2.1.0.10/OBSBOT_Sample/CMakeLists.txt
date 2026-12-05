cmake_minimum_required(VERSION 3.16)

set(OBSBOT_SAMPLE_VERSION "2.1.0.10")
project(OBSBOT_Sample VERSION ${OBSBOT_SAMPLE_VERSION})

# Prohibit in-source builds
message(STATUS "CMAKE_BINARY_DIR = ${CMAKE_BINARY_DIR}")
message(STATUS "CMAKE_SOURCE_DIR = ${CMAKE_SOURCE_DIR}")
if("${CMAKE_BINARY_DIR}" STREQUAL "${CMAKE_SOURCE_DIR}")
  message(FATAL_ERROR "RM: You cannot build in a source directory (or any directory with CMakeLists.txt file). Please"
                      "make a build subdirectory. Feel free to remove CMakeCache.txt and CMakeFiles.")
endif()

set(CMAKE_CXX_STANDARD 11)
set(CMAKE_CXX_STANDARD_REQUIRED true)

set(OBSBOT_Target "OBSBOT_Sample")

add_executable(${OBSBOT_Target} main.cpp)

if(MSVC)
  target_compile_options(${OBSBOT_Target} PRIVATE /EHsc)
endif()

# set sdk path
message(STATUS "PROJECT_SOURCE_DIR = ${PROJECT_SOURCE_DIR}")
set(SDK_ROOT
    "${PROJECT_SOURCE_DIR}/.."
    CACHE PATH "OBSBOT SDK root")
set(SDK_INCLUDE_PATH "${SDK_ROOT}/include")
if(APPLE)
  if(CMAKE_OSX_ARCHITECTURES STREQUAL "arm64")
    set(SDK_LINK_PATH ${SDK_ROOT}/macos/arm64-release)
  else()
    set(SDK_LINK_PATH ${SDK_ROOT}/macos/x86_64-release)
  endif()
elseif(WIN32)
  if(CMAKE_VS_PLATFORM_NAME STREQUAL "ARM64")
    set(SDK_WINDOWS_ARCH arm64)
  else()
    set(SDK_WINDOWS_ARCH x86)
  endif()
  set(SDK_LINK_PATH "${SDK_ROOT}/windows/${SDK_WINDOWS_ARCH}-$<IF:$<CONFIG:Debug>,debug,release>")
elseif(CMAKE_SYSTEM_NAME STREQUAL "Linux")
  if(CMAKE_SYSTEM_PROCESSOR MATCHES "^(aarch64|arm64)$")
    set(SDK_LINUX_ARCH arm64)
  elseif(CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|amd64)$")
    set(SDK_LINUX_ARCH x86_64)
  else()
    message(FATAL_ERROR "Unsupported Linux SDK architecture: ${CMAKE_SYSTEM_PROCESSOR}")
  endif()
  set(SDK_LINK_PATH "${SDK_ROOT}/linux/${SDK_LINUX_ARCH}-release")
else()
  message(FATAL_ERROR "Unsupported SDK platform: ${CMAKE_SYSTEM_NAME}")
endif()

target_sources(${OBSBOT_Target} PRIVATE main.cpp)

target_include_directories(${OBSBOT_Target} PRIVATE "${SDK_INCLUDE_PATH}")

if(APPLE)
  target_link_directories(${OBSBOT_Target} PRIVATE "${SDK_LINK_PATH}")
  target_link_libraries(${OBSBOT_Target} PRIVATE dev)

  set_target_properties(
    ${OBSBOT_Target}
    PROPERTIES XCODE_ATTRIBUTE_LD_RUNPATH_SEARCH_PATHS "@executable_path @executable_path/../Frameworks"
               BUILD_RPATH "@executable_path"
               INSTALL_RPATH "@executable_path;@executable_path/../Frameworks")

  set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -Wno-deprecated-declarations -Wno-switch")
  set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -Wall -g -stdlib=libc++")
elseif(WIN32)
  target_compile_definitions(${OBSBOT_Target} PRIVATE UNICODE _UNICODE _CRT_SECURE_NO_WARNINGS _CRT_NONSTDC_NO_WARNINGS)
  target_link_options(${OBSBOT_Target} PRIVATE "LINKER:/SAFESEH:NO")

  # 为 release 版本也生成 pdb 符号文件
  set(CMAKE_C_FLAGS_RELEASE "${CMAKE_C_FLAGS_RELEASE} /Zi")
  set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} /Zi")
  set(CMAKE_SHARED_LINKER_FLAGS_RELEASE "${CMAKE_SHARED_LINKER_FLAGS_RELEASE} /DEBUG /OPT:REF /OPT:ICF")

  target_compile_options(${OBSBOT_Target} PRIVATE /wd4091 /wd4200 /wd4267 /wd4819 /wd4834 /wd4996)
  set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} /utf-8")

  target_link_directories(${OBSBOT_Target} PRIVATE "${SDK_LINK_PATH}")

  target_link_libraries(${OBSBOT_Target} PRIVATE libdev)
else()
  target_link_directories(${OBSBOT_Target} PRIVATE "${SDK_LINK_PATH}")
  target_link_libraries(${OBSBOT_Target} PRIVATE dev)
  set_target_properties(
    ${OBSBOT_Target}
    PROPERTIES BUILD_RPATH "$ORIGIN"
               BUILD_WITH_INSTALL_RPATH TRUE
               INSTALL_RPATH "$ORIGIN")
endif()

set(SAMPLE_OUTPUT_ROOT "${PROJECT_SOURCE_DIR}/cmake-build-$<IF:$<CONFIG:Debug>,debug,release>")
if(APPLE)
  set(SAMPLE_OUTPUT_PATH "${SAMPLE_OUTPUT_ROOT}/macos/${CMAKE_OSX_ARCHITECTURES}")
elseif(WIN32)
  set(SAMPLE_OUTPUT_PATH "${SAMPLE_OUTPUT_ROOT}/windows/${SDK_WINDOWS_ARCH}")
else()
  set(SAMPLE_OUTPUT_PATH "${SAMPLE_OUTPUT_ROOT}/linux/${SDK_LINUX_ARCH}")
endif()

set_target_properties(${OBSBOT_Target} PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${SAMPLE_OUTPUT_PATH}")

# 在构建目录生成复制脚本，仅复制动态库，避免旧示例程序覆盖新编译的程序。
file(
  GENERATE
  OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/CopyRuntime-$<CONFIG>.cmake"
  CONTENT
    "
file(GLOB runtime_libraries \"${SDK_LINK_PATH}/*.dll\" \"${SDK_LINK_PATH}/*.dylib\" \"${SDK_LINK_PATH}/*.so*\")
foreach(runtime_library IN LISTS runtime_libraries)
    get_filename_component(runtime_name \"\${runtime_library}\" NAME)
    configure_file(\"\${runtime_library}\" \"$<TARGET_FILE_DIR:${OBSBOT_Target}>/\${runtime_name}\" COPYONLY)
endforeach()
")
add_custom_command(
  TARGET ${OBSBOT_Target}
  POST_BUILD
  COMMAND "${CMAKE_COMMAND}" -P "${CMAKE_CURRENT_BINARY_DIR}/CopyRuntime-$<CONFIG>.cmake"
  COMMAND "${CMAKE_COMMAND}" -E make_directory "${SDK_LINK_PATH}"
  COMMAND "${CMAKE_COMMAND}" -E copy_if_different "$<TARGET_FILE:${OBSBOT_Target}>"
          "${SDK_LINK_PATH}/$<TARGET_FILE_NAME:${OBSBOT_Target}>"
  COMMENT "Copy SDK runtime libraries and package OBSBOT_Sample"
  VERBATIM)

# install
set(PROJECT_RUN_DIR ${CMAKE_BINARY_DIR}/rundir)

# target
install(TARGETS ${OBSBOT_Target} DESTINATION ${PROJECT_RUN_DIR})
# depend lib
if(APPLE)
  install(DIRECTORY ${SDK_LINK_PATH}/ DESTINATION ${PROJECT_RUN_DIR})
else()
  install(DIRECTORY ${SDK_LINK_PATH}/ DESTINATION ${PROJECT_RUN_DIR})
endif()
