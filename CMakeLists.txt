cmake_minimum_required(VERSION 3.8)
project(imx6_face_model_smoke LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 11)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC OFF)

find_package(ncnn CONFIG REQUIRED)

set(QT5_SYSROOT "$ENV{OECORE_TARGET_SYSROOT}")
set(QT5_INCLUDE_DIR "${QT5_SYSROOT}/usr/include/qt5")
include_directories("${QT5_INCLUDE_DIR}" "${QT5_INCLUDE_DIR}/QtCore" "${QT5_INCLUDE_DIR}/QtGui")
find_library(QT5_CORE Qt5Core PATHS "${QT5_SYSROOT}/usr/lib" NO_DEFAULT_PATH)
find_library(QT5_GUI Qt5Gui PATHS "${QT5_SYSROOT}/usr/lib" NO_DEFAULT_PATH)

add_executable(face_model_smoke src/arm_model_smoke.cpp)
target_link_libraries(face_model_smoke PRIVATE ncnn "${QT5_CORE}" "${QT5_GUI}")

add_executable(face_qt_camera src/qt_camera_keys.cpp)
find_library(QT5_WIDGETS Qt5Widgets PATHS "${QT5_SYSROOT}/usr/lib" NO_DEFAULT_PATH)
target_include_directories(face_qt_camera PRIVATE "${QT5_INCLUDE_DIR}/QtWidgets")
target_link_libraries(face_qt_camera PRIVATE ncnn "${QT5_WIDGETS}" "${QT5_GUI}" "${QT5_CORE}" pthread)
