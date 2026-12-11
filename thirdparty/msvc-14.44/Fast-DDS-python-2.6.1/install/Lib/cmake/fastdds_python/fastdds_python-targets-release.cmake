#----------------------------------------------------------------
# Generated CMake target import file for configuration "Release".
#----------------------------------------------------------------

# Commands may need to know the format version.
set(CMAKE_IMPORT_FILE_VERSION 1)

# Import target "fastdds_python" for configuration "Release"
set_property(TARGET fastdds_python APPEND PROPERTY IMPORTED_CONFIGURATIONS RELEASE)
set_target_properties(fastdds_python PROPERTIES
  IMPORTED_IMPLIB_RELEASE "${_IMPORT_PREFIX}/Lib/site-packages/fastdds/fastdds_python.lib"
  IMPORTED_LOCATION_RELEASE "${_IMPORT_PREFIX}/Lib/site-packages/fastdds/_fastdds_python.pyd"
  )

list(APPEND _cmake_import_check_targets fastdds_python )
list(APPEND _cmake_import_check_files_for_fastdds_python "${_IMPORT_PREFIX}/Lib/site-packages/fastdds/fastdds_python.lib" "${_IMPORT_PREFIX}/Lib/site-packages/fastdds/_fastdds_python.pyd" )

# Commands beyond this point should not need to know the version.
set(CMAKE_IMPORT_FILE_VERSION)
