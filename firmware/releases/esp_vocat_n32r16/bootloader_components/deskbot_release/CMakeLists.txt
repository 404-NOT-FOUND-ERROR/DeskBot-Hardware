# Reproduce the accepted N32R16 bootloader descriptor on a clean ESP-IDF
# checkout. The App and the toolchain report keep the actual SDK version.
idf_component_register(REQUIRES esp_bootloader_format)

if(CONFIG_ESPTOOLPY_FLASHSIZE_32MB AND
   CONFIG_PARTITION_TABLE_CUSTOM_FILENAME STREQUAL "partitions/deskbot-upper-assets-8m.csv")
    idf_build_get_property(sdk_label IDF_VER)
    set(release_label "v5.5.5-dirty")
    if(sdk_label STREQUAL "v5.5.5")
        idf_component_get_property(desc esp_bootloader_format COMPONENT_LIB)
        target_compile_options(${desc} PRIVATE "-UIDF_VER" "-DIDF_VER=\"${release_label}\"")
    elseif(NOT sdk_label STREQUAL release_label)
        message(FATAL_ERROR "Unexpected DeskBot bootloader SDK version: ${sdk_label}")
    endif()
    message(STATUS "DeskBot bootloader descriptor: ${release_label} (SDK: ${sdk_label})")
endif()
