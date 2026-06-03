cmake_minimum_required(VERSION 3.22)
project(retrocar_uicore LANGUAGES CXX)

set(CMAKE_AUTOMOC ON)
set(CMAKE_AUTORCC ON)
set(CMAKE_AUTOUIC ON)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Qt6 REQUIRED COMPONENTS Quick Qml)

if(COMMAND qt_standard_project_setup)
  qt_standard_project_setup()
endif()

qt_add_executable(uicore
  src/headlightcontrolmodel.cpp
  src/headlightcontrolmodel.h
  src/lightingcontrolmodel.cpp
  src/lightingcontrolmodel.h
  src/main.cpp
  src/servicehealthmodel.cpp
  src/servicehealthmodel.h
  src/storagesnapshotmodel.cpp
  src/storagesnapshotmodel.h
  src/telemetrysnapshotmodel.cpp
  src/telemetrysnapshotmodel.h
)

qt_add_qml_module(uicore
  URI RetroCAR
  VERSION 1.0
  QML_FILES
    qml/Main.qml
    qml/pages/HomePage.qml
    qml/pages/DiagnosticsPage.qml
    qml/pages/HeadlightPage.qml
    qml/pages/LightingPage.qml
    qml/pages/StoragePage.qml
)

target_link_libraries(uicore PRIVATE Qt6::Core Qt6::Quick Qt6::Qml)
